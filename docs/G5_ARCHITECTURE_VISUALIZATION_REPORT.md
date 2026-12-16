# G5 Architecture flowchart verification

Branch `feature/architecture-graph`. The local G4 checkpoint is `d214db8`, created after verifying its persisted evidence on a disposable full-stack copy. G5 is uncommitted. Database revision 0006, parser 6 and resolver 3 are unchanged.

## Read-only API

The existing graph endpoint accepted only file and symbol levels. G5 adds `GET /api/projects/{project_id}/architecture`. The Files and Functions routes, indexer, G3/G4 storage, graph database schema, retrieval and embedding contracts are unchanged.

| Query parameter | Meaning |
| --- | --- |
| entity_id | Optional project-local G3 ID. Unknown IDs return 404. |
| depth | 1 to 4 hops in both directions, default 2. Returned edges retain their direction. |
| max_nodes | 1 to 500, default 500. Large overviews alternate source roots by file. |
| max_links | 1 to 1,000, default 1,000. Only links with both endpoints loaded are returned. |
| q | Optional case-insensitive substring of display name, category, source path or framework, up to 256 characters. |

The response contains nodes, links, meta and summary. Each node carries its stable id, label, path, type, line range, original G3 fact and G4 unresolved diagnostics. The fact includes symbol_id, classification_basis, framework, metadata, evidence and generation. Each directed link carries source, target, type and the persisted relationship with relationship_id, resolution evidence, source_path, line and generation.

Meta reports freshness, generation, coverage, total_nodes and total_links across the project, scoped_nodes and scoped_links before limits, returned_nodes and returned_links, loaded unresolved_count and truncated. Focus is distinct from truncation. The projection checks freshness before and after reading, restricts rows to matching project, generation, source digest and parsed coverage, and rejects stale or changing inventories with HTTP 409. Partial responses retain the existing G4 abstention from matching HTTP requests. No unresolved diagnostic creates a link.

## Visualization

Architecture uses the shared Dependency Graph toolbar, React Flow provider, layout engine, structural grouping utilities, directed edge renderer, controls and workspace source navigation. Category icons and text accompany cyan frontend, green API, orange functions and methods, purple modules, services, models and schemas, and pink tables and fields. The layout ranks connected entities from callers to dependencies and packs disconnected components separately. Group membership never creates an edge.

Compatible classifications share a card by symbol ID. Requests, routes, modules, tables and fields remain distinct. The inspector exposes classifications, framework, source ranges, rule evidence, convention labels, HTTP metadata, unresolved reasons, current generation, coverage and related entities. Parallel relationships share a connector with separate evidence entries. Internal group links remain available in the inspector.

Automatic grouping starts above 60 loaded cards. Directory and file groups expand down to class and member groups where evidence supports them. Search selects a loaded fact or opens a focused neighborhood from server search on bounded views. Category filtering, collapse, project overview, pan, zoom, fit, layout reset, dragging, minimap, incoming and outgoing highlighting and expanded workspace mode are supported.

## Browser evidence

Actual headless Chrome screenshots from the isolated Next.js and FastAPI preview follow. The browser used fallback fonts when the remote font service was inaccessible.

| View | Screenshot |
| --- | --- |
| Architecture overview | [Overview](g5-screenshots/overview.png) |
| Focused graph around save | [Focused graph](g5-screenshots/focused.png) |
| Function inspector | [Inspector](g5-screenshots/inspector.png) |
| Both schema relationships | [Edge inspector](g5-screenshots/schema-edge.png) |
| Unmatched GET | [Unresolved request](g5-screenshots/unresolved.png) |
| Larger project, partial coverage | [Grouped overview](g5-screenshots/grouped-partial.png) |

Chrome checks switched among all three modes, filtered to one route, searched for /coast/latest, collapsed into two file groups, expanded and collapsed members, opened entity and edge inspectors, focused save and returned to the overview. Open source navigated to Display.tsx in Monaco at the GET call. Zoom changed from 80% to 96%. Pointer dragging moved the hook card center from approximately (200,331) to (244,350). Panning and minimap dragging changed the viewport transform independently. Expanded mode and exit, fit and reset were exercised.

## Results

| Isolated source | Observed result |
| --- | --- |
| Preflight G4 full-stack copy | 1,037 facts and 598 relationships including 441 calls, 90 fields, 38 handlers, 11 ORM mappings and 18 schema roles. Partial TSX coverage. |
| Existing coast ZIP | Fresh generation 1. 21 facts, 13 cards, 9 directed relationships, 8 connectors and 1 unresolved GET. |
| Unseen weather ZIP | Fresh. TypeScript, Flask and Go. 5 facts and 3 relationships. The Go Scale declaration remains disconnected. |
| Larger real full-stack copy after G5 | 112 files, 108 indexed and 4 TSX syntax failures. 1,058 facts and 608 relationships. The bounded view loaded 500 facts and 206 relationships in 10 directory cards. Server search found a path outside the loaded slice and opened a 7-fact, 8-relationship focus. |

