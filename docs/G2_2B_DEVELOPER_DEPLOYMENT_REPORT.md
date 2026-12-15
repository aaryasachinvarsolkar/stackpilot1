# G2.2B Developer Migration and Live Partial-Index Deployment

**Result:** Developer migration and authorized Aquaguard publication completed on 2026-12-15. The developer services remain available at `http://127.0.0.1:8000` (backend) and `http://127.0.0.1:3000` (frontend). No commit or push was made.

## Preflight and protection

- Branch: `main`; HEAD: `d2654098683d138869f4cee89afec379fd7a6156`. G2.2 work remains in the working tree. The unrelated `frontend/editor/MonacoSurface.tsx` change is still present and was not edited.
- Developer database: `backend/stackpilot.db`; workspace root: `backend/workspaces`.
- Before migration, the database was at revision `0005`, with 13 projects, 4 conversations, 58 messages, 13 index-state rows, 315 symbol nodes, and 180 symbol-edge rows. SQLite integrity was `ok`; foreign-key check returned zero violations.
- The current DB and original workspaces were backed up before migration. Backup verification confirmed DB integrity, foreign keys, project readability checks, ZIP CRC, workspace-to-manifest consistency, schema and row-count consistency. No credentials are reproduced here.
- Aquaguard project ID: `39e5b2da-229b-49fb-83fc-392326087e12`; workspace: `backend/workspaces/aquaguard-main`; 81 source files and 48 historical chat messages. Original project IDs and metadata were preserved.

### Backup and rollback

Verified external backup: `C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G22B-pre-migration-1540`.

Artifact SHA-256 values at creation:

| Artifact | SHA-256 |
|---|---|
| `stackpilot.db` | `7F7615B9BFF64171A415BF35327C433F33C96093307EFFB4D1E0DF147124C5B8` |
| `workspaces.zip` | `729049CEFE308D3AF5AAE2FD39B95EA84D23E68F9A43099A8885ABF6F4D80BCA` |
| `manifest.json` | `41CEA01179321A4138ACB2A32458DE340012C05F5B71FE372029CDB488BC4D44` |

Rollback, if ever required: stop only the StackPilot processes and other DB writers, then run `python scripts/backup.py restore "C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G22B-pre-migration-1540" --target-db backend/stackpilot.db --move-existing`. The restore utility preserves the current DB by moving it aside and verifies the restored DB. This rollback was not needed.

The original verification passed with 347 files in the workspace archive. A post-deployment informational comparison found the backup contains files the current process identity cannot enumerate in six pre-existing workspaces (including the known Wildsight workspace); direct read-only comparison reported `WinError 5: Access is denied` for those directories. It found no added or changed readable files. This is an access limitation, not evidence that those workspaces were changed or that their backup failed. The Aquaguard source manifest independently matched before and after indexing, including the malformed file hash.

## Migration 0006

Executed with the existing virtual environment from `backend`:

```powershell
.\.venv\Scripts\python.exe -B -m alembic current
.\.venv\Scripts\python.exe -B -m alembic upgrade head
.\.venv\Scripts\python.exe -B -m alembic current
```

Result: `0005` upgraded to `0006` (`0006_project_index_file_coverage`). The additive table and outcome lookup index exist. Historical backfill added 100 `parsed` rows only for qualifying complete generations with matching evidence/source hashes; no coverage was inferred for Aquaguard's prior generation 0. Existing project, chat, chunk, evidence, symbol, and relationship rows were preserved through migration. Post-migration SQLite integrity was `ok`, with zero FK violations.

Migration test command:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g22b-migration-tests" tests\test_migrations.py
```

Result: **29 passed**, with 4 SQLAlchemy reflection warnings for the existing expression index. PostgreSQL migration testing remains unavailable; no PostgreSQL service was configured.

## Developer service startup and configuration

The old StackPilot backend and frontend listeners were identified before stopping. The previous backend shutdown was graceful; its parser worker exited with it. The application was restarted using the existing virtual environment and a temporary frontend copy with an isolated Next.js output directory to avoid the known shared `.next` collision. The temporary frontend copy uses existing `frontend/node_modules`; dependencies were not installed. The frontend targets backend port 8000.

Process-level backend safety configuration for this deployment:

```text
DATABASE_URL=sqlite+aiosqlite:///C:/Users/ADMIN/Documents/PROJECT/stackpilot1/backend/stackpilot.db
WORKSPACES_ROOT=C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces
RUNTIME_ROOT=C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\runtime
ALLOW_RUNNING_PROJECT_CODE=false
ALLOW_SENDING_CODE_TO_PROVIDER=false
LLM_PROVIDER=mock
```

No environment file was changed. Backend health returned `healthy` at `http://127.0.0.1:8000/health`; API project listing and graph/status APIs responded. Frontend loaded on port 3000, including graph and source-editor routes. The actual temporary frontend source copy is `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G22B-Frontend-20261215`.

Reproducible launch from the repository (use the configured developer environment and preserve isolated Next output to avoid collision):

