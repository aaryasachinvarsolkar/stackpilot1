# G1.2 automatic indexing verification

Date: 14 December 2026

## Implementation

Imports commit a durable `queued` index state after the permanent workspace is published. A single lifespan consumer uses a separate database session, verifies the workspace, obtains the per-project lock, then calls the Phase 2 transactional indexer. Startup requeues abandoned `building` states only when the local lock is free and the workspace is accessible. One automatic recovery is allowed. The next abandoned build is marked failed with `startup_retry_limit_reached`. A user initiated retry clears the recovery marker and invokes the existing indexing endpoint. No schema migration was added.

The frontend polls queued and building states, displays backend diagnostics, and offers Retry Indexing for available workspaces in retryable states. Missing workspaces show the restore interface. A successful index refreshes status and remounts the G1 graph using its updated generation/freshness key.

## Automated verification

Previously executed against disposable test databases with `ALLOW_RUNNING_PROJECT_CODE=false`, `ALLOW_SENDING_CODE_TO_PROVIDER=false`, and `LLM_PROVIDER=mock`.

Backend command:

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
backend/.venv/Scripts/python.exe -B -m pytest -q --tb=short --basetemp "$env:TEMP\g12-final-<unique>" backend/tests/test_persistent_import.py backend/tests/test_projects.py backend/tests/test_zip_import.py backend/tests/test_git_import.py backend/tests/test_indexer.py backend/tests/test_index_freshness.py backend/tests/test_symbol_graph_api.py backend/tests/test_impact.py backend/tests/test_impact_api.py backend/tests/test_indexed_retrieval.py backend/tests/test_phase2_lifecycle.py
```

Result: **330 passed**, 2 warnings. The warnings were Starlette's deprecated 422 constant and a pytest cache permission warning. No tests were skipped.

Frontend commands:

```powershell
npm.cmd test -- --run
npm.cmd run typecheck -- --incremental false
npm.cmd run build
```

Results: **411 passed**, typecheck passed, production build passed. The passing frontend run used the suite's expected default API URL (8000). Typechecking and build were run with preview API configuration. `git diff --check` passed.

## Browser and restart verification

The isolated preview uses `http://127.0.0.1:3002` for the frontend and `http://127.0.0.1:8002` for the backend. Its database is `%LOCALAPPDATA%\StackPilot-Persistence-QA\preview.db`; persistent project workspaces are under `%LOCALAPPDATA%\StackPilot-Persistence-QA\workspaces`. Mock LLM was enabled, project execution and external code sharing were disabled, and CORS was limited to the preview origin.

### Automatic upload

Uploaded `G12-AutoIndex-Demo.zip` through the real frontend without clicking Reindex. It reached fresh generation 1. The workspace had 4 files, with 3 supported source files indexed. The G1 graph showed 3 real file nodes and 2 actual edges: `main.py -> services.py -> utils.py`. The editor displayed the real `main.py` source. Impact Analysis loaded indexed functions. Selecting `tax` returned generation 1 static impact, with `checkout` direct and `main` indirect. No provider answer was requested.

### Restart recovery and bounded retries

`G12-Restart-Recovery` (`1e8c3f8b-c92d-4e12-abb5-1eec8b88b1d0`) was first fresh at generation 1. With the QA backend stopped, controlled SQLite instrumentation set state to `building`, generation 1, with an available workspace. On backend restart it was automatically requeued and reached fresh generation 2. Diagnostics recorded `startup_recovery_attempts: 1` and `recovery: abandoned_build_requeued`. Two unchanged source files were reused. The transactional graph was published at generation 2.

For the bound test, the QA backend was stopped again and the same disposable record was marked `building` with one recovery already recorded. Restart changed it to `failed` at generation 2 with `startup_retry_limit_reached` and `Indexing stopped after a repeated backend interruption. Retry manually.` The supported manual index API returned HTTP 200, reset the marker, and reached fresh generation 3.

An initial instrumentation attempt while SQLite was open returned `sqlite3.OperationalError: attempt to write a readonly database`. The controlled test succeeded after stopping only the QA backend listener. The developer backend was not stopped.

### Failure, retry, and missing workspace

`G12-Retry-Fixture` first showed `Incomplete`, the actual diagnostic `syntax_error: broken.py`, and Retry Indexing. After fixing only that disposable file through StackPilot's file-save API, I clicked Retry Indexing with the browser still on the graph tab. Without reloading, the UI showed `Ready · generation 2`, `Fresh`, and refetched the graph inventory. This fixture had no resolved relationships after repair. The request was submitted once and status polling resumed.

`G12-Missing-Workspace` (`22a647bb-0b03-4ced-b02d-37e071a8753e`) had only its QA folder moved aside. The browser showed `Source unavailable`, `Project source folder is missing`, Check folder again, and Restore project source. Retry Indexing was not present.

## Screenshot evidence

All evidence is outside tracked repository files at `%TEMP%\StackPilot-G12-Screens`.

| File | Observed view |
|---|---|
| `01-upload.png` | ZIP selected and project name entered |
| `02-indexing.png` | Actual indexing state, 1 of 3 files indexed |
| `03-ready.png` | Fresh generation 1 and populated three-node graph |
| `04-editor.png` | Indexed project's source in editor |
| `06-graph.png` | Populated dependency graph |
| `07-failed-retry.png` | Actual syntax error and retry button while graph view is open |
| `08-retry-success.png` | Fresh generation 2 and graph refetched without page reload |
| `09-missing-workspace.png` | Missing source message and restore controls, no retry |
| `10-impact-target.png` | Indexed `tax` selection and static impact output |
| `11-restart-recovered.png` | Recovery project available at fresh generation 3 |

`05-impact.png` and `12-restart-graph.png` were inspected and are graph views, not valid impact/restart graph evidence. They are excluded from the evidence claims above. The restart recovery transition itself was verified via persisted database state and the API, rather than a screenshot during recovery.

## Files and safety

G1.2 working-tree files:

```text
backend/app/api/indexing.py
backend/app/api/projects.py
backend/app/main.py
backend/app/services/index_state.py
backend/app/services/indexer.py
backend/app/services/initial_index.py
backend/tests/test_index_freshness.py
backend/tests/test_indexer.py
backend/tests/test_persistent_import.py
frontend/app/page.tsx
frontend/components/RestoreSource.tsx
frontend/components/WorkspaceView.tsx
frontend/lib/api.ts
frontend/lib/indexStatus.test.ts
frontend/lib/indexStatus.ts
```

`frontend/editor/MonacoSurface.tsx` remains an unrelated pre-existing modification. G1 commit `4dae55bf6f53e40e1adc1f6d1cb55d97181e9668` and G1.1 commit `30e14bdfb9b4d0ea5b0ccc4a502c878fd2f65497` are intact. No commit, push, migration, original project change, or original project reindex occurred. The developer database hash remains unavailable because its running backend holds it open. Its integrity is not inferred from a live-file hash. Backups remain preserved.

The recovery queue and locks support the existing single-process backend architecture. Distributed multi-worker locking is outside G1.2. G1.3 and G2 have not started. The preview remains available at ports 3002 and 8002 for manual inspection.
