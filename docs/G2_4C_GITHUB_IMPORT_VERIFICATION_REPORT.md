# G2.4C GitHub Import Investigation

Date: 16 December 2026. Branch: `main`. Repository HEAD observed during investigation: `ed985e94c2b23155b4b0c02eb16fe1f226582f5f`.

## Current decision

The branch-selection defect is corrected and verified in isolation. The separate HTTP 500 reported from the user-managed developer backend has **not been reproduced or assigned an exact root cause**. Its traceback has been requested because the generic frontend response does not expose the underlying exception. No developer service was restarted, and no developer database or project was modified.

The same public repository was imported successfully through the isolated backend. Therefore the repository is available and the failure is environment- or request-specific; the successful isolated import does not establish why the developer request returned HTTP 500.

## Repository and request findings

The user supplied a public repository. GitHub's repository page identifies its default branch as `master`; the `main` branch does not exist. [Repository page](https://github.com/Patelrahul4884/Attendance-Management-system-using-face-recognition)

Before the correction, the dialog initialized and reset the field to `main`, then submitted `branch: gitBranch.trim() || "main"`. The corrected dialog leaves it blank by default and omits `branch` unless the user enters one. The request payload remains `{ name, git_url, branch?, description? }` to `POST /api/projects/git`.

At the time of the initial report, the endpoint tried archive branches in the order `[requested_branch, "master", "main"]`, silently substituting `master` for explicit `main`. This was corrected as described below. The old behavior did **not** explain the reported HTTP 500: an isolated request with the same payload succeeded by importing and indexing the `master` archive.

Before the correction, download failures were collapsed to a generic 400 and explicit branch failure was not distinguished from repository failure. The corrected backend now maps repository/branch absence to 404, rate limits to 429, network failure to 502, and timeout to 504, while preserving size-limit and archive validation errors. `_publish` still wraps unexpected workspace/database exceptions as HTTP 500 and logs `Workspace publication failed for <name>` with a traceback. The isolated import did not emit that error. The user-managed traceback is needed to determine whether the developer 500 came from publication, a proxy/server layer, or another runtime condition.

### Reported failure and developer data safety

The developer API at port 8000 was queried read-only. It still reports 13 project records and no project named `Attendance-Management-system-using-face-recognition` or `G24C-Attendance-GitHub`.

The configured root is `backend/workspaces`. A read-only root listing found 16 directories: all 13 recorded UUID workspaces were present, no unowned UUID project directory was found, no `.staging-*` directory remained, and no directory named after the attempted repository existed. The import implementation downloads archive bytes in memory and stages extraction under the workspace root; it does not create a separate archive file. No developer project, index, or chat record was changed by this investigation. The original exception traceback is still required to rule out a failure before or during publication beyond these observed artifacts.

The current developer backend process is PID 25596 (Python from `backend/.venv`, Uvicorn on port 8000), owned by `DESKTOP-JBL410N\ADMIN`. The current frontend on port 3000 is owned by `DESKTOP-JBL410N\CodexSandboxOffline`. Neither process was stopped or restarted. The isolated backend on port 8003 used its separate disposable database and persistent workspace root.

## Actual isolated GitHub imports

These requests contacted GitHub through the real import endpoint; they did not use the mocked archive test helper. This table records the initial investigation, before the branch correction. In particular, the target's explicit `main` request returned 201 only because the old implementation silently selected `master`. All imported source remained inert; successful publication automatically queued indexing.

| Repository / request | HTTP result | Workspace and indexing | Graph result |
|---|---:|---|---|
| User repository, requested `main` | 201 | Available; 87 files; generation 1 fresh | 49 file nodes / 7 file links; 226 symbols / 38 symbol links |
| `pallets/itsdangerous`, explicit `main` | 201 | Available; 50 files; generation 1 fresh | 16 file nodes / 21 links; 147 symbols / 97 links |
| `kennethreitz/records`, explicit `master` | 201 | Available; 21 files; generation 1 fresh | 9 file nodes / 3 links; 111 symbols / 35 links |
| `octocat/Hello-World`, explicit `master` | 201 | Available; README-only workspace; generation 0 incomplete | No indexed graph; unsupported-only source content |

The supported-source `main` and `master` imports reached fresh status automatically. The user repository's imported generation confirms the endpoint selected its `master` content after the explicit `main` request failed. The README-only control demonstrates that successful archive import does not guarantee a graph when the repository has no eligible source files.

Before the correction, an explicit nonexistent branch returned 201 and indexed `kennethreitz/records` from `master`, creating an isolated disposable probe project. This confirmed the silent fallback defect. It is not a developer project; it was retained as a test artifact.

