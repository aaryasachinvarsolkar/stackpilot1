# G2.4 Graph Visualization and Structural Grouping

Date: 16 December 2026. Branch: `main`. Baseline commit: `ed985e94c2b23155b4b0c02eb16fe1f226582f5f`.

## Result and boundaries

G2.4 extends the existing G1 React Flow canvas for Files and Functions. It projects the selected project's existing bounded graph response into structural groups; it does not add an indexer, parser, graph store, backend endpoint, database migration, or dependency. Files mode continues to use the existing file graph response. Functions mode uses persisted symbol nodes and edges. Architecture mode remains visibly reserved for a later checkpoint.

No backend production code, imported source, original project index, developer database, credentials, or environment file was modified. Parser version remains 4, resolver version remains 2, and database revision remains 0006. No G2.5 or G3 work was started.

The docs directory has no standalone G0 graph audit file. The G2 function graph and cross-project reports were reviewed for the existing API and visual behavior.

## Previous visualization limitations

The earlier Functions canvas rendered each symbol as an individual card. The API can return hundreds of symbols, so fitting the whole graph made labels too small to read. Search and local exploration existed, but there was no structural overview, no group-level relationship summary, and no group inspector. A bounded file graph could also be mistaken for the complete project graph unless the truncation notice was read.

## Grouping model

`frontend/lib/graph/structure.ts` derives a presentation graph from only the loaded API nodes and links:

- Directory identities are `group:directory:<encoded-relative-path>`.
- File identities are `group:file:<encoded-relative-path>`.
- Class identities are `group:class:<stable-symbol-id>`.
- Original symbol IDs remain unchanged when symbols become visible.
- Directories contain loaded file symbols; expanded directories reveal file groups. Expanded file groups reveal symbols and verified class groups. Expanded class groups reveal their original class and method symbols.
- A method is grouped under a class only when source path, qualified-name prefix, and line range identify exactly one class declaration. Ambiguous ownership remains ungrouped.
- Containment is presentation metadata; it never creates a dependency edge.

The deterministic automatic policy uses the project-wide `meta.total_nodes` value, not only the currently returned page: up to 60 total symbols opens as individual symbols; more than 60 opens as directory groups. This is important because the API can return a bounded node page for large projects. Users can switch explicitly among Automatic, Directories, Files, and Individual symbols, expand/collapse groups, collapse all, or return to Project overview.

Expansion/search updates preserve positions for nodes that remain visible. Reset layout restores the deterministic layout. Project components remain keyed by project ID, so selection and query state do not carry across projects.

## Aggregated relationships

Only loaded API links contribute to the view. Links are grouped by visible source group, visible target group, and relationship type. Direction and `calls`, `imports`, and `inherits` kinds remain explicit. The projection deduplicates repeated API relationship records and retains each underlying relationship and its evidence sites. Labels distinguish grouped API relationships from source-site counts. Relationships whose endpoints collapse into the same group are retained as internal relationship evidence in the group inspector and are not shown as fabricated self-edges.

Group counts describe the loaded graph response. If the API reports truncation, the graph says it is partial and its totals remain distinct from returned/loaded counts. File graph truncation and partial index coverage remain separate signals. Aquaguard and Wildsight retain their partial coverage warnings and failed-file diagnostics. Chatbot-X-Song-Recommender's zero-edge graph remains a valid disconnected graph and explicitly says no symbol relationships were resolved.

## Search, inspector, and controls

Function search covers symbol label, qualified name, signature, and source path within loaded graph coverage. Selecting a result expands its required directory/file/class groups, selects the stable symbol, focuses the viewport, and opens its inspector. Duplicate names remain distinct and show their file paths.

The group inspector reports the group path, loaded member count, verified internal relationships, incoming/outgoing visible group relationships, and loaded-coverage limitation; it supports expansion and source opening. The symbol inspector retains kind, qualified name, signature, source range, incoming/outgoing relationships, evidence locations, source navigation, local depth-1/depth-2 exploration, and existing static impact. Aggregated-edge selection lists underlying relationships and evidence.