```powershell
cd C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd C:\Users\ADMIN\Documents\PROJECT\stackpilot1\frontend
$env:STACKPILOT_NEXT_DIST_DIR = '.next-g22-developer'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

For this verification, the frontend was served from the isolated temporary copy instead of sharing build output with QA. Do not launch a second backend against the same SQLite DB concurrently.

## Authorized Aquaguard indexing result

Only Aquaguard was reindexed. The source was not changed, repaired, moved, or reimported. Before/after manifest aggregate SHA-256 remained `f67f7fb1f2f983f8409709c3cc9584bd297e70e35d1b282ef18936a64cd0a839`; `frontend/app.js` SHA-256 remained `F65BBF636E786548AAC27479443F6E3B43CC4EA7976D4832D7BCFE928DBA0147`.

The actual supported endpoint `POST /api/projects/39e5b2da-229b-49fb-83fc-392326087e12/index` completed in 0.4865 seconds and published generation 1 as `partial` / `completed_with_errors`:

| Coverage/result | Actual result |
|---|---:|
| Discovered workspace files | 81 |
| Eligible files | 68 |
| Successfully covered | 67 parsed (unchanged files reused by hash) |
| Failed eligible files | 1 |
| Unsupported | 13 |
| Excluded | 0 |
| Symbols | 234 |
| Symbol graph relationships | 232 API relationships |
| Raw persisted symbol-edge evidence rows | 260 |
| File graph | 69 nodes, 58 links |
| Generation / status | 1 / partial |
| Failed-file diagnostic | `frontend/app.js`, JavaScript syntax error, line 287, column 1 |

The 81 source-file total differs from the 69 file graph nodes because graph inventory includes eligible/indexed graph paths and the graph response excludes unsupported inventory files; the 13 unsupported files are counted in coverage instead. No evidence for the failed JavaScript file was published. Native parser failures are isolated by the G2.2A worker boundary; this contains crashes but does not claim to repair the underlying native library issue.

## Browser and restart acceptance

Actual browser screenshots were captured with the running developer application and stored outside the repository:

`%TEMP%\stackpilot-g22b-screenshots\`

- `aquaguard-files-after-restart.png` — Files graph after backend restart; partial badge, coverage and bounded graph visible.
- `aquaguard-functions-after-restart.png` — Functions graph; 234 symbols and 232 relationships.
- `aquaguard-function-inspector-after-restart.png` — selected symbol details and source evidence.
- `aquaguard-function-local-after-restart.png` — local exploration (16 symbols, 30 relationships).
- `aquaguard-function-search-after-restart.png` — function search result.
- `aquaguard-source-editor-live.png` — verified Monaco editor showing source navigation. The similarly named post-restart editor capture was not used because the automated navigation assertion did not verify it.
- `aquaguard-impact-partial-blocked.png` — partial-index impact restriction.

Files and Functions views showed real API-backed graph evidence. Search, inspector, source navigation, local exploration, freshness/coverage warning and failed-file diagnostic were verified. The graph remained responsive. The UI's Impact action showed a generic stale-selection message, while direct supported API verification returned HTTP 409 for the partial generation. This is the intended strict consumer boundary, but the UI error wording is imprecise. Impact Analysis and indexed retrieval were not enabled for partial coverage. Existing safety and architecture tests cover that policy; no project code ran and no provider request was made.

The backend was restarted after generation 1 publication. On restart, API status still reported generation 1, partial coverage and the same diagnostic; Files and Functions graph endpoints returned the same totals. Post-restart SQLite integrity remained `ok`, with zero foreign-key violations. The application stayed healthy. Initial process enumeration returned `Access denied`; an approved elevated read-only process inspection then showed only Uvicorn parent/child processes for the developer backend on port 8000 and existing isolated preview backends on ports 8001 and 8002. No parser-worker process remained. The isolated previews were not stopped or modified.

Open `http://127.0.0.1:3000`, select **aquaguard-main**, then open **Dependency Graph**. Choose **Files** for file dependencies or **Functions** for symbols; select a function to inspect source evidence. Partial coverage is shown in the graph header/diagnostics. Impact remains unavailable while the project is partial.

## Other project preservation

The developer database still has 13 project records, 4 conversations, and 58 messages. All 13 project IDs matched the pre-migration backup; project metadata and all conversation/message rows were unchanged. Aquaguard retains its ID, 81 source files, and 48 chat messages. The other 12 projects' index/project-file/evidence/chunk/symbol/edge rows were unchanged. No other original project was reindexed.

Chatbot-X-Song-Recommender retains its 17 symbol nodes and zero symbol edges; no relationships were invented. Wildsight retains its existing record, but its workspace `backend/workspaces/984687ed-334e-4ef3-9764-c64efbbb05fa` is inaccessible under this account. No ACLs or permissions were changed. Three other prior disposable project workspaces are also inaccessible to the current process, consistent with the pre-existing access issue; their records were not modified.

## Regression and exclusions

No implementation code changed during this deployment checkpoint, so the previously completed G2.2A regression suites were not redundantly rerun. Previously recorded results include 1,510 backend tests passed, 3 skipped, 3 deselected, and 7 warnings; 418 frontend tests passed; TypeScript and isolated production build passed. The separate deployed migration suite result is 29 passed above. Two retrieval architecture guards were reproduced as baseline failures and remain documented; they were not suppressed or weakened. Windows process enumeration is unavailable under this account. PostgreSQL migration verification is unavailable. The strict Impact Analysis 409 for partial coverage is expected policy. The live Windows frontend/backend use existing code and dependencies; no external calls or imported-code execution occurred.

Final repository checks: `git diff --check` passed. No commit or push was performed. Developer DB is now at revision `0006`; source files and project records were preserved. The database remains running with the developer backend; do not hash or copy its live file directly. The verified pre-migration backup remains outside Git.

## Member 2 handover

Member 2 should treat `partial` as a completed but non-complete coverage state. Graph consumers may render only current verified covered-file evidence and must show coverage. Indexed retrieval, citation eligibility tied to indexed evidence, Impact Analysis, and agent workflows remain strict and must not treat partial as fresh. Future embeddings must bind to source hash and generation and exclude failed, stale, unsupported, or superseded evidence. See `docs/G2_2_PARTIAL_INDEXING_REPORT.md` and `docs/PARTIAL_INDEXING_PROPOSAL.md` for schema and integration contracts. Do not run a second indexing pipeline or infer missing relationships from uncovered files.
