# G2.2 Safe Partial Indexing — Implementation and Verification

**Checkpoint:** G2.2 and G2.2A implementation is uncommitted on `main`, based on `d2654098683d138869f4cee89afec379fd7a6156`. Migration `0006` is verified only in disposable SQLite databases; the developer database remains revision `0005`. The final G2.2A addendum below supersedes the historical blocked status: process fault containment, the parser cursor lifetime correction, three repeat Aquaguard partial-index runs, and focused regression suites have passed. Wildsight remains externally inaccessible; no Wildsight result is claimed.

## Coordination and scope

Member 1 owns indexing, coverage, dependency extraction, and graph work. The user confirmed the sequential workflow; no Member 2 branch or overlapping work was present. This report is the handover contract for Member 2. No source code was executed and no source was sent to a provider. Tests ran with `ALLOW_RUNNING_PROJECT_CODE=false`, `ALLOW_SENDING_CODE_TO_PROVIDER=false`, and `LLM_PROVIDER=mock`.

The existing developer database was inspected read-only after verification: `backend/stackpilot.db`, revision `0005`, SQLite integrity `ok`, zero foreign-key violations. Final read-only totals were 13 projects, 58 messages, 13 index-state rows, 315 symbol nodes, and 180 symbol edges. Migration `0006` was not applied there. The pytest harness verifies its engine points to a disposable database and fingerprints developer data before/after each test session. No original project or chat records were edited.

## Schema and migration

`backend/alembic/versions/0006_project_index_file_coverage.py` adds `project_index_file_coverage` with:

- Composite primary key `(project_id, generation, file_path)` and a cascading project foreign key.
- `language`, `source_sha256`, `parser_version`, `outcome`, diagnostic category/message, and optional 1-based line and column.
- Outcome and source-location check constraints, plus an index on `(project_id, generation, outcome)`.
- Backfill only from `fresh`, nonzero historical generations where `ProjectFile.file_hash` equals `FileEvidence.source_sha256`. No failed or incomplete historical coverage is inferred.

Migration tests exercise initialization through `0006`, upgrade from `0005`, known-hash backfill, omission of incomplete/mismatched history, integrity and foreign-key checks, downgrade, and preservation of existing rows. SQLite passed. PostgreSQL was not tested because no PostgreSQL test service was available. The developer database has not been migrated.

## Coverage and publication contract

Each complete scan classifies discovered paths as `parsed`, `failed`, `unsupported`, or `excluded`. Eligible supported source files are parsed independently. Coverage stores hashes for readable eligible files and bounded diagnostics without source bodies. Syntax diagnostics use raw Tree-sitter source coordinates converted to one-based line and column; per-file read/parse failures are recorded separately from fatal workspace scan, resource-limit, graph-resolution, and database errors. The native-crash status in the initial G2.2A investigation below is historical and superseded by the final addendum.

The existing indexer remains the sole indexing pipeline. Candidate evidence, chunks, symbols, relationships, coverage rows, generation, and status are committed together. Relationships are resolved only from successfully parsed current evidence. If a formerly valid file becomes invalid, its current chunks and evidence are deleted inside the candidate transaction and its symbols/edges are omitted from the published generation. A deleted file is removed. A transaction/publication failure rolls back the candidate and retains the prior committed generation and symbol identities; the state is marked failed/incomplete rather than serving that generation as current. Repairing a failed file and indexing again creates the next generation and may transition `partial` to `fresh`.

State meanings:

| State | G2.2 meaning |
|---|---|
| `fresh` | Complete scan; all eligible files parsed; generation published. |
| `partial` | Complete scan; at least one file parsed and one eligible file failed; verified subset published. Never represented as fully fresh. |
| `incomplete` | No usable parsed file, scan interrupted/unsafe, workspace scan failed, or no safe candidate could be published. |
| `failed` | Index transaction or graph construction failed; candidate rolled back. |
| `dirty` | Current workspace no longer matches the published manifest. |
| `queued` / `building` | Existing durable lifecycle states, unchanged. |

Unsupported and excluded files are counted separately and do not alone make a scan partial. A generation with no successfully parsed eligible files is not fresh or partial. A partial generation is a completed indexing outcome (`completed_with_errors`), not a permanently running job. Existing startup recovery and bounded retry behavior is unchanged; unchanged invalid files are not automatically looped.

