from datetime import date, datetime, timezone
from app.discovery.vacancies import listed, posting_key, reconcile_board
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.discovery.location import INDIA_LOCATIONS
from app.discovery.matching import contains, evaluate, target_role_matches, workbook_weights
from app.discovery.schemas import CandidateProfile
from app.discovery.sources import Fetcher, SourceError, fetch_jobs, resolve_board
from app.importer import duplicate_job, build_job
from app.models import Company, DiscoveryConfig, DiscoveryRun, JobEvidence, MatchingProfile
from app.schemas import JobCreate
from app.resumes import explicit_requirements


def get_profile(db):
    stored = db.get(MatchingProfile, 1)
    return CandidateProfile(**stored.settings) if stored else CandidateProfile()


def run_discovery(db, request, run_id=None):
    companies = [db.get(Company, identifier) for identifier in request.company_ids]
    if any(company is None for company in companies):
        raise ValueError("Unknown company ID; list /companies and select existing IDs")
    configs = {config.sheet: config for config in db.scalars(select(DiscoveryConfig))}
    weights = workbook_weights(configs)
    candidate = get_profile(db)
    run = DiscoveryRun(id=run_id or str(uuid4()), status="running", profile_snapshot=candidate.model_dump(), results=[])
    db.add(run)
    db.commit()
    results = []
    for company in companies:
        result = {"company_id": company.id, "company": company.name, "status": "completed",
                  "fetched": 0, "created": 0, "duplicates": 0, "irrelevant": 0, "excluded": 0,
                  "review_required": 0, "auto_approved": 0, "errors": [], "truncated": False}
        fetcher = Fetcher()
        try:
            board = None
            attempts = []
            # Cross-domain companies may have several official URLs. Try at most three.
            for career_page in company.career_pages[:3]:
                try:
                    board = resolve_board(career_page, fetcher)
                    break
                except SourceError as exc:
                    attempts.append({"career_page": career_page, "message": str(exc)})
            if board is None:
                result["source_attempts"] = attempts
                raise SourceError("No supported board resolved from the company's official career pages")
            result.update(provider=board.provider, board_url=board.url, career_page=career_page)
            batch_limit = min(request.max_jobs_per_company, 10) if board.provider == "smartrecruiters" else request.max_jobs_per_company
            # Greenhouse and Ashby return the entire board in one HTTP response.
            whole_feed = board.provider.startswith("greenhouse") or board.provider == "ashby"
            if whole_feed and request.follow_pages and not request.job_offset:
                batch_limit *= 4
            jobs, errors, truncated = fetch_jobs(board, fetcher, batch_limit, request.job_offset)
            # Larger boards can exceed the first scheduled page. Retain partial
            # results, but never reconcile absences after a page failure.
            pages = 1
            if request.follow_pages and request.job_offset == 0 and not whole_feed:
                while truncated and pages < 4 and not errors:
                    next_offset = batch_limit * pages
                    extra_fetcher = Fetcher()
                    try:
                        extra, failures, more = fetch_jobs(board, extra_fetcher, batch_limit, next_offset)
                    except SourceError as exc:
                        errors.append(str(exc))
                        break
                    finally:
                        extra_fetcher.close()
                    if not extra or {item["external_id"] for item in extra} & {item["external_id"] for item in jobs}:
                        errors.append("Empty or overlapping continuation page. Check the board again.")
                        break
                    jobs.extend(extra)
                    errors.extend(failures)
                    truncated = more
                    pages += 1
            result.update(fetched=len(jobs), errors=errors, truncated=truncated, pages=pages)
            consumed = len(jobs) + len(errors) if board.provider == "smartrecruiters" else batch_limit * pages
            result["next_offset"] = request.job_offset + consumed if truncated else None
            timestamp = reconcile_board(db, company, board, jobs, result, run,
                                        not errors and not truncated and request.job_offset == 0,
                                        candidate, configs, weights)
            for posting in jobs:
                # Limit automated intake to actual India locations. Keep the full
                # board above for reconciliation, including roles that moved abroad.
                if request.india_only:
                    if not any(contains(posting["location"] or "", loc) for loc in INDIA_LOCATIONS):
                        result["outside_india"] = result.get("outside_india", 0) + 1
                        continue
                    if candidate.target_roles and not target_role_matches(posting["title"], candidate.target_roles):
                        result["irrelevant"] += 1
                        continue
                explanation = evaluate(posting, company, candidate, configs, weights)
                if explanation["disposition"] == "irrelevant":
                    result["irrelevant"] += 1
                    continue
                if request.india_only and explanation["disposition"] == "excluded":
                    result["excluded"] += 1
                    continue
                # Stable across reruns and namespaced across companies and providers.
                job_id = posting_key(company.id, board, posting["external_id"])
                explanation["availability"] = listed(posting, timestamp)
                explanation["requirements_text"] = posting.get("requirements_text", posting["description"])
                payload = JobCreate(job_id=job_id, company=company.name, role=posting["title"],
                    location=posting["location"] or None, match_score=explanation["score"],
                    source_url=posting["url"], date_found=date.today(),
                    required_skills=explicit_requirements(posting.get("requirements_text") or posting["description"]) if explanation["title_matches"] and explanation["disposition"] == "review_required" else None,
                    # Skill keyword mentions are exposed in evidence, not asserted as requirements.
                    status="Rejected" if explanation["disposition"] == "excluded" else "New",
                    human_approval=False)
                if duplicate_job(db, payload):
                    result["duplicates"] += 1
                    continue
                try:
                    with db.begin_nested():
                        job = build_job(db, payload)
                        db.add(job)
                        db.flush()
                        db.add(JobEvidence(job_id=job_id, run_id=run.id, provider=board.provider,
                            board_url=board.url, career_page=career_page, description=posting["description"],
                            explanation=explanation))
                        db.flush()
                    result["created"] += 1
                    if job.auto_approved:
                        result["auto_approved"] += 1
                    else:
                        result[explanation["disposition"]] += 1
                except IntegrityError:
                    if duplicate_job(db, payload):
                        result["duplicates"] += 1
                    else:
                        result["errors"].append(f"Posting {posting['external_id']}: database constraint rejected row")
            if result["errors"] or result["truncated"]:
                result["status"] = "partial"
        except (SourceError, ValueError) as exc:
            result["status"] = "failed"
            result["errors"].append(str(exc)[:500])
        finally:
            fetcher.close()
        results.append(result)
        run.results = list(results)
        db.commit()
    run.finished_at = datetime.now(timezone.utc)
    statuses = [r["status"] for r in results]
    run.status = "completed" if all(s == "completed" for s in statuses) else "failed" if all(s == "failed" for s in statuses) else "partial"
    db.commit()
    return run