The shared canvas keeps zoom, pan, fit, fullscreen/expanded view, minimap, refresh, reindex, search, filters, selection, source navigation, relationship arrows, and selected-neighbor highlighting. Primary graph controls have accessible labels. No runtime execution order or architecture layer is inferred.

## Actual developer API and browser verification

The user-managed backend at `http://127.0.0.1:8000` was queried read-only. The actual frontend at port 3000 and backend were not restarted. All symbol requests below used a 500-node/1000-link bound; the Files UI retains its existing 60-node bound.

| Project | Files API | Functions API | UI grouping/result |
|---|---:|---:|---|
| M9-Payments | 7 nodes / 3 links, fresh | 17 nodes / 9 links, fresh | 17 individual items, 9 relationship groups |
| aquaguard-main | 69 nodes / 58 links, partial | 234 nodes / 232 links, partial | File UI returned 60/69 nodes and 31/58 links; function overview showed 15 directory groups and 35 aggregated relationship groups |
| NeuraWebCrafters-GenAI | 69 nodes / 60 links, fresh | 219 nodes / 133 links, fresh | File UI returned 60/69 nodes and 42/60 links; function overview showed 16 directory groups and 28 aggregated relationship groups |
| Chatbot-X-Song-Recommender | 2 nodes / 0 links, fresh | 17 nodes / 0 links, fresh | 17 disconnected items; zero relationships was stated explicitly |
| wildsight | 46 nodes / 2 links, partial | 201 nodes / 69 links, partial | 13 directory groups and 3 aggregated relationship groups |

Browser interaction used the installed headless Chrome with its built-in DevTools Protocol; no Playwright, Selenium, or other automation dependency was installed. Observed actions included project switching, Files/Functions switching, group expansion, search-result selection and automatic expansion, symbol inspector/evidence, Open in Code Editor source navigation, local graph exploration, existing M9 impact analysis, zoom controls, and minimap presence. M9 `process_payment` showed source-backed callers (`checkout`, `refund`), outgoing `adjust`, and impact results including indirect `place_order`. Aquaguard search for `main` returned three same-name matches with distinct source paths; selecting one opened the correct inspector and source range. The selected source opened in `scripts/train_improved_models.py` at lines 259–436. The Functions screen preserved Aquaguard's partial status and `frontend/app.js` diagnostic; no reindex action was used.

### Performance observations

Measured in the browser with `performance.now()` from switching Files → Functions until the graph DOM stabilized (1600×1100 headless viewport):

- M9-Payments: 509.5 ms, 17 symbol cards and 9 relationship groups.
- aquaguard-main: 872.4 ms, 234 loaded symbols projected to 15 directory groups and 35 visible aggregate groups.
- Expanding one Aquaguard group: 333.5 ms; the visible view changed from 15 to 17 items while retaining 35 visible relationship groups.

These are single local observations, not general performance guarantees. Zoom changed from 46% to 55% after Zoom in. The minimap was present. A CDP pointer-drag attempt did not produce a confirmed node position change; dragging remains enabled in React Flow but needs manual acceptance.

## Unseen Project Generalization Verification

`backend/tests/test_g24_unseen_project_generalization.py` uses the real ZIP upload API, the normal automatic indexing consumer, and the actual Files/Functions graph and source-content APIs against the disposable database/workspace guard in `backend/tests/conftest.py`. It also tests the GitHub import route with a mocked archive response; no external repository/network import is made. Every fixture reached generation 1 with parser 4 and resolver 2. No imported code was executed.

- Python cross-file chain: 2 verified file dependencies and asserted calls `main → submit → fee`.
- TypeScript imports/class/method: 1 verified file dependency and asserted `start → run`.
- Mixed Python/TypeScript: 2 file dependencies and asserted both language-local cross-file calls.
- Disconnected Python: zero file dependencies and zero symbol edges; two non-module symbols remain present.
- Malformed-source Python: partial generation with `broken.py` diagnostic, one valid file edge and valid symbol calls retained.
- Larger multi-directory project: `src/models.py`, `src/helpers.py`, 28 module files and README; class/method/function extraction and same-file `Record.save → validate` evidence verified.
- Go: one verified file dependency and asserted `main → helper` call.
- Mocked GitHub import: persisted project, generation 1, parsed source, and both graph levels verified.