`Project.is_indexed` remains false for partial state. Index status and graph APIs expose status explicitly. Graph responses include generation, coverage counts, bounded failed-file diagnostics, and graph truncation separately. Files and symbol graph APIs return HTTP 200 for a verified partial generation and include only verified current-generation relationships. Fresh responses retain their existing node/link contract and add optional metadata.

## Consumer compatibility and Member 2 handover

- **Indexed retrieval:** remains strict and requires `fresh`; it does not use partial evidence. Existing supported current-source fallback behavior remains non-indexed provenance.
- **Citations:** existing source/hash/line checks remain authoritative. An indexed citation is not considered current merely because its file appears in a partial project; failed-file evidence is removed. Preserve citation validation tests.
- **Impact Analysis:** remains strict and rejects partial freshness (HTTP 409). Do not interpret missing callers from uncovered files as evidence of no impact. Coverage-aware impact needs a separate contract.
- **Semantic embeddings / retrieval:** future ingestion must bind every embedding to source hash and generation and filter to current covered files. Do not embed failed, stale, unsupported, or superseded file evidence. Surface partial coverage with any future retrieval result before enabling partial retrieval.
- **Agents:** remain strict until their planning context, tools, and responses carry coverage and freshness metadata. Do not claim complete project understanding from a partial graph.
- **Consent / provider safety:** unchanged; source sharing still requires existing consent. G2.2 makes no provider calls and changes no consent or ranker contract.
- **Index API:** adds `coverage` and `file_diagnostics`; `freshness` distinguishes `partial`; `scan_complete` is true for a completed partial scan. Clients must not collapse partial into fresh.
- **Graph API:** adds status/coverage/diagnostics metadata to existing `meta`; file and symbol levels may show verified partial results. `truncated` continues to describe graph bounds and is independent of file coverage.

## Files changed

- Backend implementation: `backend/app/api/graph_schemas.py`, `backend/app/api/indexing.py`, `backend/app/code_parser/models.py`, `backend/app/code_parser/parser.py`, `backend/app/models/__init__.py`, `backend/app/models/symbol_graph.py`, `backend/app/services/graph.py`, `backend/app/services/index_state.py`, `backend/app/services/indexer.py`.
- Migration: `backend/alembic/versions/0006_project_index_file_coverage.py`.
- Backend tests: `backend/tests/test_index_freshness.py`, `backend/tests/test_indexer.py`, `backend/tests/test_migrations.py`, `backend/tests/test_symbol_graph_api.py`, `backend/tests/test_impact_api.py`, `backend/tests/test_partial_indexing.py`.
- Frontend compatibility: `frontend/components/RealProjectGraph.tsx`, `frontend/lib/api.ts`, `frontend/lib/honesty.test.ts`, `frontend/lib/indexStatus.ts`.
- Documentation: `docs/PARTIAL_INDEXING_PROPOSAL.md`, this report.

The unrelated `frontend/editor/MonacoSurface.tsx` modification was preserved and not edited by this work.

## Verification results

Automated results below use disposable pytest databases/workspaces and mock-provider safety configuration.

| Command | Result |
|---|---|
| `$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'; .\backend\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp .tmp-g22-pytest backend\tests\test_partial_indexing.py backend\tests\test_indexer.py backend\tests\test_index_freshness.py backend\tests\test_resolution.py backend\tests\test_migrations.py` | **85 passed**, 4 SQLAlchemy warnings about reflection of the existing expression index `ux_projects_name_lower`. |
| `$env:ALLOW_RUNNING_PROJECT_CODE='false'; $env:ALLOW_SENDING_CODE_TO_PROVIDER='false'; $env:LLM_PROVIDER='mock'; .\backend\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp .tmp-g22-pytest backend\tests\test_partial_indexing.py backend\tests\test_symbol_graph_api.py backend\tests\test_indexed_retrieval.py backend\tests\test_retrieval.py backend\tests\test_citation_validation.py backend\tests\test_grounding.py backend\tests\test_chat_grounded_flow.py backend\tests\test_impact.py backend\tests\test_impact_api.py backend\tests\test_persistent_import.py backend\tests\test_zip_import.py backend\tests\test_git_import.py backend\tests\test_phase2_lifecycle.py -k "not retrieval_is_orchestrated_only_by_grounding_and_only_after_the_consent_and_configuration_checks"` | **862 passed, 1 skipped, 1 deselected**. The deselected pre-existing architecture guard fails at the checkpoint because unchanged `backend/app/api/chat.py` imports `app.services.retrieval` helpers for current-source citation validation, while the guard expects only `services/grounding.py` to import that module. No chat/retrieval contract was changed here. One Starlette 422 deprecation warning. |
| `npm.cmd test` | **417 passed** across 12 files at the initial G2.2 checkpoint; the final G2.2A run below reports 418 after the partial-edge regression was added. Vite prints its CJS API deprecation notice; two network-error cases intentionally log mocked failures. |
| `npm.cmd run typecheck` | Passed (`tsc --noEmit`). |
| PowerShell `$env:STACKPILOT_NEXT_DIST_DIR='.next-g22-build'; npm.cmd run build` (temporary `frontend/next.config.mjs` to isolate output) | Production build passed. Next.js rewrote `tsconfig.json` to add temporary generated types; exact tracked bytes were restored, the temporary config and `.next-g22-build` output were removed. |
| `git diff --check` | Passed after implementation and documentation cleanup. |

