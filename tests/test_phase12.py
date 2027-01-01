"""Phase 12 uses isolated jobs. These tests never contact an employer."""
from datetime import datetime, timezone

import pytest

from app.match_plan import tailor
from app.models import DiscoveryRun, DispatchAttempt, Job, JobEvidence, Resume
from app.sender import consider
from app.tailoring import latest
from conftest import confirm_phase9

MASTER = """Test Candidate
TECHNICAL SKILLS
Web  React, Next.js
Data  Python, SQL
INTERNSHIPS AND PRACTICAL EXPERIENCE
Example  /  Intern
Supported the service team.
ENGINEERING PROJECTS
Web UI  /  Frontend
Built a React web app.
Documents  /  Question answering
Indexed documents with Qdrant and OpenAI.
Imports  /  Data processing
Normalized data with Python
and SQL.
EDUCATION
College of Engineering"""


@pytest.fixture
def opportunities(client, session_factory, monkeypatch):
    monkeypatch.setattr("app.sender.now", lambda: datetime(2026, 11, 18, 4, 0, tzinfo=timezone.utc))
    client.put("/matching-profile", json={"target_roles": ["Data Engineer", "AI Engineer"]}).raise_for_status()
    client.put("/dispatch", json={"enabled": True}).raise_for_status()
    with session_factory() as db:
        db.add(Resume(id="master", filename="master.pdf", text=MASTER))
        db.add(DiscoveryRun(id="run", status="completed", profile_snapshot={}, results=[]))
        db.commit()
    for key, role, text in [
        ("a", "Data Engineer", "Requirements\nJava\nPreferred\nPython"),
        ("b", "AI Engineer", "Requirements\nQdrant\nPreferred\nOpenAI"),
        ("c", "Data Engineer", "Requirements\nPython and SQL\nPython or Scala\nPreferred\nKafka"),
        ("d", "Data Engineer", "Requirements\nSQL\n5 years of professional experience"),
    ]:
        client.post("/jobs", json={"job_id": key, "company": "Atlan", "role": role,
                                  "location": "Bengaluru, India"}).raise_for_status()
        with session_factory() as db:
            db.add(JobEvidence(job_id=key, run_id="run", provider="lever",
                board_url="https://jobs.lever.co/atlan", career_page="https://example.org/careers",
                description="Description", explanation={"requirements_text": text}))
            db.commit()
    return client


def test_review_priority_before_pagination_and_review_override(opportunities):
    c = opportunities
    confirm_phase9(c, "b")
    url = "/jobs?scope=opportunities&order=match&target_only=true&limit=1&offset="
    assert [c.get(url + str(n)).json()[0]["job_id"] for n in range(4)] == ["b", "c", "a", "d"]
    rows = c.get("/discovery/vacancies").json()
    assert rows["d"]["priority"] == "Experience gap"
    assert rows["b"]["priority"] == "Strong skill match"
    assert rows["a"]["preview"]["percent"] == 0
    assert rows["a"]["preferred"]["percent"] == 100
    assert c.get("/jobs/c/match").json()["reviewed"] is False
    confirm_phase9(c, "c")
    reviewed = c.get("/jobs/c/match").json()
    assert reviewed["reviewed"] and not reviewed["unresolved"]


def test_separate_evidence_and_extract_only_master_projects(opportunities):
    c = opportunities
    match = c.get("/jobs/c/match").json()
    assert match["required_coverage"]["matched"] == ["python", "sql"]
    assert match["preferred_coverage"]["missing"] == ["kafka"]
    assert match["alternatives"][0]["supported"] == ["python"]
    assert match["unresolved"] == ["Python or Scala"]
    assert all(row["source_quote"] in MASTER for row in match["requirements"])
    assert tailor("Candidate\nPython SQL", match)[0] == "Candidate\nPython SQL"
    drafts = [c.post("/jobs/" + k + "/resume-proposals", json={}).json() for k in "bc"]
    for draft, first in zip(drafts, ["Documents", "Imports"]):
        assert draft["evidence"]["selected_projects"][0]["title"].startswith(first)
        assert draft["status"] == "pending" and not draft["pdf_sha256"]
        assert "Example  /  Intern\nSupported the service team." in draft["proposed"]
        assert "College of Engineering" in draft["proposed"]
        assert draft["original"] == MASTER
        assert "Kafka" not in draft["proposed"] and "Scala" not in draft["proposed"]
    assert "Normalized data with Python and SQL." in drafts[1]["proposed"]
    assert drafts[1]["proposed"].index("Data — Python") < drafts[1]["proposed"].index("Web — React")
    assert drafts[0]["content_sha256"] != drafts[1]["content_sha256"]


