"""Private evidence and an explicit switch to the exact PDF the owner reviewed."""
from hashlib import sha256
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Job, ResumeProposal, ApplicationPreparation
from app.resumes import RESUME_DIR, lock_library, master_resume_id, store_resume

router = APIRouter(prefix="/master", tags=["Master résumé"])
FOLDER = RESUME_DIR / "master"


def read_file(name, limit=10 * 1024 * 1024):
    path = FOLDER / name
    if FOLDER.is_symlink() or path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Master draft file unavailable")
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Master file is too large")
    return content


@router.get("")
def overview(db: Session = Depends(get_db)):
    if not (FOLDER / "evidence.json").is_file():
        return {"available": False}
    data = json.loads(read_file("evidence.json"))
    pdf = read_file("Master_Resume.pdf") if (FOLDER / "Master_Resume.pdf").is_file() else None
    profile = FOLDER / "master_profile.json"
    notes = json.loads(read_file(profile.name).decode("utf-8-sig")).get("review", []) if profile.is_file() else []
    return {"available": True, "inventory": data, "review": notes,
            "has_docx": (FOLDER / "Master_Resume.docx").is_file(),
            "pdf_id": sha256(pdf).hexdigest() if pdf else None, "active_id": master_resume_id(db)}


@router.get("/draft/{format}")
def download(format: Literal["pdf", "docx"], version: str = ""):
    name = "Master_Resume." + format
    content = read_file(name)
    if version and sha256(content).hexdigest() != version:
        raise HTTPException(409, "The draft changed. Refresh the library.")
    media = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class Approval(BaseModel):
    pdf_id: str
    active_id: str | None
    confirmed: StrictBool


@router.post("/activate")
def activate(payload: Approval, db: Session = Depends(get_db)):
    if not payload.confirmed:
        raise HTTPException(422, "Review the PDF and confirm it is accurate first.")
    pdf = read_file("Master_Resume.pdf")
    library = lock_library(db)
    if library.active_id != payload.active_id or sha256(pdf).hexdigest() != payload.pdf_id:
        raise HTTPException(409, "Draft or current master changed. Refresh and review again.")
    if library.active_id == payload.pdf_id:
        return {"id": library.active_id}
    try:
        store_resume(db, "Master_Resume.pdf", pdf)
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, "Use an unencrypted, text-based résumé PDF of up to 20 pages.") from exc
    # Lock open jobs in the same order as the approval workflow. Preserve receipts.
    submitted = select(ApplicationPreparation.job_id).where(ApplicationPreparation.submitted_on.is_not(None))
    open_jobs = select(Job).where(Job.status.in_(["New", "Shortlisted", "Approved"]),
                                  Job.job_id.not_in(submitted)).order_by(Job.job_id).with_for_update()
    for job in db.scalars(open_jobs):
        if job.auto_approved and not job.human_approval and job.status == "Approved":
            job.status = "New"
        job.auto_approved = False
        job.resume_match_percent = None
        job.resume_version = None
        for proposal in db.scalars(select(ResumeProposal).where(
                ResumeProposal.job_id == job.job_id, ResumeProposal.status.in_(["pending", "approved"]))):
            proposal.status = "superseded"
    library.active_id = payload.pdf_id
    library.removed_ids = [key for key in library.removed_ids if key != payload.pdf_id]
    db.commit()
    return {"id": payload.pdf_id}