After the imports, the test re-entered the FastAPI startup/shutdown lifespan against the same disposable database and persistent workspace root. It verified each project ID, workspace availability, generation/freshness, source content, and symbol graph node/link counts again. This tests the application lifespan restart path in-process; it is not a separate OS-process restart. Existing G1.1/G1.2 backend tests continue to cover persistent import and interrupted-job recovery. No browser upload against the developer database was performed.

Unit tests additionally cover duplicate names, disconnected nodes, deterministic identities, total-count-based automatic grouping, verified class ownership, ambiguous class handling, search ancestor expansion, relationship direction, evidence retention, and API link deduplication.

## Isolated preview and manual acceptance

Preview URL: **http://127.0.0.1:3006**. The isolated frontend build lives outside the repository at `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-preview-final-v2`, using its own `.next-g24-readonly` output. Its temporary Next.js configuration proxies `/api/*` to the user-managed backend on port 8000, so the backend's port-3000 CORS allowlist does not need modification. A temporary middleware permits only GET, HEAD, and OPTIONS under `/api`; a POST probe returned HTTP 405. This preview is read-only and does not write, import, restore, or reindex developer projects. The separate developer frontend remains at `http://127.0.0.1:3000`.

To inspect: open the preview URL, choose M9-Payments or another project, open Dependency Graph, and switch Files/Functions. On large graphs, inspect the default directory overview, expand a group, search for a symbol and select a result, inspect its source/evidence, and open it in Code Editor. Check the partial status on Aquaguard/Wildsight and the zero-relationship explanation on Chatbot-X-Song-Recommender. Zoom, pan, fit, minimap, local exploration, and group dragging can be checked there. The POST guard prevents changing original data.

If the isolated preview process stops while its temp directory remains available, start it with:

```powershell
Set-Location "$env:TEMP\stackpilot-g24-preview-final-v2"
$env:STACKPILOT_NEXT_DIST_DIR='.next-g24-readonly'
node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3006
```

## G2.4A Unseen Project Generalization Verification

Date: 16 December 2026. Verification used a separate disposable database, persistent workspace root, frontend and backend. The user-managed services at ports 3000/8000, read-only preview at 3006, developer database, original project records, and `MonacoSurface.tsx` were not modified. No imported source was executed and no external provider was called.

### Generic implementation audit

The production graph implementation contains no references to the existing project names, project IDs, fixture function names, or fixture source paths. The grouping projection in `frontend/lib/graph/structure.ts` derives directory and file membership from loaded node paths, uses stable symbol IDs for class groups, and groups a method under a class only when the source path, qualified-name prefix, and source-line bounds identify exactly one class. Group aggregation uses the loaded API edge endpoints and relationship kinds; containment creates no dependency edge. Layout uses the graph topology and node dimensions. The automatic grouping cutoff of 60 is a generic presentation policy based on the API's project-wide `total_nodes`, not a project-specific condition or expected symbol count.

Search is explicitly limited to the loaded graph response; it does not claim to search beyond the API's bounded result. The UI separately reports returned/loaded and project-wide totals and indicates graph truncation. No backend API or database contract was changed. ZIP imports were exercised through the actual isolated frontend. The Git import route was exercised by the focused backend test with a mocked archive response; no external Git host request was made.

### Unseen projects and source-backed expected results

All seven projects were new disposable projects, imported through the frontend ZIP workflow. The expected relationships below were manually defined from each fixture's source before upload. API node/link inspection confirmed actual source-backed relationships; additional symbol links include module/import evidence where shown by the indexer. All reached generation 1 without pressing Reindex. File and source API requests after restart returned project-specific data and HTTP 200 for each checked source.

