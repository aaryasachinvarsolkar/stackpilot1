# G1.3 Existing Project Workspace Recovery

## Scope and outcome

The G1.3 restore workflow was exercised against the isolated disposable preview only. No original developer project records or workspaces were changed, restored, or reindexed. Existing G1.1 Restore Project Source and G1.2 automatic indexing were reused; no schema migration or new indexing pipeline was added.

The earlier missing-folder symptom came from the old isolated G1 preview (ports 3001/8001), whose copied database rows referenced absent isolated workspace folders. It did not describe the developer database. The developer backend (ports 3000/8000) currently reports all seven original workspace folders present and readable under `backend/workspaces`.

## Original project inventory (read-only)

Inventory was obtained from the running developer API: project list, index status, and chat history. Paths and file counts reflect the API's current checks. Four legacy records report an unclassified import origin. Original ZIP archives were not found in the known import locations; since the actual source workspaces are present, no source upload is required for these records.

| Project | Project ID | Origin | Stored workspace | Exists / files | Index generation / status | Chat messages | Recovery assessment |
|---|---|---|---|---:|---|---:|---|
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | legacy/unclassified | `backend/workspaces/task-manager-service` | yes / 10 | 0 / needs_reindex | 2 | Source found and readable; no restore needed |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | legacy/unclassified | `backend/workspaces/auth-microservice` | yes / 5 | 0 / needs_reindex | 0 | Source found and readable; no restore needed |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | legacy/unclassified | `backend/workspaces/e-commerce-api` | yes / 4 | 0 / needs_reindex | 0 | Source found and readable; no restore needed |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | legacy/unclassified | `backend/workspaces/phase3-test` | yes / 4 | 0 / unindexed | 2 | Source found and readable; no restore needed |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | upload | `backend/workspaces/aquaguard-main` | yes / 81 | 0 / incomplete | 48 | Source found and readable; no restore needed |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | git | `backend/workspaces/NeuraWebCrafters-GenAI` | yes / 84 | 0 / unindexed | 6 | Source found and readable; no restore needed |
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | upload | `backend/workspaces/M9-Payments` | yes / 8 | 3 / fresh | 0 | Source found and readable; no restore needed |

Paths above are relative labels for the repository's configured workspace root; the API returned absolute paths beneath `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces`. `NeuraWebCrafters-GenAI` had 84 files in API inventory (an earlier local listing counted 85). This report does not resolve or modify that inventory difference.

### Recovery mapping and disposition

| Project | Project ID | Old path | Verified source candidate | Proposed action | Approval |
|---|---|---|---|---|---|
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | `backend/workspaces/task-manager-service` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | `backend/workspaces/auth-microservice` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | `backend/workspaces/e-commerce-api` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | `backend/workspaces/phase3-test` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | `backend/workspaces/aquaguard-main` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | `backend/workspaces/NeuraWebCrafters-GenAI` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | `backend/workspaces/M9-Payments` | Existing readable workspace | No restoration required; leave record untouched | Not applicable |

No original project is missing or awaiting an original ZIP/folder. No original restoration is required or pending. If a different isolated database was intended, provide its project inventory and original source archive/folder; do not substitute a similarly named repository.

## Restore workflow verification

On the isolated preview (`http://127.0.0.1:3002`, backend `http://127.0.0.1:8002`), the disposable project `G12-Missing-Workspace` (`22a647bb-0b03-4ced-b02d-37e071a8753e`) was marked unavailable by moving only its QA workspace aside. The UI showed the missing-source state, Restore Project Source action, and no indexing retry. Its ZIP was made from that same disposable source and selected in the actual browser. The confirmation required typing the existing project name before replacement. No original project data was involved.

The restored project retained its ID, name, upload origin, and both existing chat messages (the same message IDs before and after). Project count remained 7; no duplicate project was created. Automatic indexing published generation 2 as fresh; one supported file was available in the editor and the graph view loaded. The original QA source directory was retained as a `.missing` sibling for test cleanup/review. The source-selection and confirmation flow rejects an incorrect confirmation, source mismatch, unsafe archive, and restoration over a healthy workspace; failures preserve the existing record/workspace.

### Tests

Command (PowerShell, safety settings set for the process):

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'; backend/.venv/Scripts/python.exe -B -m pytest -q --tb=short --basetemp "$env:TEMP\g13-restore-<unique>" backend/tests/test_persistent_import.py backend/tests/test_chat_grounded_flow.py
```

Result: **41 passed** in 6.07 seconds. Pytest emitted one cache permission warning. No frontend code changed for G1.3; the already completed G1.2 frontend suite (411 passed), TypeScript check, and production build were not rerun. `git diff --check` passed at final review.

## Browser evidence

Screenshots were saved outside the repository at `%TEMP%\StackPilot-G12-Screens`:

- `09-missing-workspace.png` — unavailable source and restore action.
- `13-restore-confirmation.png` — selected replacement archive and explicit project-name confirmation.
- `14-restored-ready.png` — restored project/editor and retained chat history.
- `15-restored-graph.png` — graph view after restoration.

These are actual preview screenshots, not committed artifacts. Earlier G1.2 automatic indexing, editor, graph, impact, retry, and restart screenshots are in the same directory. The restored one-file fixture showed a real file node but did not demonstrate a multi-file dependency edge specifically after restoration; G1.2 separately verified the real `main.py -> services.py -> utils.py` graph on the same isolated preview. No claim is made that a cross-file edge was restored by this one-file G1.3 fixture.

## Remaining G1.4 verification gaps

- Repeat the restore workflow with a disposable multi-file project and verify that its cross-file dependency edges return after automatic indexing.
- Verify Impact Analysis on that restored multi-file project, including indexed function selection and actual static impact results.
- Capture screenshots of the multi-file restored graph and its Impact Analysis result. The current G1.3 restore screenshots cover the missing-source state, confirmation, editor with preserved chat, and the single-file graph only.
- These are verification gaps for the disposable workflow. Original project recovery is not pending; all seven developer workspaces were found and no original restoration is required.

## Safety and remaining work

- No original project record, source workspace, chat history, or index was modified.
- The developer DB and verified backups were preserved. A direct developer DB file hash remains unavailable while its backend is running; it was not forcibly stopped.
- G1, G1.1, and G1.2 checkpoints remain in history. The unrelated `frontend/editor/MonacoSurface.tsx` change remains untouched.
- Branch is `main`, three commits ahead of `origin/main`; no commit or push was made for G1.3.
- Known limitation: original G1 preview rows were copies whose missing paths were confined to that isolated preview; its original source candidates are not treated as originals. The current developer workspaces are all present.
- Next: no original restoration is required. G1.4 should close the disposable multi-file restoration and Impact Analysis verification gaps above. Do not modify original project records or indexes as part of that verification.