The full-stack copies use Stackpilot application sources at two different checkpoints. The later copy excluded failed evidence from CodeReviewModal.tsx, CreateProjectDialog.tsx, ProjectCreateModal.tsx and SettingsModal.tsx. Counts can change as the source tree evolves.

The coast hook makes two requests. POST /coast/readings resolves to the FastAPI route and its save handler. GET /coast/latest has no_matching_route. The save function calls TideService.record and references Reading through separate request and response rules. Tide maps to tides, which has the id field. No backend-to-ORM connection appeared. The two-hop focus on save displayed 5 facts and 5 relationships.

Targeted results were 6 backend tests passed, 32 frontend tests passed, TypeScript passed and git diff --check passed. Vitest reported a Vite CJS deprecation warning. No comprehensive regression suite ran.

## Reproduce on Windows PowerShell

Start each block at the repository root. The preview uses disposable test storage, mocked AI settings and disabled project execution. Leave existing developer servers alone. The three preview ZIPs are generated from fixture strings and source copies.

Terminal 1 starts the isolated API.

~~~powershell
Set-Location backend
.\.venv\Scripts\python.exe -m tests.preview_architecture
~~~

Terminal 2 copies the frontend to a unique temporary directory so its Next.js cache is isolated. It reuses installed dependencies and public assets.

~~~powershell
$web = Join-Path $env:TEMP ("stackpilot-g5-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $web
Copy-Item -Path frontend/app,frontend/components,frontend/chat,frontend/editor,frontend/hooks,frontend/lib,frontend/services,frontend/project,frontend/package.json,frontend/tsconfig.json,frontend/tailwind.config.js,frontend/postcss.config.js,frontend/next-env.d.ts -Destination $web -Recurse
foreach ($n in @("node_modules","public")) {
    New-Item -ItemType Junction -Path (Join-Path $web $n) -Target (Resolve-Path "frontend/$n")
}
Set-Location $web
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:18325"
$env:NEXT_TELEMETRY_DISABLED = "1"
node node_modules/next/dist/bin/next dev -H 127.0.0.1 -p 18326
~~~

Open http://127.0.0.1:18326 in Chrome. Select coastal-readings, Dependency Graph, Architecture and Expand graph. Click save, Focus graph, then Project overview. Click the request + response connector to inspect both rules. Inspect the GET card and use Open source. Try weather-station and source-atlas for disconnected and partial states. Stop the two preview commands with Ctrl+C after verification.

Terminal 3 inspects persisted results after the initial import finishes.

~~~powershell
$base = "http://127.0.0.1:18325/api/projects"
$project = (Invoke-RestMethod $base) | Where-Object name -eq "coastal-readings"
$url = "$base/$($project.id)/architecture"
$view = Invoke-RestMethod $url
$view.meta
$view.nodes | Format-Table label,type,path,start_line
$view.links | ForEach-Object { $_.relationship } | Format-Table kind,evidence,source_path,line
$view.nodes | ForEach-Object { $_.unresolved }
$save = $view.nodes | Where-Object label -eq "save"
Invoke-RestMethod "${url}?entity_id=$($save.id)&depth=2" | ConvertTo-Json -Depth 10
~~~

Targeted test commands

~~~powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_architecture_graph.py tests/test_architecture_resolution.py --tb=short --show-capture=no
Set-Location ../frontend
npm.cmd run typecheck
npm.cmd test -- lib/graph/architecture.test.ts lib/graph/layout.test.ts lib/graph/structure.test.ts lib/graph/focus.test.ts
Set-Location ..
git diff --check
~~~

## Files and G6 handoff

- backend/app/api/projects.py and backend/app/services/architecture_graph.py
- backend/tests/test_architecture_graph.py and backend/tests/preview_architecture.py
- frontend/components/RealProjectGraph.tsx, frontend/components/graph/GraphCanvas.tsx, ArchitectureView.tsx and graph.css
- frontend/lib/api.ts, frontend/lib/graph/architecture.ts and architecture.test.ts
- docs/G5_ARCHITECTURE_VISUALIZATION_REPORT.md and docs/g5-screenshots/*.png

G6 should use the persisted entity and relationship IDs with project and generation, rather than group or card IDs. Respect partial, unresolved, convention and truncation indicators. The API bounds the response but scans published architecture facts to compute totals and neighborhoods. Search lists up to 50 matches at a time. Node positions are session-local. Unknown frameworks receive only supported declarations. No runtime inference, cross-project joins or G6 changes were introduced.
