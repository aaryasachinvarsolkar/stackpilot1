# G7 Final Graph Verification

Date: 17 December 2026. Branch: `feature/architecture-graph`. Latest approved commit: `ff4c964606a84443e2ef8cc8e8fe0d1817c05514`. No G7 commit, push, merge, developer server restart, developer database operation or original project reindex was performed.

## Verification results

- `Set-Location frontend; npm.cmd run typecheck` passed.
- `Set-Location frontend; npm.cmd test -- --run` passed: 445 tests in 17 files.
- `Set-Location frontend; npm.cmd run build` passed, including Next.js compile, lint/type checking, static generation and trace collection.
- `Set-Location backend; .venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp <temporary-directory> --tb=short --show-capture=no` completed: 1,542 passed, 3 skipped, 4 failed in 322.65 seconds.
- `git diff --check` passed.

Backend failures and their observed causes:

1. `tests/test_chat_consent.py::test_the_chat_api_module_has_no_network_or_file_access_of_its_own` fails because its source guard matches the word `retrieval` in the current chat API module. It concerns Member 2's chat contract and is outside the graph changes.
2. `tests/test_retrieval.py::test_retrieval_is_orchestrated_only_by_grounding_and_only_after_the_consent_and_configuration_checks` fails its retrieval orchestration assertion. This is outside graph files. It needs its own owner investigation and is not attributed to this branch without a baseline comparison.
3. `tests/test_g24_unseen_project_generalization.py::test_unseen_project_shapes_are_imported_and_indexed_generically` timed out once during the full suite while status remained queued with zero files scanned. The test passed three independent verbose runs and two focused runs alongside queue lifecycle and architecture tests. It remains an unexplained intermittent failure: the triggering event and whether it arose from queue lifecycle, test isolation, timing or environment are unknown. No production queue code change is justified without evidence.
4. `tests/test_run.py::test_a_server_left_running_by_an_earlier_backend_is_stopped_at_startup` expected `orphan-one` from process enumeration and received no process. This is consistent with the known Windows process-enumeration limitation.

The first two were not modified during G7 and remain for Member 2 investigation. The process enumeration result is consistent with the documented Windows process-enumeration limitation. The queued-index timeout was not reproduced in three independent standalone runs or the focused combined run; this does not explain the original full-suite event. It remains unresolved and should be watched in future runs, but no production change was made without a reproducible cause.

## G7.1 automatic indexing follow-up

Exact test: `tests/test_g24_unseen_project_generalization.py::test_unseen_project_shapes_are_imported_and_indexed_generically`.

Verbose reproduction command, repeated three times with independent temporary stores:

```powershell
Set-Location backend
$base=Join-Path $env:TEMP ('g71-repro-'+[guid]::NewGuid().ToString('N'))
.venv/Scripts/python.exe -B -m pytest tests/test_g24_unseen_project_generalization.py::test_unseen_project_shapes_are_imported_and_indexed_generically -vv -s --tb=long --basetemp $base --capture=tee-sys
```

Results were 3/3 passed, each completing in approximately 3.3 seconds. A focused combined run of that test, `tests/test_persistent_import.py`, and `tests/test_architecture.py` passed 21 tests. The unseen import asserts publication generation 1, parser 6, resolver 3, valid fresh or partial status, nonempty file/symbol graphs and stable function-call results. It now also requests `/api/projects/{id}/architecture` for every uploaded fixture and verifies HTTP 200, the published generation and matching freshness. This covers ZIP and mocked GitHub import paths using the existing isolated import workflow. The suite's successful wait observes the final fresh/partial publication. No database, parser, resolver, worker or queue changes were required.

Each isolated pytest invocation emitted a cache warning because writing to the repository `.pytest_cache` is denied. Pytest continued with its cache provider warning and test outcomes were unaffected. Temporary database and workspace roots were provided explicitly.

## Graph implementation and verification boundary

Committed G3/G4/G5/G5.1/G6 functionality is present at the approved checkpoint. The current uncommitted worktree adds the dedicated System Overview diagram, module/detail navigation, summary and inspector enhancements, and compact toolbar. The JSX repair was verified by TypeScript and the successful production build.

