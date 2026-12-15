# G2.2B Follow-up — Workspace Accessibility Investigation

**Date:** 2026-12-15
**Branch / HEAD:** `main` / `d2654098683d138869f4cee89afec379fd7a6156`
**Status:** Root cause identified and resolved operationally by the user restarting the developer backend under the authorized Windows account. API status corrections are implemented and committed in the local G2.2 checkpoint. Live verification passed after the restart. G2.3 remains paused pending separate approval.

## Findings

The six “Folder inaccessible” entries are directories that exist. They were not deleted by migration, partial indexing, parser workers, or temporary-upload cleanup. The developer database path and workspace root are also correct.

The current backend tree runs as **`DESKTOP-JBL410N\CodexSandboxOffline`**. The affected directories have protected ACLs whose listed grants are only `NT AUTHORITY\SYSTEM`, `BUILTIN\Administrators`, and `OWNER RIGHTS`; the current backend principal cannot enumerate them and receives Windows error 5 (`Access is denied`). The workspace root itself grants inherited access to the sandbox group. Readable workspaces such as M9-Payments inherit that root ACL; the six affected workspace DACLs do not inherit it. A read-only enumeration under the authorized `DESKTOP-JBL410N\admin` process identity succeeded for all six.

The pre-migration backup includes and verified all six workspaces’ contents. Its archive manifest contains 138 files across these six paths. This confirms source content remains present in the backup; it does not make it readable to the current backend identity. The backup's live comparison passed when run under the authorized account. No ACL or ownership changes were made.

The backend configuration uses the absolute developer DB and workspace locations. The migration changes SQLite schema only and contains no path rewrite. Parser workers receive source bytes and do not change workspace ACLs. The frontend does not fabricate “missing”: it maps the API's `workspace_status=inaccessible` to “Folder inaccessible.”

One API behavior defect was confirmed: `/files/tree` returned HTTP 200 with `[]` when the backend could not enumerate an existing restricted directory. Also, `workspace_exists` was derived from successful file counting, so it was false for an inaccessible directory even though `workspace_status` correctly said `inaccessible`. These made the API contract ambiguous, although the dashboard's explicit status label was correct.

## Project inventory

Workspace root for all records: `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces`. The “path segment” column appended to that root is the exact stored and resolved absolute workspace path. Backend file counts are from the current `/api/projects` response; a zero count on inaccessible entries means the backend could not measure files, not that the directory is empty. For the six inaccessible projects, the backup manifest's file count is shown separately.

