# Partial Indexing Proposal and Handover

**Status:** The G2.2 design and additive migration `0006` are implemented and tested on disposable SQLite databases. G2.2A added a bounded native parser worker and corrected a Tree-sitter cursor/node lifetime defect; three isolated Aquaguard partial-index runs passed. The developer database remains at revision `0005`, and no original index was republished. Wildsight remains unreadable to this environment. See [G2.2 implementation and verification report](G2_2_PARTIAL_INDEXING_REPORT.md) for authoritative results, regression failures, and rollout boundaries. This document remains the design and Member 2 handover reference.

## Pre-G2.2 strict behavior (historical)

Before G2.2, the indexer marked the project as building and published graph evidence only when every eligible file parsed without extraction errors. That behavior made one invalid file hide all otherwise valid graph evidence. G2.2 retains transactional publication but adds the `partial` state and per-generation coverage records described in the implementation report.

## Observed Aquaguard case

`aquaguard-main/frontend/app.js` has a genuine unmatched closing brace at line 287, column 1. Tree-sitter JavaScript and `node --check` both reject it. Other files in the project may parse, but current indexing does not publish a usable graph for them after this error. Aquaguard’s source was not changed. Its index remains incomplete at generation 0. The behavior is an expected consequence of the strict contract, not a parser defect.

## Proposed state semantics

Keep the states distinct in API and UI contracts:

| State | Meaning |
|---|---|
| `fresh` | Every eligible source file in a complete scan parsed and the full project generation published successfully. |
| `partial` | A complete scan published a consistent generation from verified files, while one or more eligible files failed or were inaccessible. Coverage and affected paths are reported. This must never be represented as `fresh`. |
| `incomplete` | A safe generation could not be completed or published, such as a scan interruption or no publishable verified result. |
| `dirty` | Files changed after the last published generation; prior graph data is not current. |
| `failed` | The indexing transaction itself failed and did not publish a new generation. |

Unsupported/excluded files are counted separately from failed eligible files. They do not by themselves imply a partial index if every eligible file parsed successfully. Preserve existing `queued`, `building`, `unindexed`, and `needs_reindex` meanings. `Project.is_indexed` remains false for partial generations; consumers must use the explicit index status.

## Safe publication and coverage storage

Migration `0006_project_index_file_coverage` stores one outcome per project, generation, and relative path, with language, hash, parser version, and bounded diagnostic metadata. Historical rows are backfilled only for fresh generations whose file and evidence hashes match; incomplete history is not inferred. For each run, classify discovered paths as parsed, failed, unsupported, or excluded and retain a source hash plus diagnostic where applicable. Build a candidate generation from parsed files only. Publish file evidence, chunks, symbols, edges, coverage, generation, and `partial`/`fresh` state atomically. A crash before commit leaves the prior published generation intact; a successful commit publishes the complete candidate generation.

Never carry forward old chunks, symbols, or relationships for a failed or changed file into the new partial generation. The current generation’s graph must include only symbols belonging to files successfully parsed at that generation. Publish a relationship only when both endpoint symbols are covered. References to failed, excluded, ambiguous, or external targets remain unresolved with evidence/reason diagnostics; do not infer edges.

The existing `ProjectIndexState.status` is a string column without a database check constraint, but a durable per-file coverage contract is needed for consistent filtering and diagnostics. The approved additive migration `0006_project_index_file_coverage` implements `project_index_file_coverage(project_id, generation, file_path, outcome, source_sha256, diagnostic fields)` with a composite primary key, project foreign key and current-generation lookup index. Backfill is limited to complete historical generations whose `FileEvidence` and `ProjectFile` hashes match; incomplete history is not inferred. It was tested on disposable SQLite databases only and has not been applied to the developer database.

## Graph and impact behavior

Graph responses identify `freshness: partial`, generation, discovered/eligible/parsed/failed/unsupported/excluded files, and graph truncation independently. File and symbol graph endpoints return verified partial results with explicit coverage metadata and failed-path diagnostics; only current-generation covered nodes and edges are included. A missing edge caused by uncovered source is not proof that no dependency exists. Impact Analysis remains strict and returns the existing not-fresh response for a partial generation in G2.2; coverage-aware impact is deferred until separately designed and tested.

In G2.2, static impact remains strict and rejects a partial generation using the existing not-fresh response. Any future coverage-aware impact change must report uncovered files and avoid claiming completeness. Preserve the existing distinction between incoming affected dependencies and outgoing calls.

## Retrieval, citations, and Member 2 compatibility

Indexed retrieval remains strict: it is eligible only when the project index is `fresh`. The existing current-source fallback remains in force where supported and must preserve its non-indexed provenance. Citations remain valid only when existing source/hash/line validation succeeds; no stale citation from a failed file may be marked verified. G2.2 does not opt retrieval into partial generations.