def test_auto_draft_repeat_legacy_and_stale_review(opportunities, session_factory):
    c = opportunities
    confirm_phase9(c, "b")
    path = "/jobs/b/resume-proposals"
    with session_factory() as db:
        for _ in range(2):
            assert consider(db, db.get(Job, "b")) is None
        assert db.get(DispatchAttempt, "b") is None
        old = latest(db, "b")
        old.evidence = {**old.evidence, "version": "legacy"}
        db.commit()
        assert consider(db, db.get(Job, "b")) is None
    pending, older = c.get(path).json()
    assert older["status"] == "superseded" and pending["status"] == "pending"
    assert c.get("/discovery/vacancies").json()["b"]["draft"] == "pending"
    with session_factory() as db:
        db.get(JobEvidence, "b").explanation = {"requirements_text": "Requirements\nJava"}
        db.commit()
    assert c.get(path).json()[0]["stale_reason"]
    assert not c.get("/jobs/b/match").json()["reviewed"]
    assert c.post(path + "/" + pending["id"] + "/review", json={"decision": "approve",
        "content_sha256": pending["content_sha256"], "confirmed_truthful": True}).status_code == 409


@pytest.mark.parametrize("decision", ["reject", "edit", "approve"])
def test_do_not_replace_human_decisions(opportunities, session_factory, decision):
    c = opportunities
    path = "/jobs/c/resume-proposals"
    edit = {"before": "Supported the service team.", "after": "Helped the service team.",
            "source_quote": "Supported the service team.", "reason": "Clarity"}
    first = c.post(path, json={"edits": [edit] if decision == "edit" else []}).json()
    if decision != "edit":
        c.post(path + "/" + first["id"] + "/review", json={"decision": decision,
            "content_sha256": first["content_sha256"], "confirmed_truthful": True}).raise_for_status()
    with session_factory() as db:
        row = latest(db, "c")
        row.evidence = {**row.evidence, "version": "legacy"}
        db.commit()
        assert consider(db, db.get(Job, "c")) is None
    assert [r["id"] for r in c.get(path).json()] == [first["id"]]


def test_unavailable_never_drafted(opportunities, session_factory):
    with session_factory() as db:
        db.get(JobEvidence, "b").explanation = {"availability": {"state": "unlisted"}}
        db.commit()
        assert consider(db, db.get(Job, "b")) is None
        assert latest(db, "b") is None
    assert opportunities.post("/jobs/b/resume-proposals", json={}).status_code == 409


def test_quality_uses_posting_without_saved_answers(opportunities):
    c = opportunities
    assert c.get("/discovery/match-quality").json()["precision"] is None
    req = c.get("/jobs/c/requirements").json()
    c.put("/jobs/c/requirements", json={"expected_version": 0, "source_hash": req["source_hash"],
        "confirmed": True, "review_note": "One correction based on the posting",
        "data": {"required_skills": ["Python", "Scala", "Docker"]}}).raise_for_status()
    assert c.get("/discovery/match-quality").json() == {
        "reviewed_jobs": 1, "correct": 1, "suggested": 2, "confirmed": 3, "precision": 50, "recall": 33.3}


def test_flattened_posting_keeps_examples_and_choices_distinct():
    from types import SimpleNamespace
    from app.phase9 import extract_requirements
    job = SimpleNamespace(location="India", required_skills=None)
    description = ("We build services. What you’ll bring to the table: . "
                   "Knowledge of REST APIs (e.g., making calls, handling JSON). . "
                   "Proficiency in Java/TypeScript/Python. Preferred skills: Docker. "
                   "Benefits: Training in Kubernetes.")
    data = extract_requirements(job, description)["data"]
    assert data["required_skills"] == ["rest apis"]
    assert data["preferred_skills"] == ["docker"]
    assert any("Java/TypeScript/Python" in line for line in data["unresolved_requirements"])
    examples = extract_requirements(job, "Requirements: Tools (e.g., Python, Java).")["data"]
    assert not examples["required_skills"] and examples["unresolved_requirements"]


