# G2.3A Developer Deployment Status

## Deployment gate

This report records preflight and backup work. Deployment, original-project reindexing, browser acceptance, and the local G2.3 checkpoint are **pending** the user-managed backend restart. The backend must remain owned by the authorized Windows account; this sandbox must not stop, replace, or restart it.

## Preflight

- Branch: `main`.
- Baseline HEAD: `5a75ed3f0251cf641b375e8732537dbc30735d7a`.
- Developer database: revision `0006`; no migration is part of G2.3.
- G2.3 implementation versions: parser `4`, resolver `2`, extraction schema `3`.
- The existing live backend still reports the prior parser/resolver versions, so existing indexes need ordinary reindexing before the G2.3 extraction rules are represented.
- All 13 project records and their workspace APIs were read successfully in preflight. No original project was indexed or modified during this checkpoint. Project IDs, chat counts, index generations, and baseline graph counts are in `G2_3_EXTRACTION_RESOLUTION_REPORT.md`.
- Existing versions are guarded by index-state and evidence reuse checks: parser/schema mismatches require extraction; resolver mismatches require relationship recalculation. The normal transactional publisher removes obsolete relationships while preserving stable symbol IDs. Partial coverage remains distinct from fresh. Retrieval/citation and impact eligibility remain strict; no consumer is allowed to reinterpret partial as fresh.
- Requested improvements already supported before G2.3, those added, and intentionally unsupported cases are documented in the G2.3 extraction report.

## Backup

A verified, consistent **database-only** backup was created outside the repository before any original-project reindexing:

`C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G23A-pre-reindex-database`

Database artifact SHA-256: `c620221effed7cfcbf69104ba02992e3e7d0c4f096f82b5ded88c35783b89e0b`.

The backup verification passed SQLite integrity, foreign-key integrity, database readability, and database row/schema checks. It records revision `0006`, 13 projects, 4 conversations, 58 messages, 204 file evidence rows, 599 chunks, 206 project-file rows, 276 coverage rows, 532 symbol edges, and 750 symbol nodes. The backup intentionally contains no workspace payload; the project workspaces were verified separately through the running application. Do not treat it as a workspace archive.

## User-managed restart required

The current shell identity is `desktop-jbl410n\codexsandboxoffline`. Windows denied process-listing access (`Get-NetTCPConnection` / `Get-CimInstance Win32_Process`), so this session cannot independently validate the listener's owning PID or account. The existing API is healthy, but reports old extraction versions. The user must stop the backend from its own authorized console and start it under the authorized Windows account. Do not use Task Manager or a forced process kill from this sandbox.

In an **authorized ADMIN PowerShell** window, stop the currently running backend gracefully with `Ctrl+C` in its owning console. Then run:

```powershell
Set-Location 'C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend'
$env:ALLOW_RUNNING_PROJECT_CODE = 'false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER = 'false'
$env:LLM_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

This uses the existing virtual environment and existing configuration files; it does not edit them. Keep the backend console open. The frontend at `http://127.0.0.1:3000` does not need a restart unless its assets fail or it targets the wrong backend.

After the manual restart, verify backend health, implementation versions, revision `0006`, workspace APIs, and parser-worker initialization. Only then proceed with sequential reindexing of the specifically authorized projects (M9-Payments, Aquaguard, NeuraWebCrafters-GenAI, Chatbot-X-Song-Recommender, Wildsight), browser verification, integrity checks, and final local checkpoint. No other original project reindex is authorized.

## Working tree and verification

At report creation, intended G2.3 files are modified and `docs/G2_3_EXTRACTION_RESOLUTION_REPORT.md` is untracked. `frontend/editor/MonacoSurface.tsx` is an unrelated pre-existing modification and must remain untouched and unstaged. `git diff --check` passed during preflight (only a CRLF-to-LF advisory for `backend/app/code_parser/worker.py`). Focused G2.3 backend tests were reported as 119 passing; the complete backend suite has documented baseline failures/skips in the extraction report. No frontend source changed in G2.3, so frontend suite/build are not rerun here.

No local commit has been created. The requested checkpoint is gated on successful live deployment and reindex/browser verification.

## Live deployment result — 2026-12-15

The user confirmed a graceful manual restart under the authorized ADMIN Windows account. The live API at `http://127.0.0.1:8000` returned healthy. `http://127.0.0.1:3000` returned HTTP 200 and `/_next/static/css/app/layout.css` returned HTTP 200. The original project list returned all 13 records with available workspaces. The API did not expose a standalone code-build identifier; successful indexing responses reported parser `4` and resolver `2`, confirming the restarted service ran the G2.3 implementation. All five authorized projects were reindexed sequentially through `POST /api/projects/{project_id}/index`.

