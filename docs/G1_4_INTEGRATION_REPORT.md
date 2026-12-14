# G1.4 Persistence and Indexing Integration Verification

Date: 14 December 2026. No application implementation, original project, database, or environment file was changed by this checkpoint. Verification used the isolated QA database and disposable `G12-AutoIndex-Demo` project. No G2 work was started.

## Developer environment

| Item | Observed value | Result |
|---|---|---|
| Developer frontend | `http://127.0.0.1:3000` | HTTP 200 HTML, but not usable: Next CSS and JS chunk requests return 404, so the page remains at “Loading projects from the backend…” |
| Developer backend | `http://127.0.0.1:8000` | `/health` returns healthy; `/api/projects` returns all seven original records |
| Database configured by repository `.env` and `backend/app/config.py` | `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\stackpilot.db` | `.env` specifies relative `sqlite+aiosqlite:///./stackpilot.db`; the settings validator anchors that relative URL to the backend database directory. The root `stackpilot.db` is a separate zero-byte file. The running process command line has no DB URL override and its API returns the expected original records; the process environment itself is not exposed by an API, so an environment-only override cannot be independently ruled out. |
| Workspace root | `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces` | This is the application default; all project API paths resolve below it. No `WORKSPACES_ROOT` override is present in `.env`. |
| Developer backend/frontend checkpoint freshness | Backend PID 8512 started 15:44; frontend PID 9016 started 15:47. Both predate the current checkpoint. Backend OpenAPI lacks the current `restore-source` route. | Outdated processes; left running and untouched. |
| Frontend to backend | Frontend source defaults to `http://127.0.0.1:8000`, the correct developer backend. | Runtime communication could not be confirmed: the frontend's JS assets 404 and no project-list API request was made. |

The old 3001/8001 pair is an earlier preview. The 3002/8002 pair is the isolated QA preview restarted for this verification, with a separate database and workspaces under `%LOCALAPPDATA%\StackPilot-Persistence-QA`. Do not use either preview for the original project records.

### Original projects, read-only

All seven projects returned `workspace_exists=true`; paths were readable through backend file APIs. No original project was restored, changed, or indexed by this checkpoint.

| Project | ID | Workspace | Files | Index generation / status | Chats |
|---|---|---|---:|---|---:|
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | `backend/workspaces/task-manager-service` | 10 | 0 / needs_reindex | 2 |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | `backend/workspaces/auth-microservice` | 5 | 0 / needs_reindex | 0 |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | `backend/workspaces/e-commerce-api` | 4 | 0 / needs_reindex | 0 |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | `backend/workspaces/phase3-test` | 4 | 0 / unindexed | 2 |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | `backend/workspaces/aquaguard-main` | 81 | 0 / incomplete | 48 |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | `backend/workspaces/NeuraWebCrafters-GenAI` | 84 | 0 / unindexed | 6 |
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | `backend/workspaces/M9-Payments` | 8 | 3 / fresh | 0 |

`aquaguard-main` specifically remains available with 81 inventoried files and 48 chat messages; its existing index status is incomplete. No reindex was initiated.

### Safe developer restart instructions

The current services were not stopped. When ready to refresh them, stop each old process from its owning terminal with Ctrl+C, then start the backend and frontend in separate PowerShell terminals. These commands explicitly select the developer database and workspace root and use process-only safe mock settings; they do not edit `.env`.

Backend terminal:

```powershell
Set-Location 'C:\Users\ADMIN\Documents\PROJECT\stackpilot1'
$env:DATABASE_URL='sqlite+aiosqlite:///C:/Users/ADMIN/Documents/PROJECT/stackpilot1/backend/stackpilot.db'
$env:WORKSPACES_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces'
$env:RUNTIME_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\runtime'
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
$env:EMBEDDING_PROVIDER='mock'
& .\backend\.venv\Scripts\python.exe -B -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port 8000
```

Frontend terminal:

```powershell
Set-Location 'C:\Users\ADMIN\Documents\PROJECT\stackpilot1\frontend'
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8000'
npm.cmd run dev
```

After restart, check `http://127.0.0.1:8000/health`, `/openapi.json` (including `/api/projects/{project_id}/restore-source`), and the frontend project list. Port 3000 must be free before starting the frontend. The commands above do not include any reindex request.

## Disposable multi-file restore workflow

The QA project `G12-AutoIndex-Demo`, ID `cd40f5cf-e362-4a82-aba2-d020c0178799`, had `main.py`, `services.py`, `utils.py`, and `README.md`. Its real source was:

```python
# main.py
from services import checkout
def main(amount): return checkout(amount)

# services.py
from utils import tax
def checkout(amount): return amount + tax(amount)

# utils.py
def tax(amount): return amount * 0.1
```

Before the missing-workspace simulation it had a fresh index at generation 1. A harmless chat exchange was recorded through the mock backend; the assistant response accurately reported that chat was unavailable and that nothing was sent to a provider. The workspace was moved, not deleted, to a QA-only `.g14-verify-source` sibling. The backend reported `workspace_status=missing`, and the actual frontend showed its missing-source message and ZIP restore confirmation. The original fixture ZIP was selected in the UI and the existing project name had to be typed to confirm.

Restore kept the same project ID, name, origin, and both chat message IDs. The QA project count remained 7. Automatic indexing published fresh generation 3. The source editor opened the real `services.py` content. The real file graph showed 3 source nodes and 2 directed edges:

- `main.py -> services.py` (`imports`, `calls`)
- `services.py -> utils.py` (`imports`, `calls`)

The symbol IDs for `main`, `checkout`, and `tax` remained stable through restoration. Impact Analysis loaded indexed symbols. Selecting `utils.py · tax` returned generation 3 static impact: direct `services.py · checkout` call plus the `services.py` import relationship; indirect `main.py · main` call plus its module relationship; zero outgoing dependencies and zero unresolved references. No LLM assessment was requested.

## Browser graph verification

On the restored project, the browser showed the fresh generation indicator, three actual graph cards, two real directed edges, and the minimap. Search for `services.py` returned one matching file. Selecting it opened the Module inspector with incoming `main.py` and outgoing `utils.py` relationships. “Open in Code Editor” navigated to the correct `services.py`. Zoom changed from 114% to 137%, Fit to view returned to 114%, and a drag changed the viewport translation. Restoration required no manual reindex; after it completed, the graph displayed generation 3.

## Full restart persistence

Only the isolated QA backend and frontend were restarted; developer listeners on ports 3000/8000 were not stopped. A normal termination request failed for the detached Next process tree, so only its confirmed isolated QA listener tree was force-stopped before restarting. The QA backend restarted against the same `preview.db` and workspace root, with project execution and external provider sharing disabled and `LLM_PROVIDER=mock`. The frontend restarted from a separate temporary production build because the shared repository `.next` artifacts were incomplete and shared by old listeners.

After restart, the QA project retained its ID, four source files, same two chat message IDs, fresh generation 3, stable symbol IDs, three graph nodes, two graph edges, and the same direct/indirect static impact. Actual browser checks after restart reopened the project, displayed the graph, selected `utils.py · tax` in Impact Analysis, and opened `services.py` in the editor.

The isolated frontend build initially failed in the sandbox because Next.js could not fetch its declared Inter and JetBrains Mono font assets. An approved temporary build with network access succeeded; no dependency installation occurred. Its source copy was made from 73 tracked frontend files and used a junction to the existing installed dependencies. The successful isolated frontend is at `http://127.0.0.1:3002`; QA backend is at `http://127.0.0.1:8002`.

## Tests and prior regression results

