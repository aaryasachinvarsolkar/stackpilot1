# G2 Cross-Project Verification and Regression Fix

Date: 15 December 2026. Branch: `main`. This report adds cross-project verification to [the G2 implementation report](G2_FUNCTION_GRAPH_REPORT.md).

## Real-world indexing and browser attempt (15 December 2026)

### Aquaguard diagnostic

The affected file is `aquaguard-main/frontend/app.js` (JavaScript, `.js`, 81,388 bytes). The index diagnostic is `syntax_error: frontend/app.js`. Tree-sitter 0.26.0 with `tree-sitter-javascript` 0.25.0 reports one `ERROR` node at line 287, column 1 through column 2, on a closing `}`. `node --check` independently reports `SyntaxError: Unexpected token '}'` at line 287. The source contains top-level statements at lines 274–286 followed by that unmatched brace. This is genuine invalid JavaScript, not an unsupported language construct or grammar coverage gap. It is ordinary application source, not generated output; `.js` is supported by the indexer.

The 81 workspace files include 69 graph-inventory paths and 68 files eligible for source indexing. The graph inventory includes one JSON file, `models/feature_config.json`, which the source indexer correctly does not parse. The other 12 workspace files are outside the graph's supported inventory path set (including HTML, CSS, and other assets). No generated file was incorrectly selected. The source scan was complete with no scan-limit or read errors.

### Existing indexing contract and result

The indexer does not support publishable partial coverage: it persists file/chunk evidence, then calls graph publication only when the job has no extraction errors. A syntax error therefore leaves the project incomplete and prevents a fresh graph from the other files. Graph and symbol APIs correctly refuse to present an incomplete generation as current. Changing this would require a separate compatible indexing/publication contract and coordinated changes to freshness, graph, retrieval, and impact consumers. No such change was introduced without approval.

Before indexing, Aquaguard was confirmed as project ID `39e5b2da-229b-49fb-83fc-392326087e12`, workspace `backend/workspaces/aquaguard-main`, 81 workspace files, and 48 chat messages. Its index was incomplete at generation 0. A current consistent backup was created at `C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G2-original-index-preflight`. Creation-time strict-live verification passed. A sandbox-limited follow-up could not read managed demo directories; rerunning strict-live verification with authorized directory access passed all checks, including DB integrity, foreign keys, archive CRC, manifest, live DB counts/schema, and workspace manifest.

The supported `POST /api/projects/39e5b2da-229b-49fb-83fc-392326087e12/index` request completed in 0.346 seconds. Result: 68 scanned, 67 unchanged, 0 newly indexed, 1 failed, 0 chunks created, 0 removed, generation remained 0, status `completed_with_errors`, freshness `incomplete`, diagnostic `syntax_error: frontend/app.js`. Existing 67 `ProjectFile` and `FileEvidence` rows and 193 code chunks remain; symbol nodes and symbol edges remain 0. The same project ID, source workspace, and 48 messages remain. No source was edited.

SQLite read-only checks after the request report `integrity_check=ok` and zero foreign-key violations. No original project ID, source file, or chat history was changed. Only the authorized Aquaguard indexing request was made; no other original project was reindexed.

### Aquaguard browser result

At `http://127.0.0.1:3000`, Files mode showed 60 of 69 inventory files, zero relationships, incomplete status, generation 0, and the bounded-graph notice. Functions mode showed “Function graph unavailable · incomplete,” the syntax diagnostic, and a retry action; it had no nodes or edges. Thus cross-file edge inspection, function inspector, function relationship navigation, local function exploration, and indexed-symbol impact verification cannot pass for Aquaguard until a fresh index is possible. Historical chat citations visible in the existing conversation are marked stale. Source and chat data remain untouched.

Screenshots (outside Git):

- `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\aquaguard_after_index_attempt_files.png`
- `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\aquaguard_after_index_attempt_functions.png`
- `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\aquaguard_after_index_attempt_impact.png`
- `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\aquaguard_file_source_navigation.png` (file search/selection and Code Editor navigation; function-level navigation could not be verified because no fresh symbols exist)

### Remaining original indexing and new uploads

This paragraph records the initial Aquaguard-only attempt. The later independent indexing authorized on 15 December is recorded in “Final authorized original-project indexing and acceptance” below. Aquaguard remains unchanged and incomplete. M9-Payments remains fresh at generation 3 and was not reindexed.