| Project | ID | Import / created (UTC) | Path segment | Directory exists | Backend enumerate/read | API workspace status / exists / files / tree | Index generation / status | Conversations / messages | Backup manifest files |
|---|---|---|---|---|---|---|---|---:|---:|
| Chatbot-X-Song-Recommender | `4d1426fb-2249-4a73-bcd5-2bcc320d55a4` | Git / 2026-12-15 06:40 | `4d1426fb-2249-4a73-bcd5-2bcc320d55a4` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 1 / fresh | 0 / 0 | 18 |
| Theft-Detection-Using-Face-Recognition | `4c408fc5-c55b-4451-bb5e-2d7eb4cdb1c2` | Git / 2026-12-15 06:28 | `4c408fc5-c55b-4451-bb5e-2d7eb4cdb1c2` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 1 / fresh | 0 / 0 | 10 |
| wildsight | `984687ed-334e-4ef3-9764-c64efbbb05fa` | Git / 2026-12-15 06:24 | `984687ed-334e-4ef3-9764-c64efbbb05fa` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 0 / incomplete | 0 / 0 | 95 |
| G2-Mixed-Upload | `c9af9c81-b5a1-4dbf-b182-2f350690efaf` | ZIP / 2026-12-14 21:47 | `c9af9c81-b5a1-4dbf-b182-2f350690efaf` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 1 / fresh | 0 / 0 | 6 |
| G2-React-Upload | `c215c82e-8e3f-4507-b9dd-49c390de19ee` | ZIP / 2026-12-14 21:47 | `c215c82e-8e3f-4507-b9dd-49c390de19ee` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 1 / fresh | 0 / 0 | 5 |
| G2-Python-Upload | `b710fa11-4365-47d0-871d-d525043f9545` | ZIP / 2026-12-14 21:47 | `b710fa11-4365-47d0-871d-d525043f9545` | Yes | Denied (WinError 5) | inaccessible / false / 0 / HTTP 200 `[]` | 1 / fresh | 0 / 0 | 4 |
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | ZIP / 2026-12-14 09:36 | `M9-Payments` | Yes | Readable | available / true / 8 / HTTP 200, 8 top-level nodes | 3 / fresh | 0 / 0 | 8 |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | Git / 2026-10-21 16:56 | `NeuraWebCrafters-GenAI` | Yes | Readable | available / true / 84 / HTTP 200, 4 top-level nodes | 1 / fresh | 1 / 6 | 85 |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | ZIP / 2026-10-19 04:18 | `aquaguard-main` | Yes | Readable | available / true / 81 / HTTP 200, 21 top-level nodes | 1 / partial | 1 / 48 | 81 |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | Existing / 2026-09-23 09:44 | `phase3-test` | Yes | Readable | available / true / 4 / HTTP 200, 3 top-level nodes | 1 / fresh | 1 / 2 | 4 |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | Existing / 2026-09-23 09:44 | `e-commerce-api` | Yes | Readable | available / true / 4 / HTTP 200, 4 top-level nodes | 1 / fresh | 0 / 0 | 4 |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | Existing / 2026-09-23 09:44 | `auth-microservice` | Yes | Readable | available / true / 5 / HTTP 200, 5 top-level nodes | 1 / fresh | 0 / 0 | 5 |
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | Existing / 2026-09-23 09:44 | `task-manager-service` | Yes | Readable | available / true / 10 / HTTP 200, 4 top-level nodes | 1 / fresh | 1 / 2 | 10 |

The six inaccessible records have no chats; all 58 existing messages remain in the four conversations across the 13 records. Project IDs, metadata, index generations, and source workspaces were not modified in this investigation. Aquaguard remains generation 1 partial.

### Before / after evidence

| Evidence point | Accessibility result |
|---|---|
| G1.4 report (2026-12-14) | All seven then-existing projects were readable through backend file APIs. |
| Pre-migration backup, after the six additional imports | `projects_readable`, archive CRC, archive/manifest consistency, and workspace comparison all passed under the authorized ADMIN execution. The archive recorded all six restricted directories' contents. |
| Developer backend after G2.2B restart | Seven workspaces readable; six directories exist but are denied to `CodexSandboxOffline`. This is process-identity/ACL mismatch, not a missing-folder result. |
| Current frontend browser, `http://127.0.0.1:3000` | 13 project cards load. It labels the six as “Folder inaccessible” and the seven readable projects as “Folder found.” Screenshot: `%TEMP%\stackpilot-g22b-workspace-access-dashboard.png`. |

## Corrective changes

The working-tree changes make accessibility semantics explicit without changing permissions:

- `workspace_path_exists()` checks whether a path entry exists independently of enumeration rights; project responses no longer equate denied access with a missing path.
- File endpoints distinguish missing (404, `workspace_missing`) from inaccessible (409, `workspace_inaccessible`). A permission failure can no longer appear as an empty HTTP 200 tree.
- Import publication explicitly requires `workspace_status == available`, preserving the guarantee that an inaccessible staged folder cannot be committed as a successful import.
- Dashboard status rendering prioritizes `workspace_status`; workspace retry/reindex remains disabled unless status is available.
- No migrations, DB writes, source edits, ACL changes, or ownership changes were made by this follow-up.

Files changed for this follow-up:

- `backend/app/services/workspace.py`
- `backend/app/api/projects.py`
- `backend/app/api/files.py`
- `backend/tests/test_projects.py`
- `backend/tests/test_files.py`
- `frontend/components/DashboardView.tsx`
- `frontend/components/WorkspaceView.tsx`
- `docs/G2_2B_WORKSPACE_ACCESSIBILITY_REPORT.md`

These source changes are not running in the developer services yet. The current frontend is a separate temporary build copy, and current backend remains the process running as `CodexSandboxOffline`.

## Import and regression verification

