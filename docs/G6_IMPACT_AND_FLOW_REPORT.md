# G6 impact analysis and architecture flow

Local G5/G5.1 checkpoint `5858511faf1087271fc912c9e29ec44e86619460` on feature/architecture-graph. G6 remains uncommitted. The available impact specification was PHASE_2_IMPACT_CONTRACT.md. IMPACT_CONTRACT.md was absent. No migration, index rebuild requirement, worker, retrieval or embedding changes. Revision 0006, parser 6, resolver 3 and protocol 2 remain unchanged.

## API

GET `/api/projects/{project_id}/architecture/impact` requires stable `entity_id` and positive `index_generation` from the architecture projection. Optional `mode` defaults to impact and accepts flow. `max_depth` defaults to 3 (1–8), `max_nodes` defaults to 100 (1–500 reached declarations excluding the root and outgoing context).

The function impact freshness check runs before reading and again before returning. A stale generation, dirty workspace or partial index returns 409. Unknown entities return 404 and invalid bounds return 422. The shared G5 reader uses parsed coverage, matching source hashes and published generation. Function impact remains separate.

The response includes generation, freshness, mode, requested entity_id, canonical target, entities keyed by stable ID, relationships, traversed_ids, incoming, outgoing, direct, indirect, paths, unresolved, cycle_edges, examined_sites, max_depth, max_nodes, truncated and limit_reasons. Edges keep original source_id, target_id, rule, line and source_path alongside canonical source, target and semantics. Compatible symbol roles count once. HTTP sites, routes, tables and fields retain distinct identities.

Impact walks incoming links in breadth-first order. Direct means one hop and indirect means two or more at minimum distance. One-hop outgoing evidence provides context only. Flow follows outgoing links. Lists describe the returned subgraph. Both modes display paths in stored direction. Each reached entity gets one deterministic shortest witness. The inspector hides redundant prefixes and keeps parallel and alternate edges in evidence. DFS identifies cycle closures in traversed links. The root never counts toward impact. Up to 2,000 relationship sites are examined, with at most 100 additional outgoing context sites within that budget. Limits are explicit. Unresolved requests terminate paths.

| Stored kind | Forward dependency | Reverse potential impact |
|---|---|---|
| makes_request | Owner to static request site | Site to owner |
| requests | Request to matched method and route | Route to matching clients |
| handled_by | Route to bound handler | Handler to route |
| calls | Caller to resolved callee | Callee to callers |
| uses_request_schema | Handler to input type | Type to consuming handlers |
| uses_response_schema | Handler to output type | Type to producing handlers |
| maps_to | Model to mapped table | Table to mapped models |
| has_field | Table to declared field | Field to declaring table |

Only calls represents a resolved call. These are potential static dependencies. The index cannot establish runtime execution. G4 supplies no general backend-to-model reference kind. No link was inferred from names or proximity.

## Browser and API verification

Isolated Chrome with Next on 18326 and the test API on 18325. Test ZIP uploads used the ASGI import endpoint and temporary storage. No developer imports, reindexing or server restarts. M9 used a disposable copy and tidal used a copy of the G5.1 upload ZIP.

| Project | Facts / edges | Expected | Observed |
|---|---:|---|---|
| coastal-readings | 21 / 9 | save depends on a method and one schema and has three upstream dependents | 13 cards, 8 connectors. One direct POST route, two indirect entities (POST request and useGauge). TideService.record plus Reading with both schema sites. No Tide or tides in impact. |
| m9-copy | 10 / 6 | process_payment has two direct callers and one indirect | checkout and refund direct, place_order indirect, adjust outgoing |
| tidal-copy | 20 / 10 | reserve has a route and upstream client | POST /harbor/berths route direct, request and useBerths.check indirect, BerthCount and remaining outgoing |
| library-cards, new Flask and TypeScript ZIP | 10 / 9 | Branch convergence counts once, recursion terminates | cards reached 6 via 7 edges, title counted once. loop_a reached loop_b with two links and a cycle warning. alone had no paths. |
| partial-coast | 8 / 2 | Incomplete coverage blocks analysis | One indexed file and one failed. Inspector required repair and reindex. API tests rejected partial analysis in both modes. |

