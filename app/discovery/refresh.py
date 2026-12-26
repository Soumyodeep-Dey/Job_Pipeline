"""Dashboard vacancy history and a one-click refresh of the workbook employers."""
from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.background import enqueue
from app.database import get_db
from app.discovery.location import india_opportunity
from app.discovery.vacancies import availability, unavailable, OPEN
from app.models import ApplicationPreparation, ApplicantProfile, BackgroundTask, Company, Job, JobEvidence
from app.phase9 import suggested_matches

router = APIRouter(tags=["Vacancy review"])


@router.get("/discovery/vacancies")
def vacancies(db: Session = Depends(get_db)):
    profile = db.get(ApplicantProfile, 1)
    actual = profile.data.get("experience_years") if profile else None
    rows = {}
    for job, ev in db.execute(select(Job, JobEvidence).join(JobEvidence).where(Job.status.in_(OPEN))):
        info = {**availability(ev), "company_id": job.company_id}
        if india_opportunity(job) and not unavailable(ev):
            suggestion = suggested_matches(db, job, ev)
            info["preview"] = suggestion["preview"]
            info["years"] = suggestion["data"]["minimum_experience_years"]
            if actual is not None and info["years"] is not None and actual < info["years"]:
                info["experience_gap"] = f"Posting suggests {info['years']:g} years. Your profile lists {actual:g}."
        rows[job.job_id] = info
    # Label historical rule exclusions explicitly, independent of employer decisions.
    excluded = select(Job.job_id).join(JobEvidence).where(
        Job.status == "Rejected", JobEvidence.explanation["disposition"].as_string() == "excluded",
        Job.job_id.not_in(select(ApplicationPreparation.job_id).where(ApplicationPreparation.submitted_on.is_not(None))))
    for identifier in db.scalars(excluded):
        rows[identifier] = {"rule_exclusion": True}
    return rows


@router.post("/discovery/refresh", status_code=202)
def refresh(db: Session = Depends(get_db)):
    """Prioritize employers with active India leads, then scan the rest in small batches."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(741911)"))
    busy = {company for task in db.scalars(select(BackgroundTask).where(
        BackgroundTask.status.in_(["queued", "running"]))) for company in task.payload["company_ids"]}
    priority = {job.company_id for job in db.scalars(select(Job).where(Job.status.in_(OPEN)))
                if india_opportunity(job)}
    known = set(db.scalars(select(Job.company_id).join(JobEvidence).distinct()))
    ids = [c.id for c in db.scalars(select(Company)) if c.career_pages and c.id not in busy]
    ids.sort(key=lambda k: (k not in priority, k not in known, k))
    tasks = []
    for index in range(0, len(ids), 5):
        task = enqueue(db, {"company_ids": ids[index:index+5], "job_offset": 0,
                            "max_jobs_per_company": 300, "follow_pages": True, "india_only": True})
        tasks.append(task.id)
    db.commit()
    return {"companies": len(ids), "already_queued_or_running": len(busy), "tasks": tasks}
