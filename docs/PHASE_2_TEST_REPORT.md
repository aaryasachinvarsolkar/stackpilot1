# Phase 2 test report · 14 December 2026

Windows, M9 checkpoint 178b669. The first results table describes the original M9 run. See the final sections for subsequent verification. The [Phase 1 baseline](PHASE_1_BASELINE.md) and [audit](PHASE_1_AUDIT.md) describe the earlier repository. The [handover](PHASE_2_HANDOVER.md) covers startup, recovery and next-phase interfaces.

## Results

| Check | Phase 1 | Final M9 |
| --- | --- | --- |
| Backend | 1,342 passed, 3 skipped, 7 warnings in 79.05 s | 1,479 collected, 1,457 passed, 0 failed, 3 skipped, 19 deselected, 7 warnings in 46.81 s |
| Frontend | 393 passed | 396 passed in 10 files, 0 failed, no skips, 0.901 s in Vitest |
| TypeScript | Passed | Exit 0 |
| Next.js production build | Passed | Exit 0, four static pages generated |

The backend selection differs from the historical run. The additional 115 passes are a count difference, not a matching-test performance comparison. No existing or introduced failures remained among executed tests. The original baseline did not identify its three skipped tests. Frontend checks included the user's pre-existing MonacoSurface.tsx modification. No build time for the individual typecheck or production build was recorded.

## Reproduce the safe backend run

Run this PowerShell block from the repository root with the existing backend virtual environment. The guard deliberately requires another override review if the expected exclusions change.

```powershell
Set-Location backend
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
$omit = @(Select-String -Path tests/test_run.py -Pattern '^async def (test_\w+)\(.*\ballowed\b' | ForEach-Object { '--deselect=tests/test_run.py::' + $_.Matches[0].Groups[1].Value })
$omit += '--deselect=tests/test_security_regressions.py::test_f6_generated_fastapi_starter_actually_runs'
if ($omit.Count -ne 19) { throw 'Recheck test safety overrides' }
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -rs --tb=short @omit
```

For the integrated fixture alone, from backend with those environment flags run `.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -rs tests/test_phase2_lifecycle.py --tb=short --show-capture=no`. It passed in 1.38 s. The first draft assumed a disk search must rank the changed file first. BM25 ranked its caller first. The final test checks that every result is disk-origin and verifies the exact changed path, bytes hash and body. The initial broad run had 1,454 passes. The final run includes three additional graph safety cases.

### Exclusions and diagnostics

- Pytest skipped test_editor_workflow.py:203, test_preview.py:137 and test_retrieval.py:904. This account could not create the required symlinks.
- The 18 tests below in test_run.py use the allowed fixture, which explicitly enables project execution. Some exercise refusal paths, others launch synthetic servers or installers. The restricted run excludes every opt-in, including refusal paths.
- The nineteenth deselection, test_security_regressions.py::test_f6_generated_fastapi_starter_actually_runs, calls a Python subprocess in a generated workspace.
- The included orphan cleanup tests launch isolated sleeping Python processes, not project files. Junction fixtures can invoke the Windows junction utility. Provider and Git import request tests use local doubles. No live model request, project launch or project dependency install was authorized.
- Four SQLAlchemy warnings concern unsupported reflection of ux_projects_name_lower in migration tests. The inactive websocket test emits Starlette TestClient/httpx and AnyIO portal deprecations. The ZIP rejection test emits the HTTP 422 constant deprecation. Historical tests were retained.

```text
test_a_project_with_no_way_to_start_says_how_to_add_one
test_a_broken_stackpilot_json_is_reported_not_run
test_the_project_starts_and_the_page_can_reach_it_through_the_forwarder
test_the_project_never_sees_stackpilots_own_secrets
test_the_page_is_re_pointed_at_the_forwarder_only_while_running_and_the_file_is_untouched
test_stopping_ends_the_process_and_the_forwarder_stops_answering
test_stop_all_ends_every_process
test_a_project_that_crashes_on_start_is_reported_with_its_output
test_the_install_step_runs_once_and_is_skipped_until_the_files_change
test_a_failing_install_stops_before_anything_starts
test_restart_starts_the_project_again_on_a_fresh_process
test_only_a_few_projects_can_run_at_once
test_starting_twice_does_not_start_a_second_copy
test_a_websocket_from_the_page_is_relayed_to_the_project
test_a_missing_program_is_reported_up_front_and_refuses_to_start
test_a_project_that_insists_on_a_port_someone_else_is_using_says_so
test_a_project_with_a_fixed_port_is_started_on_exactly_that_port
test_a_started_project_leaves_a_record_that_is_removed_when_it_stops
```