- G1.4 made no source-code changes and ran no new automated test suite. Its new integration evidence is from live HTTP/API and browser checks above.
- G1.3 focused backend tests: 41 passed (`test_persistent_import.py`, `test_chat_grounded_flow.py`), as documented in [G1.3 report](G1_3_RECOVERY_REPORT.md).
- G1.2 checkpoint results: 330 backend tests and 411 frontend tests passed; TypeScript and production build passed, as accepted and recorded in [G1.2 report](G1_2_VERIFICATION_REPORT.md).
- G1.4 temporary isolated production frontend build passed. The earlier sandbox-only font fetch failure was resolved with the approved temporary build; it was not an application compile failure.
- `git diff --check` passed after report creation (see final repository check).

## Screenshot evidence

Actual browser screenshots are outside Git at `%TEMP%\StackPilot-G12-Screens`:

- `16-g14-restore-confirmation.png` — missing workspace message, selected original fixture ZIP, explicit project-name confirmation.
- `17-g14-restored-ready.png` — restored project ready at generation 3, editor, and retained chat.
- `18-g14-restored-graph.png` — restored real 3-node / 2-edge file graph with freshness and minimap.
- `21-g14-restored-impact-tax.png` — static direct and indirect impact for `utils.py · tax`.
- `22-g14-search-results.png`, `23-g14-selected-inspector.png`, `24-g14-source-navigation.png` — graph search, inspector, and editor navigation.
- `28-g14-graph-after-restart-verified.png`, `29-g14-impact-after-restart-verified.png`, `30-g14-editor-after-restart-verified.png` — browser evidence after the full QA restart.

## Preservation, limitations, and readiness

- All seven original workspaces and their IDs, chats, and index states were read-only. None was restored, modified, deleted, or reindexed. The developer database and verified backups were not modified. A direct hash of the running developer database was not attempted.
- G1 through G1.3 commits remain intact. The unrelated `frontend/editor/MonacoSurface.tsx` edit remains untouched. Branch remains `main`; no commit or push was made for G1.4.
- Git status at report time: `main...origin/main [ahead 4]`, this report untracked, and `frontend/editor/MonacoSurface.tsx` modified. No other implementation changes were present.
- Limitations: developer runtime on 3000/8000 is outdated, and frontend static assets currently 404; use the restart commands above before manual work in the developer UI. The old 3001/8001 preview is separate. AI chat/change suggestions were unavailable in QA mock mode; deterministic graph and static impact were verified without them.
- G1.4 integration verification is complete on isolated QA. G2 has not started; proceed only after approval and after the developer services are safely restarted if live original-project UI access is needed.

## Developer environment recovery addendum — 15 December 2026

This addendum supersedes the earlier developer-environment status above, which described the pre-recovery state. The isolated QA integration findings remain unchanged.

### Verified services and root causes

- Frontend: `http://127.0.0.1:3000`, running current frontend code from `%TEMP%\StackPilot-Developer-Frontend-20261215-005017` on listener PID 19796. Backend: `http://127.0.0.1:8000`, current code from the repository `backend` directory on listener PID 2632. Both bind to `127.0.0.1`. QA 3002/8002 and the separate 3001 listener were not stopped.
- The frontend 404s came from the old Next development process on 3000 sharing the default `frontend/.next` output with a production process on 3001. The app page artifact existed while `server/vendor-chunks/next.js` was missing. The current frontend was built and started from a temporary source copy using the existing node_modules junction, avoiding any deletion of potentially shared build artifacts. The temporary production build's first attempt could not fetch Next font assets; the approved network-enabled retry completed successfully. No packages were installed.
- The old port-8000 backend was stale: its OpenAPI schema omitted `/api/projects/{project_id}/restore-source`. The confirmed StackPilot backend process tree was stopped and current code restarted. The current OpenAPI includes the restore route.
- Current frontend API configuration is `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`; actual browser requests used that backend. The frontend returned HTML successfully and all 9 required CSS/JS assets returned HTTP 200. Browser error collector: `[]`.
- Actual developer DB: `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\stackpilot.db`; configured workspace root: `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces`. Root-level `stackpilot.db` is a separate zero-byte file and was not used. Current and pre-restart migration revisions are `0005 (head)`; no migration ran.
- Pre-restart backup: `C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-001954-G14-pre-restart`. It was created and strictly verified with the existing backup utility. Post-restart strict verification also passed for SQLite integrity, foreign keys, revision, project counts, workspace accessibility and backup archive/manifest consistency. The live developer database file hash remains unavailable; the backend was not stopped for hashing. Logical integrity and preserved records were verified instead.
- The repository `.env` was preserved. Its provider configuration was not changed. Process-only safety flags disabled project-code execution and external provider sharing; runtime chat status reported `can_send=false` and `consent=false`. No imported code was run and no external provider call was made.

