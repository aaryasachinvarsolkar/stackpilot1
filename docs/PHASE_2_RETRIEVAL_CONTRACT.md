# StackPilot graph and retrieval contract

## Project retrieval

```python
from app.services.grounding import retrieve_for_project
from app.services.retrieval_contracts import Candidate, RankedCandidate, Ranker

result = await retrieve_for_project(
    db, project, "How does calculate_tax compute the amount?",
    max_excerpts=8, max_chars=24000, ranker=None,
)
```

Pass an async SQLAlchemy session and a persisted Project. Grounding checks the project root against the database through the adapter in `app/services/indexed_retrieval.py`. Index reads use a separate read session on the same bind. The local service performs no provider requests or implicit reindex. The synchronous `app.services.retrieval.retrieve(project_root, question, ...)` remains available.

The result is a `RetrievalResult` with excerpts, total_chars, redactions, files_scanned, skipped, scan_truncated and problem. The project entry point returns frozen `ProjectExcerpt` instances extending the eight existing Excerpt fields (id, path, start_line, end_line, text, file_sha256, score, redactions). Extra fields are origin, complete, symbol_id, chunk_id, qualified_name, kind, signature and generation. Keep these local. Chat prompts and responses retain the existing citation format.

## Candidate construction and safety

1. Validate the live manifest, inventory counts, index state and versions. A fresh project uses project-scoped joins on symbol, file and chunk index with matching kind and range. Check the stable identity, metadata, file SHA-256 and each stored chunk line against current disk bytes decoded as UTF-8 with normalized line endings.
2. The existing bounded reader enforces project containment and rejects links, prohibited names, binary or generated content and oversized files. It redacts the whole file before slicing, including multiline private keys. Only the redacted lines supply candidate text. Signatures are optional and suppressed for unsafe declarations or files with redactions.
3. Complete function, method, class and other named ranges compete with disk windows covering gaps, documentation, configuration and unsupported languages. Ambiguous or invalid chunks lose indexed eligibility. Eligible uncovered lines remain searchable. A valid enclosing class can still cover a rejected method.
4. Lexical scoring uses the existing tokenization, BM25 term weights, ubiquitous-term filtering, path and filename mentions, definition and documentation bonuses and relative score cutoff. Qualified names contribute tokens alongside declarations, docstrings and bodies. Scores can change with different document boundaries.
5. Select up to eight excerpts, three per file, 3,000 characters per excerpt and 24,000 characters total. Smaller caller budgets apply. Skip overlapping indexed ranges and duplicate text. An oversized candidate uses a contiguous high-match window or a marked cut for an oversized single line. Its returned range is adjusted and complete is false. Disk windows always have complete false.
6. Recheck selected file hashes and the live generation after ranking. On change, missing or nonfresh index, or failed index read after project validation, use the bounded synchronous disk engine. This path bypasses custom ranking. The reader caps scans at 2,000 files or 8 MiB, with 256 KiB per file. Inspect scan_truncated and skipped. No filesystem snapshot prevents a later edit.
7. Citation IDs are local to one result, starting at E1. For example, `{"excerpt_id":"E1","line_start":1,"line_end":2}`. Grounding validates ID, range and optional path, then rereads current permitted source. Changed cited lines are stale. Unchanged cited lines can remain verified after an unrelated edit. Verification establishes source correspondence only.

Project chat, change analysis, new-file context and large-file edits use this path after configuration and consent checks. Small-file edits still receive the whole permitted source. Approval, secret checks and optimistic write conflicts remain in the existing change service.

## Phase 3 ranking boundary

`Candidate` is frozen. Fields in constructor order follow.

| Field | Meaning |
| --- | --- |
| project_id | Owner of this retrieval |
| symbol_id, chunk_id | Stable logical ID and replaceable row UUID, both nullable |
| path, start_line, end_line | Project-relative path and one-based inclusive range |
| file_sha256, generation | Digest of original bytes and index generation, generation null for disk |
| kind, origin | Parser kind or window, origin indexed or disk |
| complete, text | Full permitted range flag and already redacted source |
| qualified_name, signature | Optional trailing metadata defaulting to None |

Implement synchronous `Ranker.rank(question: str, candidates: Sequence[Candidate]) -> Sequence[RankedCandidate]`. It runs in a worker thread. Return `RankedCandidate(candidate, score, channel)` in best-first order. Reuse the exact supplied objects. Clones, foreign or modified candidates, duplicate selections and invalid scores are discarded. Use finite Python int or float scores and a string channel. The adapter selects from private originals and reapplies limits. A ranker sees the permitted corpus before excerpt budgeting. Treat it as trusted local code with untrusted output, never as a provider transport. No network, embeddings or model dependencies are required here.