| Project | ID | Prior → final generation | Final state | Eligible / indexed / failed | Symbols / symbol relationships | File nodes / relationships | Duration |
|---|---|---:|---|---:|---:|---:|---:|
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | 3 → 4 | fresh | 7 / 7 / 0 | 17 / 9 | 7 / 3 | 0.503 s |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | 1 → 2 | partial | 68 / 67 / 1 | 234 / 232 | 69 / 58 | 1.765 s |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | 1 → 2 | fresh | 61 / 61 / 0 | 219 / 133 | 69 / 60 | 1.385 s |
| Chatbot-X-Song-Recommender | `4d1426fb-2249-4a73-bcd5-2bcc320d55a4` | 1 → 2 | fresh | 2 / 2 / 0 | 17 / 0 | 2 / 0 | 0.130 s |
| wildsight | `984687ed-334e-4ef3-9764-c64efbbb05fa` | 1 → 2 | partial | 38 / 37 / 1 | 201 / 69 | 46 / 2 | 1.241 s |

All five returned parser `4` and resolver `2`. Aquaguard retained its actual `frontend/app.js` syntax diagnostic at line 287, column 1. Wildsight retained its actual `frontend/src/App.jsx` syntax diagnostic at line 1354, column 113. Neither source was modified. Chatbot’s zero resolved relationships remain a valid result, not a fabricated or repaired graph.

The file and symbol graph APIs returned the counts above, with current generation and coverage metadata. Fresh M9 Impact Analysis succeeded at generation 4 (4 direct, 2 indirect, 1 outgoing). Aquaguard Impact Analysis correctly returned HTTP 409 with `freshness: partial`; strict partial-index rejection remains active. Aquaguard chat history returned 48 messages and NeuraWebCrafters returned 6 in their latest conversations; the pre-reindex backup recorded 4 conversations and 58 total messages. Project records remain 13 and the API retained every preflight project ID. Reindexing used source reads and did not update source files.

Read-only SQLite inspection after indexing reported revision `0006`, `integrity_check = ok`, no foreign-key violations, 13 projects, 4 conversations, 58 messages, 204 file evidence rows, 599 code chunks, 206 project files, 563 coverage rows, 532 symbol edges, and 750 symbol nodes. The higher coverage-row count is expected from publishing the new generations. The pre-reindex backup still passes its own database integrity, foreign-key, readability, ZIP CRC, and manifest checks. Its verifier now reports that database row counts and workspaces differ from live, as expected after authorized reindexing; it remains an intact pre-reindex recovery point, not a snapshot of the new generations.

## Browser verification

**Automated API verification:** The running developer API returned current Files and Functions graph metadata for all five projects, as tabulated above. Fresh M9 Impact Analysis succeeded at generation 4; partial Aquaguard Impact Analysis correctly returned HTTP 409. These checks do not prove browser interaction.

**Automated dashboard screenshot verification:** Microsoft Edge headless rendered the actual frontend and loaded the 13-project list. Screenshot: `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g23a-browser\developer-dashboard-after-hydration.png`. The DOM contained the loaded project cards; frontend HTML and CSS responses were successful. No graph UI interactions were automated and no graph screenshots were captured.

**User-performed interactive browser acceptance:** The user reports manually verifying all five authorized projects in the actual developer browser and has approved that as the interactive acceptance evidence for this checkpoint. This is user-confirmed acceptance, not an automated graph-interaction test; this session did not independently operate the graph UI.

**Unavailable automated interactive tooling:** `npm.cmd ls playwright @playwright/test --depth=0` reported an empty dependency tree; Python probes found no Selenium, Playwright, or WebSocket client. An isolated Edge DevTools attempt failed with `Edge DevTools page target did not start`. No browser automation dependencies were installed, per instruction.

The targeted regression command was:

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g23a-focused" backend\tests\test_resolution.py backend\tests\test_call_extraction.py backend\tests\test_parser_worker.py backend\tests\test_index_freshness.py backend\tests\test_partial_indexing.py backend\tests\test_symbol_graph_api.py backend\tests\test_impact_api.py
```

Result: **119 passed in 20.61s**. `git diff --check` passed. The previously documented full backend suite has known failures/skips and is not described as fully passing. No frontend code changed during this deployment, so frontend tests, type checking, and build were not repeated.

## Final deployment and checkpoint status

Final read-only checks after deployment confirmed parser `4`, resolver `2`, revision `0006`, all 13 project IDs, 4 conversations / 58 messages, SQLite integrity `ok`, no foreign-key violations, all five graph counts above, a healthy backend, and frontend HTTP 200. The user-confirmed interactive browser acceptance closes the manual acceptance gate. Automated graph interaction remains explicitly untested. The local G2.3 checkpoint is recorded in the repository commit history; the unrelated `frontend/editor/MonacoSurface.tsx` change is excluded. The developer services remain running.