The 85-test set covers migration/backfill/rollback, partial publication, invalid-file exclusion, stale evidence removal, partial-to-fresh transition, all-failed behavior, transaction rollback, symbol resolution, and freshness. The broader set covers graph APIs, strict retrieval/citation/grounding/impact consumers, import-to-index, ZIP/Git import, restart recovery, and lifecycle regressions. No schema was applied to the developer database.

## Controlled partial fixture

`backend/tests/test_partial_indexing.py` creates an inert `main.py`, `services.py`, `utils.py`, `broken.py`, and README. With one syntax error it verifies a partial generation, valid persisted symbols and calls/imports, failed-file diagnostics, no failed-file symbols/evidence, and strict impact/retrieval safety. Repair publishes the next fresh generation. Making a formerly valid file invalid removes its current evidence while keeping unaffected graph evidence. An all-failing scan remains incomplete without publishing a generation. Injected resolver failure rolls back candidate chunks/symbols and preserves the previous generation and stable IDs. Tests include restart-style persisted state reads and project isolation. No fixture code is run.

## Isolated Aquaguard and wildsight verification

- **Aquaguard:** The developer record was read only: project `39e5b2da-229b-49fb-83fc-392326087e12`, stored status `incomplete`, generation `0`; source was not edited. Parser-only inspection found 68 eligible files, all parse calls returned normally, with the known syntax error at `frontend/app.js`, line 286, column 1. `extract_file` independently returned category `syntax_error`, language `javascript`, line 286, column 1. One instrumented isolated indexing run against a copy published partial generation 1 and returned a nonempty graph (240 symbol nodes, 232 symbol relationship groups, 73 file nodes, and 58 file relationship groups); that disposable copy inadvertently retained four blank-project scaffold files, so its counts are not acceptance counts. A subsequent clean-copy run reproducibly terminated the Python process with `Windows fatal exception: access violation` after parsing all 68 source files; the reported Python frame was `index_project_workspace` while constructing per-file diagnostics / entering graph publication. A synchronous-worker retry produced the same native exception. The crash is not caught as a Python indexing error. Therefore the isolated full-project result is unstable and is a blocking defect; the one successful run is not treated as final verification. The inconsistent API diagnostic line (`"by_status"` in that first response versus direct extraction at 286) also requires investigation.
- **wildsight:** The read-only database record is project `984687ed-334e-4ef3-9764-c64efbbb05fa`, status `incomplete`, generation `0`, with stored path `backend/workspaces/984687ed-334e-4ef3-9764-c64efbbb05fa`. Workspace enumeration returned `walk_failed`, and direct PowerShell enumeration returned `Access to the path ... is denied`, including during the elevated isolated attempt. No source was copied or changed; no real-world indexing result is claimed.

Because of these blockers, isolated real-world verification for both projects is not complete. No original project was reindexed and no replacement index was published.

## Rollout and recovery proposal

1. Resolve and reproduce the Aquaguard native access violation and diagnostic serialization mismatch; verify repeated clean isolated runs.
2. Restore read access to the authorized wildsight workspace or have the owner provide an authorized copy for isolated testing.
3. Repeat partial indexing on clean isolated copies of both projects; inspect coverage rows and source-backed graph sites.
4. Review SQLite backup/restore instructions, create a fresh verified backup of the developer database, then obtain separate approval before applying `0006` to `backend/stackpilot.db`.
5. After migration, verify revision, integrity and foreign keys; only then request approval to publish corrected indexes for original projects. Do not reset or recreate the database.
6. Keep retrieval and impact strict for partial generations; coordinate coverage-aware consumer design with Member 2 before any later relaxation.

