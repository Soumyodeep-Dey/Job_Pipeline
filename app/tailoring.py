"""Human reviewed, job-specific resumes. Job approval never approves wording."""
from datetime import datetime, timezone
from difflib import unified_diff
from hashlib import sha256
import json
import os
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationPreparation, Company, Job, JobEvidence, Resume, ResumeProposal
from app.resumes import master_resume_id
from app.match_plan import plan, tailor, VERSION
from app.discovery.vacancies import unavailable
from app.resume_exports import export_resume, validate_exports

router = APIRouter(tags=['Resume review and export'])
DB = Annotated[Session, Depends(get_db)]

def digest(value):
    return sha256(value.encode('utf-8')).hexdigest()

def normalized(value):
    return value.replace('\ufffd', '-').replace('\r\n', '\n').strip()

def fingerprint(db, job):
    evidence = db.get(JobEvidence, job.job_id)
    from app.models import JobRequirementReview
    review = db.get(JobRequirementReview, job.job_id)
    review_marker = {'requirements_review_version': review.version} if review else {}
    structured = evidence.explanation.get('requirements_text') if evidence else None
    if structured and structured != evidence.description:
        review_marker['requirements_text'] = structured
    return digest(json.dumps({**review_marker, 'role': job.role, 'company': job.company_id, 'location': job.location,
        'source_url': job.source_url, 'required_skills': (job.required_skills or '').strip() or None,
        'description': evidence.description if evidence else ''}, sort_keys=True))

def latest(db, job_id):
    return db.scalar(select(ResumeProposal).where(ResumeProposal.job_id == job_id)
        .order_by(ResumeProposal.created_at.desc(), ResumeProposal.id.desc()).limit(1))

def posting_identity(job):
    return {key: getattr(job, key) for key in ('company_id', 'role', 'location', 'source_url')}


def unchanged_approval(db, job, proposal, master):
    # Wording consent belongs only to this exact job, master, text and pair of exports.
    if (proposal.status != 'approved' or not proposal.reviewed_at
            or proposal.evidence.get('posting_identity') != posting_identity(job)
            or not proposal.pdf or not proposal.docx
            or sha256(proposal.pdf).hexdigest() != proposal.pdf_sha256
            or sha256(proposal.docx).hexdigest() != proposal.docx_sha256):
        return False
    match = plan(db, job, master)
    if not match['available']:
        return False
    content, _, _ = tailor(proposal.master_text, match)
    for edit in proposal.evidence.get('edits', []):
        if edit['source_quote'] not in proposal.master_text or content.count(edit['before']) != 1:
            return False
        content = content.replace(edit['before'], edit['after'], 1)
    return content == proposal.content and digest(content) == proposal.content_sha256


def stale_reason(db, job, proposal):
    master = db.get(Resume, proposal.master_id)
    if master is None or normalized(master.text) != proposal.master_text:
        return 'Master resume content changed; create a new proposal'
    if master_resume_id(db) != proposal.master_id:
        return 'Configured master resume changed; create a new proposal'
    if fingerprint(db, job) != proposal.job_fingerprint:
        if unchanged_approval(db, job, proposal, master):
            return None
        return 'Job inputs changed. Create a fresh proposal to review the current wording.'
    return None

def needs_draft(db, job, proposal):
    if proposal is None or proposal.status == 'superseded':
        return True
    if proposal.status == 'rejected' or proposal.evidence.get('edits'):
        return False
    if proposal.status == 'approved':
        return bool(stale_reason(db, job, proposal))
    return proposal.evidence.get('version') != VERSION or bool(stale_reason(db, job, proposal))


@router.get('/jobs/{job_id}/match')
def job_match(job_id: str, db: DB):
    return plan(db, get_job(db, job_id))


def approved_proposal(db, job):
    proposal = latest(db, job.job_id)
    if proposal is None or proposal.status != 'approved':
        return None, 'Review and approve the current job-specific resume version'
    reason = stale_reason(db, job, proposal)
    if reason:
        return None, reason
    if not proposal.pdf or not proposal.docx:
        return None, 'Approved resume exports are missing'
    if (digest(proposal.content) != proposal.content_sha256 or
            sha256(proposal.pdf).hexdigest() != proposal.pdf_sha256 or
            sha256(proposal.docx).hexdigest() != proposal.docx_sha256):
        return None, 'Export integrity check failed. Review a fresh proposal.'
    return proposal, None