The three disposable uploads remain available to the backend and fresh at generation 1. Their original frontend uploads automatically initiated indexing; no manual reindex was used. Existing graph, impact, project switching, and source-navigation evidence remains applicable. Current read-only DB counts are Python 6 symbols/4 edges, React+TypeScript 9/4, and mixed 10/2. Their IDs and graph breakdown are in the generic upload table below.

No parser, indexing, schema, or database code changes were made. No external LLM call or imported-code execution occurred. Developer services remain running. To obtain an Aquaguard graph, its owner must repair the invalid source and authorize another indexing attempt, or separately approve a partial-coverage contract change. This strict-indexing limitation does not prevent independent projects from being indexed.

## Findings

### Why Functions mode appeared available only for M9-Payments

Functions mode is project-generic. It requests the selected project ID from the existing symbol graph endpoint and displays only persisted nodes and edges for a fresh generation. Following the separately authorized indexing run, six of the seven original developer projects have fresh indexes. Aquaguard alone remains incomplete and correctly returns HTTP 409 `index_not_fresh` because its source has a genuine syntax error. This is the freshness contract working as designed, not an M9-specific code path.

The three newly uploaded disposable projects each automatically reached fresh generation 1 and displayed their own symbol graphs, confirming that Functions mode is not limited to M9-Payments.

### Why file graphs appeared changed

The G2 backend did not change the graph service, file graph API, or persisted relationships. G2 requests `level=file` explicitly; this is the same API level that was the previous endpoint default. In file mode the shared canvas retains file IDs/paths, file categories, file dimensions, deterministic layout, and the API's directed links. G1 introduced the interactive canvas and its visual presentation; G2 extended that shared canvas with symbol cards, modes, filters, and inspector behaviors.

The displayed data differs between projects because the existing API deliberately returns an inventory-only graph when an index is unindexed, incomplete, dirty, or needs reindexing. It suppresses indexed relationships in that state so stale edges are not presented as current. The pre-G2 aquaguard screenshot showed 60 of 69 visible inventory files and 0 relationships. Current read-only API and browser checks report the same 60/69 and 0 relationships. M9-Payments remains 7 file nodes/3 edges, matching its existing fresh index.

One actual G2 presentation defect was found: the truncation notice said “symbols” in Files mode. It now uses a mode-specific entity name (“files” or “symbols”), with a regression test. No dependency data was restored from stale or fabricated sources.

## Original developer project inventory

The initial rows were updated after the authorized sequential indexing run. Counts below use live project/status/graph APIs and read-only SQLite inspection. Graph inventory counts include supported graph paths; bounded UI results are marked as truncated. All seven original workspaces are available and readable. Workspace source bytes and IDs match the verified backup.

| Project | Project ID | Workspace files | Stored language metadata | Index / generation | Indexed symbols | File graph | Symbol graph | Chat messages | Explanation |
|---|---|---:|---|---|---:|---|---|---:|---|
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | 8 | Python, TypeScript, Go | fresh / 3 | 17 | 7 nodes, 3 edges; available | 17 nodes, 9 relationships; available | 0 | Existing current index. |
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | 85 (API lists 84) | JavaScript, Python, HTML, CSS | fresh / 1 | 219 | 69 nodes, 60 links (UI bounded: 60/42) | 219 nodes, 133 relationships | 6 | 61 eligible files indexed; complete scan; 1,391 unresolved references. |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | 81 (API lists 80) | Python, JavaScript, HTML, CSS | incomplete / 0 | 0 persisted | 60 of 69 inventory nodes, 0 edges; truncated | HTTP 409 | 48 | `syntax_error: frontend/app.js:287:1`; preserved, no retry. |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | 4 | Python | fresh / 1 | 4 | 2 nodes, 0 edges | 4 nodes, 0 relationships | 2 | 2 eligible files indexed; no extraction errors. |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | 4 (stored count 42) | Go, PostgreSQL, Docker | fresh / 1 | 3 | 2 nodes, 0 edges | 3 nodes, 0 relationships | 0 | 2 eligible files indexed; no extraction errors. Cached count predates indexing and differs from live count. |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | 5 (stored count 18) | TypeScript, Next.js, Redis | fresh / 1 | 9 | 4 nodes, 0 edges | 9 nodes, 0 relationships | 0 | 3 eligible files indexed; no extraction errors. Cached count predates indexing and differs from live count. |
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | 10 (stored count 24) | Python, SQLAlchemy, AsyncPG | fresh / 1 | 15 | 8 nodes, 0 edges | 15 nodes, 1 relationship | 2 | 8 eligible files indexed; one same-file `inherits` relationship; no extraction errors. |

