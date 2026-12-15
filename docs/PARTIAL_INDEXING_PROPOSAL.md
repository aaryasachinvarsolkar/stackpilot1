# Partial Indexing Proposal

**Status:** Design proposal only. No implementation or migration is authorized by this document.

## Current strict transactional behavior

The current indexer marks the project state as building, scans supported workspace files, persists file and chunk evidence, and publishes symbol nodes and resolved edges only when the complete indexing job has no extraction errors. Any parse or read error leaves the project incomplete; graph, retrieval, and impact operations that require a fresh index do not present the resulting records as a current project graph. This is deliberately conservative and preserves the meaning of `fresh` as a complete successful scan.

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

Unsupported/excluded files should be counted separately from failed eligible files. They do not by themselves imply a partial index if the documented indexable source set was completely scanned. Preserve existing `queued`, `building`, `unindexed`, and `needs_reindex` meanings.

## Safe publication and coverage storage

For each run, classify each discovered path as parsed, failed, unsupported, or excluded and retain a source hash plus diagnostic where applicable. Build a candidate generation from parsed files only. Publish its file evidence, chunks, symbols, edges, coverage manifest, generation, and `partial`/`fresh` state atomically. A crash before commit must leave the prior published generation intact; a crash after commit must leave the complete new generation visible.

Never carry forward old chunks, symbols, or relationships for a failed or changed file into the new partial generation. The current generation’s graph must include only symbols belonging to files successfully parsed at that generation. Publish a relationship only when both endpoint symbols are covered. References to failed, excluded, ambiguous, or external targets remain unresolved with evidence/reason diagnostics; do not infer edges.

The existing `ProjectIndexState.status` is a string column without a database check constraint, but a durable per-file coverage contract is needed for consistent filtering and diagnostics. Recommended additive migration: a table such as `project_index_file_coverage(project_id, generation, file_path, outcome, source_sha256, diagnostic)` with a composite primary key and project foreign key, plus indexes for current-generation lookup. Backfill legacy complete generations from matching `FileEvidence`/`ProjectFile` hashes; do not infer coverage for incomplete projects. No migration has been created or run.

## Graph and impact behavior

Graph responses should identify `freshness: partial`, generation, files discovered/eligible/covered/failed, and truncation independently. Include only current-generation covered nodes and edges. Show failed paths and their diagnostics in a coverage panel. Local neighborhoods may cross only verified edges; a missing edge caused by uncovered source must not be described as proof that no dependency exists.

Static impact should operate only on covered symbols and verified edges. Return coverage metadata and an explicit limitation that callers/usages in failed files may be absent. Do not count uncovered symbols as unrelated, and do not claim the result is exhaustive. Preserve the existing distinction between incoming affected dependencies and outgoing calls.

## Retrieval, citations, and Member 2 compatibility

Retrieval must filter candidates to current-generation covered files. Citations remain valid only when the existing source/hash/line validation succeeds. Partial coverage must be surfaced with every retrieval result so answers cannot imply that all project code was considered. No stale citation from a failed file may be marked verified. If the target file is uncovered, indexed retrieval should reject that request or use the existing current-source fallback with explicit non-indexed provenance.

Member 2’s semantic retrieval and agent work must consume the same coverage filter. Embeddings for uncovered or superseded file generations must not enter retrieval. Agent planning and tool results must carry partial-coverage metadata and avoid claiming a complete repository explanation. This proposal does not implement semantic retrieval, embeddings, provider calls, or agents.

## Compatibility and migration considerations

The proposal changes the API contract: clients must distinguish `partial` from `fresh`, and any current frontend union/schema that assumes only existing statuses must be updated. Keep existing clients safe by returning an explicit coverage object and retaining HTTP 409 for dirty, failed, or absent generations; define separately whether partial graph/retrieval endpoints return 200 with `freshness=partial` or require an explicit `allow_partial` request. The safer default is to return partial results only with explicit opt-in until every consumer is coverage-aware.

An additive database migration is recommended for per-file coverage and backfill of known complete generations. It must be reviewed, tested on disposable copies, and separately approved before running on the developer database. No schema change is made here.

## Required verification before implementation acceptance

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

## Approval boundary

This document proposes future design only. It does not authorize a database migration, indexing-contract implementation, Aquaguard retry, source edit, or change to retrieval/impact freshness guarantees.
