# G2.3 Function Extraction and Dependency Resolution

**Checkpoint:** G2.3, local working changes on `main` (not committed). The user-managed backend and frontend were not stopped or restarted; no original developer project was indexed or modified. No schema migration was added.

## Baseline and contracts

The indexer dispatches each eligible file to the existing isolated Tree-sitter worker. Only validated JSON extraction evidence returns to the coordinator; workspace discovery, hashes, stable symbol IDs, resolution, SQLite transactions, generation publication, and coverage remain coordinator-owned. `FileEvidence` stores the extraction contract and `SymbolEdge.provenance` stores relationship kind, source site, language, rule, import line, and resolver version. Migration 0006 coverage semantics remain unchanged. The Files/Functions graph API, strict retrieval/citation eligibility, strict impact eligibility, and agent safety gates are unchanged.

The baseline had parser/resolver versions 1/1. Extraction evidence now has schema version 3, parser version 4, and resolver version 2. Existing indexed records therefore need ordinary reindexing before the new rules are visible; **the developer database is intentionally not reindexed**. This is data invalidation through the existing version contract, not a database migration.

## Confirmed gaps and corrections

- JavaScript/TypeScript already extracted named declarations, variable-bound arrows/function expressions, async declarations, classes/methods, local exports, and ESM imports. Existing duplicate-name abstention, static `this.method` checks, and Python lexical-shadow checks were retained.
- Static CommonJS `require("./literal")` bindings were not extracted. Added literal-only default/namespace and object-destructured bindings, static `module.exports = { ... }`, `module.exports = identifier`, and `exports.name = identifier` export evidence. Resolver targets must still be uniquely resolved in the local workspace. Computed require paths remain unresolved. Shadowed `require` bindings are excluded after full lexical binding collection, including declarations later in source. `require()` is not recorded as a call edge.
- Named ESM `export { name as alias } from "./module"` was previously dropped. It is now preserved as import/re-export evidence; the resolver emits an import relationship and follows a unique named re-export to its verified target. Re-export cycles abstain as ambiguous. `export *` records the module dependency, but does not guess named exports from it.
- Python methods decorated with additional decorators alongside `@classmethod` were not recognized as class-bound receivers. Classmethod recognition now checks the decorator set. Instance methods with unrelated decorators retain receiver evidence; static methods do not acquire implicit receiver typing.
- No evidence justified broad name matching. External, built-in, framework, dynamic and unresolved names remain abstentions rather than graph edges. No architecture or runtime relationships are inferred.

## Relationship and evidence behavior

CommonJS bindings and re-export state are serialized through the existing worker contract; native AST objects remain inside the worker. Import relationships stay `imports`; call sites stay `calls`; inheritance remains `inherits`. The edge provenance records the actual source line/column and deterministic resolution rule. Stable IDs are unchanged because declaration identity inputs did not change. Parser/schema/resolver versions invalidate unchanged evidence when relevant extraction semantics change. The existing transactional indexer removes stale evidence, re-resolves callers, and publishes graph plus coverage atomically. Failed files remain excluded, and partial/fresh semantics are unchanged.

The worker response validator now requires explicit `is_reexport` and `is_commonjs` booleans in serialized import evidence. No process isolation, retries, timeout, crash handling, or parser cleanup behavior was weakened.

## Isolated ground-truth checks

Focused inert fixtures cover CommonJS named/destructured and namespace imports, named exports, dynamic require abstention, ESM named re-export chains, Python aliases/calls/inheritance/shadowing, duplicate names, recursion/cycles, and existing Go package/receiver behavior. The CommonJS fixture has three manually specified call relationships; all three were present and no other call relationship was emitted (**fixture subset precision 3/3 and recall 3/3, 100% each**). The named re-export fixture resolved its one expected caller to the implementation symbol and emitted the barrel import evidence. These are fixture metrics, not general accuracy claims.