With `ALLOW_RUNNING_PROJECT_CODE=false`, `ALLOW_SENDING_CODE_TO_PROVIDER=false`, and `LLM_PROVIDER=mock`, the disposable import/regression command was:

```powershell
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g22b-access-regression-final-2" backend\tests\test_projects.py backend\tests\test_files.py backend\tests\test_persistent_import.py backend\tests\test_zip_import.py backend\tests\test_git_import.py
```

Result: **290 passed**, one existing Starlette 422 deprecation warning. This covers ZIP imports, mocked GitHub imports with network access blocked, automatic indexing, graph publication, restore identity/chat preservation, missing folders, inaccessible response handling, and failed-publication rollback. These tests use disposable database/workspaces; they do not touch original projects or call GitHub.

Frontend checks:

```powershell
npm.cmd test
npm.cmd run typecheck
```

Results: **418 frontend tests passed across 12 files**; TypeScript passed. Expected mocked network-error logs and Vite's CJS deprecation notice appeared.

An isolated production build was attempted from a temporary frontend copy. It stopped making observable progress after printing `Creating an optimized production build ...`; its Next trace stopped updating and the process remained idle. I interrupted only this test build. Result: **not verified** (the session exited 1 on Ctrl+C); this is not reported as a successful build.

The actual browser screenshot shows the current, still-running dashboard and its API-derived labels. A full live ZIP/GitHub browser import and backend/frontend restart were not repeated in this follow-up: the current backend is under the wrong Windows principal, and it could not be gracefully stopped from this session. Earlier isolated import suites passed; they do not prove a cross-account Windows restart.

## Remaining blocker and required action

The authorized account can enumerate the six directories, while the runtime principal cannot. The safe resolution is to stop the backend from its owning terminal with Ctrl+C and restart it as the authorized Windows account that owns or has read/list/traverse rights to the workspace directories. Do not recursively alter ACLs or take ownership. If the intended runtime is `CodexSandboxOffline`, an administrator must approve a narrowly scoped ACL grant for these exact project directories; that was not done here.

I attempted only a non-forced stop of the identified StackPilot process tree (parent PID 4620, listener PID 2360):

```powershell
taskkill.exe /PID 4620 /T
```

Windows returned: `The process with PID 2360 (child process of PID 4620) could not be terminated. Reason: This process can only be terminated forcefully (with /F option).` The parent also could not be terminated while its child remained. No `/F` termination was attempted. Services are still running; a restart under the authorized account requires access to the backend's owning console or separate approval for a forced stop of this confirmed StackPilot-only process tree.

## Data, backup, and repository safety

A second consistent backup was created and all checks passed before the attempted restart:

`C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G22B-access-followup-pre-restart`

The backup utility passed DB integrity, foreign keys, project readability, ZIP CRC/manifest matching, row/schema consistency, workspace comparison, and environment-file copy checks. Backup artifact hashes:

| Artifact | SHA-256 |
|---|---|
| DB | `7D20046E24AA1A8344B09CAE556CD4CC991BA8DD1B399F0E3A483AB52C59E02B` |
| Workspace ZIP | `729049CEFE308D3AF5AAE2FD39B95EA84D23E68F9A43099A8885ABF6F4D80BCA` |
| Manifest | `41CEA01179321A4138ACB2A32458DE340012C05F5B71FE372029CDB488BC4D44` |

The live DB remains at revision `0006`; this investigation did not alter records, indexes, chats, or source. No original project was reindexed. No push or commit was made. G2.3 and the pending G2.2B checkpoint remain paused. `frontend/editor/MonacoSurface.tsx` remains untouched by this follow-up.

`git diff --check` passed before checkpointing. The implementation and reports in this checkpoint were committed locally on `main`; no push was made. The unrelated `frontend/editor/MonacoSurface.tsx` modification remains the only uncommitted working-tree change and was excluded from the checkpoint.

## User-managed restart and final live verification

The user subsequently restarted the developer backend under `DESKTOP-JBL410N\ADMIN` and manually confirmed that the application and affected projects work. I did not stop, replace, or restart either service. Read-only verification against the running services confirmed:

- Backend `http://127.0.0.1:8000/health`: `healthy`. The listener's Uvicorn process owner is `DESKTOP-JBL410N\ADMIN`.
- Frontend `http://127.0.0.1:3000`: HTTP 200. The frontend's sampled CSS and JavaScript assets returned HTTP 200 on the successful verification pass.
- All 13 projects now report `workspace_status=available`, `workspace_exists=true`, and their file trees return HTTP 200 with non-empty contents. The API-reported file counts are: Chatbot-X-Song-Recommender 18; Theft-Detection-Using-Face-Recognition 10; wildsight 95; G2-Mixed-Upload 6; G2-React-Upload 5; G2-Python-Upload 4; M9-Payments 8; NeuraWebCrafters-GenAI 84; aquaguard-main 81; phase3-test 4; e-commerce-api 4; auth-microservice 5; task-manager-service 10.
- Top-level tree node counts in the same order are 13, 4, 5, 3, 2, 4, 8, 4, 21, 3, 4, 5, and 4. These are API tree nodes, not recursive file counts.
- Wildsight source is readable through the backend file-content API: `README.md`, 91 lines, SHA-256 `5b42dd94db48774fd9678e729a7efbb3bef3857ca483171bed505d7703e2782e`.
- Aquaguard remains generation 1 `partial`, with coverage 81 discovered / 68 eligible / 67 parsed / 1 failed / 13 unsupported / 0 excluded. Its graphs return 69 file nodes / 58 links and 234 symbol nodes / 232 links.
- Read-only SQLite checks report revision `0006`, integrity `ok`, zero FK violations, 13 projects, 4 conversations, and 58 messages. Project IDs, conversation IDs, and message IDs match the verified post-index backup.

Wildsight is now generation 1 `partial` rather than the generation 0 `incomplete` recorded in the pre-restart snapshot. The database says the generation completed at `2026-12-15 13:14:09.522397`; coverage is 95 discovered, 38 eligible, 37 parsed, 1 failed, 56 unsupported, and 1 excluded. Its diagnostic is a syntax error in `frontend/src/App.jsx` at line 1354, column 113. This change happened during the user-managed restart window; I issued no manual reindex request. It is consistent with existing automatic queued/recovery indexing, but the trigger was not instrumented, so I do not claim a definitive trigger. No other original project was reindexed by this follow-up.

### Isolated production build completion

The earlier isolated build stalled with Next.js's default worker concurrency. It completed successfully when rerun from the same isolated temporary copy with `experimental.cpus: 1`; the user-managed frontend build directory was not used or changed. The temporary config and output were confined to:

`%TEMP%\stackpilot-g22b-workspace-build-277a926774304af8a7c0fdc96366d86d`

Result: optimized production compilation, lint/type validation, page data collection, all four static page generation tasks, and build trace collection passed. No dependency was installed.

### Correct backend startup procedure

Run the backend in a normal PowerShell terminal logged into the Windows account authorized for the project directories (currently `DESKTOP-JBL410N\ADMIN`). Do not start it from Antigravity's sandbox-owned process context. Preserve the developer DB and workspace root explicitly:

```powershell
Set-Location 'C:\Users\ADMIN\Documents\PROJECT\stackpilot1'
$env:DATABASE_URL='sqlite+aiosqlite:///C:/Users/ADMIN/Documents/PROJECT/stackpilot1/backend/stackpilot.db'
$env:WORKSPACES_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces'
$env:RUNTIME_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\runtime'
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
& .\backend\.venv\Scripts\python.exe -B -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port 8000
```

Use the user's existing frontend on port 3000; do not launch another Next.js process against the same build directory. Verify the backend listener owner with `Get-CimInstance Win32_Process` and confirm it is the authorized account before relying on workspace status. An Antigravity tool process can run as `CodexSandboxOffline`; it must not replace this user-managed backend with a sandbox-owned process. No ACL changes or permissions bypass are needed when the backend runs as the authorized account.

The file-tree API correction has focused coverage: accessible trees return data, missing folders remain 404, and inaccessible folders return 409 with `workspace_inaccessible` rather than HTTP 200 with `[]`. The project response independently reports path existence and access status. Import publication still requires `workspace_status=available`.