Original IDs, source files, chat histories, and workspaces remain intact. Aquaguard remains incomplete at generation 0 and published no symbols or graph edges.

## Generic upload and graph verification

Three inert ZIP projects were uploaded using the actual frontend on port 3000. The automatic initial indexer completed each without a manual reindex request. Persistent workspaces use the G1.1 project-ID directory layout under `backend/workspaces/`. The imported source was never executed.

| Disposable project | Project ID | Indexed files | Generation | Files graph | Functions graph | Impact |
|---|---|---:|---:|---|---|---|
| G2-Python-Upload | `b710fa11-4365-47d0-871d-d525043f9545` | 3 | 1 fresh | 3 nodes, 2 imports (`main.py → services.py`, `services.py → utils.py`) | 6 symbols, 4 directed relationships | Browser Analyze Impact returned 2 direct, 0 indirect, 1 outgoing for `place_order`, with source evidence. |
| G2-React-Upload | `c215c82e-8e3f-4507-b9dd-49c390de19ee` | 4 | 1 fresh | 4 nodes, 3 imports | 9 symbols, 4 relationships (3 imports and the indexed `submitOrder → formatOrder` call) | API returned 200 for a symbol at generation 1; `submitOrder` impact returned 1 direct and 1 outgoing. |
| G2-Mixed-Upload | `c9af9c81-b5a1-4dbf-b182-2f350690efaf` | 5 | 1 fresh | 5 nodes, 1 source-backed frontend import | 10 symbols, 2 relationships | API returned 200 at generation 1. No frontend-to-backend route relationship is inferred; architecture extraction is later scope. |

The graph node totals exclude README files because the indexer/graph includes only supported source files. Each uploaded project was isolated by its own stable ID and directory. The browser displayed its actual project name, its own generation, and its graph counts.

### Project switching and source behavior

Browser switching M9-Payments → Python upload → React upload → mixed upload showed each project's own file/function graph. Switching M9-Payments → Python again reset to Files mode, cleared the search field, closed the inspector, and showed only the Python project's 3 file nodes/2 edges at generation 1. M9 remained 7/3 at generation 3 and 17/9 in Functions mode.

Function-card selection opened the symbol inspector with the actual path, line range, signature, incoming/outgoing relationships, and indexed evidence. “Open in Code Editor” opened the selected Python source at the corresponding function. The actual graph impact request succeeded. Existing G1 search/filter and React Flow interactions remain shared with Files mode.

## Regression verification

After the truncation wording fix:

- Backend: 40 passed using `tests/test_symbol_graph_api.py`, `tests/test_impact.py`, `tests/test_impact_api.py`, `tests/test_index_freshness.py`, and `tests/test_phase2_lifecycle.py`.
- Frontend: 417 passed across 12 test files (`npm.cmd test`). One sandbox attempt was blocked reading the Vitest config; the same command passed when rerun with required elevated permission.
- TypeScript: `npm.cmd run typecheck` passed.
- Production: `npm.cmd run build` passed in the isolated directory `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-Release-20261215-024725` after copying the two updated graph source files there. The first sandbox attempt was denied access to Google Fonts; the authorized retry succeeded. The repository `.next` directory was not used.
- `git diff --check`: passed (line-ending normalization warnings only).

## Browser screenshots and URLs

Screenshots are stored outside Git at `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\`:

- `M9_Payments_files.png`, `M9_Payments_functions.png`
- `G2_Python_Upload_files.png`, `G2_Python_Upload_functions.png`
- `G2_React_Upload_files.png`, `G2_React_Upload_functions.png`
- `G2_Mixed_Upload_files.png`, `G2_Mixed_Upload_functions.png`
- `G2_Python_selected_inspector.png`, `G2_Python_impact.png`, `G2_Python_source.png`
- `aquaguard_inventory_graph.png` — current incomplete inventory view; 60/69 files, 0 edges, and the corrected “files” truncation label.

Live developer frontend: `http://127.0.0.1:3000`. Backend: `http://127.0.0.1:8000`. The browser confirmed both graph and API calls target the developer backend. During the isolated production build check, port 3000's confirmed StackPilot `next start` process shared that isolated build directory; rebuilding it made a hard reload return asset 400/404 responses. Only that identified frontend process was restarted against the completed isolated build. The backend was not stopped. Subsequent actual browser reload returned HTTP 200 for CSS, JavaScript, fonts, and `/api/projects`; all 10 rows (7 original + 3 disposable) loaded.

