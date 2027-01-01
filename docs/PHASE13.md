# Phase 13 · Daily application plan

[All phases](../README.md) · [Next → Gmail application tracking](PHASE14.md) · [Previous → Phase 12.2](PHASE12_2.md)

## Check before sending

On [Job review](http://localhost:8000/), open **Today's application plan**. Click **Check again** to refresh the timestamp and counts. The plan covers open India jobs matching your saved target roles across all pages. Filters below the panel affect the opportunity list only.

| Metric | Meaning |
| --- | --- |
| Slots left | Five minus submission attempts started today in India, including attempts with uncertain receipts |
| Locally ready | Jobs that pass local checks, even when paused or outside the daily window |
| Can proceed now | Locally ready jobs within the remaining allowance, zero when paused or before 9 AM IST |
| Need attention | Jobs with missing checks, unsupported sources, pending questions or held attempts |

Five slots left and zero ready means there are no locally eligible applications to send. Discovery tasks have a separate queue. Check **Background tasks** for worker health, scheduling, answers, receipts and the sender switch.

1. Expand **View checks** for a job. Use its button to open the relevant section. The plan never edits a job or changes your sender settings.
2. Check the original posting and resolve unanswered conditions. Never remove an unresolved requirement simply to pass the check.
3. Preview the tailored résumé, verify claims and approve the exact version if appropriate. If manually approving a job, also select **Approved** under tracking status and save.
4. Return to the plan and choose **Check again**. Review all locally ready jobs before enabling automatic applications. For a held attempt, reconcile the outcome before considering another application.

## Implementation and limits

The authenticated FastAPI endpoint `GET /dispatch/plan` reads PostgreSQL via SQLAlchemy. It filters open targets, consults saved attempts and employer questions, and runs the sender's packet checks. When preparation is absent, it models the checklist the sender would construct after live verification in memory. Extra documents still require a saved confirmation. No external requests, database writes or slot reservations occur during this check. No database migration or extra service is required.

The browser shows ready jobs in sender scan order, newest discovery date first and then job ID. Positions are estimates. The plan cannot verify worker uptime, employer form changes, online availability, new questions or receipts. Another sender pass can change the allowance. The sender rechecks before clicking submit. Opening a job or refreshing the plan does not authorize sending.

## PowerShell verification

Run from the project root with Docker Desktop running. The test script creates a temporary PostgreSQL instance. The final deployment command updates only the API of an already running stack.

```powershell
docker compose images
docker compose config --quiet
docker compose -f docker-compose.test.yml config --quiet
.\test.ps1 tests/test_phase13.py tests/test_phase12.py
.\test.ps1
docker compose up -d --build --no-deps --wait api
docker compose ps
Start-Process 'http://localhost:8000/'
```

The full isolated PostgreSQL run passed 184 tests with one dependency deprecation warning. The deployed dashboard and plan endpoint were verified with the sender paused and no dispatch attempts recorded.

Automated checks cover authentication, paused and scheduled states, exhausted capacity, held attempts, duplicate destinations, target filtering, stale requirements, read-only behavior and dashboard navigation.