### Frontend

From the repository root, run each command in order and stop on any nonzero exit.

```powershell
Set-Location frontend
$env:NEXT_TELEMETRY_DISABLED='1'
npm.cmd test
npm.cmd run typecheck -- --incremental false
npm.cmd run build
```

The initial run had 394 passes. Two new request tests exercise explicit indexing followed by graph refetch and a busy-index error. Assertions for the former hardcoded graph and chat claims now check the actual inventory, coverage, freshness and fallback wording. The Vite CJS API deprecation remains. Simulated fetch failure and HTTP 500 tests intentionally write stderr. The prebuild copies Monaco from existing node_modules. No font download failure or dependency installation occurred.

## Integration evidence

- tests/conftest.py redirects database, workspaces and runtime to a temporary directory before app import and fingerprints originals. The full run includes project registration, ZIP and mocked Git import, editor and conflicts, parser, graph, migration, project integrity, retrieval, grounding, consent, changes and isolation suites.
- test_phase2_lifecycle.py uploads two inert identical archives via the real API. Python, TS, JS and Go evidence hashes and chunk IDs join to the persisted node inventory. The two projects have distinct stable IDs. Files, full symbols, a local neighborhood, direct checkout and indirect submit_order are checked against the database.
- The natural-language question retrieves the complete calculate_charge function. The test verifies the original file hash, E1 and chat citation. A fake model receives the selected body and verified caller metadata. Review produces a diff. An empty approval returns 400 and leaves the file untouched.
- Explicit approval replaces a helper call and shifts the definition by one line. Both apply and revert invalidate freshness. File links disappear, symbol and impact requests return 409, previous citations become stale and disk retrieval reflects current bytes. Generation 2 has the same symbol ID, a new chunk UUID and no obsolete helper edge. Generation 3 restores original bytes, evidence keys, paths and verified retrieval. The second project's graph and freshness remain intact.
- M8 fixtures also cover recursion, cycles, shortest paths, inheritance, import filtering, 2,001 sites, stale generation rejection, oversize targets, redaction and fabricated model evidence. M7 tests exercise whole-file multiline redaction and altered, foreign and nonfinite ranker results.

## Migration rehearsal and smoke tests

The configured SQLite file was backend/stackpilot.db at 0004. From backend, `.\.venv\Scripts\python.exe -B -m alembic heads` reported only 0005. The root stackpilot.db is an unrelated empty file.

The rehearsal used scripts.backup.create with Sources(env_files=()) outside the repository, verify(strict_live=True), and restore to new DB and workspace paths. This exercised SQLite online backup and avoided copying environment files. app.database.migrations.upgrade_to_head was given the explicit restored async SQLite URL. Integrity and foreign key checks passed before and after. All original rows were compared by value before any project path was changed. There were 6 projects, 4 conversations, 58 messages and zero project_files, code_chunks and embeddings. test_symbol_schema.py independently seeds a real chunk and embedding and checks 0004 → 0005 → 0004 → head with preserved values.

Inspection confirmed project_index_state, file_evidence, symbol_nodes and symbol_edges, project/file and directional indexes, unique edge sites, composite project ownership and cascading foreign keys. A second restore into recovered.db matched all original 0004 rows. Recovery over the live file was not attempted. PostgreSQL was not tested.

Only restored project root paths were remapped into the private copied workspace. Uvicorn ran on 127.0.0.1:8000 with isolated DATABASE_URL, WORKSPACES_ROOT and RUNTIME_ROOT, mock provider and both safety flags false. Next production ran via node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3000. Both health routes succeeded, readiness reported connected, OpenAPI returned 26 paths and the frontend returned 200. The six-project list, project detail and tree loaded. One existing copied workspace freshly indexed 61 files. The graph reported 69 inventory nodes and 60 links, 219 symbols and 133 symbol links. Local graph, impact and complete indexed service retrieval passed. Repeat indexing reused the existing files. Model integration was exercised separately via the fake ASGI chat and analysis test.

Headless Chrome via local DevTools opened an additional inert M9Visual ZIP project. The first browser attempt blocked loopback name resolution. Exempting 127.0.0.1 fixed the harness. Visual screenshot review confirmed cart.py and fees.py with one link, fresh generation and provider disabled. Automation also verified graph reindex, opening fees.py in Monaco and offline selection of calculate_tax in Impact Analysis. No preview or run requests were permitted. Temporary browser, Next and Uvicorn processes were stopped. Browser testing did not exercise a live provider or interactive approvals.

