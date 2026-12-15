# G2 Function-Level Dependency Graph

## Result

G2 adds a Functions mode to the existing Dependency Graph and reuses the G1 React Flow canvas. Functions mode reads persisted Phase 2 symbol nodes and edges; it does not introduce another parser, indexer, graph store, database migration, or rendering system. Architecture mode is visibly reserved for a later checkpoint.

## Contracts and design

The implementation uses `GET /api/projects/{project_id}/graph?level=symbol`, with optional `symbol_id` and `depth=1|2` for bounded local exploration. It respects stable symbol IDs, returned relationship types (`calls`, `imports`, `inherits`), evidence sites, generation, freshness, truncation, and server node/link limits. Impact uses `GET /api/projects/{project_id}/impact` with `symbol_id` and the graph's `index_generation`. Direct and indirect incoming impact is kept separate from outgoing dependencies and described as static potential impact.

The shared canvas supports files and functions. Function cards show symbol category, qualified name, signature when present, relative path, and source lines. Directional edges preserve indexed relationship types and evidence. Search includes qualified names and paths; filters cover symbol and relationship types. Selecting a symbol opens an inspector with source navigation, evidence locations, callers/callees, local exploration, and impact analysis. Stale, unavailable, truncated, and empty graph states use the existing freshness/API contracts. Project changes and superseded requests are cancelled or ignored.

Layout remains deterministic and uses the existing layout utility. Duplicate simple names use stable IDs, so same-named functions in different files remain distinct. Category colors distinguish functions, methods, classes, and other supported symbols. This graph is static evidence and does not claim runtime call order or business meaning.

## Changed files

- `backend/tests/test_symbol_graph_api.py` — regression for duplicate names, file-scoped IDs, resolved target, and disconnected symbols.
- `frontend/components/RealProjectGraph.tsx` — Files/Functions mode, bounded graph requests, freshness handling, polling, local exploration, and impact requests.
- `frontend/components/WorkspaceView.tsx` — source selection carries line range.
- `frontend/components/graph/GraphCanvas.tsx` — shared interactive canvas, search/filters, selection, evidence and impact integration.
- `frontend/components/graph/GraphElements.tsx` — symbol cards and category styling.
- `frontend/components/graph/GraphInspector.tsx` — function details, relationship navigation, evidence, source navigation and impact.
- `frontend/components/graph/graph.css` — graph controls, cards, inspector and legend styling.
- `frontend/lib/api.ts` — symbol graph and impact API types/helpers.
- `frontend/lib/api.test.ts` — bounded graph and impact request contracts.
- `frontend/lib/graph/layout.ts` — qualified-name/signature search.
- `frontend/lib/graph/layout.test.ts` — duplicate-name search, category and card layout regressions.
- `frontend/lib/honesty.test.ts` — updated graph status wording assertion.

The pre-existing unrelated `frontend/editor/MonacoSurface.tsx` modification remains untouched and is not part of G2.

## Verification

Developer project used for browser/API verification: M9-Payments, ID `893ecf13-0900-4a5e-be17-12c1cc932232`, existing fresh generation 3. It was not reindexed or modified. The actual symbol response contained 17 nodes and 9 links, without truncation. The file graph contained 7 nodes and 3 links. Observed file edges were `checkout.py → payments.py`, `orders.py → checkout.py`, and `refunds.py → payments.py`. For `process_payment`, the indexed call relationships include callers `checkout` and `refund`, outgoing call `adjust`, and indirect caller `place_order`; impact also reports module/import dependencies under the API's supported semantics.

Browser verification used the current StackPilot frontend at `http://127.0.0.1:3000` and backend at `http://127.0.0.1:8000`. It verified mode switching, graph counts, search, symbol/relationship filters, selection and inspector, evidence locations, source navigation, local depth 1 and 2 neighborhoods, static impact, existing Impact Analysis target selection, zoom, pan, minimap, and expanded view. No critical browser console errors were observed. Node dragging is enabled in the shared React Flow canvas; a controlled pointer-drag attempt did not yield a reliable position-change observation, so drag persistence is not claimed as independently browser-verified in this checkpoint.

Commands and results:

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'; .\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\g2-pytest-final" tests/test_symbol_graph_api.py tests/test_impact.py tests/test_impact_api.py tests/test_index_freshness.py tests/test_phase2_lifecycle.py
# 40 passed
```

```powershell
npm.cmd test
# 417 passed across 12 test files (final suite result; see cross-project report)
npm.cmd run typecheck
# passed
npm.cmd run build
# passed using an isolated temporary source/build directory
git diff --check
# passed; Git emitted only line-ending normalization warnings for two existing-style text files
```

The isolated frontend build directory was `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-Release-20261215-024725`, avoiding the previously observed shared `.next` collision. No dependencies were added. During the initial feature verification, no database migration, developer DB write, original project reindex, imported-code execution, or external provider call was performed. Later, the explicitly authorized original-project indexing changed index data only; its results and current database integrity are documented in [the cross-project report](G2_CROSS_PROJECT_VERIFICATION_REPORT.md).

Screenshots are outside the repository at `C:\Users\ADMIN\AppData\Local\Temp\StackPilot-G2-Screenshots\`:

- `01-file-graph.png` — existing file graph.
- `02-complete-function-graph.png` — full 17-node, 9-edge function graph.
- `03-selected-function-inspector.png` — selected function and evidence.
- `04-function-impact.png` — static impact details.
- `05-local-function-graph.png` and `05b-local-function-graph-depth2.png` — bounded local graphs.
- `06-function-search.png` — function search.
- `07-impact-analysis-tab.png` — existing Impact Analysis interface.
- `08-source-navigation.png` — source navigation.
- `09-expanded-function-graph.png` — expanded graph view.

## Limitations and safety

- Architecture mode, cross-layer API resolution, semantic retrieval, runtime traces, and agent workflows remain out of scope.
- Graph data is bounded by API limits; truncation is surfaced in the UI. Large projects require local exploration.
- Static impact reports potential dependencies, not guaranteed runtime effects. Synthetic module/import relationships are shown only when returned by the existing API.
- `aquaguard-main` was not reindexed or changed; its previously reported incomplete generation remains outside this verification.
- No schema migration was introduced. The developer SQLite database was subsequently updated by the authorized indexing recorded in the cross-project report; it remains at revision 0005 with integrity and foreign-key checks passing. The verified pre-index backup remains available.
- No Member 2 implementation overlap was found during the initial G2 status inspection; the only pre-existing unrelated modification was MonacoSurface.tsx.

## Repository checkpoint

Branch is `main`, HEAD remains `25d74e1e39f52185de49566db2e59039aaada264`; G1 through G1.4 checkpoint commits remain in history. G2 changes are uncommitted. No commit or push was performed. G3 has not started.