| Project | Fixture focus and expected calls | Index / coverage | Files graph | Functions graph |
|---|---|---|---:|---:|
| `G24A-Python-CrossCalls` | `main.start → services.submit → util.calculate` (2 expected cross-file calls) | Fresh, generation 1 | 3 nodes / 2 edges | 6 nodes / 4 links |
| `G24A-TypeScript-Classes` | TypeScript imports, `Client` class/method, arrow function; `main.start → client.run` (1 expected call) | Fresh, generation 1 | 2 nodes / 1 edge | 7 nodes / 5 links |
| `G24A-Mixed-FullStack` | Python and TypeScript source; `api.endpoint → api.serve` and `web.render → web.paint` (2 expected calls) | Fresh, generation 1 | 4 nodes / 2 edges | 8 nodes / 4 links |
| `G24A-Disconnected` | Independent functions in separate files; 0 expected internal relationships | Fresh, generation 1 | 2 nodes / 0 edges | 6 symbols / 0 links; four non-module declarations remain visible |
| `G24A-Partial` | Two valid files and malformed `broken.py`; `main.entry → service.serve` (1 expected call) | Partial, generation 1; 2 indexed, 1 failed | 3 nodes / 1 edge | 4 nodes / 2 links; the failed file's unverified symbols are absent |
| `G24A-Large-Graph` | Multiple directories, generated declarations, class `Store`, method `save`, one source-backed `Store.save → validate` call | Fresh, generation 1; 67 discovered, 66 indexed, 1 unsupported README | 66 nodes / 0 file edges | 590 total symbols, 500 loaded, 1 total relationship; response is truncated |
| `G24A-Go-Dependencies` | Go declarations and `main → helper` | Fresh, generation 1; two supported source files, `go.mod` excluded | 2 nodes / 1 edge | 4 nodes / 1 link |

The backend assertion compared the expected call endpoints by source path and qualified symbol identity, and confirmed a persisted `calls` relationship for each expected call in the Python, TypeScript, mixed, partial, and Go fixtures. The disconnected fixture deliberately had no call assertions and remained a valid zero-edge graph. The large fixture contained 590 indexed symbols after its class/method addition; 500 were returned at the API bound, with `truncated=true`. Its file graph had 66 nodes and no cross-file file edge; its one symbol relationship is within a source file, so no file edge was expected. The 1 unsupported file was the README, not a parse failure. The partial fixture retained the valid relationship while exposing the syntax diagnostic for `broken.py`.

### Browser, grouping, navigation, and dragging

Actual headless Chrome browser sessions at a 1600×1000 outer window (1582 CSS-pixel page width) used the isolated frontend at `http://127.0.0.1:3007` and its same-origin API proxy to backend port 8003. The browser project list contained the seven disposable IDs only. Files and Functions modes displayed each selected project's own counts/status. Individual function and class nodes rendered for small graphs. The TypeScript fixture formed `client.ts` and `main.ts` file groups; expanding `client.ts` formed a `Client` class group only from the indexed ownership metadata. The large project opened by default as two readable directory cards (`src` and `modules`) at 120% zoom, showing 4 and 496 loaded symbols respectively. Expanding the source hierarchy revealed file groups and the `Store` class group. Searching `Store.save` selected its method, showed its `src/core.py:4` inspector and opened that source file in the editor. Cross-project browser checks selected a symbol, showed its inspector, and opened source navigation for Python, TypeScript, mixed, disconnected, partial, large, and Go projects.

Search-driven focus initially selected the right symbol but did not bring it into the viewport. Investigation found the selected node was being measured before React Flow had installed it, and an inspector-width `ResizeObserver` then fit the entire graph over the selected view. `frontend/lib/graph/focus.ts` now waits until React Flow exposes the node before centering; the observer suppresses whole-graph fit while a selected inspector is open. Browser retest centered `function_000_00` at 100% zoom in a 286×150 card, and Open in Code Editor showed `src/modules/m000.py` at the indexed line. Three focused unit tests cover this behavior.