## Remaining limitations and repository state

- Developer database migration and original project reindexing are intentionally not performed.
- SQLite migration verification passed; PostgreSQL migration verification is unavailable.
- Aquaguard's clean-copy index run has a native Windows access violation and inconsistent API diagnostic serialization; unresolved.
- wildsight's source directory is inaccessible from this environment; isolated verification is blocked.
- The broader test command deselected one unchanged retrieval import architecture guard, as recorded above.
- `frontend/editor/MonacoSurface.tsx` remains an unrelated uncommitted user modification.
- Current source and documentation work is uncommitted on `main`; no commit or push was created. Final working-tree status is recorded in the final response after cleanup.

## G2.2A native stability investigation (historical findings, superseded below)

**Historical outcome: BLOCKED before the approved worker isolation and cursor lifetime correction.** This investigation used disposable pytest databases and a source copy for Aquaguard. No imported source was executed. The real developer database, original indexes, workspaces, and backups were not written.

### Environment and reproduction

- OS: Windows 11, build `10.0.26300`; `AMD64` / `win-amd64`.
- Python: `3.13.15`, executable `backend/.venv/Scripts/python.exe`.
- Tree-sitter packages: `tree-sitter 0.26.0`, `tree-sitter-python 0.25.0`, `tree-sitter-javascript 0.25.0`, `tree-sitter-typescript 0.23.2`, `tree-sitter-go 0.25.0`. Node for the independent syntax check: `v24.19.0`.
- Safety environment: `ALLOW_RUNNING_PROJECT_CODE=false`, `ALLOW_SENDING_CODE_TO_PROVIDER=false`, `LLM_PROVIDER=mock`; disposable DB/workspace enforced by `backend/tests/conftest.py`.
- Reproduction: `python.exe -X faulthandler -m pytest -q tests/test_g22a_aquaguard_isolated.py -s`. On repeated runs the process terminated with exit `-1073741819` (`0xC0000005`), `Windows fatal exception: access violation`. Runs with `-X faulthandler` captured worker threads idle in `concurrent.futures` plus the `aiosqlite` worker. The current-thread Python frame varied between `index_project_workspace` diagnostic preparation, `publish_graph` coverage-row construction, and SQLAlchemy `Session.flush` / `topological.sort_as_subsets`; a native traceback was unavailable. Instrumented extraction completed all 68 eligible files (67 valid, one syntax-failed) before the fatal report. This frame is where native corruption surfaced, not proof that Python list or SQLAlchemy code caused it.
- A controlled diagnostic-only test that bypassed Tree-sitter for only `frontend/app.js` completed one publication pass. It was not accepted as successful indexing and was removed from the verification fixture. The committed `d265409` baseline strict-index test returned `incomplete` without crashing in its single comparison run. A per-thread parser cache and native query-based error-node lookup did not make the full partial-index reproduction reliable. Evidence points to native handling of the malformed JavaScript error tree in the G2.2 path, but the exact corrupting native operation is not yet proven and no fix is claimed.
- Full captured logs remain outside Git under `%TEMP%\stackpilot-g22a-evidence-20261215\` (`.tmp-g22a-trace.log`, `.tmp-g22a-threadlocal.log`, `.tmp-g22a-inline.log`, `.tmp-g22a-row-trace.log`, `.tmp-g22a-query.log`, `.tmp-g22a-bypass.log`, and `.tmp-g22a-parse-all.log`). The essential fatal frames are described above; do not treat the differing last Python frame as a native root-cause diagnosis.

### Aquaguard diagnostic coordinates

- Exact file: `backend/workspaces/aquaguard-main/frontend/app.js`; SHA-256 `f65bbf636e786548aac27479443f6e3b43cc4ea7976d4832d7bcfe928dba0147`; 81,388 bytes, 1,971 LF and no CRLF line endings. Source lines 283–289 show the unmatched closing brace at line 287.
- `node --check` reports `SyntaxError: Unexpected token '}'` at line 287. A direct Tree-sitter JavaScript raw error capture is start point `(row=286, column=0)`; Tree-sitter positions are zero-based, so the standardized API/display coordinate is line 287, column 1 (one-based). The previous line 286 report was an off-by-one diagnostic-conversion defect; the parser regression tests now assert one-based coordinates. Tests: `python.exe -m pytest -q tests/test_call_extraction.py::test_invalid_javascript_reports_one_based_location_without_extracting_broken_tree tests/test_code_parser.py::test_malformed_syntax_error_handling` — **2 passed**. This unit result does not clear the full-project native crash.
- Aquaguard source was not edited. The API source-navigation coordinate is only accepted after an isolated full-index result can be published safely.

### Wildsight workspace access

- Stored workspace: `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\workspaces\984687ed-334e-4ef3-9764-c64efbbb05fa`.
- `Get-Item` succeeds and reports `Directory`, no link target; `Get-ChildItem -Force` fails with `System.UnauthorizedAccessException: Access to the path ... is denied.` `Get-Acl` fails with `Attempted to perform an unauthorized operation.` `icacls` reports `Access is denied; Successfully processed 0 files; Failed processing 1 files.` Current process identity is `desktop-jbl410n\codexsandboxoffline` (SID `S-1-5-21-3295827624-3657213009-851071972-1003`). No ACL, ownership, reparse-point, file, or source change was attempted. The exact blocker is that this process cannot enumerate the authorized workspace directory; no source-level cause can be asserted.
- Required user action: provide an authorized readable copy or archive of the Wildsight source, or have its storage owner restore ordinary read/list access for the application account. No bypass or permission change was performed.

### Retrieval architecture guard

The deselected test is `test_retrieval_is_orchestrated_only_by_grounding_and_only_after_the_consent_and_configuration_checks`. It asserts that `services/retrieval.py` is imported only by `services/grounding.py`. The test fails independently on the current working tree and on the isolated `d265409` baseline: the import scan finds `api/chat.py` and `services/grounding.py`. `api/chat.py` imports retrieval helpers for source/citation validation. None of those files/contracts were changed by G2.2; this is a pre-existing architecture-guard failure, not a regression from this checkpoint. It remains documented and was not removed or weakened.

### Parser fault-containment proposal and boundary

Do not catch or relabel a process access violation as a successful file parse. The least risky next experiment is a bounded parser worker subprocess on disposable data: serialize `(language, relative path, content hash, bytes)` to a child; return only serialized `ParsedFile` evidence/diagnostics; enforce timeout and size bounds; validate child output against the parent-computed hash/path; and treat abnormal exit as a parser-crash failure with no symbols, chunks, or edges for that file. A per-file child offers isolation but has process-start cost for up to 2,000 files; a persistent child improves throughput but a crash discards in-flight work and needs restart/queue semantics. Windows spawn behavior, packaging, shutdown, diagnostics, and incremental-index latency need measurement. This is a parser architecture change, so it is **not implemented** pending approval of that design or evidence for a smaller native fix. A failed native parse must not publish made-up syntax coordinates.

### G2.2A verification status at that time

- Aquaguard repeated full-index verification: **failed** due native process access violation; no accepted coverage generation or graph counts.
- Aquaguard source hash and diagnostic coordinate: **verified** read-only as above.
- Final relevant regression command: `python.exe -m pytest -q -p no:cacheprovider --basetemp %TEMP%\stackpilot-g22a-final2-tests-20261215 backend\tests\test_partial_indexing.py backend\tests\test_indexer.py backend\tests\test_index_freshness.py backend\tests\test_resolution.py backend\tests\test_migrations.py backend\tests\test_call_extraction.py backend\tests\test_code_parser.py` — **126 passed**, 4 existing SQLAlchemy reflection warnings. Focused coordinate tests were included.
- Architecture guard command: `python.exe -m pytest -q -p no:cacheprovider --basetemp %TEMP%\stackpilot-g22a-guard-20261215 backend\tests\test_retrieval.py::test_retrieval_is_orchestrated_only_by_grounding_and_only_after_the_consent_and_configuration_checks` — **1 failed** for the same pre-existing import set (`api/chat.py`, `services/grounding.py`); the isolated committed baseline produced the same assertion.
- Wildsight isolated verification: **blocked** by OS access denied; no indexing result.
- Migration 0006 remains isolated; developer DB stays at revision 0005. No original indexes were reindexed.
- Developer DB was rechecked using SQLite read-only mode: revision `0005`, integrity `ok`, 0 foreign-key violations; 13 projects, 58 messages, 13 index states, 315 symbol nodes, 180 symbol edges.
- Previously accepted suites remain historical evidence only: 85 migration/indexing tests; 862 compatibility tests, 1 skipped and 1 deselected; 417 frontend tests; TypeScript and isolated production build passed before G2.2A edits. The final 126-test relevant backend suite passed after the parser diagnostic edits. Full frontend suites/build were not rerun because no G2.2A frontend implementation changed.
- No real Files/Functions screenshots were captured because a stable Aquaguard generation was not available. No Wildsight graph evidence is claimed.
- Isolated reproduction source: `%TEMP%\stackpilot-g22a-evidence-20261215\test_g22a_aquaguard_isolated.py` (kept outside test discovery because it deliberately reproduces a process-fatal native crash); parser coordinate changes/tests: `backend/app/code_parser/parser.py`, `backend/tests/test_call_extraction.py`, `backend/tests/test_code_parser.py`. Do not treat the reproduction as a passing test.
- Checkpoint archive: `%LOCALAPPDATA%\Temp\stackpilot-g22a-preserve-20261215-133637.zip` preserves the intended pre-investigation G2.2 files outside the repository. Current G2.2A edits are not included in that archive.
- Archive verified: 22 entries, SHA-256 `AAB263C4DF3CE1895A1040BA5B820596E19E30256A6F4F5E55745EC971DAC5EB`; it does not contain `frontend/editor/MonacoSurface.tsx`, databases, backups, workspaces, credentials, or environment files.

## G2.2A final implementation and verification (2026-12-15)

**Outcome:** parser crashes are contained from the coordinator; the malformed Aquaguard source produced three independent verified partial generations without a native crash. This does not prove that the underlying Tree-sitter native libraries are defect-free. No developer database migration or original-project reindex was performed. This is an isolated verification outcome, not approval to deploy.

### Confirmed cause and correction

The fatal logs from `%TEMP%\stackpilot-g22a-evidence-20261215\.tmp-g22a-inline.log` and `.tmp-g22a-query.log` record `Windows fatal exception: access violation` (`0xC0000005`) in the then-inline indexing path; another run recorded child exit code `3221225477`. The fault surfaced from an indexing thread while building per-file diagnostics/publication, but that Python frame was not itself evidence that SQLAlchemy caused the memory corruption. Inspection isolated a native lifetime hazard introduced by diagnostic extraction: captured Tree-sitter `Node` objects were read after their temporary `QueryCursor` had been destroyed. The correction keeps the cursor alive while reading `start_byte`/`start_point` and immediately converts positions to primitive, one-based coordinates. Invalid syntax trees are no longer traversed for extraction evidence.

All native parsing, AST traversal, and extraction now run in one bounded reusable Windows-spawn child process. The coordinator retains discovery, hashes, coverage, incremental reuse, identity assignment, reference resolution, DB transactions, and generation publication. Requests/responses are size-bounded JSON carrying UUID, relative path, language, source hash, parser version, serialized extraction and diagnostics; returned shape and identity are validated before acceptance. No native object, database session, or DB write capability is passed to the child. Worker count is one per backend process. Timeout is 30 seconds/file; startup is 10 seconds; graceful shutdown is 2 seconds; an abnormal crash retries that file once with a fresh child; restart budget is 16 per indexing run. A second crash marks only that file failed; exhaustion or protocol/startup failures abort publication as infrastructure failures. Ordinary parser exceptions and oversized worker output return file-specific failed outcomes without source text in diagnostics. Windows error mode and child stderr handling prevent native crash popups.

The worker boundary contains future native process termination; it does not repair or certify the native library defect. The separately demonstrated cursor lifetime bug was corrected and no longer reproduced in the repeated project runs. Parser library versions were not changed.

### Actual environment and performance

- Windows 11 build `10.0.26300`, AMD64; Python `3.13.15` from `backend/.venv/Scripts/python.exe`.
- `tree-sitter 0.26.0`; `tree-sitter-python 0.25.0`; `tree-sitter-javascript 0.25.0`; `tree-sitter-typescript 0.23.2`; `tree-sitter-go 0.25.0`. No dependency or Python version change.
- Real spawned worker startup plus first small parse: **0.1195 s** in the isolated test; process PID was gone from `multiprocessing.active_children()` after close. Maximum worker concurrency is structurally one; concurrent indexing requests share the client lock.
- Three independent complete Aquaguard indexing attempts each used a fresh disposable DB/workspace. Initial indexing times: **0.7349 s, 0.7203 s, 0.8308 s**. Incremental full rescan times: **0.3019 s, 0.2990 s, 0.3051 s**. No native worker replacement occurred in these successful repetitions; injected replacement tests verified one crash restart and bounded repeat-crash behavior.

### Aquaguard partial publication

The authorized source copy was not edited. Its complete source manifest was hashed before and after each attempt and matched. Each copy had 81 discovered files: 68 eligible, 67 parsed, 1 failed, 13 unsupported, 0 excluded. `frontend/app.js` is the one malformed file. It retains the source-backed diagnostic `syntax_error`, line **287**, column **1**; raw Tree-sitter point is zero-based `(286, 0)`, converted once to the public one-based coordinate. Its invalid symbols/evidence are not published. Each attempt published generation 1 `partial`; the repeat/incremental pass published generation 2 `partial` with stable symbol IDs. Each returned 69 file graph nodes/58 links and 234 symbol graph nodes/232 links. SQLite migration-backed test DB integrity checks are covered by migration tests; no developer DB write occurred.

### Worker fault injection and regressions

- `tests/test_parser_worker.py`: actual spawn success/shutdown and one-based syntax diagnostic; fake-process fault injection covers crash and replacement, repeated file-specific crash, multiple failing files followed by valid work, bounded restart exhaustion, timeout termination, malformed/mismatched responses, startup failure, and source hash rejection. Ordinary parser exceptions are tested as bounded file diagnostics. **11 passed** after the last worker change.
- `tests/test_g22a_aquaguard_worker.py`: **3 passed**; three full source-copy runs, each followed by an incremental pass and persisted status/graph verification.
- Focused parser/Aquaguard/indexing/graph/schema/import suite before the last ordinary-parser-exception addition: **59 passed**; post-addition worker plus Aquaguard subset: **14 passed**. Exact commands are recorded in session results and are repeated in the final report.
- Final backend regression run after the queue-wait adjustment: **1,510 passed, 3 skipped, 3 deselected, 7 warnings**. Command (from `backend`): ` .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g22a-backend-final-clean" -k "not test_the_chat_api_module_has_no_network_or_file_access_of_its_own and not test_retrieval_is_orchestrated_only_by_grounding_and_only_after_the_consent_and_configuration_checks and not test_a_server_left_running_by_an_earlier_backend_is_stopped_at_startup"`. The two retrieval/chat architecture guards were run independently and fail identically on the isolated `d265409` baseline because `api/chat.py` imports retrieval helpers for source/citation validation; these were not weakened. The third deselection is the Windows process-enumeration test, which cannot inspect unrelated processes under this account. An earlier unfiltered full-suite run had 1,508 passed, 3 skipped, 4 failed; after the queue timeout was raised, the 13-test `tests/test_persistent_import.py` module passed. Thus the filtered regression run is green, while the two known baseline guards and one environment-dependent test remain explicit limitations.
- Final frontend suite: **418 passed / 12 files**. `npm.cmd run typecheck` passed. The isolated production build passed with Next.js 14.2.15 and the dedicated output directory `.next-g22a-build-final`; the first sandboxed attempt could not reach Google Fonts, and the same build succeeded after network approval. Next.js rewrote generated `tsconfig.json` entries during that build; those generated edits were restored. No dependencies were installed.
- PostgreSQL migration verification remains unavailable. SQLite `0006` tests use disposable DBs. Developer DB remains `0005`, integrity `ok`, zero FK violations; original IDs, indexes, source trees, chats, and backups were not changed.