## Final authorized original-project indexing and acceptance

After the user removed the Aquaguard gating condition, the five named available projects were indexed sequentially through `POST /api/projects/{id}/index`. Each reached terminal `completed` / `fresh` status at generation 1, with complete scans, zero failed files, and no extraction errors. Project IDs, original workspace bytes, and chat-message counts match the verified pre-index backup. This run used the existing database and indexer; no project source was changed or executed.

| Project | ID | Before state / generation | Workspace files | Eligible scanned / indexed | Chats | Result | Elapsed (s) | File graph (nodes / links) | Functions graph (nodes / links) | Diagnostics |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---|
| NeuraWebCrafters-GenAI | `72509e3f-6bb8-4974-a220-dfb14ac87e6f` | unindexed / 0 | 85 (API lists 84) | 61 / 61 | 6 | fresh / 1 | 1.395 | 69 / 60 | 219 / 133 | 0 failed; 1,391 unresolved (684 external, 519 shadowed, 123 unsupported, 64 dynamic, 1 missing module); no extraction errors. |
| phase3-test | `8d5922eb-fdb7-4a30-aaf0-56a15608c362` | unindexed / 0 | 4 | 2 / 2 | 2 | fresh / 1 | 0.123 | 2 / 0 | 4 / 0 | 0 failed; 6 unresolved (4 external, 1 unsupported, 1 shadowed); no extraction errors. |
| e-commerce-api | `de9c9451-dca5-48a9-ad0f-c3740a6e0eff` | needs_reindex / 0 | 4 (stored count 42) | 2 / 2 | 0 | fresh / 1 | 0.127 | 2 / 0 | 3 / 0 | 0 failed; 5 unresolved external references; no extraction errors. |
| auth-microservice | `e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80` | needs_reindex / 0 | 5 (stored count 18) | 3 / 3 | 0 | fresh / 1 | 0.147 | 4 / 0 | 9 / 0 | 0 failed; 4 unresolved (2 external, 2 unsupported); no extraction errors. |
| task-manager-service | `8c421f17-5b3f-4253-9ba5-381658112dff` | needs_reindex / 0 | 10 (stored count 24) | 8 / 8 | 2 | fresh / 1 | 0.216 | 8 / 0 | 15 / 1 | 0 failed; 37 unresolved (27 external, 6 shadowed, 3 invalid scope, 1 unsupported); one persisted `inherits` relationship; no extraction errors. |
| aquaguard-main | `39e5b2da-229b-49fb-83fc-392326087e12` | incomplete / 0 | 81 (API lists 80) | 68 eligible / 0 publishable | 48 | incomplete / 0 | prior attempt: 0.346 | inventory only: 69 total, 60 displayed / 0 links | HTTP 409 | Genuine syntax error `frontend/app.js:287:1`; no retry was made. |
| M9-Payments | `893ecf13-0900-4a5e-be17-12c1cc932232` | fresh / 3 | 8 | not run | 0 | fresh / 3 | — | 7 / 3 | 17 / 9 | skipped as requested. |

The UI’s default Neura Files canvas displays 60 nodes and 42 grouped links, with a “partial view — graph is bounded” indicator; the full graph API metadata reports 69 nodes and 60 links. Functions mode displays all 219 nodes and 133 grouped relationships. The database has 153 individual symbol-edge evidence rows; the API combines sites into 133 endpoint/kind relationship groups. Neura’s selected `_should_skip` symbol showed its indexed incoming caller and two source evidence sites. Analyze Impact returned one direct dependency. Focus Local Graph reduced the graph to two nodes and one edge. Open in Code Editor opened `backend/agents/backend_extractor.py` at lines 21–34.

The other projects displayed only persisted data: phase3-test 2 files/0 file links and 4 symbols/0 links; e-commerce-api 2/0 and 3/0; auth-microservice 4/0 and 9/0; task-manager-service 8/0 and 15/1. The first three have no resolved relationships in the current static index. Task-manager’s single relationship is same-file inheritance, so it does not create a file-level dependency. Inspectors and static Analyze Impact loaded in the browser for all five; sampled functions without callers returned zero impact. No links were fabricated.

