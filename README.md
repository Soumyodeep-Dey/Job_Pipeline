# Job Pipeline

A Python, FastAPI and PostgreSQL project for discovering jobs and tracking applications, built in cumulative phases. **Phase 1 remains the foundation; Phase 2 adds discovery on top of it.**

**Current phase — [Phase 14 · Gmail application tracking](docs/PHASE14.md)**

Ask Codex **“Sync Gmail for my tracked applications”** for an on-demand read-only search of the connected mailbox. In **Applications & follow-ups**, review ambiguous messages and proposed status changes against the original email. Refresh reloads PostgreSQL records only. No recurring Gmail check or public webhook is required.

Open **Today's application plan** in Job review to compare unused slots, locally ready jobs and the number that can proceed now. Choose **Check again** for a fresh read-only check. Each job links to its next review step. The plan never enables sending or submits applications.

Open [Job review](http://localhost:8000/) with the credentials from your private `.env`. Choose **India · open matches** and **Review priority**. Select a job to see skill evidence, open questions and the proposed résumé. Check the original posting and save reviewed requirements. **Preview tailored résumé** checks the draft without replacing a saved version. Only choose **Save as pending résumé** when ready for a new review. An 80% required-skill match may approve a job. You still approve each résumé before the enabled sender can use it.

[Phase 11](docs/PHASE11.md) continues to refresh employer listings. The application limit remains five per day from 9 AM IST, subject to availability, eligibility, answers and supported forms. All previous guides are listed below.

## All phases and documentation

| Phase | Scope | Status | Guide |
| --- | --- | --- | --- |
| 1 — Data foundation | Excel inspection/imports, company and job tables, tracking APIs, approval rules, Docker and tests | Completed | [Phase 1](docs/PHASE1.md) |
| 2 — Discovery pilot | Official source resolution, Greenhouse/Lever/Ashby feeds, explainable matching, evidence, run history and migrations | Completed as a pilot | [Phase 2](docs/PHASE2.md) |
| 3 — Coverage and matching quality | Audit career URLs and missing profiles, improve role/experience/location interpretation, evaluate decisions, handle larger boards | Implemented with documented matching limits | [Phase 3](docs/PHASE3.md) |
| 4 — Review dashboard | Company selection, discovery controls, job filters, descriptions, explanations and approval controls | Implemented | [Phase 4](docs/PHASE4.md) |
| 5 — Background automation | Workers, schedules, controlled retries, notifications and monitoring; decide whether n8n is useful | Implemented; schedules opt-in | [Phase 5](docs/PHASE5.md) |
| 6 — Application preparation and tracking | Verified profile facts, résumé versions, checklists, optional draft assistance and follow-ups | Implemented | [Phase 6](docs/PHASE6.md) |
| 7 — Reliable deployment | Authentication, deployment, backups, restore testing, monitoring and end-to-end verification | Implemented locally; public deployment configuration prepared | [Phase 7](docs/PHASE7.md) |
| 8 — Target-role automation and application assistance | Changeable designations, daily discovery, evidence-based résumé proposals, explicit version approval and PDF/DOCX exports | Implemented; external submissions remain assisted/manual | [Phase 8](docs/PHASE8.md) |
| 9 — Applicant eligibility | Confirmed profile, reusable answers, reviewed required/preferred conditions, eligibility checks and audit history | Implemented; external submissions remain assisted/manual | [Phase 9](docs/PHASE9.md) |
| 9.1 — Discovery coverage | Company source diagnostics, India visibility funnel, exclusion provenance and public SmartRecruiters connector | Implemented with source limitations | [Phase 9.1](docs/PHASE9_1.md) |
| 9.2 — Résumé library | Delete the active résumé and scan for its replacement | Implemented | [Phase 9.2](docs/PHASE9_2.md) |
| 10 — Automatic applications | Docker sender, posting and approval checks, duplicate prevention and receipt reconciliation | Implemented for supported hosted forms | [Phase 10](docs/PHASE10.md) |
| 10.1 — Daily allowance and answers | 9 AM IST start, five-send daily cap, employer questions and exact-answer reuse | Implemented for supported forms | [Phase 10.1](docs/PHASE10_1.md) |
| 10.5 — Master résumé | Compare source versions, review evidence, activate one PDF | Implemented | [Phase 10.5](docs/PHASE10_5.md) |
| 11 — India vacancy review | Follow official openings links, refresh employer boards, retire stale listings and preview requirements against the master résumé | Implemented for supported boards | [Phase 11](docs/PHASE11.md) |
| 12 — Job matching and tailored drafts | Review priority, required and preferred evidence, project selection, version protection and extraction quality | Implemented locally | [Phase 12](docs/PHASE12.md) |
| 12.2 — Focused résumé review | Role-specific summary, selected experience, source comparison, verified exports and application checks | Implemented locally | [Phase 12.2](docs/PHASE12_2.md) |
| 13 — Improved automatic applications and reusable answers | Daily plan and readiness checks alongside the existing sender and reusable answers | Implemented locally | [Phase 13](docs/PHASE13.md) · [Answers](docs/PHASE10_1.md) |
| 14 — Gmail integration and application tracking | On-demand Gmail connector, receipt matching, application timelines and outcome review | Implemented locally | [Phase 14](docs/PHASE14.md) |
| 15 — Interview preparation and recruiter communication | Interview practice and reviewed responses | Planned | — |
| 16 — Application analytics and continuous improvement | Pipeline metrics and feedback | Planned | — |
| 17 — Cloud deployment | 24/7 operation | Planned | — |

Phase 8 keeps résumé approval separate from job-match approval. Review and explicitly approve each job-specific version before exporting or using the normal submission-recording flow. Choose AI Engineer, Data Engineer or custom designations under **Background tasks → Target designations**. The existing worker uses the saved selection; changing a designation never adds unproven résumé skills.

The [daily phone reminder guide](docs/PHASE10_1.md#daily-phone-reminder) explains the 08:50 IST alert, how to record an offline reason, and how to resume applications when you start Docker later.

## Where to start

- **Imports and manual tracking:** [Phase 1 guide](docs/PHASE1.md), including workbook findings, the 12 tracker columns, endpoints and PowerShell examples.
- **Upgrading or discovering jobs:** [Phase 2 guide](docs/PHASE2.md), including backup/restore instructions, migrations, the data-flow diagram, matching rules and discovery commands.
- **Résumé import, automatic approval and coverage:** [Phase 3 guide](docs/PHASE3.md), including adding new résumés and the exact scoring formula.
- **Browser dashboard:** [Phase 4 guide](docs/PHASE4.md), including what each screen does, technology choices and approval controls.
- **Background discovery:** [Phase 5 guide](docs/PHASE5.md), including task recovery, retries, schedules, worker health and notifications.
- **Application preparation:** [Phase 6 guide](docs/PHASE6.md), including the data flow, checklist, selected-résumé approval, drafts, submission records and follow-ups.
- **Sign-in, backups and deployment:** [Phase 7 guide](docs/PHASE7.md), including authentication, restore drills, monitoring and HTTPS deployment.
- **Applicant profile and eligibility:** [Phase 9 guide](docs/PHASE9.md). Confirm your facts, review the posting requirements, and resolve eligibility blockers before approving a résumé.
- **Phase 10:** [Automatic application setup, verification and coverage](docs/PHASE10.md). Public deployment remains optional.

## Run the current application

Install Docker Desktop with Linux containers enabled. Keep both original workbooks in `data/`. Before upgrading an existing Phase 1 database, follow the [Phase 2 backup instructions](docs/PHASE2.md#start-or-upgrade-powershell).

Run from PowerShell:

```powershell
Set-Location 'D:\OFFICIAL WORK\PROJECTS\Somnath Da\Job_Pipeline'
.\.venv\Scripts\python.exe scripts/setup_local.py
docker desktop start
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod 'http://localhost:8000/health'
.\.venv\Scripts\python.exe scripts/smoke.py
Start-Process 'http://localhost:8000/'
```

If `docker desktop start` is unavailable, open Docker Desktop from the Start menu. The local `.env` uses PostgreSQL host port **15432** because Windows rejected the previous 55432 binding after the Docker update; `.env.example` retains 5432 for other machines. Containers still connect to PostgreSQL internally at `db:5432`. The API uses port **8000** unless changed in `.env`.

Docker startup applies Alembic migrations before launching the API. This is a single-owner authenticated service bound to localhost. The setup script generates private credentials in `.env`; it preserves existing database settings. See [Phase 7](docs/PHASE7.md) for first-time Python setup, sign-in, authenticated API commands and the separate HTTPS deployment configuration. Public hosting has not been activated.

Import companies before importing or creating jobs:

```powershell
$base = 'http://localhost:8000'
$credential = Get-Credential -UserName 'owner' -Message 'Credentials from .env'
$pair = $credential.UserName + ':' + $credential.GetNetworkCredential().Password
$headers = @{ Authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($pair)) }
Remove-Variable pair
Invoke-RestMethod -Method Post "$base/imports/companies" -Headers $headers
Invoke-RestMethod -Method Post "$base/imports/jobs" -Headers $headers
```

The supplied tracker originally contained headers only, so its import creates zero jobs unless you add rows. Excel imports are one-way: database updates do not write back to Excel.

## Project structure

```text
Job_Pipeline/
├── data/                    # Original Excel inputs
├── app/
│   ├── database.py          # Database connections and sessions
│   ├── models.py            # Tables and constraints
│   ├── schemas.py           # Tracker validation
│   ├── importer.py          # Excel importers
│   ├── main.py              # Tracking API and startup
│   ├── applications.py      # Phase 6 preparation and follow-up API
│   ├── migrate.py           # Migration entry point
│   └── discovery/           # Phase 2 sources, matching, service and routes
├── migrations/              # Versioned database changes
├── tests/                   # Tracking, discovery and migration tests
├── docs/
│   ├── PHASE1.md            # Preserved foundation guide
│   ├── PHASE2.md            # Discovery pilot guide
│   ├── PHASE3.md            # Coverage, resumes and approval
│   ├── PHASE4.md            # Browser dashboard guide
│   ├── PHASE5.md            # Worker, schedules and notifications
│   ├── PHASE6.md            # Preparation, submissions and follow-ups
│   └── PHASE7.md            # Sign-in, deployment, backups and monitoring
├── resume/                  # Local PDFs; excluded from Git and image
├── backups/                 # Local backups; excluded from Git
├── scripts/                 # Setup, backup/restore verification and smoke checks
├── deploy/Caddyfile          # HTTPS reverse proxy configuration
├── docker-compose.production.yml
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
├── requirements.txt
├── .env.example
└── README.md                # Overview and index for every phase
```

The main stack is Python, FastAPI, PostgreSQL, SQLAlchemy and Docker Compose. Supporting tools include openpyxl for Excel, HTTPX for source requests, Alembic for migrations, and pytest for tests. Dependency versions are in [requirements.txt](requirements.txt).

## Tests, logs and shutdown

Run these PowerShell commands from the repository root with Docker Desktop running. The test script builds the browser-capable image and starts a separate PostgreSQL 16 server with temporary storage on an internal network. It publishes no ports and mounts the Excel data read-only. Each database test gets a fresh schema, including the Alembic migration test. The script removes the test stack even when pytest fails.

```powershell
.\test.ps1
# Or run a single test file
.\test.ps1 tests/test_migrations.py
```

The test runner supplies TEST_DATABASE_URL for job_pipeline_test. Direct pytest runs require that dedicated database and will fail without explicit configuration. Never point tests at the live database. Older phase verification counts describe the former dual-engine suite.

Use these separate commands only to view logs and stop the live stack.

```powershell
docker compose logs --tail 100 api db
docker compose down
```

Normal shutdown retains the database volume. Do not add `--volumes` unless you intend to delete its data. Credentials, database backups and source workbooks are excluded from Git.

Recorded verification at phase completion: **45 tests passed for Phase 1**, and **73 for Phase 2**. These are historical results, not fresh test runs. Full results and live-pilot limitations are retained in each phase guide.

Phase 3 verification on 2026-09-27: **98 tests passed** across SQLite and PostgreSQL, Docker services healthy, and all four supplied PDF résumés imported with repeat-import deduplication verified. See [Phase 3](docs/PHASE3.md) for the matching limits and how to add new résumés.

Phase 4 verification: **102 tests passed**, Docker rebuilt successfully, and the dashboard was checked in the browser. [Open the dashboard](http://localhost:8000/).

## Documentation convention for future phases

Phase 7 verification (2026-09-30): **169 tests passed, 1 SQLite-only concurrency skip**; final security checks passed on both databases. Local services and authenticated smoke checks passed. A backup was restored into an isolated temporary container and verified (440 companies, 12 jobs, 4 résumé versions). Local and HTTPS Compose configurations validated; public deployment awaits a server/domain. See [Phase 7](docs/PHASE7.md).

Phase 5 verification (2026-09-28): **127 tests passed, 1 SQLite-only concurrency skip**; API, PostgreSQL and worker healthy. A live queued discovery task completed and produced a local notification. No recurring schedules were enabled. See [Phase 5](docs/PHASE5.md).

1. Keep this README as the project-wide overview; do not replace earlier phase documentation with the newest phase.
2. Create `docs/PHASE<N>.md` when starting each phase, following the existing uppercase naming convention.
3. Record its scope, implementation steps, technology choices, data/schema changes, commands, tests, results and limitations.
4. Link the new guide from this README and add navigation to the previous phase.
5. Preserve earlier guides and dated verification results. Clearly label compatibility notes when commands need updating for the current checkout.
6. Update the current-phase label and roadmap status to reflect actual progress. Keep unimplemented features marked as proposed.

India-focus correction (2026-09-28): dashboard defaults to India-location opportunities, retains excluded jobs in history, and rejects placeholder matching profiles. **106 tests passed.** Current pilot source limitations and discovery results are recorded in [Phase 4](docs/PHASE4.md#india-focus-correction--2026-09-28).

## India discovery and master résumé update — 2026-10-03

A full 440-company sweep fetched 2,161 postings from supported sources and populated eight India review candidates. 383 company sources remain unresolved or inaccessible; see the [coverage report and repeatable sweep commands](docs/INDIA_DISCOVERY.md). Matching now retains flagged technical candidates when exact role wording or a company keyword profile is missing. Your selected AI / Full Stack PDF is the single active master via `MASTER_RESUME_ID`; historical versions remain available with `/resumes?include_archived=true`.
