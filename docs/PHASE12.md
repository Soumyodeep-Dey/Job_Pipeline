# Phase 12 · Job matching and tailored résumé drafts

[All phases](../README.md) · [Phase 11 discovery](PHASE11.md) · [Application controls](PHASE10_1.md)

Phase 12 helps you decide which India jobs to review first. It uses the single active master résumé, your saved profile and the employer's posting. The matching and drafting code runs locally. It needs no model credentials or new database tables.

## From posting to application

```mermaid
flowchart TD
  A[Workbook employers and target roles] --> B[Phase 11 discovery]
  B --> C[Open India posting]
  C --> D[Separate requirements and preferences]
  M[Active master résumé] --> E[Compare skills and show source passages]
  D --> E
  E --> F[Rank jobs for review]
  E --> G[Select relevant skill groups and projects]
  F --> H[Check posting and confirm requirements]
  H --> I{Requirements changed?}
  I -- Yes --> G
  I -- No --> J[Check eligibility and job approval]
  G --> K[Review exact draft and changes]
  K -- Revise --> G
  K -- Approve --> L[Create PDF and DOCX]
  J --> N{All sender checks pass?}
  L --> N
  N -- No --> O[Resolve questions or wait for a slot]
  N -- Yes --> P[Supported employer form]
  P --> Q{Verified receipt?}
  Q -- Yes --> R[Record application]
  Q -- Uncertain --> S[Check manually before any retry]
```

## How to use it

1. Open [Job review](http://localhost:8000/). Select **India · open matches**, **My target roles** and **Review priority**. Click **Apply filters**. Use **Most recent** for date order. These controls only change your view.
2. Select a job. Open the original posting. Check the required and preferred skills separately. A mention in the master is evidence of wording. Verify the depth of experience yourself. If the description says “Python or Scala”, you can see which one appears in the master while the condition stays unresolved.
3. Choose **1. Check requirements**. Correct the suggestions, verify work mode, years and other conditions, then save your review. Keep unresolved questions listed until you can answer them. Saving a review invalidates the previous proposal. Recheck eligibility.
4. Choose **2. Review résumé**. The enabled sender prepares drafts for open, discovered target roles while the daily window is open and capacity remains. Refresh the workspace after one 30-second cycle, or use **Create fresh proposal from master** immediately. Creating a fresh proposal replaces the current version and starts a new review. Check any edits you want to preserve first.
5. Compare the proposed text with the original and the changes. Expand each project to see why it was selected. To revise a sentence, supply the original passage, replacement, supporting quotation and reason. Every saved revision requires a new decision.
6. Approve only after checking the exact version. Approval creates downloadable PDF and DOCX files. **When automatic applications are enabled, the next sender pass can submit the approved PDF if every other check passes.** Pause automatic applications under **Background tasks** before approving if you only want to download a copy.
7. Check application readiness and the question inbox. The sender still enforces the India scope, role filters, job approval, eligibility, supported forms, duplicate checks and daily allowance. A pending draft consumes no slot. An uncertain outcome requires reconciliation.

## How to interpret the numbers

- **Suitability** comes from the workbook discovery rules. It is separate from the résumé comparison.
- **Required coverage** counts distinct required skills supported by the master, divided by the number of distinct required skills. The preferred percentage uses a separate denominator. Missing information displays as unknown. Only the existing assessment workflow can grant automatic job approval at 80% coverage. This never grants résumé approval.
- **Review priority** groups strong reviewed matches first, then high coverage with outstanding checks, unclear requirements, skill gaps, and known experience or eligibility gaps. Within a group, higher required coverage, fewer unresolved conditions and higher preferred coverage come first. Recent listings break ties. Sorting happens before pagination and does not reorder external sends.
- **How accurate are the skill suggestions?** compares a new extraction from each available, reviewed India posting with your current confirmed required skills. Precision is the fraction of suggestions you confirmed. Recall is the fraction of confirmed skills the extractor found. Each job-skill pair counts once. Empty denominators show no percentage. This measures agreement with your reviews and says nothing about interview odds.

## How the draft is built

`app/match_plan.py` gives required skills 10 points, preferred skills 4 and supported alternatives 3 when ranking a project or a skill group. Related terms provide up to 3 points per topic, doubled for topics in the title. Topic points affect ordering only. These weights are heuristics and never change eligibility or approval.

Use standalone headings such as **Technical Skills**, **Internships and Practical Experience**, **Engineering Projects** and **Education**. Put each project or internship heading on its own line using `Name  /  Description`. The builder moves complete skill groups, prioritizes two relevant projects when possible, and keeps further projects with matching evidence. It preserves employer order, dates and claims and joins wrapped lines. Unrecognized layouts may stay unchanged. The master file remains intact. Inspect the result because section parsing, aliases and ambiguous wording can produce mistakes.

`app/tailoring.py` saves the draft, its evidence and the exact version. Untouched pending drafts can be refreshed automatically. The sender leaves rejected and manually edited drafts alone. Changed inputs require a fresh review. Older reviews based on a different representation of the posting may also require confirmation. Submitted snapshots remain historical records.

Older descriptions sometimes arrive as a single paragraph. The parser recovers common headings and sentence boundaries when it recognizes them. Lists such as `Java/TypeScript/Python` stay unresolved. Check the original wording, especially when a description uses examples or unusual headings. A small number of reviews cannot establish accuracy across employers.

## Authenticated API

| Request | Use |
| --- | --- |
| `GET /jobs?scope=opportunities&target_only=true&order=match` | Review open target jobs in priority order |
| `GET /discovery/vacancies` | Check draft status, skill summaries and experience gaps |
| `GET /jobs/{job_id}/match` | Inspect matched and missing terms, alternatives and source quotes |
| `GET /discovery/match-quality` | Compare suggestions with reviewed requirements |
| `GET /jobs/{job_id}/resume-proposals` | Inspect versions, changes, evidence and stale reasons |

## PowerShell

Run these commands from the computer hosting Docker Desktop. The tests create isolated data. The application services use your existing settings, including any enabled sender.

```powershell
Set-Location -LiteralPath 'D:\PROJECTS\Somnath Da\Job_Pipeline'
docker compose images
docker compose config --quiet
docker compose up -d --wait db
docker compose build api sender
docker compose run --rm --no-deps -e TEST_POSTGRES=1 sender python -m pytest -q -p no:cacheprovider tests/test_phase12.py
# Full regression suite with the two Excel workbooks mounted read-only
docker compose run --rm --no-deps -v "${PWD}/data:/code/data:ro" -e TEST_POSTGRES=1 sender python -m pytest -q -p no:cacheprovider -rs
docker compose up -d --wait
docker compose ps
Invoke-RestMethod -Uri 'http://localhost:8000/health'
Start-Process 'http://localhost:8000/'
```

If a draft is missing, check the active master, current role filters, posting availability and sender schedule. If a skill looks wrong, check its quoted source and review the requirements. If the displayed version is stale, generate a new one before approving.