Focused command (safety environment set to mock provider, project execution false, provider sharing false):

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g23-focused2" backend\tests\test_resolution.py backend\tests\test_call_extraction.py backend\tests\test_parser_worker.py backend\tests\test_index_freshness.py backend\tests\test_partial_indexing.py backend\tests\test_symbol_graph_api.py backend\tests\test_impact_api.py
```

Result before the final re-export additions: **116 passed**. The narrower post-re-export run had **44 passed, 2 failed** because the expected call column was 39 rather than the actual source column 44 and the established extraction test did not yet expect the newly recorded re-export binding. Both assertions were corrected; final suite results are recorded below.

## Read-only baseline diagnostics

The live API (old user-managed process, parser/resolver 1/1) was queried read-only; no indexing POST was issued. Graph API totals and unresolved reason counts:

| Project | Status/gen | Symbols | Grouped relationships | Unresolved | Existing resolver reasons |
|---|---:|---:|---:|---:|---|
| Aquaguard | partial/1 | 234 | 232 | 2,440 | external 1,328; shadowed 757; dynamic 239; unsupported 110; invalid_scope 6 |
| NeuraWebCrafters-GenAI | fresh/1 | 219 | 133 | 1,391 | external 684; shadowed 519; unsupported 123; dynamic 64; missing_module 1 |
| Chatbot-X-Song-Recommender | fresh/1 | 17 | 0 | 44 | external 24; shadowed 15; dynamic 5 |
| Wildsight | partial/1 | 201 | 69 | 2,186 | external 1,254; shadowed 586; unsupported 160; dynamic 129; ambiguous 55; missing_module 2 |
| M9-Payments | fresh/3 | 17 | 9 | 0 | none |

The existing diagnostics do not retain enough information to subdivide `external` into built-ins, framework APIs, standard library, and third-party libraries. `shadowed` is conservative abstention, not a resolver defect by itself. The chatbot result is consistent with its two eligible indexed files containing external/dynamic call sites; no internal edges were fabricated. Aquaguard's one invalid JavaScript file remains failed and absent from current evidence.

## Isolated real-project comparisons

Source files were read through the authorized local StackPilot file APIs into disposable copies under `%TEMP%`; source code was not sent to a provider or executed. Each copy was indexed by the existing pipeline in a separate SQLite database at migration head 0006. Only index-eligible source files were copied, so the table's file totals are eligible-source counts, not whole-workspace inventories. Unsupported/non-source workspace entries were not copied.

| Project copy | Eligible source files copied / parsed | Failed | Symbols (baseline → isolated) | Grouped relationships (baseline → isolated) | Relationship-site rows | Unresolved (baseline → isolated) | Isolated duration | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Aquaguard | 68 / 67 | 1 | 234 → 234 | 232 → 232 | 260 | 2,440 → 2,440 | 3.43 s | partial; invalid file excluded |
| NeuraWebCrafters-GenAI | 61 / 61 | 0 | 219 → 219 | 133 → 133 | 153 | 1,391 → 1,391 | 0.97 s | fresh |
| Chatbot-X-Song-Recommender | 2 / 2 | 0 | 17 → 17 | 0 → 0 | 0 | 44 → 44 | 0.08 s | fresh; disconnected symbols retained |
| Wildsight | 38 / 37 | 1 | 201 → 201 | 69 → 69 | 92 | 2,186 → 2,186 | 1.92 s | partial; source diagnostic retained |
| M9-Payments | 7 / 7 | 0 | 17 → 17 | 9 → 9 | 9 | 0 → 0 | 0.13 s | fresh |

Grouped API links and underlying site rows are different units (for example, Neura has 133 grouped links backed by 153 relationship-site rows). The five projects had unchanged symbol and grouped-relationship counts. Neura's complete normalized relationship-site set matched exactly (153/153). Aquaguard and Wildsight API edges explicitly truncate site evidence at five (`sites_truncated=true`); the isolated row totals include sites omitted from the baseline API response, not extra graph links. For example, `get_species_impact` calls nested `by_status` at `species_service.py:341:38` (six source sites total, five returned), and `RiskEstimator.estimate_risk` calls nested `get_val` at `intelligence.py:64:14` and `:65:14` (seven total, five returned). Their grouped links exist in both. This source-backed comparison guards against regressions but is not a claim that every edge was manually inspected. Representative Neura evidence includes `extract_backend_entities` calling `_should_skip` at `backend/agents/backend_extractor.py:152:12` and importing `EdgeEntity` from `backend/agents/schemas.py:3:22`.

All **176** saved source files were SHA-256 verified against their file API responses before indexing. The copy/index runner used `DATABASE_URL=sqlite+aiosqlite:///.../isolated.db`, a temporary `WORKSPACES_ROOT`, `LLM_PROVIDER=mock`, `ALLOW_RUNNING_PROJECT_CODE=false`, and `ALLOW_SENDING_CODE_TO_PROVIDER=false`. It invoked `ensure_database_ready()` and `index_project_workspace()`; the developer DB was not altered. The first measurement runner returned nonzero after the results because the temporary harness mistakenly awaited synchronous `close_parser_worker()`. After correcting that harness call, all five copies indexed and the runner exited 0 with normal worker cleanup. This was a verification harness correction, not an application defect.

