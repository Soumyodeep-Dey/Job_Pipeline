"""Receive minimal Gmail connector observations. Email content never runs as instructions."""
from datetime import datetime, timezone
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.dispatch_policy import INDIA
from app.models import ApplicationMail, ApplicationPreparation, Company, GmailSync, Job

router = APIRouter(prefix="/gmail", tags=["Gmail tracking"])
DB = Annotated[Session, Depends(get_db)]
GmailId = Annotated[str, Field(pattern=r"^[a-f0-9]{12,32}$")]
OUTCOMES = {"interview": "Interview", "rejection": "Rejected", "offer": "Offer"}
RECEIPT = re.compile(r"\b(?:we(?: have|'ve) received your application|application (?:has been )?received|"
                     r"thank you for applying (?:to|for)|your application (?:was|has been) submitted)\b", re.I)
ATS = {"ashbyhq.com", "greenhouse-mail.io", "lever.co", "greenhouse.io"}


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: GmailId
    thread_id: GmailId
    received_at: AwareDatetime
    domain: str = Field(pattern=r"^[a-z0-9.-]+\.[a-z]{2,}$", max_length=253)
    kind: Literal["receipt", "reply", "interview", "assessment", "rejection", "offer"]
    # Short-lived subject and relevant passage, never persisted or returned.
    evidence: str = Field(min_length=5, max_length=1600)
    authenticated_sender: bool = False


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[Observation] = Field(max_length=100)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["confirm", "dismiss"]
    job_id: str | None = None
    expected_status: str | None = None
    verified: bool = False


def tracked(db):
    query = (select(Job, Company.name, ApplicationPreparation)
             .join(Company, Company.id == Job.company_id)
             .outerjoin(ApplicationPreparation, ApplicationPreparation.job_id == Job.job_id)
             .where(Job.status.in_(["Applied", "Interview", "Offer"]) |
                    ApplicationPreparation.submitted_on.is_not(None) |
                    Job.job_id.in_(select(ApplicationMail.job_id).where(ApplicationMail.job_id.is_not(None)))))
    return {j.job_id: (j, name, prep) for j, name, prep in db.execute(query)}


def contains(value, phrase):
    clean = lambda s: " ".join(re.findall(r"\w+", s.casefold()))
    return bool(clean(phrase)) and " " + clean(phrase) + " " in " " + clean(value) + " "


def match_mail(db, msg, jobs):
    day = msg.received_at.astimezone(INDIA).date()
    eligible = {key for key, (job, _, prep) in jobs.items()
                if day >= (prep.submitted_on if prep and prep.submitted_on else job.date_found)}
    company = {key for key in eligible if contains(msg.evidence, jobs[key][1])}
    thread = set(db.scalars(select(ApplicationMail.job_id).where(
        ApplicationMail.thread_id == msg.thread_id, ApplicationMail.decision.in_(["linked", "confirmed"]),
        ApplicationMail.job_id.is_not(None)))) & eligible
    candidates = company | thread
    exact = {key for key in company if contains(msg.evidence, jobs[key][0].role)}
    # A title fragment can name a different opening (e.g. Engineer versus Engineer II).
    if len(company) > 1:
        exact.clear()
    # Do not resolve overlapping titles or competing employers by picking the first row.
    known = {key for key in candidates if jobs[key][2] and
             msg.message_id in (jobs[key][2].reference or "").lower()}
    trusted = msg.authenticated_sender and any(
        msg.domain == host or msg.domain.endswith("." + host) for host in ATS)
    if msg.kind == "receipt" and not RECEIPT.search(msg.evidence.replace("’", "'")):
        return [], None
    if exact:
        role = jobs[next(iter(exact))][0].role
        # Require the role right next to the receipt language, not in a quoted signature.
        direct = re.search(r"(?:application for|applying for) (?:the )?" + re.escape(role)
                           + r"(?= (?:position|role|at)\b|[.!?,]|$)", " ".join(msg.evidence.split()), re.I)
        if not direct:
            exact.clear()
    if (msg.kind == "receipt" and trusted and len(exact) == 1 and
            len({jobs[k][1] for k in candidates}) == 1 and thread <= exact and known <= exact):
        return sorted(candidates), next(iter(exact))
    return sorted(candidates), None


@router.get("/tracking")
def tracking(db: DB):
    jobs = tracked(db)
    sync = db.get(GmailSync, 1)
    return {"last_sync": sync.checked_at if sync else None, "last_imported": sync.imported if sync else 0,
            "jobs": [{"job_id": key, "company": name, "role": job.role, "status": job.status,
                      "submitted_on": prep.submitted_on if prep else None, "found_on": job.date_found}
                     for key, (job, name, prep) in jobs.items()],
            "events": [{"message_id": m.message_id, "thread_id": m.thread_id, "job_id": m.job_id,
                        "kind": m.kind, "received_at": m.received_at, "domain": m.domain,
                        "decision": m.decision, "candidates": m.candidates, "reviewed_at": m.reviewed_at,
                        "previous_status": m.previous_status, "suggested_status": OUTCOMES.get(m.kind)}
                       for m in db.scalars(select(ApplicationMail).order_by(ApplicationMail.received_at.desc()))]}


@router.post("/sync")
def sync_mail(batch: Batch, db: DB):
    # Serialise overlapping connector runs. The Gmail message ID is also a primary key.
    db.execute(text("SELECT pg_advisory_xact_lock(741914)"))
    jobs = tracked(db)
    now = datetime.now(timezone.utc)
    imported = []
    duplicates = ignored = 0
    seen = set()
    for msg in sorted(batch.messages, key=lambda m: m.received_at):
        if msg.message_id in seen or db.get(ApplicationMail, msg.message_id):
            duplicates += 1
            continue
        if msg.received_at > now:
            ignored += 1
            continue
        candidates, linked = match_mail(db, msg, jobs)
        if not candidates:
            ignored += 1
            continue
        seen.add(msg.message_id)
        decision = "linked" if linked else "pending"
        db.add(ApplicationMail(message_id=msg.message_id, thread_id=msg.thread_id, job_id=linked,
              candidates=candidates, kind=msg.kind, domain=msg.domain, received_at=msg.received_at,
              decision=decision))
        db.flush()
        imported.append({"message_id": msg.message_id, "decision": decision, "job_id": linked})
    db.merge(GmailSync(id=1, checked_at=now, imported=len(imported)))
    db.commit()
    return {"imported": imported, "duplicates": duplicates, "ignored": ignored}


@router.post("/events/{message_id}/review")
def review_event(message_id: GmailId, payload: Decision, db: DB):
    event = db.get(ApplicationMail, message_id, with_for_update=True)
    if not event:
        raise HTTPException(404, "Message not found")
    if event.decision != "pending":
        raise HTTPException(409, "This message has already been reviewed")
    if payload.action == "dismiss":
        event.decision = "dismissed"
    else:
        if not payload.verified or payload.job_id not in event.candidates:
            raise HTTPException(422, "Verify the original email and choose an exact tracked job")
        job = db.get(Job, payload.job_id, with_for_update=True)
        if job is None or job.job_id not in tracked(db) or job.status != payload.expected_status:
            raise HTTPException(409, "Application changed. Refresh and check again.")
        event.previous_status = job.status
        new = OUTCOMES.get(event.kind)
        if new and new != job.status:
            if job.status not in ("Applied", "Interview"):
                raise HTTPException(409, "Cannot overwrite a closed application or offer")
            job.status = new
        event.job_id, event.decision = job.job_id, "confirmed"
    event.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"decision": event.decision, "job_id": event.job_id}
