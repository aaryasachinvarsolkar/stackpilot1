# G3 architecture extraction report

Work was performed on feature/architecture-graph at baseline c651f370da6cc3b7e8df985d7a30357b870ee7de. Database revision remains 0006.

## Publication and shared contract

The parser collects file-local facts from valid Tree-sitter trees. The isolated worker validates the new ParsedFile.architecture list. The indexer retains these facts in FileEvidence.evidence["architecture"] for incremental reuse. It materializes FileEvidence.evidence["architecture_entities"] inside the existing guarded publication transaction for every parsed file, including unchanged files. Failed files contribute no entities. Removal, rollback and manifest checks use the existing publication path.

Parser version 5 invalidates version 4 evidence through the existing freshness check. Reindex existing projects before consuming G3. No migration, new table, public endpoint, retrieval payload change, chunk change or relaxation of Member 2 freshness checks is required. The parser and worker must deploy together.

| Published key | Meaning |
| --- | --- |
| entity_id | SHA-256 over the G2 symbol ID, category, framework, sorted metadata and occurrence number among identical facts. Independent of line shifts and generation. Identical repeated sites are distinguishable only by order. |
| symbol_id | Existing unambiguous declaration ID or module ID for file-level facts, including HTTP calls and Express registrations. |
| category, framework | Fact type and framework label. Generic declarations and service naming evidence have a null framework. |
| source_path, start_line, end_line | Project-relative path and one-based inclusive evidence range. Schema usage ranges refer to the usage site. |
| evidence | Rule that produced the fact, such as jsx_return, decorator or declarative_mapping. |
| metadata | Selected method, path, prefix, router, handler, context, table and field values as applicable. No request bodies, headers, query strings or source snippets are copied into these fields. |
| generation | Project generation assigned at publication. |

## Supported evidence and examples

The new coastal readings ZIP fixture contains a React TSX module and a Python API. Its automatic index produced the following examples.

| Source | Extracted facts |
| --- | --- |
| Display.tsx | Frontend module, Display component, Gauge context provider and useGauge hook calling React useState |
| Display.tsx | fetch POST /coast/readings and Axios GET /coast/latest through an imported alias |
| services/tides.py | FastAPI router prefix /coast, POST /readings and handler save |
| services/tides.py | Reading Pydantic schema, typed request parameter and explicit response model |
| services/tides.py | Tide SQLAlchemy model, explicit tides table and id column |
| services/tides.py | Function save, class TideService and method record. The service label records the combined services directory and Service class suffix convention. |

Additional coverage includes Flask Blueprint method lists, Express Router registration and named handlers, static local router mounts, module aliases, SQLAlchemy Table and Column declarations, and existing unambiguous function, class and method symbols across supported languages. Prefix and path remain separate. No call-to-route links or other G4 edges were created.

## Verification

10 targeted tests passed with one warning. The run used the backend virtual environment and the existing disposable SQLite and workspace harness. No imported code was executed. No external provider, dependency installation or backend restart was needed.

- Seven tests in tests/test_architecture.py cover automatic ZIP import, incremental and partial publication, a disposable real-project copy, Flask, Express, aliases, registration, shadowing and dynamic cases. The fixture reached fresh generation 1, preserved IDs after a line shift at generation 2 and retained only Python entities after a syntax failure at partial generation 3.
- The real-project ZIP copied all 56 Python files under backend/app into the sandbox and reached fresh publication with routes, models and schemas. An earlier run exposed a native access violation on files.py. The extractor now uses source byte slices and indexed point coordinates. The failing file and complete source copy passed afterward.
- Three existing targeted cases passed, covering spawned worker shutdown, repeatable incremental indexing and rollback of a failed publication.
- git diff --check passed. No full regression or G2 verification suite was run.

Run from backend with the project virtual environment.

~~~text
python -m pytest -q tests/test_architecture.py tests/test_parser_worker.py::test_real_spawn_worker_parses_and_shuts_down_cleanly tests/test_indexer.py::test_repeatable_idempotent_indexing tests/test_partial_indexing.py::test_publication_exception_rolls_back_candidate_and_preserves_previous_generation
~~~

## Limits and G4 handoff

- Extraction is syntactic and local. Ambiguous bindings can suppress valid facts, including repeated names in independent scopes. No runtime evaluation, cross-file mount composition, imported schema resolution, wrapper expansion or dependency injection analysis is performed.
- React components require named capitalized functions returning JSX with a React import. Higher-order components, class components, implicit JSX runtimes without an import and hooks composed solely of other custom hooks are outside coverage.
- Request paths are restricted to simple literal slash paths. Computed paths, query strings, absolute URLs, custom HTTP clients and dynamic method options are unsupported. Nested routers, chained Express builders and indirect registrations are outside coverage.
- Schema roles cover direct local BaseModel types. Generic containers, string annotations, inferred tables, implicit ORM fields and dynamic mappings are unsupported. Service naming is convention evidence only and does not establish a runtime role.
- G4 should read published entities only after checking current project state, generation, parser version and parsed file coverage. Keep partial coverage explicit and strict retrieval fresh-only. Use symbol IDs for declaration lookup and treat local paths, handler names and schema usage as evidence requiring independent resolution. Do not infer connectivity from matching names alone.

## Modified files

- backend/app/code_parser/architecture.py
- backend/app/code_parser/models.py
- backend/app/code_parser/parser.py
- backend/app/code_parser/worker.py
- backend/app/services/index_state.py
- backend/app/services/indexer.py
- backend/tests/test_architecture.py
- docs/G3_ARCHITECTURE_EXTRACTION_REPORT.md

The pre-existing frontend/editor/MonacoSurface.tsx edit was preserved.