## Graph HTTP contract

`GET /api/projects/{project_id}/graph` uses level=file by default. Set level=symbol for stable nodes. Optional symbol_id selects a bidirectional local neighborhood with depth 1 (default) or 2. Links retain their original direction. The center sorts first, then minimum distance, file path, start line and stable ID. Both modes default to max_nodes=60 and max_links=80, with bounds 1–500 and 1–1000. Unknown or foreign centers return 404 on a fresh project. Invalid bounds or a file-level center return 422.

Responses include nodes, links, summary and meta. File nodes keep id equal to path, label and display type. Analyzed describes indexed membership. Symbol nodes include project_id, stable id, path, label, qualified_name, type, kind, safe signature, start_line, end_line and optional chunk_id and distance. Synthetic module nodes may have no chunk. No source body is returned.

File links collapse directed file pairs and omit self-links. An import uses the legacy type import. Symbol links group by directed endpoints and kind. Each link lists kinds, site_count, up to five ordered sites and sites_truncated. Site coordinates are one-based lines and UTF-8 byte columns. Meta reports level, freshness, generation, inventory_only, total/returned/omitted counts for nodes and links, truncated, unresolved_count, reason_counts, symbol_id and depth. Totals cover the requested scope before caps. Unresolved counts are project-wide. Only links with both endpoints present are returned. Site truncation is independent of graph truncation.

### Captured example

The migrated SQLite round-trip fixture indexed app.py importing calculate_tax from fees.py. The following responses show selected fields and abbreviated IDs. Use full returned IDs in requests.

`GET /api/projects/d3d8c8b5-e7cb-4ff9-bb10-bcca7ba5b1a5/graph`

```json
{"nodes":[{"id":"app.py","path":"app.py","label":"app.py","type":"entry"},{"id":"fees.py","path":"fees.py","label":"fees.py","type":"module"}],
 "links":[{"source":"app.py","target":"fees.py","type":"import","kinds":["imports","calls"],"site_count":2}],
 "meta":{"level":"file","freshness":"fresh","generation":1,"truncated":false}}
```

`GET /api/projects/d3d8c8b5-e7cb-4ff9-bb10-bcca7ba5b1a5/graph?level=symbol`

```json
{"nodes":[{"id":"204fd6a2…","qualified_name":"checkout","path":"app.py","start_line":2,"end_line":2},
          {"id":"bdac7a08…","qualified_name":"calculate_tax","path":"fees.py","signature":"def calculate_tax(amount)","start_line":1,"end_line":2}],
 "links":[{"source":"204fd6a2…","target":"bdac7a08…","type":"calls","site_count":1,
           "sites":[{"path":"app.py","line":2,"column":24,"binding_slot":0,"kind":"calls","rule":"explicit_import","language":"python","resolver_version":1,"import_line":1}]}]}
```

`GET /api/projects/d3d8c8b5-e7cb-4ff9-bb10-bcca7ba5b1a5/graph?level=symbol&symbol_id=204fd6a2c97ddc921b9d9e59484828dcf74d9da508ceec6d4e71c10476a3ea02&depth=1`

```json
{"nodes":[{"label":"checkout","distance":0},{"label":"calculate_tax","distance":1}],
 "links":[{"source":"204fd6a2…","target":"bdac7a08…","type":"calls"}],
 "summary":"2 of 2 nodes, 1 of 1 relationships",
 "meta":{"level":"symbol","generation":1,"depth":1,"returned_nodes":2,"returned_links":1,"truncated":false}}
```

The example question returned E1 at fees.py lines 1–2, origin indexed, complete true. Changing the multiplier from 2 to 3 made that citation stale. File mode returned inventory_only true with empty links. Symbol mode returned HTTP 409 with `{"detail":{"code":"index_not_fresh","freshness":"dirty","generation":1}}`. Disk retrieval returned the new multiplier. Reindexing restored the same logical call and complete indexed result in generation 2.

Graph coverage is limited to M5 resolution. The read path validates the manifest before and after projection without persisting status changes. External modifications require another index run to publish updated relationships. File inventory examines up to 2,000 permitted paths plus a lookahead, then merges indexed paths when fresh. When inventory_truncated is true, truncated is also true and counts cover only known paths. Local neighborhoods do not classify impact.