The focused architecture projection suite passes as part of the 445 frontend tests. Files, Functions and Architecture are retained by the frontend implementation. This G7 run did not complete live browser verification, actual source navigation, impact/flow interaction, or per-project counts for M9-Payments, Aquaguard, NeuraWebCrafters, Chatbot-X-Song-Recommender, Attendance Management, Wildsight and tidal-ledger-g51. Existing isolated fixture evidence is documented in `G6_IMPACT_AND_FLOW_REPORT.md` and does not substitute for those G7 browser checks. Screenshots in `docs/g6_1_screenshots/` are pre-existing artifacts and were not captured in this run.

## G7.2 isolated project, browser, persistence and performance verification

No developer server, database or source workspace was accessed. An isolated backend was started on port 18725, then shut down and restarted on 18735 against an isolated database/workspace copy. The isolated frontend used port 18726 and was configured for the first backend URL. Original developer ports 8000 and 3000 were untouched.

### Live isolated graph API results

Times below are single-request wall-clock measurements from PowerShell against the restarted isolated backend. They include local HTTP overhead and are observations, not performance guarantees. Node/edge counts are the returned counts. All responses were generation 1; the five fresh projects reported fresh coverage and `truncated=false`. `partial-coast` correctly remained partial and reported `coverage_complete=false`.

| Disposable project | Source files | Files nodes/edges (ms) | Functions nodes/edges (ms) | Architecture facts/edges (ms) | Index |
|---|---:|---:|---:|---:|---|
| `g72-unseen-import` | 3 (2 eligible) | 2/0 (41) | 5/1 (32) | 5/4 (23) | fresh, generation 1 |
| `tidal-copy` | 4 | 4/1 (35) | 12/4 (34) | 20/10 (30) | fresh, generation 1 |
| `m9-copy` | 8 | 7/3 (41) | 17/9 (42) | 10/6 (34) | fresh, generation 1 |
| `partial-coast` | 2 | 2/0 (28) | 3/0 (28) | 8/2 (21) | partial, generation 1 |
| `library-cards` | 2 | 2/0 (32) | 10/6 (31) | 10/9 (26) | fresh, generation 1 |
| `coastal-readings` | 2 | 2/0 (34) | 9/0 (27) | 21/9 (25) | fresh, generation 1 |

Each architecture response matched the project freshness and generation. The unseen import was made as a ZIP through the actual isolated API. Its recorded transition was `queued` at 0 scanned/0 indexed and generation 0, then `fresh` at 2 scanned/2 indexed and generation 1 after 88 ms. It used parser 6/resolver 3, detected Python and TypeScript, and extracted the literal `POST /api/orders` request, matching FastAPI route, handler and the verified four architecture relationships. One discovered file was unsupported and excluded from the eligible denominator; coverage was complete for eligible files. No imported source was executed.

### Browser and screenshots

The isolated frontend rendered the imported project against its isolated backend. Actual browser inspection confirmed the collapsed compact toolbar, dedicated three-card System Overview, verified HTTP/API/backend connectors, overview-to-module-to-detail navigation, and detailed entities (`submit`, `POST /api/orders`, `create_order`) with their real request/route/handler edges and source line evidence. The browser exposed a duplicated summary header, character separators rendered as question marks, and module cards producing an empty detail view; these were corrected in the frontend. TypeScript and the focused tests passed after the corrections. Browser checks did not cover every shared control (notably all fullscreen/minimap and complete project-switch paths), so those remain acceptance items.

Actual screenshots captured in `docs/g6_1_screenshots/`:

- `g72-system-overview.png` — corrected overview, toolbar, legend and workspace.
- `g72-detailed-architecture.png` — focused request, route and handler entities.
- `g72-impact-and-flow.png` — analysis panel state in the browser.

The worktree also contains `g72-module-architecture.png`, which is byte-identical to the detailed screenshot and is excluded as duplicate evidence. The historical `before-*` images are not controlled same-project comparisons and are excluded from the proposed checkpoint.

The focused architecture frontend test command `npm.cmd test -- lib/graph/systemArchitecture.test.ts --reporter=dot` passed 8 tests using the approved elevated Vitest execution. Running it in the restricted sandbox failed before test collection with `Cannot read directory "../../../..": Access is denied`; the elevated rerun passed. `npm.cmd run typecheck` passed after the UI corrections. `git diff --check` passed. Although the browser interaction reached the module screen and then detailed screen, a distinct module screenshot was not successfully captured; this remains an evidence gap.

