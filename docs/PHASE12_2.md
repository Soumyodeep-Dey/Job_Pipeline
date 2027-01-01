# Phase 12.2 · Preview before applying

[All phases](../README.md) · [Next → Daily application plan](PHASE13.md) · [Phase 12 matching](PHASE12.md)

## Review one application

1. In [Job review](http://localhost:8000/), select an open India posting. Read the original employer description. Compare the keyword matches with **Conditions to verify**. The evidence fraction counts each distinct required skill and each unresolved statement once. Two keyword matches plus six unanswered conditions gives 2/8, or 25%. This heuristic measures the evidence identified so far. It cannot estimate the probability of selection.
2. Choose **Check requirements**. Verify the extracted conditions, dates, location and work arrangements against your profile. Source hints are suggestions. Keep every condition you cannot verify unresolved. Save only an accurate review. Your earlier 80% job approval rule remains separate. The sender checks eligibility again before submission.
3. Choose **Review résumé** and **Preview tailored résumé**. This preview creates temporary PDF and DOCX data in memory. It leaves the master, saved drafts, approvals, preparation and sender unchanged. Compare **Check wording against the master** with the source and inspect omitted entries.
4. **Save as pending résumé** replaces the current version if a fresh draft is needed. A preview token detects changed input, approval or draft state. The new version needs your decision. Check every sentence, especially manual revisions. The résumé confirmation creates approved files and can allow an enabled sender to proceed. Pause sending in **Background tasks** before approving if you only want to inspect downloads.
5. **Before applying** lists outstanding blockers and links to the job decision, requirements and preparation checklist. A manually approved job also needs the **Approved** tracking status. A checked box by itself is insufficient. Confirm that the posting is open and the location is suitable. Save preparation. Old approved files remain available for download, but automatic sending requires the new verified export check.
6. Keep sending paused until you have checked the actual documents and resolved all outstanding conditions. Enabling the sender applies to every eligible job. It checks the application packet again before the external action. Blank or unsupported answers and extra uploads may need manual attention. Confirm submissions using receipts.

## How it works

The local matcher prioritizes role topics and demonstrated skills. It recognizes standalone sections and headings formatted as `Organization  /  Work and dates`. It selects up to three relevant internships in source order and two projects. The summary draws from project headings and supported skills. Sentence rewrites use a small dictionary of complete source sentences. Other sentences stay in the original wording. The code never sends your master to a text generation service. Unrecognized layouts or loss of matched evidence can cause fallback to the original text. A source quotation does not prove a manual edit is accurate.

The export check reads the PDF and DOCX back and compares their words with the proposal. A PDF over two pages or a mismatch blocks approval. Saved file hashes are checked again before use. DOCX pagination can vary between editors. These checks cannot certify acceptance by a particular employer's ATS.

The preparation view verifies the approved résumé automatically. The posting text is scanned for common additional files such as a transcript or cover letter. A mention can be optional and the list is incomplete. Inspect the actual posting and live form. The extra-document checkbox records readiness for this posting version and does not upload any files.

## Verification

The authenticated read-only endpoint `GET /jobs/{job_id}/resume-preview` returns text, source comparisons, omissions, page count and the preview token. The dashboard sends the token with the existing proposal creation request. No database migration is needed.

Run from the project root in PowerShell.

```powershell
docker compose config --quiet
.\test.ps1 tests/test_phase122.py tests/test_phase12.py tests/test_tailoring.py
.\test.ps1
```

The tests run on a disposable PostgreSQL instance. Browser tests use synthetic jobs and intercepted requests. No real application is submitted.