Project switching among the five newly indexed originals, M9-Payments, and G2-Python-Upload displayed project-specific status and nodes. Switching M9 → Python upload → Neura showed 7/3, 3/2, and bounded 60/42 file nodes/links respectively; search and inspector state reset. Neura search located two `_should_skip` definitions in their separate files. Function-type filtering reduced rendered nodes to Neura 103/219, phase3-test 2/4, e-commerce-api 1/3, auth-microservice 4/9, and task-manager-service 4/15. For all five projects, selecting an indexed function and choosing Open in Code Editor selected the Code tab and loaded source in Monaco. Neura’s inspector, relationship evidence, local exploration, and impact were verified directly. Functions graphs with no static relationships honestly report zero links.

The full Neura function graph fits 219 symbols at 3% zoom, so individual cards are not readable in the whole-project overview. Focus Local Graph around `_should_skip` returned two nodes/one edge and fitted them at 114% zoom; those cards, source locations, call direction, inspector, and evidence were readable. The file overview likewise discloses its bounded 60-node view. This is the documented scale limitation for large project-wide views; local neighborhoods remain inspectable.

Real browser screenshots are outside Git at `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-RealWorld-Acceptance\`: `NeuraWebCrafters_GenAI_files.png`, `NeuraWebCrafters_GenAI_functions.png`, `NeuraWebCrafters-inspector-impact.png`, `NeuraWebCrafters-local-function-inspector.png`, `NeuraWebCrafters-source-navigation.png`, `phase3_test_files.png`, `phase3_test_functions.png`, `e_commerce_api_files.png`, `e_commerce_api_functions.png`, `auth_microservice_files.png`, `auth_microservice_functions.png`, `task_manager_service_files.png`, `task_manager_service_functions.png`, and `task_manager_service_selected_impact.png`. Existing M9 and disposable-project screenshots remain under `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-CrossProject-Screenshots\`.

The verified backup `C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261215-G2-original-index-preflight` remains available. Its workspace archive was compared after indexing; all seven original project trees match file-for-file and SHA-256. The backup database intentionally predates these index generations. Current read-only SQLite checks report `integrity_check=ok`, zero foreign-key violations, and revision `0005`. Project IDs and per-project chat counts match the backup. See the design-only [partial-indexing proposal](PARTIAL_INDEXING_PROPOSAL.md). Regression evidence was reused because no implementation changed: 40 backend tests and 417 frontend tests passed; TypeScript and isolated production build passed. `git diff --check` passes with line-ending warnings only. Services remain at ports 3000 and 8000.

## Defect, scope, and repository safety

The only demonstrated code defect was the G2 truncation banner using symbol terminology for file inventory. Fixed with `graphEntityName(mode)` and a focused test. No hardcoded M9 project ID, demo project ID, names, nodes, relationships, or project-specific graph conditions were found in the production graph implementation. The selected project ID is used for graph, index status, neighborhood, and impact requests; fetch uses `cache: "no-store"` and project-keyed components reset view state.

G2 adds no backend production code changes, parser/indexer changes, dependencies, schema changes, or migrations. The developer database now has three authorized disposable project records and their automatically indexed data; the seven original project IDs, workspaces, source files, and chats remain unchanged. No code execution or external LLM request was made. The unrelated `frontend/editor/MonacoSurface.tsx` change remains untouched.

Current branch remains `main` at `25d74e1e39f52185de49566db2e59039aaada264`. G1 through G1.4 checkpoints remain in history. G2 implementation and these verification changes are uncommitted. No push or commit was performed. G3 has not started.

## Remaining limitations

- Aquaguard is the one original project without a fresh symbol graph; its strict-indexing failure is expected from the verified source syntax error.
- `aquaguard-main` requires source repair by its owner or separately approved partial-coverage semantics before it can publish a usable fresh graph.
- The file graph remains bounded (60 visible nodes); truncation is disclosed and can require project-local exploration.
- Mixed frontend/backend route matching and architecture extraction are not implemented in G2.
- Static impact is evidence-based potential impact, not a guarantee of runtime effects.

## Acceptance disposition

Generic G2 behavior is demonstrated on five independently indexed original projects, existing fresh M9-Payments, and three disposable uploads. Six of seven original projects have fresh indexes. Aquaguard remains incomplete at generation 0 due to its verified genuine JavaScript syntax error; its source was not changed or retried, and partial-index behavior was not implemented. Original sources and chat histories remain preserved, the database is healthy, and G3 has not started.