### Isolated restart and integrity

The unseen-import project's copied isolated database and workspace were preserved outside the repository, then the isolated backend was restarted against those copies. After restart the same project ID (`e2374fe8-0937-41bd-b21e-90a0599988a1`) was present, status remained fresh, generation 1 was published, its workspace was available, and all three graph APIs still returned the counts above with the same generation and architecture relationships. The source files remained on disk (`app/routes.py`, `src/client.ts`, `README.md`), enabling source navigation. SQLite `integrity_check` returned `ok`; `foreign_key_check` returned no rows. This was an isolated six-project database, not the developer database.

### Requested project coverage and remaining acceptance

The available isolated copies of M9-Payments (as `m9-copy`), tidal-ledger-g51 (as `tidal-copy`), coastal, a partial coastal fixture and a non-full-stack library fixture were checked through actual Files, Functions and Architecture APIs. The M9 disposable copy retained the previously observed 17 symbols/9 call edges. The imported unseen ZIP also passed all three APIs and the browser drill-down.

No accessible isolated copies of NeuraWebCrafters, Aquaguard, Chatbot-X-Song-Recommender, Attendance Management or Wildsight were present in this sandbox for fresh G7.2 API/browser verification. Earlier approved project evidence is not represented as a new G7.2 check. The partial fixture and library fixture cover partial and non-full-stack behavior, but do not substitute for those named project checks. No large-project latency or rendering benchmark was available; the largest accessible copy here had 8 source files. The unseen project's indexing duration was 88 ms; graph API measurements are shown above.

Remaining G7 integration acceptance includes the unresolved intermittent full-suite queued-index timeout, the two Member 2 retrieval failures, browser verification of the remaining shared controls/projects, and performance measurement on an accessible genuinely large project. Windows process enumeration remains an environment limitation. No full suites were rerun for G7.2.

## Contracts and integration status

No database migration or parser/resolver/protocol version change was made. Required versions remain database revision 0006, parser 6, resolver 3 and worker protocol 2. Architecture reads published G3 entities and G4 relationships. Architecture impact uses the G6 generation-pinned freshness contract. Existing function impact and retrieval contracts were not changed by G7.

Potential shared merge points include `frontend/components/graph/GraphCanvas.tsx`, `frontend/components/graph/ArchitectureView.tsx`, `frontend/components/graph/GraphInspector.tsx`, `frontend/lib/api.ts`, `backend/app/api/projects.py`, `backend/app/services/architecture_graph.py`, and `backend/app/services/impact.py`. Member 2's retrieval changes should be reviewed carefully around `backend/app/api/chat.py`, `backend/app/services/grounding.py`, `backend/app/services/impact.py`, CodeChunk/Embedding schemas, and the freshness gates. No other member branch was merged.

## G7.3 checkpoint preparation

On the current worktree, the focused command `npm.cmd test -- lib/graph/systemArchitecture.test.ts --reporter=dot` passed 8/8 tests; `npm.cmd run typecheck` passed; `npm.cmd run build` completed successfully; and `git diff --check` passed. The production build ran Next.js 14.2.15 compile, lint/type validation, static generation and build trace collection. Full suites were not repeated.

`backend/tests/preview_architecture.py` was reviewed and is excluded from the proposed checkpoint: it seeds named disposable fixtures, optionally reads locally supplied M9/tidal copies, and exists as a local browser-preview convenience rather than portable product/test infrastructure. The duplicate `g72-module-architecture.png` and historical `before-*` captures are also excluded; only the distinct overview, detailed and impact/flow screenshots are proposed. No manual verification results from the user were supplied for G7.3. The actual limitations above remain, and this preparation does not assert unconditional G7 integration acceptance.

## Worktree readiness

The worktree contains modified graph preview, architecture view and graph CSS files, the unseen-import regression test, new system diagram/projection/test files, screenshot artifacts and these reports, plus a separate modified `frontend/editor/MonacoSurface.tsx`. That MonacoSurface modification is preserved and excluded from the proposed architecture commit. `git diff --check` passes. No credentials, databases, workspace sources, node_modules, virtual environments or build output should be included. No paths are staged. Integration is not fully signed off: the original indexing timeout remains unexplained and named-project/browser/performance checks remain outstanding.