Chrome showed useGauge → POST /coast/readings request → matching FastAPI route → save → TideService.record or Reading. At depth five, six reached entities and seven links included the unresolved GET /coast/latest site. It had no route. At depth one save showed one direct and zero indirect with a warning. Separate Tide → tides → tides.id exploration showed structural mapping and field membership. Evidence navigation opened Display.tsx from line 7.

[Impact highlighting](g6-screenshots/impact.png) · [Flow and evidence](g6-screenshots/flow.png) · [Opened source](g6-screenshots/source.png)

## Manual verification

Run from the repository root in two PowerShell terminals. Optional G6_COPIES points to a disposable directory containing M9 files under M9 and the tidal archive as tidal.zip. Omit for the three built-in ZIPs.

```powershell
Set-Location backend
$env:G6_PREVIEW="1"
.venv/Scripts/python.exe -B -m tests.preview_architecture
```

```powershell
$web=Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $web
Copy-Item -Path frontend/app,frontend/components,frontend/chat,frontend/editor,frontend/hooks,frontend/lib,frontend/services,frontend/project,frontend/package.json,frontend/tsconfig.json,frontend/tailwind.config.js,frontend/postcss.config.js,frontend/next-env.d.ts -Destination $web -Recurse
foreach ($n in 'public','node_modules') {
    New-Item -ItemType Junction -Path (Join-Path $web $n) -Target (Resolve-Path "frontend/$n")
}
Set-Location $web
$env:NEXT_PUBLIC_API_URL="http://127.0.0.1:18325"
$env:NEXT_TELEMETRY_DISABLED="1"
node node_modules/next/dist/bin/next dev -H 127.0.0.1 -p 18326
```

Open http://127.0.0.1:18326 and select coastal-readings → Dependency Graph → Architecture → Expand graph. Select save and Analyze Impact. Change depth from three to one and back. Choose an ordered path to isolate it, then All paths and Reset analysis. Select useGauge and Explore Flow at depth five. Open source from the request evidence. Try Tide separately and check partial-coast and library-cards. Stop previews with Ctrl+C.

For API inspection in a third terminal run

```powershell
$baseUrl='http://127.0.0.1:18325/api/projects'
$p=(Invoke-RestMethod $baseUrl) | Where-Object name -eq coastal-readings
$url="$baseUrl/$($p.id)/architecture"
$graph=Invoke-RestMethod $url
$save=$graph.nodes | Where-Object label -eq save
Invoke-RestMethod "$url/impact?entity_id=$($save.id)&index_generation=$($graph.meta.generation)&mode=impact" | ConvertTo-Json -Depth 12
```

## Targeted checks

Seven backend and seven frontend tests passed. TypeScript and git diff --check passed. No comprehensive suite was run.

```powershell
Set-Location backend
$base=Join-Path $env:TEMP ([guid]::NewGuid().ToString())
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_architecture_impact.py tests/test_impact_api.py::test_payments tests/test_impact_api.py::test_isolation_limits_and_external tests/test_architecture_graph.py::test_coast_projection --basetemp $base --tb=short --show-capture=no
Set-Location ../frontend
npm.cmd test -- lib/graph/analysis.test.ts lib/graph/architecture.test.ts
npm.cmd run typecheck
Set-Location ..
git diff --check
```

## Changed files and G7 considerations

- backend/app/api/projects.py, backend/app/services/architecture_graph.py, backend/app/services/architecture_impact.py
- backend/tests/test_architecture_impact.py, backend/tests/preview_architecture.py
- frontend/lib/api.ts, frontend/lib/graph/analysis.ts, frontend/lib/graph/analysis.test.ts
- frontend/components/graph/ArchitectureView.tsx, AnalysisPanel.tsx and graph.css
- This report and the three linked PNGs. The existing MonacoSurface.tsx edit remains untouched.

The canvas switches to declaration cards during analysis and dims unrelated cards. Above 80 loaded facts it limits context to analysis entities and matching symbols. Only fresh, generation-matched overlays are accepted. Traversal and returned results are bounded, but building adjacency still reads the full published project. G7 should measure large-project memory and latency, exercise concurrent publication and navigation between bounded views, and run the deferred regression suites. Future relationship kinds need explicit direction, semantics and evidence tests before traversal.