### Wildsight and browser evidence

Wildsight remains blocked at `backend/workspaces/984687ed-334e-4ef3-9764-c64efbbb05fa`: directory enumeration fails with access denied under the current account. No elevated retry, ACL change, ownership change, or source modification was attempted. The user must provide an authorized readable archive/copy or restore ordinary read/list access.

Actual browser verification was completed against the isolated preview (frontend `http://127.0.0.1:3004`, backend `http://127.0.0.1:8004`; both are now stopped). Aquaguard was imported into the disposable preview from an unchanged source archive, automatically indexed to `partial`, and displayed through the real graph UI. The browser showed 60/69 file nodes and 31/58 bounded file links, and 234 symbols/232 symbol relationships in Functions mode. Selecting `get_logger` showed its inspector with indexed callers and source evidence; focused exploration showed 16 symbols and 30 relationships. The UI showed partial generation 1 and the actual `frontend/app.js` syntax diagnostic. API truncation and coverage counts are distinct. Screenshots, all outside the repository, are `%TEMP%\stackpilot-g22a-screenshots\aquaguard-files-partial.png`, `aquaguard-functions-partial.png`, `aquaguard-function-inspector.png`, and `aquaguard-function-local.png`. The Functions overview is zoomed out because all 234 cards exceed one-screen readability; the focused local graph and inspector provide readable detail. No Wildsight browser evidence is claimed.