## Test status and remaining verification

The complete backend test suite was run with:

```powershell
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g23-regression" backend\tests
```

Safety variables were the same mock/no-execution/no-provider settings. The complete backend suite on the final implementation reported **1,518 passed, 3 failed, 3 skipped, 7 warnings** in 277 seconds. The three failures are the existing two retrieval architecture guards documented in G2.2 and the Windows process-enumeration test unavailable under this account. There were no G2.3 test failures. The focused resolution, extraction, worker, freshness, partial indexing, graph and impact suite passed **119 tests**. No frontend or public API response schema changed; prior frontend suite (418 tests), TypeScript and isolated production build remain applicable and were not repeated. Final `git diff --check` passed.

## Limitations and handover

- G2.3 does not classify components/routes/services/models; those are G3/G4 scope.
- Computed imports, CommonJS re-export chains, `export *` named target resolution, dynamic dispatch, ambiguous names, external APIs, inferred runtime types, and framework reflection remain unresolved. Named ESM re-export chains and direct CommonJS exports are supported.
- The unresolved evidence schema currently categorizes broad reasons but does not preserve every unresolved identifier text; separating third-party, built-in, and framework symbols would need a versioned evidence contract and privacy review.
- The current run does not reindex original projects. Their parser/resolver 1/1 indexes will report `needs_reindex` only after code with versions 4/2 is deployed; no live deployment or original index refresh was authorized.
- Member 2 should treat partial generations as graph-only verified evidence under the existing gates. Semantic retrieval, citations, impact and agents must continue requiring `fresh`; embedding/version keys must account for parser/evidence version if symbol chunks are regenerated. No provider or agent contract was relaxed.
- Developer database remains at revision 0006; no migration, source edits, service restart, commit, or push was performed. `frontend/editor/MonacoSurface.tsx` remains untouched.

## Final implementation checkpoint state

At implementation verification time, `git diff --check` passed and no original source, index, workspace, or project record had been modified. The subsequently authorized deployment and reindex results are documented in [G2.3A_DEPLOYMENT_REPORT.md](G2_3A_DEPLOYMENT_REPORT.md). As of that report, branch `main` remains based on `5a75ed3f0251cf641b375e8732537dbc30735d7a`; developer API health and frontend HTTP/asset checks passed; database revision remains 0006; SQLite integrity is `ok` with zero foreign-key violations. Five authorized original projects have since been reindexed; no source files or project identities were changed.

G2.3 working-tree implementation and verification files:

- `backend/app/code_parser/languages/python.py`
- `backend/app/code_parser/languages/typescript.py`
- `backend/app/code_parser/models.py`
- `backend/app/code_parser/worker.py`
- `backend/app/services/index_state.py`
- `backend/app/services/resolution.py`
- `backend/tests/test_call_extraction.py`
- `backend/tests/test_index_freshness.py`
- `backend/tests/test_resolution.py`
- `docs/G2_3_EXTRACTION_RESOLUTION_REPORT.md`

The unrelated `frontend/editor/MonacoSurface.tsx` modification remains separately unmodified. Interactive graph acceptance was subsequently performed and confirmed by the user; the G2.3A deployment report records the distinction between that manual acceptance and automated API/dashboard checks. The local G2.3 checkpoint is recorded separately from the Monaco modification; no push was made.