An invalid GitHub host returns HTTP 400. Focused tests confirm invalid URLs are rejected before network access and do not create a project/workspace.

## Tests and limits

Executed against disposable test databases/workspaces with project execution disabled and mock providers:

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short --basetemp "$env:TEMP\stackpilot-g24c-tests" tests\test_git_import.py tests\test_persistent_import.py tests\test_zip_import.py tests\test_g24_unseen_project_generalization.py
```

Result: **237 passed**, with one existing FastAPI/Starlette 422 deprecation warning. These tests use mocked GitHub responses; the live import results above are separate.

At the initial investigation stage, no repository source was changed. The subsequent branch correction changed only `backend/app/api/projects.py`, `backend/tests/test_git_import.py`, and `frontend/components/CreateProjectDialog.tsx`, as detailed below. Credentials, environment files, original project workspaces, and the developer database were not changed. No migrations, dependency installs, imported-code execution, external LLM calls, commits, or pushes occurred. The G2.4 preview remains in place.

## G2.4C branch correction and targeted verification

The backend now reads GitHub repository metadata before downloading. If `branch` is omitted or blank, it selects the repository's returned `default_branch`. If the user supplies a branch, it requests that branch exactly once; a missing branch returns HTTP 404 with an actionable message. Branch path segments are safely URL-encoded. Repository/private-access errors, rate limiting, timeouts, network/download failures, and size limits receive distinct client-safe responses. Existing archive path/size protections and permanent workspace publication remain in use. The frontend branch field is optional and blank by default; an entered branch is sent unchanged.

Targeted verification:

- Backend: `pytest -q -p no:cacheprovider --tb=short --basetemp "$env:TEMP\stackpilot-g24c-tests-targeted-rerun" tests\test_git_import.py tests\test_persistent_import.py tests\test_zip_import.py` — **238 passed**, one existing FastAPI/Starlette deprecation warning.
- Frontend: `npm.cmd run typecheck` — passed.
- Isolated live GitHub import with no branch: HTTP 201; default branch resolved to `master`; workspace available; automatic index reached **fresh generation 1**, 87 files discovered, 46 eligible/parsed, 41 unsupported, 226 symbols, 38 symbol relationships.
- Isolated live import with explicit nonexistent `main`: HTTP 404, `Branch 'main' was not found ...`; no project record was created.
- No full suite, production build, or broad browser verification was repeated.

Files changed for this correction: `backend/app/api/projects.py`, `backend/tests/test_git_import.py`, and `frontend/components/CreateProjectDialog.tsx`. No migration or dependency change was introduced.

## Remaining developer HTTP 500 diagnostic

The port-8000 backend process was identified as PID 25596, running the repository virtual environment under `DESKTOP-JBL410N\ADMIN`; its terminal traceback is not available to this session. The developer API still returns 13 projects with no record for the attempted import. The configured `backend/workspaces` root has no unmatched UUID directory or `.staging-*` directory. This rules out an observed committed project/workspace artifact, but does not identify the exception that generated HTTP 500. Please provide the backend terminal output for that failed POST, especially any `Workspace publication failed for ...` traceback. The developer HTTP 500 cause remains a separate outstanding blocker.

## Combined G2.4 deployment follow-up — 16 December 2026

The current G2.4 frontend was refreshed on port 3000 and its dashboard hydrated in the existing Chrome instance. The GitHub import dialog was inspected in the browser: the Branch field is empty and its placeholder says it will use the repository default. Focused import regressions passed (**238 passed**, one existing deprecation warning), graph/API frontend tests passed (**47 passed**), TypeScript passed, and an isolated final production build passed. A verified pre-deployment backup is at `C:\Users\ADMIN\AppData\Local\StackPilotBackups\G24-deploy-20261216-033948` (DB hash `b6eca29ba128be77aa89eb78f57e82ff956a34d98b30a64b33ad08b8ad09c2bd`; revision 0006; integrity and foreign keys clean; all 13 projects and workspace archive verified).

The existing backend on port 8000 remains under `DESKTOP-JBL410N\ADMIN` (PID 25596 with Uvicorn child 4184). It has not been restarted by this session, so the new backend branch-selection behavior is not yet live there. The user has the exact restart command and has been asked to restart it in the authorized ADMIN console. The developer retry of `https://github.com/Patelrahul4884/Attendance-Management-system-using-face-recognition` with Branch blank is pending that restart. The earlier developer HTTP 500 remains undiagnosed until that actual retry; if it recurs, its ADMIN-console traceback is needed. No import, original-project reindex, commit, or push occurred in this follow-up.