The earlier automated drag attempt used a 762×428 browser window. At that size the graph surface was only 23px tall and the candidate node was obscured by the inspector/controls, so the hit test did not reach React Flow. This was a test viewport limitation, not evidence of a pointer handler defect. At the usable 1600×1000 browser size, dragging the directory card changed its React Flow transform from `translate(0px, 0px)` to `translate(90px, 60px)` and moved its measured card rectangle. This confirms dragging in the automated browser. A broad directory expansion in the 590-symbol graph displayed 68 cards at 13% zoom; the project overview remained readable at 120%, and bounded search focused a single symbol at 100%. Large expanded views can still require search/local exploration for readability.

Measured in the browser, expanding one large-graph group until the DOM settled took **156.1 ms** and yielded 68 visible nodes (54 groups), with auto-fit at 13%. This is one local observation, not a performance guarantee. Existing G2.4 real-project observations above remain separate and were not rerun.

### Restart persistence and integrity

The isolated backend OS process was stopped and restarted against the same disposable SQLite database and persistent workspace root; the frontend remained on port 3007. After restart, the API returned all seven same project IDs, available workspace status, generation 1, the same graph totals, and HTTP 200 source content for each fixture. The partial fixture remained `partial`; the other six remained `fresh`. The large response remained 500 of 590 symbols with truncation and preserved the `Store` class and method. SQLite `PRAGMA integrity_check` returned `ok`; `PRAGMA foreign_key_check` returned zero violations. This restart did not involve the developer services or developer database.

### Defect correction and regression results

The search-focus defect correction changed `frontend/components/graph/GraphCanvas.tsx` and added `frontend/lib/graph/focus.ts` plus `frontend/lib/graph/focus.test.ts`. No indexing, graph API, database, migration, retrieval, impact, freshness, or safety contract changed.

Commands and results:

- `npm.cmd test` in `frontend`: **429 passed**, 14 test files passed. Two test cases intentionally log simulated network/HTTP failures; they passed.
- `npm.cmd run typecheck` in `frontend`: passed.
- `pytest -q -p no:cacheprovider --tb=short --basetemp "$env:TEMP\stackpilot-g24a-backend-final" tests\test_g24_unseen_project_generalization.py tests\test_symbol_graph_api.py` in `backend`: **18 passed**.
- Isolated production build: `node node_modules/next/dist/bin/next build` in `%TEMP%\stackpilot-g24a-build`: passed compilation, type validation, and static page generation. The first sandboxed attempt could not fetch the two existing `next/font` Google Fonts (`connect EACCES`); rerunning the same build with approved network access succeeded. No dependencies were installed. Next modified only the temporary copy's `tsconfig.json` to include its build type directory.
- `git diff --check`: passed.

### Evidence and preview

