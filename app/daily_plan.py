"""Read-only preview of local sender checks, with no employer traffic or reservations."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.discovery.location import india_opportunity
from app.discovery.matching import target_role_matches
from app.discovery.service import get_profile
from app.discovery.vacancies import OPEN, unavailable
from app.dispatch import destination, now, packet
from app.dispatch_policy import budget
from app.form_questions import questions_resolved
from app.models import (ApplicantProfile, ApplicationPreparation, Company, DispatchAttempt, DispatchControl,
                        Job, JobEvidence)
from app.phase9 import eligibility
from app.tailoring import approved_proposal
from app.resumes import master_resume_id

router = APIRouter(tags=["Daily application plan"])


def inspect_job(db, job, ev, attempt, destinations):
    url = destination(job, ev)
    reasons, _ = packet(db, job, project_preparation=True)
    if attempt and (attempt.submission_started_at or attempt.state not in {"scheduled", "waiting_answers"}):
        return "hold", "automation", ["Check the existing attempt before taking further action."], None
    if url and (destinations.get(url, job.job_id) != job.job_id or (attempt and attempt.destination != url)):
        return "hold", "automation", ["Posting destination conflicts with a previous attempt."], None
    if attempt and attempt.state == "waiting_answers" and not questions_resolved(db, job.job_id):
        return "questions", "automation", ["Employer questions need answers.", *reasons], None
    if not url:
        return "assisted", "detail", reasons, None
    if not reasons:
        return "ready", "tailored-review", [], url
    checks = eligibility(db, job)
    proposal, _ = approved_proposal(db, job)
    profile = db.get(ApplicantProfile, 1)
    if not master_resume_id(db):
        step = "resumes"
    elif not checks["requirements_current"]:
        step = "requirements-review"
    elif not profile or not all(profile.data.get(key) for key in ("full_name", "email")):
        step = "profile"
    elif checks["status"] != "eligible":
        step = "requirements-review"
    elif not proposal or not proposal.evidence.get("verified_pages"):
        step = "tailored-review"
    elif job.status != "Approved" or any("manual approval required" in item for item in reasons):
        step = "job-decision"
    else:
        step = "application-preparation"
    if job.human_approval and job.status != "Approved":
        reasons.append("The manual checkbox is checked. Set tracking status to Approved and save only if you intend to proceed.")
    return "review", step, reasons, None


@router.get("/dispatch/plan")
def daily_plan(db: Session = Depends(get_db)):
    checked = now()
    schedule = budget(db, checked)
    control = db.get(DispatchControl, 1)
    enabled = bool(control and control.enabled)
    roles = get_profile(db).target_roles
    destinations = dict(db.execute(select(DispatchAttempt.destination, DispatchAttempt.job_id)).all())
    query = (select(Job, Company.name, JobEvidence, ApplicationPreparation, DispatchAttempt)
             .join(Company, Company.id == Job.company_id)
             .outerjoin(JobEvidence, JobEvidence.job_id == Job.job_id)
             .outerjoin(ApplicationPreparation, ApplicationPreparation.job_id == Job.job_id)
             .outerjoin(DispatchAttempt, DispatchAttempt.job_id == Job.job_id)
             .where(Job.status.in_(OPEN))
             .order_by(Job.date_found.desc(), Job.job_id))
    rows = []
    ready = 0
    for job, company, ev, prep, attempt in db.execute(query):
        if (not roles or not india_opportunity(job) or not target_role_matches(job.role, roles)
                or unavailable(ev) or (prep and prep.submitted_on)):
            continue
        state, step, reasons, url = inspect_job(db, job, ev, attempt, destinations)
        if state == "ready":
            ready += 1
            destinations[url] = job.job_id
        rows.append({"job_id": job.job_id, "company": company, "role": job.role, "state": state,
                     "next_step": step, "blockers": reasons,
                     "position": ready if state == "ready" else None})
    capacity = min(ready, schedule["remaining"])
    return {"checked_at": checked, "enabled": enabled, "schedule": schedule, "ready": ready,
            "within_limit": capacity, "eligible_now": capacity if enabled and schedule["can_send"] else 0,
            "targets": roles, "items": rows}
