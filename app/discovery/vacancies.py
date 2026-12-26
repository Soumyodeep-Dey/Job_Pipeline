"""Reconcile only records whose original provider, tenant and job ID we can prove."""
from datetime import datetime, timezone
from hashlib import sha256

from sqlalchemy import select

from app.discovery.sources import board_from_url
from app.models import (ApplicationPreparation, DispatchAttempt, Job, JobEvidence,
                        ResumeProposal)

OPEN = ("New", "Shortlisted", "Approved")


def posting_key(company_id, board, external_id):
    identity = f"{company_id}:{board.provider}:{board.token}:{external_id}"
    return "discovered-" + sha256(identity.encode()).hexdigest()[:40]


def availability(evidence):
    return (getattr(evidence, "explanation", None) or {}).get("availability", {})


def unavailable(evidence):
    return availability(evidence).get("state") in {"unlisted", "changed", "excluded"}


def listed(posting, timestamp):
    return {"state": "listed", "checked_at": timestamp, "last_seen": timestamp,
            "external_id": posting["external_id"]}


def reconcile_board(db, company, board, postings, result, run, complete, candidate, configs, weights):
    """An offset, an error, an empty page or a partial feed never proves absence."""
    from app.discovery.matching import evaluate

    timestamp = datetime.now(timezone.utc).isoformat()
    result.update(checked_at=timestamp, refreshed=0, unlisted=0, changed=0)
    by_id = {posting_key(company.id, board, p["external_id"]): p for p in postings}
    by_url = {p["url"] for p in postings}
    complete = complete and bool(postings) and len(by_id) == len(postings) == len(by_url)
    result["complete_snapshot"] = complete
    submitted = select(ApplicationPreparation.job_id).where(ApplicationPreparation.submitted_on.is_not(None))
    started = select(DispatchAttempt.job_id).where(DispatchAttempt.submission_started_at.is_not(None))
    query = (select(Job, JobEvidence).join(JobEvidence)
             .where(Job.company_id == company.id, Job.status.in_(OPEN),
                    Job.job_id.not_in(submitted), Job.job_id.not_in(started),
                    JobEvidence.provider == board.provider)
             .order_by(Job.job_id).with_for_update().execution_options(populate_existing=True))
    for job, ev in db.execute(query):
        previous = board_from_url(ev.board_url)
        if not previous or previous.token != board.token or not job.job_id.startswith("discovered-"):
            continue
        old = availability(ev)
        if old.get("checked_at", "") > run.started_at.isoformat():
            continue
        p = by_id.get(job.job_id)
        if p is None:
            if not complete or job.source_url in by_url:
                continue
            check = {**old, "state": "unlisted", "checked_at": timestamp,
                     "reason": "Missing from a complete employer board. Retained in history."}
            result["unlisted"] += 1
        elif p["url"] != job.source_url or p["title"] != job.role or (p["location"] or None) != job.location:
            check = {**listed(p, timestamp), "state": "changed", "current_title": p["title"],
                     "current_location": p["location"], "reason": "The employer changed the title, location or link for this ID."}
            result["changed"] += 1
        else:
            check = listed(p, timestamp)
            result["refreshed"] += 1
            if ev.description != p["description"]:
                result["changed"] += 1
                evaluation = evaluate(p, company, candidate, configs, weights)
                ev.description = p["description"]
                ev.explanation = evaluation
                job.match_score = evaluation["score"]
                job.required_skills = None
                job.resume_match_percent = None
                job.resume_version = None
                job.auto_approved = job.human_approval = False
                if job.status == "Approved":
                    job.status = "New"
                check["revised_at"] = timestamp
            elif old.get("revised_at"):
                check["revised_at"] = old["revised_at"]
            if ev.explanation.get("disposition") == "excluded":
                check.update(state="excluded", reason="The revised posting failed discovery rules.")
            ev.explanation = {**ev.explanation, "requirements_text": p.get("requirements_text", p["description"])}
        # Even if a removed listing later returns, old consent must not silently send it.
        if check["state"] != "listed" or check.get("revised_at") == timestamp:
            for proposal in db.scalars(select(ResumeProposal).where(
                    ResumeProposal.job_id == job.job_id, ResumeProposal.status.in_(["pending", "approved"]))):
                proposal.status = "superseded"
        ev.explanation = {**ev.explanation, "availability": check}
        ev.run_id = run.id
    return timestamp