def get_job(db, job_id, lock=False):
    stmt = select(Job).where(Job.job_id == job_id)
    job = db.scalar(stmt.with_for_update() if lock else stmt)
    if job is None:
        raise HTTPException(404, 'Job not found')
    return job

def editable(db, job):
    prep = db.get(ApplicationPreparation, job.job_id)
    if (prep and prep.submitted_on) or job.status in ('Applied', 'Interview', 'Offer', 'Withdrawn'):
        raise HTTPException(409, 'Submitted jobs are frozen; their resume history is preserved')

def response(db, job, proposal):
    if proposal is None:
        return None
    return {'id': proposal.id, 'job_id': proposal.job_id, 'master_id': proposal.master_id,
        'created_at': proposal.created_at, 'reviewed_at': proposal.reviewed_at,
        'reviewed_by': proposal.reviewed_by, 'status': proposal.status,
        'original': proposal.master_text, 'proposed': proposal.content,
        'content_sha256': proposal.content_sha256, 'evidence': proposal.evidence,
        'diff': '\n'.join(unified_diff(proposal.master_text.splitlines(), proposal.content.splitlines(),
                         fromfile='Master resume', tofile='Proposed resume', lineterm='')),
        'stale_reason': stale_reason(db, job, proposal),
        'pdf_sha256': proposal.pdf_sha256, 'docx_sha256': proposal.docx_sha256}

class Edit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    before: str = Field(min_length=1, max_length=4000)
    after: str = Field(min_length=1, max_length=4000)
    source_quote: str = Field(min_length=1, max_length=4000)
    reason: str = Field(min_length=1, max_length=1000)

class ProposalInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    resume_id: str | None = None
    preview_token: str | None = Field(None, min_length=64, max_length=64)
    edits: list[Edit] = Field(default_factory=list, max_length=20)

class ReviewInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    decision: Literal['approve', 'reject']
    content_sha256: str = Field(min_length=64, max_length=64)
    confirmed_truthful: bool = False

@router.get('/jobs/{job_id}/resume-proposals')
def proposals(job_id: str, db: DB):
    job = get_job(db, job_id)
    return [response(db, job, p) for p in db.scalars(select(ResumeProposal)
        .where(ResumeProposal.job_id == job_id).order_by(ResumeProposal.created_at.desc(), ResumeProposal.id.desc()).limit(50))]

def preview_token(db, job, master, content):
    current = latest(db, job.job_id)
    return digest(json.dumps([fingerprint(db, job), master.id, digest(master.text), digest(content),
                              current.id if current else None, current.status if current else None]))


def checked_exports(content):
    try:
        pdf, word = export_resume(content)
        return pdf, word, validate_exports(content, pdf, word)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/jobs/{job_id}/resume-preview')
def preview_resume(job_id: str, db: DB):
    job = get_job(db, job_id)
    editable(db, job)
    selected = master_resume_id(db)
    master = db.get(Resume, selected) if selected else None
    if not master:
        raise HTTPException(422, 'Import a master résumé first')
    match = plan(db, job, master)
    if not match['available']:
        raise HTTPException(409, 'Posting unavailable')
    original = normalized(master.text)
    content, projects, changes = tailor(original, match)
    _, _, pages = checked_exports(content)
    return {'content': content, 'master_id': selected, 'pages': pages, 'words': len(content.split()),
            'original_words': len(original.split()), 'match': match, 'projects': projects,
            'changes': changes, 'token': preview_token(db, job, master, content)}


