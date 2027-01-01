"""No network or live records. Exercise preview, consent and fail-closed dispatch."""
import pytest

from app.models import JobEvidence, Resume, ResumeProposal
from test_phase12 import opportunities, MASTER
from conftest import confirm_phase9

PATH = "/jobs/b"
PROPOSALS = PATH + "/resume-proposals"
SOURCE = "Refine prompts for large language models and check outputs for accuracy and consistency."


def approve(c, draft):
    return c.post(PROPOSALS + "/" + draft["id"] + "/review", json={
        "content_sha256": draft["content_sha256"], "decision": "approve", "confirmed_truthful": True})


def test_preview_filters_rewrites_and_never_commits(opportunities, session_factory):
    c = opportunities
    with session_factory() as db:
        db.get(Resume, "master").text = MASTER.replace("Supported the service team.",
            SOURCE + "\nOther  /  Web content\nPublished articles about travel.")
        db.get(JobEvidence, "b").explanation = {
            "requirements_text": "Requirements\nQdrant\nExperience in compiler design.\nStrong distributed systems knowledge."}
        db.commit()
    preview = c.get(PATH + "/resume-preview").json()
    assert preview["match"]["evidence_coverage"] == {"percent": 33.3, "supported": 1, "total": 3}
    assert preview["pages"] == 1
    assert "PROFESSIONAL SUMMARY" in preview["content"]
    assert "Evaluate large language model responses" in preview["content"]
    assert "Published articles" not in preview["content"]
    assert "compiler design" not in preview["content"]
    assert any(item["source"] == SOURCE for item in preview["match"]["claim_sources"])
    assert c.get(PROPOSALS).json() == []
    draft = c.post(PROPOSALS, json={"preview_token": preview["token"]}).json()
    assert draft["proposed"] == preview["content"] and draft["status"] == "pending"
    assert c.post(PROPOSALS, json={"preview_token": preview["token"]}).status_code == 409
    assert not c.get(PATH + "/preparation").json()["resume_files_verified"]
    assert approve(c, draft).status_code == 200
    assert c.get(PATH + "/preparation").json()["resume_files_verified"]
    assert c.get(PATH + "/dispatch").json()["blockers"]
    assert not c.get("/dispatch").json()["attempts"]


def test_software_experience_beats_incidental_spreadsheet_use(opportunities, session_factory):
    from app.models import Job
    with session_factory() as db:
        db.get(Job, "b").role = "SDE II"
        db.get(JobEvidence, "b").explanation = {"requirements_text": "Backend services and data pipelines."}
        db.get(Resume, "master").text = MASTER.replace("Supported the service team.",
            "Tracked support tickets in Excel.\nStudio  /  Software development\nBuilt onboarding features.")
        db.commit()
    text = opportunities.get(PATH + "/resume-preview").json()["content"]
    assert "Studio" in text and "Tracked support tickets" not in text


def test_old_preview_cannot_replace_an_approval(opportunities, session_factory):
    c = opportunities
    draft = c.post(PROPOSALS, json={}).json()
    approve(c, draft).raise_for_status()
    preview = c.get(PATH + "/resume-preview").json()
    with session_factory() as db:
        db.get(JobEvidence, "b").description = "Revised posting"
        db.commit()
    assert c.post(PROPOSALS, json={"preview_token": preview["token"]}).status_code == 409
    assert c.get(PROPOSALS).json()[0]["status"] == "approved"


def test_extra_files_need_confirmation_for_this_posting(opportunities, session_factory):
    c = opportunities
    with session_factory() as db:
        db.get(JobEvidence, "b").explanation = {
            "requirements_text": "Requirements\nQdrant\nPlease attach a cover letter and transcript."}
        db.commit()
    confirm_phase9(c, "b")
    approve(c, c.post(PROPOSALS, json={}).json()).raise_for_status()
    url = PATH + "/preparation"
    body = {"resume_id":"master","checklist":{"posting_open":True,"location_eligible":True}}
    result = c.put(url, json=body).json()
    assert result["resume_files_verified"] and not result["ready"]
    assert result["additional_documents"] == ["cover letter", "transcript"]
    body["checklist"]["documents_ready"] = True
    assert c.put(url, json=body).json()["extra_documents_confirmed"]
    with session_factory() as db:
        db.get(JobEvidence, "b").description = "Updated listing"
        db.commit()
    assert not c.get(url).json()["extra_documents_confirmed"]


@pytest.mark.parametrize("field", ["pdf","docx","content"])
def test_corruption_blocks_readiness_and_export(opportunities, session_factory, field):
    c = opportunities
    draft = c.post(PROPOSALS, json={}).json()
    approve(c, draft).raise_for_status()
    with session_factory() as db:
        row = db.get(ResumeProposal, draft["id"])
        setattr(row, field, "Different claim" if field=="content" else b"broken")
        db.commit()
    assert not c.get(PATH + "/preparation").json()["resume_files_verified"]
    assert c.get(PROPOSALS + "/" + draft["id"] + "/export/pdf").status_code == 409
    assert c.get(PATH + "/dispatch").json()["packet"] is None


def test_extra_pages_fail_review(opportunities, session_factory):
    c = opportunities
    with session_factory() as db:
        db.get(Resume,"master").text = "Candidate\n" + "Supported Python applications.\n"*180
        db.commit()
    draft = c.post(PROPOSALS, json={}).json()
    assert approve(c,draft).status_code == 422
    assert c.get(PROPOSALS).json()[0]["status"] == "pending"
