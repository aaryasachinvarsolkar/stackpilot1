# Architecture Graph Handover

Branch: `feature/architecture-graph`. Approved baseline: `ff4c964606a84443e2ef8cc8e8fe0d1817c05514`. The branch has additional uncommitted G6.1/G6.2 UI work. Preserve `frontend/editor/MonacoSurface.tsx`, which is separately modified.

## Pipeline and contracts

The existing Tree-sitter indexing pipeline parses supported Python, JavaScript, TypeScript and Go files in isolated parser workers. G3 architecture entities are stored in `FileEvidence.evidence["architecture_entities"]`, with stable entity and symbol IDs, role, framework, source range, classification basis, evidence, metadata and index generation. G4 stores source-backed relationships and unresolved request evidence alongside those facts. Publication is generation-bound and incremental. Failed-file evidence is excluded from a complete graph claim. Current compatibility versions are database 0006, parser 6, resolver 3 and worker protocol 2.

The Architecture graph API is `GET /api/projects/{project_id}/architecture`, with optional entity focus, depth, bounds and text query. The projection reuses published evidence and reports freshness, generation, totals, truncation and coverage. Architecture analysis is `GET /api/projects/{project_id}/architecture/impact`, requiring an entity ID and index generation. Modes are `impact` and `flow`, with bounded depth and node count. Freshness is checked around the query. Partial/stale indexes fail closed. Structural mapping and field membership remain distinct from calls. No unsupported backend-to-ORM relationship is inferred.

See `docs/G4_CROSS_LAYER_RELATIONSHIP_REPORT.md`, `docs/G5_ARCHITECTURE_VISUALIZATION_REPORT.md`, `docs/G6_IMPACT_AND_FLOW_REPORT.md`, `docs/PHASE_2_HANDOVER.md`, `docs/RETRIEVAL_CONTRACT.md` and `docs/PHASE_2_IMPACT_CONTRACT.md` for specific schemas and contracts.

## Frontend graph modes

`GraphCanvas.tsx` selects Files, Functions or Architecture while retaining shared React Flow controls. Files and Functions use existing graph APIs and identities. Architecture consumes G3/G4 evidence. The dedicated `SystemArchitectureDiagram.tsx` renders role containers from `systemOverview`. `systemArchitecture.ts` also provides module grouping, focused detail scoping, summaries and inspector data. `ArchitectureView.tsx` coordinates overview, module and detailed navigation, search, evidence inspector, source links, and G6 impact/flow panels. `GraphElements.tsx` contains shared relationship rendering. No relationship is created solely from visual adjacency.

G6 impact and flow are potential static dependency analyses, not runtime traces. Symbol aliases are grouped for display. Relationship identity and evidence are retained. Partial coverage is indicated. API requests use real entity IDs and pinned index generations.

## Index freshness and retrieval compatibility

Do not bypass parser/resolver version checks, file hash validation, transactional publication, generation checks, or retrieval/agent freshness gates. A stale, failed or partial project must not be presented as a complete impact result. G6 did not change CodeChunk or Embedding contracts. Coordinate changes to shared `backend/app/api/projects.py`, `backend/app/services/impact.py`, `frontend/lib/api.ts`, graph workspace dispatch, graph inspector and parser evidence ownership with the corresponding phase owner before merging.

## Merge considerations

Member 2 owns `feature/rag-agents`; Member 3 owns `feature/execution-devtools`; Member 4 owns `feature/knowledge-integration`. Likely overlap zones include `backend/app/api/projects.py`, indexing/freshness services, `frontend/lib/api.ts`, `GraphCanvas.tsx`, project graph workspace routing and shared UI shell. Retrieval and embedding contract files should receive priority review during integration. Do not resolve conflicts by replacing freshness checks with cached graph state. Preserve function identity and existing relationships while adding architecture presentation.

G7 recorded 1,542 backend passes, 3 skips and 4 failures, plus 445 frontend passes, successful TypeScript checking and successful production build. G7.1's unseen ZIP/GitHub import test passed three independent runs and a focused 21-test sequence; its single full-suite queued-at-zero-scanned timeout remains unexplained and is not attributed to production queue code. The two retrieval failures remain for Member 2. Windows process enumeration has a known environment limitation.

G7.2 verified disposable coastal, M9, tidal, partial-coast and library projects through Files, Functions and Architecture APIs. A previously unseen ZIP was imported through the isolated API and automatically reached fresh generation 1 (2 eligible files indexed in 88 ms). It retained its project identity, workspace, graph entities, evidence and generation across an isolated backend restart; isolated SQLite integrity passed and foreign key violations were zero. A real browser verified compact overview rendering and overview/module/detail drill-down. Screenshots and response measurements are in `docs/G7_FINAL_GRAPH_VERIFICATION_REPORT.md` and `docs/g6_1_screenshots/`.

NeuraWebCrafters, Aquaguard, Chatbot-X-Song-Recommender, Attendance Management and Wildsight were not accessible as isolated project copies for fresh G7.2 verification. The largest accessible project copy contained eight source files, so large-project performance remains unmeasured. Browser coverage for fullscreen/minimap, all project-switch paths and all named projects remains incomplete. Do not describe G7 as fully accepted until these conditions and the unresolved timeout are reviewed. See the final report for the precise limits and actual measurements.

## Suggested review sequence

1. Inspect `git status --short` and preserve the unrelated MonacoSurface modification.
2. Review G3/G4 evidence schemas and current freshness requirements before resolving shared backend changes.
3. Review `systemArchitecture.test.ts`, architecture graph tests, and the failing full-suite cases with each owner.
4. Continue from the remaining named-project/browser/performance checks and track the unresolved intermittent queue timeout without changing production queue code absent evidence.
5. Run full regression suites once the branches are integrated, not during this handover.