### Original project preservation and browser result

After restart, the backend returned the same seven original project IDs, workspace paths, file counts, chat counts, generations and index statuses recorded above; each workspace remained available. No project source, record, chat or index was modified, and no reindex request was issued. `aquaguard-main` (`39e5b2da-229b-49fb-83fc-392326087e12`) opened with 81 files and its 48 chat messages. It remains `incomplete`, generation 0, inventory-only; that state was not changed. The dependency graph correctly indicated indexing was needed. Its retry control was left untouched. No restore control appeared because its source workspace exists.

The browser verified the seven-project list, aquaguard source tree/editor, chat history panel and dependency graph. Project requests went to port 8000. Current backend health was `healthy`, database `connected`, and the restore route was present. The safe run-status endpoint reported `allowed=false`; no run was active.

### Exact launch commands

Backend command used, from PowerShell in the repository backend directory. These values were process-scoped and did not change `.env`:

```powershell
Set-Location 'C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend'
$env:DATABASE_URL='sqlite+aiosqlite:///C:/Users/ADMIN/Documents/PROJECT/stackpilot1/backend/stackpilot.db'
$env:WORKSPACES_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces'
$env:RUNTIME_ROOT='C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\runtime'
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
& ..\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend source was copied from the current tracked frontend to the temporary directory listed above, with `node_modules` linked to the existing installation. It was built with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` and process safety flags false, then started with:

```powershell
Set-Location "$env:TEMP\StackPilot-Developer-Frontend-20261215-005017"
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8000'
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
node .\node_modules\next\dist\bin\next start -H 127.0.0.1 -p 3000
```

### Screenshots and final checks

Actual screenshots are stored outside the repository at `%TEMP%\StackPilot-G14-Screens`:

- `developer-project-list.png` — all seven projects loaded.
- `developer-aquaguard-source-chat.png` — aquaguard source/editor and chat UI.
- `developer-aquaguard-graph.png` — accurate incomplete/index-generation status; no reindex performed.

`git diff --check` passed. No source implementation changed during this recovery. G1 through G1.3 commits remain intact. Branch is `main`, ahead of `origin/main` by four commits. The unrelated `frontend/editor/MonacoSurface.tsx` change remains untouched; this report remains untracked. Developer DB and verified backup are preserved. No commit or push was made.

### Remaining limitation

`aquaguard-main` has source files and chat history available but its existing index is incomplete at generation 0. It requires separate approval before reindexing, as requested. The live database SHA-256 is not reported because hashing a DB actively used by the backend was declined in favor of safe logical verification. No other blocker remains for accessing existing projects at the working local UI.

#### Rebuild the isolated temporary frontend

The verified temporary copy is already present at the path above. To rebuild it without colliding with the port-3001 repository build, use a PowerShell terminal:

```powershell
Set-Location "$env:TEMP\StackPilot-Developer-Frontend-20261215-005017"
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8000'
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
npm.cmd run build
```

Then run the `next start` command above. This procedure reuses the existing linked dependencies and does not touch the repository's `frontend/.next` output, database, workspaces, or environment files.
