# G4 cross-layer relationship resolution

Local G3 checkpoint 6b20b1af23f847f216bab3f041e7d09626837690 on feature/architecture-graph. G4 remains uncommitted.

## Contract and publication

Revision 0006 remains sufficient. Parser 6 captures request coordinates and direct local constructor-method evidence in the existing worker. Resolver 3 rebuilds outgoing relationships for every parsed file in the guarded graph transaction, including unchanged callers. Older indexes require reindexing through the existing freshness mechanism. No original project was reindexed.

Each FileEvidence.evidence object contains the following lists.

- architecture_entities retains the G3 identity algorithm and adds display_name from qualified symbols or metadata and classification_basis of structural or convention. Service labels are convention-based and never prove a call.
- architecture_relationships stores relationship_id, source_id, kind, target_id, generation, source_path, line and evidence. Endpoints are project-local G3 entity IDs. SHA-256 of source ID, kind and target ID gives one identity per directed relationship. Repeated calls retain the first supporting site. Hook and component roles take precedence over generic function roles for calls.
- architecture_unresolved stores source_id, kind, reason and generation for unsupported or nonunique joins. Existing G2 unresolved diagnostics remain independent.

Only read records for the current published project generation. Partial publication omits failed files and suppresses HTTP matching across the inventory because missing files might contain competing routes. Existing strict consumers still require fresh status. No graph API, retrieval, chunk, embedding or agent contract changed.

## Actual coast fixture publication

| Source | Kind | Target |
| --- | --- | --- |
| hook useGauge | makes_request | HTTP POST /coast/readings |
| hook useGauge | makes_request | HTTP GET /coast/latest |
| HTTP POST /coast/readings | requests | FastAPI POST /coast/readings |
| FastAPI POST /coast/readings | handled_by | function save |
| function save | calls | method TideService.record |
| function save | uses_request_schema | schema Reading |
| function save | uses_response_schema | schema Reading |
| model Tide | maps_to | table tides |
| table tides | has_field | field tides.id |

GET /coast/latest produced no_matching_route. No evidence links the record method to Tide. The data mapping remains separate.

## Limits

HTTP joins require a unique exact method and literal prefix plus path. There is no runtime URL expansion, proxy inference or parameter substitution. Named local Express handlers are supported. Inline handlers without declaration IDs remain unresolved. Calls follow G2 symbol edges plus direct zero-argument construction of plain local Python classes with unambiguous method declarations. Custom dispatch, inheritance, indirect instances and dynamic constructors are outside that additional rule. Schema roles require G3 local schema evidence. The resolver performs no runtime analysis.

## Verification

11 targeted tests passed with one warning. Isolated imports verified the persisted triples above, duplicate routes, method mismatch, shadowing, Flask and Express, repeated cross-file calls, multiple explicit tables, stable IDs after line shifts, partial publication and recovery. Compatibility checks covered worker isolation, unchanged callers, embeddings, retrieval freshness, rollback and project generalization. The existing generalization test now expects the current versions. No full regression suite ran.

PowerShell from the repository root

~~~powershell
Set-Location backend
$base = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
.venv/Scripts/python.exe -m pytest -q tests/test_architecture_resolution.py tests/test_index_freshness.py::test_incremental_evidence_and_embeddings tests/test_indexed_retrieval.py::test_external_edit_during_ranking tests/test_partial_indexing.py::test_publication_exception_rolls_back_candidate_and_preserves_previous_generation tests/test_partial_indexing.py::test_partial_index_publishes_verified_coverage_and_transitions_to_fresh tests/test_parser_worker.py::test_real_spawn_worker_parses_and_shuts_down_cleanly tests/test_resolution.py::test_unchanged_callers_rebind_and_projects_are_isolated tests/test_g24_unseen_project_generalization.py --tb=short --show-capture=stdout --disable-warnings --basetemp $base -s
~~~

## Files

- backend/app/code_parser/architecture.py, evidence.py, languages/python.py, models.py, parser.py and worker.py
- backend/app/services/architecture_resolution.py, index_state.py and indexer.py
- backend/tests/test_architecture_resolution.py and test_g24_unseen_project_generalization.py
- docs/G4_CROSS_LAYER_RELATIONSHIP_REPORT.md