@router.post('/jobs/{job_id}/resume-proposals', status_code=201)
def create_proposal(job_id: str, payload: ProposalInput, db: DB):
    job = get_job(db, job_id, True)
    editable(db, job)
    selected = master_resume_id(db)
    if master_resume_id(db) and payload.resume_id and payload.resume_id != master_resume_id(db):
        raise HTTPException(422, 'Use the configured master resume')
    master = db.get(Resume, selected) if selected else None
    if master is None:
        raise HTTPException(422, 'Select an imported master resume first')
    original = normalized(master.text)
    evidence = plan(db, job, master)
    if not evidence['available']:
        raise HTTPException(409, 'The original posting is no longer available')
    content, projects, changes = tailor(original, evidence)
    for edit in payload.edits:
        if edit.source_quote not in original:
            raise HTTPException(422, 'Each source quote must occur verbatim in the master resume')
        if content.count(edit.before) != 1:
            raise HTTPException(422, 'Each before passage must occur exactly once in the proposed resume')
        content = content.replace(edit.before, edit.after, 1)
    if payload.preview_token and payload.preview_token != preview_token(db, job, master, content):
        raise HTTPException(409, 'The job, master or draft changed. Preview again.')
    if len(content) > 60000:
        raise HTTPException(422, 'Proposal exceeds 60000 characters')
    current = latest(db, job_id)
    if (current and current.status == 'approved' and current.evidence.get('verified_pages') and content == current.content
            and not stale_reason(db, job, current)):
        return response(db, job, current)
    for old in db.scalars(select(ResumeProposal).where(ResumeProposal.job_id == job_id,
                           ResumeProposal.status.in_(['pending', 'approved']))):
        old.status = 'superseded'
    proposal = ResumeProposal(id=str(uuid4()), job_id=job_id, master_id=master.id,
        created_at=datetime.now(timezone.utc), status='pending', master_text=original,
        job_fingerprint=fingerprint(db, job), content=content, content_sha256=digest(content),
        evidence={**evidence, 'posting_identity': posting_identity(job), 'selected_projects': projects, 'edits': [e.model_dump() for e in payload.edits],
            'automatic_change': ' '.join(changes),
            'review_note': 'Check the supporting passages, dates and claims. A keyword alone cannot establish proficiency.'})
    db.add(proposal)
    db.commit()
    return response(db, job, proposal)

@router.post('/jobs/{job_id}/resume-proposals/{proposal_id}/review')
def review(job_id: str, proposal_id: str, payload: ReviewInput, db: DB):
    job = get_job(db, job_id, True)
    editable(db, job)
    proposal = db.get(ResumeProposal, proposal_id)
    if proposal is None or proposal.job_id != job_id:
        raise HTTPException(404, 'Proposal not found for this job')
    if proposal.status != 'pending' or latest(db, job_id).id != proposal.id:
        raise HTTPException(409, 'Only the current pending proposal can be reviewed')
    if payload.content_sha256 != proposal.content_sha256:
        raise HTTPException(409, 'The displayed version does not match; reload and review it')
    reason = stale_reason(db, job, proposal)
    if reason:
        raise HTTPException(409, reason)
    if payload.decision == 'approve':
        if proposal.evidence.get('version') != VERSION:
            raise HTTPException(409, 'Preview the updated résumé and save a current draft before approving.')
        if unavailable(db.get(JobEvidence, job_id)):
            raise HTTPException(409, 'The original posting is no longer available')
        if not payload.confirmed_truthful:
            raise HTTPException(422, 'Confirm that you reviewed the exact version and its claims are truthful')
        if digest(proposal.content) != proposal.content_sha256:
            raise HTTPException(409, 'Proposal content changed. Refresh before approving.')
        pdf, word, pages = checked_exports(proposal.content)
        proposal.evidence = {**proposal.evidence, 'verified_pages': pages}
        proposal.pdf, proposal.docx = pdf, word
        proposal.pdf_sha256, proposal.docx_sha256 = sha256(pdf).hexdigest(), sha256(word).hexdigest()
        proposal.evidence = {**proposal.evidence, 'posting_identity': posting_identity(job)}
        proposal.status = 'approved'
    else:
        proposal.status = 'rejected'
    proposal.reviewed_at = datetime.now(timezone.utc)
    proposal.reviewed_by = os.getenv('AUTH_USERNAME', 'workspace-owner')
    db.commit()
    return response(db, job, proposal)

@router.get('/jobs/{job_id}/resume-proposals/{proposal_id}/export/{format}')
def download(job_id: str, proposal_id: str, format: Literal['pdf', 'docx'], db: DB):
    job = get_job(db, job_id)
    proposal = db.get(ResumeProposal, proposal_id)
    if proposal is None or proposal.job_id != job_id:
        raise HTTPException(404, 'Proposal not found for this job')
    prep = db.get(ApplicationPreparation, job_id)
    historical = bool(prep and prep.submitted_on and (prep.submission_snapshot or {}).get('resume_proposal_id') == proposal.id)
    if not historical:
        current, reason = approved_proposal(db, job)
        if reason or current.id != proposal.id:
            raise HTTPException(409, reason or 'Export only the current approved version')
    data = getattr(proposal, format)
    if not data:
        raise HTTPException(409, 'Export unavailable')
    return Response(data, media_type='application/pdf' if format == 'pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        headers={'Content-Disposition': f'attachment; filename="resume-{proposal.id}.{format}"',
                 'X-Content-SHA256': getattr(proposal, format + '_sha256')})