def test_dashboard_review_navigation(opportunities):
    from urllib.parse import urlsplit
    playwright = pytest.importorskip("playwright.sync_api")
    c = opportunities
    draft = c.post("/jobs/b/resume-proposals", json={}).raise_for_status().json()
    review_path = "/jobs/b/resume-proposals/" + draft["id"] + "/review"
    errors = []

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != "localhost":
            route.abort()
            return
        if route.request.method == "POST" and url.path == review_path:
            result = c.post(review_path, json=route.request.post_data_json)
        elif route.request.method == "GET":
            result = c.get(url.path + ("?" + url.query if url.query else ""))
        else:
            route.abort()
            return
        route.fulfill(status=result.status_code, body=result.content,
                      content_type=result.headers.get("content-type", "text/plain"))

    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path="/usr/bin/chromium")
        page = browser.new_page(viewport={"width": 1366, "height": 850})
        page.set_default_timeout(6000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", serve)
        page.goto("http://localhost/")
        plan = page.locator("#daily-plan")
        plan.get_by_text("Slots left", exact=True).wait_for()
        row = plan.locator(".daily-row").filter(has_text="AI Engineer").first
        row.locator("summary").click()
        assert "assisted" in row.inner_text().lower()
        row.get_by_role("button", name="Open job").click()
        page.locator("#tailored-review").wait_for()
        assert "100%" in page.locator("section.match-card").inner_text()
        page.get_by_text("2. Review résumé", exact=True).click()
        assert page.locator("#tailored-review details[open] pre").first.inner_text().startswith("Test Candidate")
        page.set_viewport_size({"width": 390, "height": 844})
        assert plan.bounding_box()["width"] <= 390
        assert page.locator("section.match-card").bounding_box()["width"] <= 390
        section = page.locator("#tailored-review")
        section.get_by_text("Preview tailored résumé", exact=True).click()
        section.get_by_text("Preview only · no changes saved", exact=True).wait_for()
        assert len(c.get("/jobs/b/resume-proposals").json()) == 1
        approve = section.get_by_role("button", name="Approve this")
        approve.click()
        section.get_by_text("Review the text and tick", exact=False).wait_for()
        assert c.get("/jobs/b/resume-proposals").json()[0]["status"] == "pending"
        section.locator("input[type=checkbox]").check()
        approve.click()
        page.get_by_text("Résumé approval · approved", exact=True).wait_for()
        page.get_by_text("Job approval · pending", exact=True).wait_for()
        section.get_by_text("Preparation checklist", exact=True).click()
        page.locator("#application-preparation").get_by_text("Your job-specific résumé is approved.", exact=False).wait_for()
        for fmt, signature in [("PDF", b"%PDF"), ("DOCX", b"PK")]:
            link = section.get_by_text("Download approved " + fmt)
            link.wait_for()
            assert c.get(link.get_attribute("href")).content.startswith(signature)
        assert not errors
        browser.close()


def test_blank_skills_and_identical_refresh_keep_exports(opportunities, session_factory):
    c = opportunities
    path = "/jobs/b/resume-proposals"
    draft = c.post(path, json={}).json()
    approved = c.post(path + "/" + draft["id"] + "/review", json={
        "decision": "approve", "content_sha256": draft["content_sha256"],
        "confirmed_truthful": True}).json()
    c.post("/jobs/b/resume-assessment", json={"required_skills": "  "}).raise_for_status()
    with session_factory() as db:
        job = db.get(Job, "b")
        assert job.required_skills is None
        assert consider(db, job) is None
    assert c.post(path, json={}).json()["id"] == approved["id"]
    confirm_phase9(c, "b")
    with session_factory() as db:
        assert consider(db, db.get(Job, "b")) is None
        assert db.get(DispatchAttempt, "b") is None
    current, = c.get(path).json()
    assert current["status"] == "approved" and not current["stale_reason"]
    for key in ("id", "reviewed_at", "pdf_sha256", "docx_sha256"):
        assert current[key] == approved[key]
    with session_factory() as db:
        db.get(JobEvidence, "b").explanation = {"requirements_text": "Requirements\nPython and SQL"}
        db.commit()
        assert consider(db, db.get(Job, "b")) is None
    new, old = c.get(path).json()
    assert new["status"] == "pending" and old["status"] == "superseded"
    assert new["content_sha256"] != old["content_sha256"]
    assert not c.get("/jobs/b/requirements").json()["review_current"]