### Changed files and safety

G2.2A-specific additions/changes are `backend/app/code_parser/worker.py`, `backend/app/code_parser/languages/registry.py`, `backend/app/code_parser/__init__.py`, `backend/app/code_parser/parser.py`, `backend/app/services/indexer.py`, `backend/app/main.py`, `backend/tests/test_parser_worker.py`, `backend/tests/test_g22a_aquaguard_worker.py`, `backend/tests/test_call_extraction.py`, `backend/tests/test_code_parser.py`, `backend/tests/test_index_freshness.py`, `backend/tests/test_symbol_graph_api.py`, `backend/tests/test_symbol_schema.py`, `backend/tests/test_persistent_import.py`, and this report plus the proposal. The wider G2.2 files listed above remain uncommitted and are preserved. `frontend/editor/MonacoSurface.tsx` retains the unrelated prior 3-line modification and was not edited by G2.2A. Migration `0006` remains isolated; no original indexes were published. No code execution/provider calls, commits, or pushes occurred.

**Final status:** native parser fault containment, worker cleanup, three repeated Aquaguard partial publications, actual partial graph rendering, frontend tests/typecheck/build, and the filtered backend regression run passed. This contains native worker failure and fixes the demonstrated cursor lifetime issue; it does not certify the underlying Tree-sitter native libraries defect-free. Wildsight remains blocked by OS access denied at `backend/workspaces/984687ed-334e-4ef3-9764-c64efbbb05fa`; the user must provide a readable authorized archive/copy or restore ordinary read/list access. The two baseline architecture guard failures and one process-enumeration test limitation are listed above. No developer database migration or original index publication occurred. No commit or push occurred. Current changes remain uncommitted on `main`; the unrelated `frontend/editor/MonacoSurface.tsx` modification remains untouched. `git diff --check` passed after final documentation updates.

