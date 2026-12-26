# Phase 11 — India discovery and vacancy review

Open [Job review](http://localhost:8000/) and select **Refresh employer listings**. This queues one pass over companies that have imported career pages, prioritizing companies with existing India leads. It skips companies already queued or running. Check **Background tasks** for progress and **Companies & discovery** for employer-level results. The task panel shows up to 20 items and prioritizes running tasks. Use **Refresh workspace** for current counts.

## What the views mean

- **India · open matches** shows new, shortlisted and approved India opportunities, with the designation filter applied by default. A listing can still require more experience than you have. **Awaiting a board check** means there is no Phase 11 listing observation yet.
- **India · include applications** also shows tracked applications. Use **All tracked jobs** and **All roles / history** for the complete tracker.
- **Unavailable / excluded / other locations** includes listings absent from a complete board and IDs whose title, location or link changed. A source removal does not record an employer rejection.
- A timestamp is the last successful observation. Errors, incomplete pages and empty feeds cannot prove absence. If an employer switches providers, old listings need separate verification.

## How discovery works

1. Start with the workbook's career URLs. Resolve an explicit board or follow up to two linked openings pages on the same official host or www alias, one hop deep. Accept one supported provider and tenant. Ambiguous or inaccessible sources remain in diagnostics.
2. Read public Greenhouse, Lever, Ashby or SmartRecruiters listings. Managed daily searches and full refreshes process up to four batches of 300 listings per board (10 per batch for SmartRecruiters). Greenhouse and Ashby use a single feed. A truncated run records a continuation offset. No closure inference uses a continuation offset.
3. Reconcile jobs by company, provider, board token and original posting ID before applying filters. Protect submitted applications and attempts where submission started. Retire outdated proposals. For revised descriptions, clear old approval and score data and require a fresh requirements review.
4. Filter automated intake to India, selected title aliases, workbook rules and experience constraints. Generic remote work alone is insufficient. The India intake counts excluded openings without creating new rejection records. The legacy API option for all locations still stores exclusions for compatibility.
5. Show separate mandatory and preferred skill suggestions, experience, work arrangement, unresolved conditions and source quotes. Estimates use the active résumé. Missing information stays unknown. A vocabulary-based parser can miss unusual wording or include false matches.

## Review a match

Open the employer link, compare the suggestions with the live posting and correct them under **Requirements and eligibility**. Confirm the actual requirements. The existing 80% rule evaluates job approval against required skills, independently of suitability and non-skill conditions. Review the exact job-specific résumé and any outstanding employer questions. The sender rechecks the employer posting before attempting submission. SmartRecruiters and unsupported custom forms require assisted completion.

## Start or update locally

Run PowerShell in the existing project with Docker Desktop running and your private .env in place.

```powershell
Set-Location -LiteralPath 'D:\PROJECTS\Somnath Da\Job_Pipeline'
docker compose up -d --build --wait
docker compose ps
Start-Process 'http://localhost:8000/'
```

The authenticated API supports `POST /discovery/refresh`, `GET /discovery/vacancies`, `GET /jobs?scope=opportunities&target_only=true` and `GET /jobs/{job_id}/requirements`. For a focused pass use **Companies & discovery**, select up to five employers and choose **Discover India jobs**. The task API accepts `india_only` and `follow_pages` independently. Existing 12-column tracker responses remain compatible. Availability and structured text live in discovery evidence, so there is no database migration.