Actual browser screenshots are stored outside the repository at `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24a\`:

- Large grouped overview after backend restart: `large-overview-post-restart.png`.
- Large file groups and class hierarchy: `large-class-group-post-restart.png`.
- Large selected function, evidence, inspector and truncated coverage: `large-search-inspector-final.png`.
- Source editor navigation: `large-source-editor-final.png`.
- Partial graph: `partial-browser.png`.
- Disconnected graph: `disconnected-browser.png`.
- TypeScript class/function graph: `g24a-typescript-classes-functions-browser.png`.
- Python graph: `g24a-python-crosscalls-functions-browser.png`.
- Mixed-language graph: `g24a-mixed-fullstack-functions-browser.png`.
- Go graph: `g24a-go-dependencies-functions-browser.png`.

The isolated writable preview remains at **http://127.0.0.1:3007** (frontend) and **http://127.0.0.1:8003** (backend), with mock providers and project execution/external sharing disabled. The existing read-only preview at port 3006 remains available and untouched. The browser was automated through Chrome DevTools Protocol; no manual user interaction is claimed. Final visual acceptance remains with the user.

### Permanent unseen-project acceptance requirement

The global applicability requirement remains in force for future checkpoints: verify previously unseen projects through supported import and automatic indexing paths, compare expected and actual source-backed symbols/relationships, exercise grouping/search/inspector/source navigation and restart persistence, and report unsupported patterns accurately. These seven fixtures are G2.4A evidence, not a claim of universal language/framework support. ZIP upload was tested through the browser. Git import was covered using the mocked Git archive integration test rather than an external Git provider.

G2.4C corrected GitHub default/explicit branch handling and verified it with an isolated live import. The separate developer HTTP 500 remains unresolved pending its user-managed backend traceback. See [G2.4C GitHub Import Investigation](G2_4C_GITHUB_IMPORT_VERIFICATION_REPORT.md) for results.

### Git and safety status

Branch remains `main` at `ed985e94c2b23155b4b0c02eb16fe1f226582f5f`; no commit or push was made. Intended G2.4 files remain uncommitted. `frontend/editor/MonacoSurface.tsx` remains an unrelated pre-existing modification and was not edited. The developer database, original projects, chats, indexes, developer backend/frontend, and port 3006 preview were untouched. The isolated app and its disposable database/workspace remain available for inspection.

Automated screenshots are stored outside Git:

- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\preview-dashboard-final.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\m9-function-graph.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\m9-local-function-graph.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\m9-impact.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-grouped-overview.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-expanded-group.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-group-inspector.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-search-inspector.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-source-editor.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\aquaguard-file-graph.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\NeuraWebCrafters-GenAI-files.png` and `NeuraWebCrafters-GenAI-functions.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\wildsight-files.png` and `wildsight-functions.png`
- `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-evidence\chatbot-disconnected-symbols.png`

## Verification results