Member 2’s semantic retrieval and agent work must consume the same coverage filter. Embeddings for uncovered or superseded file generations must not enter retrieval. Agent planning and tool results must carry partial-coverage metadata and avoid claiming a complete repository explanation. This proposal does not implement semantic retrieval, embeddings, provider calls, or agents.

## Compatibility and migration considerations

The API contract now distinguishes `partial` from `fresh`. Graph endpoints return HTTP 200 for a published partial generation with `freshness=partial` and explicit coverage; dirty, incomplete, failed, and absent symbol generations retain their existing not-fresh behavior. Indexed retrieval, citations dependent on indexed retrieval, impact, and agent consumers do not treat a partial generation as complete. Frontend clients must not collapse `partial` into `fresh`.

The additive SQLite migration is implemented and verified on disposable databases. PostgreSQL migration behavior was not exercised because no PostgreSQL verification environment was available. The developer database has not been migrated. See the G2.2 report for the proposed rollout and backup/recovery steps.

## G2.2A native parser stability finding and correction

An isolated Aquaguard index repeatedly terminated Python 3.13 on Windows with `0xC0000005` while processing the malformed `frontend/app.js`. The raw syntax location is zero-based Tree-sitter row 286, column 0, standardized to line 287, column 1; the earlier line 286 display was an off-by-one conversion. Inspection found that captured Tree-sitter nodes were accessed after their temporary `QueryCursor` had been destroyed. The parser now retains the cursor through coordinate extraction, converts positions immediately to primitive one-based coordinates, and does not traverse invalid trees for symbols. A bounded reusable worker process now contains future native exits independently of the coordinator. The repeated run results and exact limits are in the G2.2 report.

The worker protocol sends bounded source bytes and returns validated serializable extraction output, with no native objects or database session crossing the boundary. One spawned process is reused and serialized; per-file timeout is 30 seconds, startup timeout 10 seconds, a crashing file gets one replacement-worker retry, and each indexing run allows at most 16 worker restarts before failing infrastructure-level. A second crash for a file records a file-level failure with no accepted evidence. This contains access violations but does not certify or repair the native libraries. The actual library versions were not changed. The developer database still requires separately approved migration to `0006` before publication of replacement original-project indexes. Wildsight verification requires an authorized readable source copy or ordinary read/list permission for the application account.

## Required follow-up verification and future consumer work

- Unit tests for each state transition and parse/read/scan failure class.
- Atomic publication tests proving old generations remain visible after injected failure and no mixed-generation rows are visible.
- Stale evidence removal tests for a formerly indexed file that now fails or is deleted.
- Cross-project isolation and stable symbol identity tests.
- Graph tests proving all endpoints are covered, failed-file nodes/edges are excluded, unresolved references remain unresolved, and truncation/coverage counts are accurate.
- Impact tests demonstrating non-exhaustive results and target rejection for uncovered symbols.
- Retrieval, grounding, and citation tests proving coverage filtering and source-hash validation.
- Migration/backfill tests on disposable databases and old schema fixtures.
- Frontend tests for `fresh` versus `partial`, failed paths, dirty/incomplete behavior, retry, and explicit partial-result consent.
- Member 2 integration tests for semantic retrieval and agent context, without sending source to a provider unless separately authorized.
- End-to-end fixtures including Aquaguard’s malformed file alongside valid source files, plus all-valid, all-failed, interrupted, unsupported-only, and changed-after-publication cases.

G2.2A executed the Aquaguard malformed-source case three times against fresh disposable DB/workspace states, plus incremental reindex in each attempt. Each result published partial coverage (67/68 eligible parsed; one diagnostic failure) with source-backed graph data. Do not imply that Wildsight passed; its workspace remains inaccessible here. Actual browser verification later succeeded on an isolated preview (`http://127.0.0.1:3004`, backend `http://127.0.0.1:8004`): Files mode showed 60/69 nodes and 31/58 bounded links; Functions showed 234 symbols/232 relationships; the selected function inspector and local graph showed source evidence. Screenshots are outside the repository at `%TEMP%\stackpilot-g22a-screenshots\aquaguard-files-partial.png`, `aquaguard-functions-partial.png`, `aquaguard-function-inspector.png`, and `aquaguard-function-local.png`. The frontend now renders API-verified edges for both `fresh` and `partial` states while suppressing stale/non-current states; this does not broaden retrieval, citation, impact, or agent eligibility. See the implementation report addendum for test commands, timings, known baseline/environment test exclusions, and remaining verification limits.

## Approval boundary

G2.2 implementation is confined to isolated test databases and the working tree. It does not authorize migration of the developer database, reindexing or publishing new generations for Aquaguard, wildsight, or other original projects, source edits, partial retrieval/impact, or G2.3 work.