An additional CLI rehearsal used scripts/backup.py restore with a new cli.db target. With DATABASE_URL explicitly pinned to that file and verified against application settings, `python -B -m alembic current`, `python -B -m alembic upgrade head` and `python -B -m alembic current` showed 0004 → 0005 (head). The runbook's value, integrity and empty-derived-table assertions passed on this copy. Both temporary loopback ports refused connections after shutdown. Rehearsal data is private and remains outside the repository under the user's temporary directory. It must be excluded from any handover.

## Audit disposition

| Severity | Finding and disposition |
| --- | --- |
| Critical | No confirmed critical defect remained in the inspected and tested Phase 2 paths. The live database still requires separate migration approval. |
| Major, fixed | Graph UI had no indexing action and still advertised regex links. Added the planned explicit POST, status-aware refetch, inventory and error handling. Removed the copilot's unconditional unindexed claim. |
| Major, fixed | Generation alone could miss external edits during graph projection. Revalidate the live manifest before returning links. Tests edit the file during projection in both modes. |
| Major, fixed | File inventory could accumulate an unrestricted list independently of the index scan. Bound permitted paths, merge indexed paths, expose inventory_truncated and test the bound. |
| Minor, fixed | API, schema, testing and overview pages described pre-index behavior and future capabilities as current. Updated the current contracts and upgrade warnings. |
| Minor, remaining | API info provides a conservative legacy capability list. Display roles are filename hints. The selector and graph can omit symbols under caps. Directory enumeration and whole-project evidence and candidate processing can be expensive on dense projects. |
| Deferred | Unsupported dynamic bindings, advanced module inference, semantic indexing, agent execution, authentication, distributed coordination, PostgreSQL validation and advanced graph controls are outside this verification. |

Neither the sample UI nor a mock response supplies real graph edges. The project's semantic and agent scaffolding is disconnected from the active lexical workflow by design. The sync retrieval API and project-aware path share scanning and scoring. Selection differs because indexed results need stronger identity, overlap and freshness checks. The chat and changes routes preserve consent, citations and explicit approvals. The graph and impact services share stored evidence but answer different traversal questions. No schema change was needed.

## Protected originals during the M9 rehearsal

These hashes matched before and after rehearsal, prior to live migration.

| Path | Hash |
| --- | --- |
| stackpilot.db | SHA-256 E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855 |
| backend/stackpilot.db | SHA-256 0EA68E0F566EF9CD42E715A5481D784F650F6A00B0C272297C367698CB47F62F |
| frontend/editor/MonacoSurface.tsx | Git blob 9c17abce47372fa8213b50672e696c793382898d |

## Approved local migration and live verification

The verified backup preceded the live SQLite upgrade from 0004 to 0005. Integrity, foreign keys, existing rows and new schema definitions passed verification. All six original projects returned records, trees and readable files. Three reported unindexed and three needs_reindex. None was reindexed. The backup was verified again after the demo.

The inert M9-Payments ZIP produced 7 file evidence rows, 17 symbols, 9 edges and 10 code chunks. The call-filtered impact API reported checkout and refund directly, place_order indirectly and adjust separately downstream. Indexed retrieval returned the complete process_payment definition at payments.py lines 4-5 with a verified citation. An edit made the index dirty, graph and impact returned 409, and disk retrieval found the new body. Browser reindexing advanced to generation 2 with stable IDs and removed the obsolete call. Restoring the original bytes and reindexing produced fresh generation 3.

Headless Chrome exercised the dashboard, file graph, inspector, editor, reindex control, target selector, chat surface and empty modification preview. The favicon returned 404. Mock mode correctly blocked live model analysis with 503. An isolated fake verified targeted analysis. Live provider responses and populated approval controls remain unverified.

## Final cleanup checks

Standalone imports of dependency_context, impact and graph reproduced a cycle through eager API route registration. Loading the package router on access preserves the public export and lets services import schemas independently. The dashboard now describes indexed analysis and provider consent.

With project execution and provider transmission disabled and LLM_PROVIDER=mock, the following focused selection passed 50 tests. Run from backend.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_service_imports.py tests/test_impact.py tests/test_impact_api.py tests/test_symbol_graph_api.py tests/test_indexed_retrieval.py tests/test_phase2_lifecycle.py
```

The release frontend was checked separately from the running build, using the tracked Monaco source and existing dependencies. With backend/app/api/files.py available for the language mapping test, `npm.cmd test` passed 397 tests across 10 files. `npm.cmd run typecheck -- --incremental false` and `npm.cmd run build` passed. The build generated four static pages. The browser session above preceded this wording change.
