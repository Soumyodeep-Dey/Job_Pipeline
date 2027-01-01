from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import ApplicationPreparation, DispatchAttempt, Job, JobEvidence, ResumeProposal
from test_applications import prepared
from test_dispatch import ready, URL
from test_daily_answers import AT, history


@pytest.fixture
def plan(client, ready, monkeypatch):
    monkeypatch.setattr("app.daily_plan.now", lambda: AT)
    def check():
        response = client.get("/dispatch/plan")
        response.raise_for_status()
        return response.json()
    return check


def test_preview_does_not_reserve_prepare_or_send(client, ready, plan):
    first = plan()
    assert first["eligible_now"] == first["ready"] == 1
    assert first["items"][0]["position"] == 1
    assert plan() == first
    assert "pdf_sha256" not in str(first) and "test@example.org" not in str(first)
    with ready() as db:
        assert db.get(ApplicationPreparation, "apply") is None
        assert db.get(DispatchAttempt, "apply") is None
        assert len(db.scalars(select(ResumeProposal)).all()) == 2
    client.put("/dispatch", json={"enabled": False}).raise_for_status()
    paused = plan()
    assert not paused["enabled"] and paused["ready"] == 1
    assert paused["eligible_now"] == 0 and paused["schedule"]["remaining"] == 5


def test_time_and_allowance_are_separate(ready, plan, monkeypatch):
    monkeypatch.setattr("app.daily_plan.now", lambda: AT - timedelta(hours=1))
    assert plan()["eligible_now"] == 0
    monkeypatch.setattr("app.daily_plan.now", lambda: AT)
    with ready() as db:
        history(db, 5, AT)
    result = plan()
    assert result["ready"] == 1 and result["within_limit"] == result["eligible_now"] == 0


@pytest.mark.parametrize("state", ["uncertain","waiting_answers","needs_review","checking"])
def test_pending_attempts_are_not_ready(ready, plan, state):
    with ready() as db:
        db.add(DispatchAttempt(job_id="apply", state=state, destination=URL, updated_at=AT,
                message="Test only", snapshot={}, submission_started_at=AT if state=="uncertain" else None))
        db.commit()
    result = plan()
    assert not result["ready"]
    assert result["items"][0]["state"] == ("questions" if state=="waiting_answers" else "hold")


def test_scope_and_invalidation(client, ready, plan):
    with ready() as db:
        job = db.get(Job, "apply")
        job.location = "Boston, US"
        db.commit()
        assert not plan()["items"]
        job.location = "India"
        job.status = "Applied"
        db.commit()
        assert not plan()["items"]
        job.status = "New"
        db.get(JobEvidence, "apply").explanation = {"availability":{"state":"unlisted"}}
        db.commit()
        assert not plan()["items"]
        db.get(JobEvidence, "apply").explanation = {}
        db.get(JobEvidence, "apply").description = "Changed posting"
        db.commit()
    item = plan()["items"][0]
    assert item["state"] == "review" and item["next_step"] == "requirements-review"
    client.put("/matching-profile", json={"target_roles":["Security Analyst"]}).raise_for_status()
    assert not plan()["items"]


def test_duplicate_destination_and_manual_status(ready, plan):
    with ready() as db:
        job = db.get(Job, "apply")
        job.status = "New"
        job.human_approval = True
        db.commit()
        item = plan()["items"][0]
        assert item["next_step"] == "job-decision"
        assert any("checkbox" in s for s in item["blockers"])
        history(db, 1, AT)
        db.get(DispatchAttempt, "history-0").destination = URL
        db.commit()
    assert plan()["items"][0]["state"] == "hold"


def test_plan_requires_auth(client):
    client.auth = None
    assert client.get("/dispatch/plan").status_code == 401