Commands run after the final implementation edits:

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short --basetemp "$env:TEMP\stackpilot-g24-final-backend2" backend\tests\test_g24_unseen_project_generalization.py backend\tests\test_persistent_import.py backend\tests\test_symbol_graph_api.py backend\tests\test_impact_api.py
# 40 passed
```

```powershell
npm.cmd test
# 426 passed across 13 files
npm.cmd run typecheck
# passed
```

Production build working directory: `C:\Users\ADMIN\AppData\Local\Temp\stackpilot-g24-preview-final-v2`.

```powershell
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:3006'; npm.cmd run build
# passed in the isolated temp frontend using .next-g24-readonly
```

During fixture refinement, early assertions were corrected to account for module nodes in symbol responses, the valid Go file dependency, and the absence of a relationship for an unimported cross-file name. The fixture now asserts only source-backed calls (including a same-file class method call); no parser or resolver implementation defect was found by those failures.

The first sandboxed Vitest invocation was blocked by filesystem access while resolving its config; the same suite passed when rerun with local permissions. Next.js needed network access for its existing Google Font declarations; the isolated build passed after the permitted network-enabled rerun. The only test warnings were existing Vitest CJS API deprecation and deliberate mock chat-error stderr. No tests were skipped or deselected in the final commands. `git diff --check` exited 0 with the existing CRLF-to-LF advisory for `graph.css`.

Focused backend verification used safe test fixtures and isolated database/workspace paths. It did not use the developer database. The developer API returned 13 projects and the graph data above. Original projects were queried only with GET requests; no project was reindexed. A POST to the isolated preview was blocked with 405.

## Exact repository changes

- Modified: `frontend/components/RealProjectGraph.tsx`
- Modified: `frontend/components/graph/GraphCanvas.tsx`
- Modified: `frontend/components/graph/GraphElements.tsx`
- Modified: `frontend/components/graph/GraphInspector.tsx`
- Modified: `frontend/components/graph/graph.css`
- Modified: `frontend/lib/api.ts` (optional frontend type for aggregate relationship count; no API response change)
- Added: `frontend/lib/graph/structure.ts`
- Added: `frontend/lib/graph/structure.test.ts`
- Added: `frontend/lib/graph/focus.ts`
- Added: `frontend/lib/graph/focus.test.ts`
- Added: `backend/tests/test_g24_unseen_project_generalization.py`
- Added: `docs/G2_4_GRAPH_VISUALIZATION_REPORT.md`

No dependency or lockfile changes. The existing unrelated `frontend/editor/MonacoSurface.tsx` modification was not edited and must remain excluded from any later checkpoint.

## Remaining limitations and handover

- API responses remain bounded. File graphs in these projects use the existing 60-node UI bound; displayed group totals and links represent loaded API data, not unreturned nodes.
- Static graph structure is not runtime execution order. No architecture-layer categories or cross-layer relationships were introduced.
- The backend's stored relationship evidence stays at symbol/file level; group relationships are a frontend projection only.
- Node dragging was confirmed by the G2.4A wide-viewport browser test; the original small-viewport attempt was inconclusive because the candidate node was obscured.
- The unseen-project test enters the real application lifespan in-process but does not restart an OS process for each fixture. Persistent workspace and interrupted-index restart regressions remain covered by the existing G1.1/G1.2 suite.
- Semantic retrieval and agent consumers are unchanged. Partial-index Impact Analysis and retrieval eligibility remain strict.

Member 2 should treat `GraphGroup` and `ViewLink` as presentation-only types. Do not persist group nodes or treat aggregated relationship counts as new evidence. Continue to use original stable symbol IDs, existing graph APIs, freshness/coverage metadata, and strict partial-index consumer gates.

## Git and data safety

Current branch remains `main`, HEAD remains `ed985e94c2b23155b4b0c02eb16fe1f226582f5f`. G1 through G2.3 checkpoint history is intact. The pending work consists only of the listed G2.4 files plus the unrelated existing MonacoSurface.tsx modification. No databases, backups, screenshots, imported workspace, credentials, environment files, or build artifacts are in the intended source changes. No commit or push was made.

The running developer backend at port 8000 and frontend at port 3000 were not stopped or restarted. Developer database revision 0006 and existing project generations were not modified. The isolated preview is running at port 3006; G2.4 is ready for visual acceptance, with node dragging specifically awaiting manual confirmation.

## Combined deployment follow-up — 16 December 2026

Before frontend deployment, the documented `scripts/backup.py` utility created and verified `C:\Users\ADMIN\AppData\Local\StackPilotBackups\G24-deploy-20261216-033948`. Its online SQLite backup reports revision `0006`, integrity `ok`, zero foreign-key violations, 13 projects, 4 conversations, 58 messages, and matching workspace manifest (347 files). Backup DB SHA-256: `b6eca29ba128be77aa89eb78f57e82ff956a34d98b30a64b33ad08b8ad09c2bd`.

The existing StackPilot Next.js process on port 3000 was refreshed from the current source; the ADMIN-owned Uvicorn backend on port 8000 was not stopped or replaced. The refreshed frontend returns HTTP 200, serves its CSS/JS assets with HTTP 200, and hydrated in the existing headless Chrome session. The dashboard showed all 13 project records with available folders. Actual browser/API checks showed Aquaguard partial Files (69 nodes/58 links) and Functions (234 nodes/232 links), NeuraWeb Functions (219 symbols/133 links, grouped into 16 directories), and Chatbot Functions (17 disconnected symbols, zero links). Screenshots are outside the repository: `%LOCALAPPDATA%\Temp\stackpilot-g24-aquaguard-graph.png`, `stackpilot-g24-aquaguard-functions.png`, `stackpilot-g24-neura-functions.png`, and `stackpilot-g24-chatbot-functions.png`.

Verification: focused frontend graph/API tests **47 passed**; focused backend Git/ZIP/persistent import tests **238 passed** with one existing Starlette deprecation warning; `npm.cmd run typecheck` passed; isolated production build passed at `%TEMP%\stackpilot-g24-final-build-20261216`; `git diff --check` passed before this follow-up. Earlier G2.4 frontend regression results remain 429 passed and were not repeated.

The live backend remains the existing ADMIN process (PID 25596, worker PID 4184), so it has not loaded the pending G2.4C branch correction. The user was provided the documented restart commands and asked to restart that backend manually. The actual developer GitHub import with Branch blank, its browser result, and visual confirmation of the resulting project are therefore pending; no project import or original-project reindex was performed in this follow-up. No commit or push has been made.