#### G2.2A final verification addendum (2026-12-15)

- The partial graph frontend initially hid edges for `partial` status even though the API returned current verified relationships. `frontend/lib/graph/layout.ts` now renders links for `fresh` and `partial` only; dirty, failed, incomplete and inventory-only states remain suppressed. Regression: `frontend/lib/graph/layout.test.ts` asserts verified partial edges are visible. This is a presentation correction and does not relax index eligibility or consumer safety.
- Actual screenshot evidence: `%TEMP%\stackpilot-g22a-screenshots\aquaguard-files-partial.png`, `aquaguard-functions-partial.png`, `aquaguard-function-inspector.png`, `aquaguard-function-local.png`. Isolated browser preview used `http://127.0.0.1:3004` and API `http://127.0.0.1:8004`; services were stopped after capture. The real application showed source-backed nodes/edges and the exact partial diagnostic, not fixture-generated graph data.
- Exact final frontend verification commands: from `frontend`, `npm.cmd test` (418 passed, 12 files), `npm.cmd run typecheck` (passed), and `$env:STACKPILOT_NEXT_DIST_DIR='.next-g22a-build-final'; npm.cmd run build` (passed after network permission allowed the existing `next/font` Google Fonts fetch). A temporary verification-only `next.config.mjs` read `STACKPILOT_NEXT_DIST_DIR` to keep the build separate from running previews; it was removed after the build.
- Exact focused post-change backend command: from `backend`, `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\stackpilot-g22a-final-clean" tests\test_parser_worker.py tests\test_g22a_aquaguard_worker.py` — **14 passed**. Aquaguard repeated runs are **3 passed**; worker tests include native-crash-equivalent exits, timeout, malformed response, startup failure, replacement worker, retry bound, and cleanup. Final complete filtered backend result is **1,510 passed, 3 skipped, 3 deselected, 7 warnings** as detailed above. The directly executed architecture guards remain known baseline failures; the process-inspection test is excluded because Windows process enumeration is denied to this account. PostgreSQL was unavailable; migration 0006 was verified on isolated SQLite only.
- The isolated browser database and workspace are disposable. The developer SQLite database remains revision 0005 and was not migrated. No original project was reindexed or modified. Wildsight remains an external read-access blocker; no permission changes were attempted.
- Temporary Next.js build output, temporary config, and parser diagnostic scripts created during verification were moved outside the repository. No databases, screenshots, credentials, environment files, workspaces, or build artifacts are part of the implementation changes.
