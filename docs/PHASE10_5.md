# Phase 10.5 — One master résumé from many sources

The private source folder can hold many versions. The application uses one active résumé. The evidence index helps you check claims. Its contents never count toward a match by themselves.

## Review the draft

1. Open [Résumé library](http://localhost:8000/) and choose **Review PDF** under Master résumé. The Word draft is editable.
2. Expand **Review notes and source changes** and **Search evidence across versions**. Search by skill, organization or filename. Expand a result for its source files and extracted line numbers. Multiple copies of one claim do not verify it.
3. If you edit the Word draft, save it and export a matching text PDF to `resume\master\Master_Resume.pdf`. Reload the library and check the PDF again. This exact PDF is the version used for activation.
4. Once it is accurate, confirm the checkbox and select **Use reviewed PDF as master**. The API rejects a changed PDF or stale active version. You do not need to delete the previous master. **Find replacement PDF** belongs to the separate legacy import workflow.
5. In **Job review**, confirm current requirements and reassess each open match. Check the preparation uses the new master and approve the new job-specific wording before submission. Earlier application receipts remain in history.

## Add evidence later

In PowerShell, run these commands from the project folder. Put new copies in `resume\originals` to separate them from the older top-level PDF replacement feature.

```powershell
Set-Location -LiteralPath 'D:\PROJECTS\Somnath Da\Job_Pipeline'
New-Item -ItemType Directory -Force -Path '.\resume\originals'
.\.venv\Scripts\python.exe -B .\scripts\resume_sources.py
```

For continuous monitoring while PowerShell is open, use `.\.venv\Scripts\python.exe -B .\scripts\resume_sources.py --watch`. Press Ctrl+C to stop it. This only updates the evidence index.

Reload the library. The local scan checks top-level files in `resume` and recursively checks `resume/originals`. It skips `resume/master`. PDF and DOCX use pypdf and python-docx. Binary DOC files require antiword on PATH (available with this machine's Git for Windows installation). HTML in a DOC file is read as text. Scans do not perform OCR. Review any errors. Exact normalized text duplicates are grouped. Minor changes, including PDF line wrapping, can still produce separate entries. The new-text filter compares with the last changed inventory.

## Rebuild from structured data

The profile JSON is a curated local file. Review each responsibility against its evidence and update the relevant entries in `resume\master\master_profile.json`. Each page contains sections with items, wording, dates and source filenames. Resolve conflicting information yourself before adding it. The scan never rewrites the curated profile. Keep a copy of any separate Word edits before rebuilding because the following command overwrites the DOCX.

```powershell
.\.venv\Scripts\python.exe -B .\scripts\master_document.py
Start-Process -FilePath '.\resume\master\Master_Resume.docx'
```

Export the PDF in Word as described above. Use the Word and PDF files directly if you prefer editing in Word. Changes made in Word are not synchronized back to JSON. The evidence, profile, PDF and Word files are ignored by Git and excluded from Docker builds. The API reads the private folder through its read-only mount.

## Install the updated services on an existing instance

```powershell
docker compose up -d --build --no-deps api sender
docker compose ps
```

Recreating the API also refreshes the mounted paths after moving the project. The scanner runs on the host. The sender reads only the selected version in PostgreSQL. The dashboard does not need a new build for subsequent file changes.
