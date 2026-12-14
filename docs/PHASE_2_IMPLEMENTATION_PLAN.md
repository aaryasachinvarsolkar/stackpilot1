# Phase 2 implementation plan · StackPilot

## Resume here after G1.3 · 14 December 2026

G1.3 restore workflow verification and the read-only original-project mapping are recorded in [the G1.3 recovery report](G1_3_RECOVERY_REPORT.md). All seven developer workspaces exist and are readable. No original restoration is required or pending. The old missing paths were in the isolated 3001/8001 preview.

Phase 1 and Phase 2 shipped at `e70234b`. See [the handover](PHASE_2_HANDOVER.md) for setup and contracts. The original proposal below is historical.

- **G1** · `4dae55b` adds the React Flow file canvas, deterministic layout with cycle handling, search, inspector, minimap, navigation and freshness controls. Its isolated snapshot passed 409 frontend tests, typechecking and production build.
- **G1.1** · Find the local checkpoint with `git log -1 --grep="fix: ensure persistent project workspaces and safe import lifecycle"`. ZIP, GitHub archive and starter imports stage under the configured root, publish into a UUID directory and verify availability before commit. Relative roots resolve from the backend directory. Keep existing absolute paths and schema 0005. The default Git-ignored root is `backend/workspaces`. Use persistent storage outside the system temporary directory for managed imports.
- **Diagnosis** · The old 3001/8001 preview had six copied rows pointing to absent isolated folders. The developer database on 3000/8000 had seven readable workspaces. The 3002/8002 QA environment has a distinct database, including a separate aquaguard project. Recheck configuration and project IDs before acting. Never redirect a test database into live workspaces.
- **G1.1 verification** · The isolated checkpoint passed 414 backend tests (one Starlette deprecation warning), 409 frontend tests, typechecking and the production build. After archive removal and one manual index, a disposable two-file upload retained its bytes, ID, generation 1 and one dependency across a backend restart from another working directory. The earlier combined working tree passed 420 backend and 410 frontend tests including pending work.
- **G1.2** · Checkpoint `39774ad` adds automatic initial indexing, bounded abandoned-build recovery, and retry UI. See [the G1.2 verification report](G1_2_VERIFICATION_REPORT.md) for the recorded tests and preview results.

### Remaining work and approval boundaries

1. **G1.3 complete** · Existing restore controls were verified on a disposable QA project. All seven original developer workspaces are present and readable; no original restoration or project-record change is required.
2. **G1.4 remaining** · Verify restore of a disposable multi-file project, its cross-file dependency edges after automatic indexing, and Impact Analysis on that restored project. Capture corresponding screenshots. Do not modify original project records, workspaces, or indexes during this verification.
3. Investigate the original aquaguard syntax diagnostic independently if needed.
4. Keep G2 function visualization and Member 2's semantic retrieval and agent work separate. Check published branches before changes. Do not push without approval.

## Original proposal

**Planning date 13 December 2026 · Phase 1 and 2 target 14 December · final project deadline 23 December**

This is a proposal. The [audit](PHASE_1_AUDIT.md) and [recorded baseline](PHASE_1_BASELINE.md) describe the current implementation. All new contracts below are proposed. No migration or feature is applied by this document.

## 1. Delivery decision

One engineer needs an estimated **40–60 focused hours** for the mandatory scope, including fixtures, integration and regression work. The full scope cannot reliably ship by 14 December. Assume 8–12 focused hours available across the remainder of 13 December and 14 December. Actual availability is unknown. Keep the deadline deliverable narrow and label it **foundation only**.

| Window | Deliverable | Completion rule |
|---|---|---|
| 13 Dec, 2–3 h | M0 contracts and fixtures, start M1 | Agree on symbol identity, evidence format, freshness and Phase 3 adapter. Give the teammate fixtures immediately. |
| 14 Dec, 6–9 h | Finish M1 and M2, then regression checkpoint | Migration rehearsal on copies, compatible parser types and conservative Python extraction. No claim of integrated graph, retrieval or impact. If time runs short, finish M0–M1, keep extraction unshipped and leave the developer DB untouched. |
| 15–16 Dec | M3–M5 | All visitors, incremental evidence and resolution. Review the authoritative index before switching graph reads. |
| 17–18 Dec | M6–M7 | File/symbol graph and lexical retrieval integration. Phase 3 can implement against the agreed interface independently. |
| 19–21 Dec | M8–M9 | Offline impact, proposal context and regression review. |
| 22–23 Dec | Integration buffer for the team | Resolve Phase 3 contract mismatches, rerun allowed checks and document limitations. This schedule assumes uninterrupted work and no major migration issues. |

M0–M9 are mandatory for **full** Phase 2. If 14 December is immovable, explicitly defer M3–M9 beyond the personal milestone or reassign them. Do not trade away integrity, tests or truthful coverage. The minimum 14 December milestone does not require switching any live read path. Keep schema work on an implementation branch until deployment is approved because startup rejects an existing behind-head DB.

**Optional after acceptance** — persisted reverse adjacency caches, background indexing, filesystem watchers, precise overload/type inference, tsconfig path aliases, workspace packages, re-export chains, graph pagination, additional language grammars and richer graph controls. Exclude BERT, hybrid ranking, agents, authentication, Docker sandboxing and advanced visualization. No new runtime dependency is planned.

## 2. Exact change inventory

Paths below use **B = `backend/app/`**, **T = `backend/tests/`**, **F = `frontend/`**. Each comma-separated path inherits the indicated prefix. Files described as new do not exist in the audited tree.

| Milestone | Create | Modify |
|---|---|---|
| M0 | T `test_phase2_contracts.py`, `fixtures/phase2_cases.py` | None |
| M1 | `backend/alembic/versions/0005_symbol_graph.py`, B `models/symbol_graph.py`, T `test_symbol_schema.py` | B `models/__init__.py`, T `test_migrations.py` |
| M2 | B `code_parser/identity.py`, T `test_call_extraction.py` | B `code_parser/models.py`, `code_parser/__init__.py`, `code_parser/parser.py`, `code_parser/languages/python.py`, T `test_code_parser.py` |
| M3 | No extra modules | B `code_parser/languages/typescript.py`, `code_parser/languages/go.py`, T `test_call_extraction.py` |
| M4 | B `services/index_state.py`, T `test_index_freshness.py` | B `services/indexer.py`, `api/indexing.py`, `api/files.py`, `api/changes.py`, T `test_indexer.py`, `test_file_conflicts.py`, `test_changes.py` |
| M5 | B `services/resolution.py`, T `test_resolution.py` | B `services/indexer.py`, `services/index_state.py`, T `test_indexer.py` |
| M6 | B `services/graph.py`, `api/graph_schemas.py`, T `test_graph.py`, F `lib/graph.test.ts` | B `api/projects.py`, `services/workspace.py`, F `lib/api.ts`, `components/RealProjectGraph.tsx`, `lib/realViews.test.ts` |
| M7 | B `services/indexed_retrieval.py`, T `test_indexed_retrieval.py` | B `services/retrieval.py`, `services/grounding.py`, `api/chat.py`, `services/changes.py`, `api/changes.py`, T `test_retrieval.py`, `test_chat_grounded_flow.py`, `test_citation_validation.py` |
| M8 | B `services/impact.py`, T `test_static_impact.py` | B `api/projects.py`, `api/graph_schemas.py`, `api/changes.py`, `services/changes.py`, T `test_changes.py`, F `lib/api.ts`, `lib/useChangeFlow.ts`, `components/RealImpactView.tsx`, `lib/realViews.test.ts` |
| M9 | T `test_phase2_workflow.py` | `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, `TESTING.md` |

Keep `models/code_chunk.py`, `models/project.py` and migrations 0001–0004 unchanged by using side tables and explicit queries. Reuse existing router registration in B `api/routes.py:16–23`. No new project router, vector storage, demo changes, dependency edits or Monaco changes. Use the existing AsyncSession dependency and ID-first project lookup. Keep request-facing schemas out of ORM classes.

## 3. M1 schema and migration

### Relational design

Use SQLAlchemy 2 mapped models on the existing Base. UUIDs use String(36), SHA-256 hex keys use String(64), line/column/count fields use Integer, timestamps use the existing UTCDateTime convention, and JSON carries versioned structured evidence. Required fields are non-null unless marked optional. Keep canonical paths on ProjectFile. Source text stays in CodeChunk.

| New table and model | Fields, constraints and purpose |
|---|---|
| `project_index_state` / ProjectIndexState | project_id PK → projects.id CASCADE, generation integer default 0, mutation_epoch integer default 0, parser_version and resolver_version integers default 0, status String(24), manifest_sha256 optional, completed_at optional, diagnostics JSON with safe counts/reason codes. One persisted state per project. Absence means never built under 0005. |
| `file_evidence` / FileEvidence | project_id, file_id composite PK, FK (file_id, project_id) → project_files(id, project_id) CASCADE. source_sha256, parser_version, language String(32), evidence JSON containing schema_version, module/package, imports, calls, bases, scope bindings and unresolved site reasons. File evidence exists even with zero chunks or only imports. Keep no extra source bodies or literal arguments. |
| `symbol_nodes` / SymbolNode | PK (project_id, symbol_id), file_id, kind String(32), qualified_name Text, signature nullable Text, start_line/end_line, chunk_index nullable Integer. Same composite file FK as FileEvidence. One synthetic module per file plus named definitions. Check start_line ≥ 1 and end_line ≥ start_line. Index (project_id, file_id). |
| `symbol_edges` / SymbolEdge | project_id, source_id, target_id, kind String(12) checked in calls/imports/inherits, line, column, evidence_key String(64), provenance JSON with binding rule, spelling, optional import line and resolver version. PK (project_id, evidence_key). Composite FKs (project_id, source_id) and (project_id, target_id) → symbol_nodes(project_id, symbol_id), both CASCADE. Index (project_id, target_id, kind) and (project_id, source_id, kind). Allow self-calls. |

Compute evidence_key over canonical JSON [source_id, target_id, kind, line, column, binding_slot]. Deduplicate identical evidence while preserving different sites on the same line. Source file and language derive from the source node and FileEvidence. Use one-based lines and one-based UTF-8 byte columns in evidence. Store no null-target edges. Keep unresolved references with explicit reasons in FileEvidence, refreshed at resolution time.

For definition bodies, join SymbolNode to CodeChunk on project_id, file_id and chunk_index, using the existing unique (file_id, chunk_index) index. Treat the ordinal as an optional lookup hint only. Validate kind, symbol ID in metadata, range and source hash before consuming a body. Write the logical ID into CodeChunk.metadata_json. A missing/mismatched join disables indexed body use and marks repair required. Never reference a regenerated chunk UUID from an edge. Existing Embedding.chunk_id cascades continue to apply to replaced chunks. No embeddings are generated.

### Upgrade and rollback

1. Match `backend/alembic/versions/0004_code_chunks_and_embeddings.py:17–30` with revision `0005`, down_revision `0004`, other revision attributes None, explicit op.create_table/index and named constraints. Use the existing unique parent index ux_project_files_id_project_id. Import new models in B `models/__init__.py` for metadata discovery. Avoid SQLite table rebuilds and dialect-only SQL.
2. Add state, evidence, nodes and edges in that order. No source scanning or mass chunk rewrite in upgrade. Old projects without state are `needs_reindex` even when Project.is_indexed is true. Derive the public flag from authoritative state once M4 lands. Preserve old file IDs, chunks, embeddings, projects and chat.
3. Test empty → head and seeded 0004 → 0005 → 0004 → head on disposable databases. Compare original row fingerprints, FK checks, indexes and head. Downgrade drops only the four new tables in reverse order and their indexes. Derived evidence must be rebuilt after re-upgrade. Never downgrade, reset or stamp a live database during testing.
4. Update head-specific assertions in T `test_migrations.py:159–165,199,236,316,481–490` after checking the target of each call. Keep explicit 0004 tests around lines 578–610 at 0004. For an approved deployment verify the correct configured DB and backup using `scripts/backup.py` for SQLite, then run `alembic upgrade head` from backend. The startup guard in B `database/migrations.py:55–77` stays intact. Test PostgreSQL separately if a disposable instance exists.

## 4. M2–M3 parser and logical identity

Preserve `parse_source(source, file_path_or_ext, language=None)` and `parse_file` in B `code_parser/parser.py:69–180`. Extend frozen dataclasses in `code_parser/models.py:6–42` with trailing defaults. Keep existing field order, SymbolKind and the first five ParsedFile fields. Use default_factory for lists. Export new types in `code_parser/__init__.py`.

```python
@dataclass(frozen=True)
class CallReference:
    caller: str             # local qualified key or <module>
    callee_name: str
    receiver: str | None    # lexical receiver, no argument text
    qualified_scope: str
    line_number: int
    column: int             # one-based byte position
    form: str = "direct"    # direct, member, dynamic

# Additional fields, all with compatible defaults
# CodeSymbol: qualified_name, declaration_column, scope_key
# ImportReference: bound_name, imported_name, scope_key, relative_level, type_only
# ParsedFile: calls, bases, bindings, module_name
# BaseReference: owner, base_name, receiver, line_number, column
# ScopeBinding: scope_key, name, kind, line_number, column
```

Preserve aggregate ImportReference.names for existing tests. Add a per-specifier binding list to ImportReference for multi-name aliases such as `from x import a as b, c as d`. Each binding carries original, local and type_only. Never flatten aliases into a single module alias. Extend existing visitor functions with an optional evidence collector passed by parse_source so existing two-value symbol/import callers continue working. Inspect early returns in visitors to descend into bodies exactly once. Track lexical scopes on entry/exit, separate owner class from executable caller and collect shadowing parameters, assignments and local declarations. Skip uncertain decorators, computed targets, complex receivers and anonymous execution contexts with a counted reason. Never attribute anonymous callback calls to an enclosing named function by default.

**Identity v1.** Hash canonical UTF-8 JSON [identity_version, project.id, language, normalized_project_relative_path, kind, qualified_lexical_name]. Normalize separators to forward slashes, reject root escapes and retain case. Use reserved `<module>` for the synthetic file node and nested segments for class, Go receiver type, outer and inner definitions. Include neither line numbers, hashes, signatures, parser version nor chunk UUID. Stability covers body edits, line shifts and equivalent rebuilds. Moves, renames and scope changes intentionally yield new IDs. If same-scope definitions collide, keep both chunks with an ambiguity diagnostic, exclude the conflicting identities from resolvable nodes and never use first/last match. Keep identity version separate from extraction version.

| Visitor under B `code_parser/languages/` | Mandatory positive cases | Abstain or limit |
|---|---|---|
| `python.py:31 onward` | call/function, identifier, attribute, nested def, recursive calls, class methods, explicit base classes, import/from aliases and relative modules. Distinguish class scope from function lexical scope. | Wildcards, rebinding, monkey patches, ambiguous MRO, inferred instance types, dynamic getattr. |
| `typescript.py:27 onward` | JS/JSX/TS/TSX call_expression, named functions, variable-bound arrows/functions, method_definition, named/default/namespace import bindings, explicit class extends, this.method. Record export visibility and default binding. | Type-only imports cannot resolve runtime calls. Skip computed properties, uncertain this capture, overload collisions and unmodeled require/re-exports. |
| `go.py:32 onward` | call_expression, identifier, selector_expression, package clause, named functions, methods, pointer/value receiver normalization, receiver variable binding and import aliases. | No inheritance from embedding. Ignore dot/blank import calls, interface dispatch and unknown receiver types. |

Use existing parser support for .mjs and .cjs when extending the indexer's narrower suffix list. Pin behavior with fixtures. Root.has_error must be surfaced even with ParsedFile.error unset. Never publish uncertain edges from malformed files. Keep parser singleton use serialized if scans move to workers, or use thread-local parser instances.

## 5. M4–M5 incremental indexing, resolution and freshness

Extend B `services/indexer.py:117–181,184 onward` and the current awaited POST and status routes. Keep per-project locks, 409 behavior, count fields, status strings and unchanged-file performance. No queue or watcher.

1. **Begin.** Under the project lock, capture mutation_epoch, mark state building, set Project.is_indexed false and commit. Keep the last successful generation for diagnostics. Persist safe totals. An interrupted build must never be read as fresh. A subsequent explicit POST can recover an abandoned build after verifying no local job owns it. Single backend process is the supported deployment.
2. **Enumerate.** Sort directories and paths, retain existing path/link, binary and size checks and limits. Track discovered, eligible, successfully read, confirmed ineligible, failed, and missing paths separately. Propagate walk/stat errors through onerror. Compute a sorted manifest hash of eligible (path, byte SHA-256), relevant resolver configuration including go.mod, and policy version. Record size and scan exclusions. Never trust mtime alone.
3. **Extract pass.** Reuse ProjectFile, CodeChunk and FileEvidence when byte hash, parser_version and expected evidence/chunk counts agree. Handle valid empty-symbol or zero-chunk evidence explicitly. Reparse changed files, replacing their chunks and evidence in the existing per-file transaction. Store argument-free references for symbol-bearing files too. Preserve unchanged chunk UUIDs and embeddings. Rebuild all files once after 0005. A resolver-only version bump reuses parsed evidence.
4. **Failures and removals.** Keep prior rows on transient read, decode or parse failure. Continue processing other files to preserve T `test_indexer.py:343–369`. Only prune absent paths after complete enumeration and confirmation of absence. Never infer deletion from lack of processing. Explicitly ineligible files are excluded from publication. A scan cap, inaccessible subtree, missing root or parser error prevents fresh publication. Keep partial file work for retry, hide old graph data and fall back to safe disk reads.
5. **Resolve pass.** Load all current project symbols, module paths, import bindings and scopes, including unchanged files, before resolving any references. Recompute all edges from persisted evidence on every changed generation. This deliberately avoids incremental edge patching when a new definition changes an unchanged caller's meaning. A fully unchanged fresh run may return early after manifest validation. Use maps by module, owner and local name, never a global substring search.
6. **Publish.** Recheck manifest and epoch. In one transaction replace only this project's derived nodes/edges in FK order, persist unresolved diagnostics, verify counts and endpoints, and conditionally advance generation if the captured epoch still matches. Mark fresh, update last_indexed_at and Project.is_indexed together. Roll back on conflict. Per-file commits can precede this transaction, so readers must check state before and after loading. A failed publish cannot expose a partially rebuilt graph. Until M5 is wired, expose extraction-only status internally and keep the graph switch off.
7. **Invalidate.** B `api/files.py:292 onward` and `api/changes.py:64–73` share an invalidate_project_index helper. After validation and before disk mutation, atomically increment mutation_epoch, set dirty and clear is_indexed under the same project lock. Hold through save/apply/revert, including partial rollback. If state cannot be persisted, do not begin a write. A rejected late conflict may conservatively leave the index dirty. Retain existing conflict codes and response formats. Never hold this lock across model calls. New/imported projects begin unindexed.
8. **External edits.** check_freshness(project, db) compares versions, persisted state and a bounded live manifest before serving graph, impact or trusted index status. Check file SHA again for every retrieved body. Treat inaccessible or changed inputs as stale/incomplete and require explicit reindex. Offload blocking scans with asyncio.to_thread, keeping AsyncSession on the event loop. Avoid a full scan for every dashboard row. Project lists show the last known flag, authoritative consumers revalidate. Recheck generation when returning results. External edits after verification remain a documented race mitigated by citation and apply hashes.

Keep existing IndexJobResponse.status (including completed_with_errors and failed). Add `freshness` = unindexed | needs_reindex | building | fresh | dirty | incomplete | failed, generation, parser_version, resolver_version, scan_complete, files_failed, unresolved_count, excluded_count and reason_counts. Use status GET after restart even if the job map is empty. A valid but ambiguous call is unresolved evidence, not an I/O failure. Prevent source text, full exception payloads and absolute paths in diagnostics.

### Resolution policy

All links point from dependent to dependency. The source of imports is the importing module or lexical owner, with a target module or uniquely imported declaration. Calls go from executable owner to resolved callable. Inherits goes from subclass to explicit base. Import sites and call sites are distinct evidence.

- Resolve lexical names from innermost enclosing binding outward. A shadowed, noncallable or conflicting candidate stops the search. Resolve unique direct recursion, nested local functions and static same-owner receivers only where the receiver is proven. Avoid implicit global name matching. Resolve aliases before matching exported names.
- Python uses project-relative dotted modules, package __init__ files and relative levels. Require a unique module root. Support explicit self/cls receivers in applicable methods. JS/TS resolves explicit relative paths, supported suffixes and index modules only if unique, and follows known named/default exports and namespace bindings. Go groups files by directory and package, reads a unique go.mod module prefix for local imports and resolves package functions or known receiver methods. Ambiguous package layouts remain unresolved.
- Emit an edge only when exactly one admissible site target survives. Record rule names such as lexical, explicit_import, same_receiver and explicit_base. Mark ambiguous, shadowed, external, dynamic, missing_module, unsupported or invalid_scope in diagnostics. No fuzzy matching. Static binding is evidence of source structure, never a guarantee of runtime dispatch.

## 6. M6 graph API

Keep B `api/projects.py:545–548` get_project_graph and F `lib/api.ts:170–190`. Replace the regex path in B `services/workspace.py:334 onward` with a deterministic node-only fallback for unindexed projects. Move indexed projection into services/graph.py. No database mutation on GET.

- **GET `/api/projects/{project_id}/graph`** defaults to `level=file&max_nodes=60&max_links=80`. Optional `level=symbol` provides function-level detail with methods, classes and module endpoints for context. Validate level and positive limits with FastAPI, hard maxima 500 nodes and 1,000 links. Unknown project 404, invalid query 422. Keep ID/name lookup. Use typed GraphResponse, GraphNode, GraphLink and GraphMeta models.
- File mode retains the existing relative-path id, label, path, type and string summary. Keep the existing role labels for layout only. Collapse cross-file links by (source path, target path), retain type import when import evidence exists, otherwise use calls or inherits. Include all kinds and evidence counts. Omit same-file links only in this projection. Preserve eligible isolated files and label JSON/unsupported inventory nodes as unanalysed. On unindexed/dirty/incomplete states return 200 with bounded file inventory, empty links, explicit freshness and reindex guidance. Never synthesize regex links.
- Symbol mode uses stable IDs and one-based inclusive ranges. For nonfresh state return 409 with detail.code index_not_fresh and freshness. Resolve the entire project before applying display limits. Sort nodes by path, line and ID, restrict edges to selected endpoints, then sort and cap edges. Count omitted links including hidden endpoints. Aggregate same-kind sites per pair and cap displayed sites at five with site_count. Report unresolved counts by reason and bounded source locations without code. Truncation and unresolved counts are independent.
- F RealProjectGraph keeps its existing layout and navigation. Show loading, API failure, stale/empty, unresolved and truncated indicators. Add an explicit Index/Reindex action calling the existing POST `/api/projects/{project_id}/index`, disable double submits, read GET `/index/status` after conflict or reload and refetch on success. Avoid simulated progress. Function-level mode can be API-only for this phase.

Example symbol response, with IDs and signatures shortened for readability:

```json
{
  "nodes": [
    {"id":"a","label":"run","path":"app.py","type":"function","qualified_name":"run","signature":"run()","start_line":4,"end_line":8},
    {"id":"b","label":"load","path":"data.py","type":"function","qualified_name":"load","signature":"load()","start_line":2,"end_line":5}
  ],
  "links":[{"source":"a","target":"b","type":"calls","site_count":1,
    "sites":[{"path":"app.py","line":6,"column":5,"rule":"explicit_import","import_line":1,"language":"python"}]}],
  "summary":"2 symbols, 1 relationship",
  "meta":{"level":"symbol","freshness":"fresh","generation":3,"total_nodes":2,"total_links":1,
    "omitted_nodes":0,"omitted_links":0,"truncated":false,"unresolved_count":0,"reason_counts":{},"unresolved_samples":[]}
}
```

Apply existing permitted-file rules to exposed signatures and diagnostics. Redact source-derived fields, omit unsafe metadata and never return CodeChunk.content through graph endpoints.

## 7. M7 lexical retrieval and Phase 3 handoff

Retain sync B `services/retrieval.py:531` retrieve and its current positional/keyword contract for disk-only callers. Preserve Excerpt and RetrievalResult at lines 355–375, including E1-style IDs, redactions, skipped counts and scan_truncated. Add an async adapter in B `services/indexed_retrieval.py`. Freeze these **v1** Python boundaries at M0 using fixture values, then implement at M7.

```python
@dataclass(frozen=True)
class Candidate:
    project_id: str
    symbol_id: str | None
    chunk_id: str | None
    path: str
    start_line: int
    end_line: int
    file_sha256: str
    generation: int | None
    kind: str
    origin: str                  # indexed or disk
    complete: bool
    text: str                    # permitted and redacted only

@dataclass(frozen=True)
class RankedCandidate:
    candidate: Candidate
    score: float
    channel: str                 # lexical in Phase 2

class Ranker(Protocol):
    def rank(self, question: str, candidates: Sequence[Candidate]) -> Sequence[RankedCandidate]: ...

async def retrieve_for_project(db, project, question: str, *,
                               max_excerpts: int = 8, max_chars: int = 24_000,
                               ranker: Ranker | None = None) -> RetrievalResult: ...
```

Phase 3 receives immutable, project-scoped candidates and a ranking seam. Use (project_id, symbol_id, file_sha256, start_line, end_line) for merging, with path in place of missing symbol_id. chunk_id is an ephemeral join key for the existing Embedding model. Rankers may score only supplied candidates. Reject foreign, stale or altered output. Phase 3 can prepare scores asynchronously before the synchronous ranking step. Keep candidate validation, assembly, redaction, limits and citations in StackPilot. No model packages, vector search, network traffic or fusion logic in Phase 2.

1. Check configuration and provider consent first in answer_grounded and analyze/propose. Pass project context from B `api/chat.py:172` and `api/changes.py:52–62` via optional keyword parameters or injected adapter. Preserve the existing two-argument disk path and test doubles. Do not share AsyncSession across threads or concurrent tasks. Fetch immutable projected rows on the event loop, then offload CPU/file work.
2. Within existing file/byte limits, join fresh project chunks to files and symbols. Load through the same permitted-file and redaction pipeline as disk retrieval. Verify raw file hash, current range and normalized chunk text against disk, then slice the **whole-file redacted lines** for display and ranking. A stale hash, missing evidence, unsupported file or unindexed project selects live disk windows. Unreadable/prohibited files contribute nothing. Do not let a stale DB record bypass policy.
3. Prefer whole function and method ranges. Keep module-level statements and docs searchable with disk windows for uncovered areas. Avoid double-counting overlapping windows and enclosing class bodies. Reuse tokenization, BM25 weighting, path/definition/mention/doc bonuses, deterministic tie-breaking and overlap limits in B `services/retrieval.py:283–354,531–727`. Verify disk-only output equality. Indexed rankings may legitimately change when document boundaries change.
4. Preserve 8 excerpts, 3 per file, 3,000 characters per excerpt and 24,000 total, or tighter caller caps. A function larger than its budget cannot be sent whole. Offer the complete permitted candidate internally when it fits file limits, otherwise select a bounded disk window with accurate lines and complete=false. Never label a cut body as complete. Propagate completeness via optional trailing Excerpt fields with defaults. Keep file and range hash validation in B `services/grounding.py:208–292` and recheck before prompt use.
5. On index read failure log only a safe reason and use existing disk retrieval through a healthy session boundary. No implicit indexing or embedding creation during a chat request.

## 8. M8 deterministic impact and proposal context

Implement the pure traversal in B `services/impact.py` and a project-scoped loader in the same module. Expose GET `/api/projects/{project_id}/impact?symbol_id=<id>&max_depth=3&max_nodes=100` using the existing projects router. No provider or project execution is required. Default kinds are calls, imports and inherits. Accept repeated `kind` query parameters for a subset. Validate depth 1–8, nodes 1–500, at most 2,000 examined sites. Return 404 for an unknown project or target outside this project, 409 for a nonfresh index and 422 for invalid bounds. Never consult the UI's capped graph response.

```python
def reverse_impact(target_id, incoming, outgoing, *, kinds, max_depth=3,
                   max_nodes=100, max_sites=2000) -> ImpactResult: ...
async def impact_for_project(db, project, symbol_id, **limits) -> ImpactResult: ...
```

- Load project-scoped incoming edges by target_id in bounded frontier batches. Use collections.deque, visited initialized with target, and sorted neighbors for reproducible shortest paths. Record each parent and edge site on first discovery. Include each non-root symbol once. Stop at the configured bounds and report the exact limit hit when more work remains. Cap outgoing results separately and disclose omissions.
- Return target, generation, direct[], indirect[], outgoing[], unresolved_count, truncated and limit_reasons[]. Each dependent has symbol_id, path, distance, path_ids and evidence[] with source, target, kind, path, line, column and rule. For C → B → A and target A, B is direct at distance 1, C indirect at 2 with path_ids [C,B,A]. Show A → D only in outgoing unless D independently reaches A. Self-recursion may appear in outgoing, never as a dependent. Cycle members may be both callers and callees with distinct evidence. A module import alone does not prove a call to every symbol in that file.
- Extend AnalyzeRequest and ProposeRequest with optional target_symbol_id and index_generation. Old payloads continue unchanged. F useChangeFlow stores the selected ID and generation, clears them on project change and keeps static results separate from model affected_files. In RealImpactView offer a minimal target selector using symbol-mode results, show coverage limits and allow offline traversal independently of canSend. No automatic choice from ambiguous free text. If no target is selected, keep today's workflow.
- B `services/changes.py:250–310,346–398,463–536` should accept optional verified context. For an explicit target revalidate generation and hash, supply its permitted complete function body when it fits the existing window, then bounded direct caller and callee signatures with provenance. Reserve budget for the approved edit source. Fall back to clearly partial context for large definitions. If an explicit target is stale, require refresh instead of silently changing target. No neighbor body or signature bypasses content checks or consent. Keep actual edit matching on original validated source. Model risk, rationale and suggestions stay in the existing result fields, separate from static_impact. No automatic file approvals, expanded write permissions or changes to hash-guarded apply/revert.

## 9. Ordered milestones and acceptance tests

Effort includes writing tests and the milestone's local checks. Estimates are engineering hours for one person. Each row is an independently reviewable checkpoint. Land only after its tests pass. M6 and M7 can proceed independently after M5. M8 uses both.

| Step | Hours | Unit and integration gate |
|---|---:|---|
| M0 · Lock compatibility and examples | 2–3 | Capture current GraphNode/GraphLink/summary keys, existing retrieve output, current project fixture and example Candidate records. Define expected A ↔ B, C → B, A → D, recursion and duplicate names in two projects. Baseline contract tests pass against existing code. Future expected edges are fixture data until their consumer lands. |
| M1 · Add schema | 3–4 | Single 0005 head, seeded round trip and empty upgrade pass. SQLite rejects each cross-project endpoint, orphan file and duplicate site. Deleting a fixture file cascades its nodes and incoming/outgoing edges only. Preserve existing chunk and embedding rows on upgrade. Run migration, integrity, backup and cutover suites. |
| M2 · Identity and Python | 3–5 | Existing parser tests pass. New tests assert one-based lines and UTF-8 columns, nested owners, aliased imports, methods, recursion, explicit bases and shadowing. ID survives shifted lines and changed body, differs across projects/owners. Invalid syntax is visible and duplicate names do not resolve. This ends the proposed 14 December checkpoint. |
| M3 · JS/TS and Go | 4–6 | TS, TSX, JS, JSX, MJS, CJS and Go fixtures exercise alias, namespace, arrow, method, package, pointer receiver and recursive calls. Count each site once. Include negative dynamic, type-only and interface examples. Preserve existing parser return shapes. |
| M4 · Incremental evidence and freshness | 6–9 | Repeated index reuses unchanged rows. Version bump reparses identical bytes. Read failure on a previously indexed file preserves its rows. Confirmed deletion, directory error, cap, missing root, cancelled job and overlapping index requests have distinct outcomes. Verify save, apply, revert, external same-size edits, restart and mutation during scan invalidate freshness. No production graph cutover yet. |
| M5 · Resolve and publish | 5–8 | Reverse file discovery order and compare exact sorted edge sets. Test forward references, imported aliases, ambiguous modules, shadowing, recursion and cross-file cycles. Changing only a callee updates unchanged callers. Resolver bump keeps chunk IDs. Inject transaction failure and confirm no partial graph is readable. Two projects with identical paths never share results. |
| M6 · Graph and minimal frontend wiring | 4–6 | Existing file contract renders. Symbol responses have stable IDs, signatures, correct locations and site rules. Every link endpoint exists under caps. Test empty, dirty, failed, unsupported, isolated nodes, >60 nodes, >80 links, invalid limits and 404. Vitest verifies reindex request, status, errors and refetch. |
| M7 · Retrieval | 5–7 | Compare disk-only rankings to existing fixtures. A function spanning a 40-line boundary is returned complete within budget. Oversized bodies are labeled partial. Mixed indexed and unsupported documents remain searchable. Test NUL, prohibited files, secrets across lines, tampered chunk content, changed hashes, stale citations, limits and forbidden provider calls. A fake ranker cannot introduce another project's candidate. |
| M8 · BFS and proposals | 5–8 | Chain, diamond, cycle, self-call, isolated node, outgoing-only, duplicate sites and every limit produce exact distances and stable paths. Offline endpoint works with consent off. Verify static and suggested results stay separate. Inspect prepared prompt data using local fakes, including missing, stale, secret and oversized targets. Existing no-write-before-approval, conflict and revert tests pass. |
| M9 · End-to-end regression and handoff | 3–4 | Isolated project → index → graph → retrieve → impact → deterministic fixture proposal → apply → dirty → reindex → revert → rebuild. Check hash, graph and citations at each transition, including another project unaffected throughout. Run allowed backend suites, all frontend tests, typecheck and production build. Record exclusions and outstanding risks. Update API, database and test docs and provide teammate fixture plus v1 interface. |
| **Total** | **40–60** | M0–M2 total **8–12**. Remaining M3–M9 total **32–48**. |

### Safe verification lane

- Start from the [baseline](PHASE_1_BASELINE.md). Use existing backend .venv, temporary SQLite databases and isolated workspace/runtime fixtures. Set ALLOW_RUNNING_PROJECT_CODE=false, ALLOW_SENDING_CODE_TO_PROVIDER=false and LLM_PROVIDER=mock. Do not load real credentials. Avoid real network calls, runner launches or installs. Use pure fixtures and stub the provider transport before exercising any model response logic.
- Before executing tests, review collected test IDs and overrides including T `test_run.py:60` and provider/consent fixtures. Exclude execution-enabling cases and any live access. Exercise consent denial and pure parsing separately. Use an explicit reviewed allowlist for focused runs, then run the permitted regression set with recorded deselections. Do not silently weaken or remove old tests. A full historical rerun involving project execution requires explicit approval.
- Use `python -B -m pytest -p no:cacheprovider -q <reviewed test paths or node IDs>` from backend. Compare original passing cases individually. The 1,342 historical backend passes are a baseline, not a number to claim from a restricted run. Record all new tests and the three historical skips separately. Require all 393 original frontend tests plus new cases, `npm test`, `npm run typecheck -- --incremental false` and `npm run build` in an isolated copy containing the cross-tree backend input. Record environmental blockers accurately.
- Check Git status before and after each milestone. Preserve the pre-existing F `editor/MonacoSurface.tsx` diff, both local databases and all real workspaces. Never use developer data as a migration fixture. Keep new dependency count zero.

## 10. Risks and release gates

| Risk or blocker | Mitigation and decision |
|---|---|
| Deadline pressure | Deliver the verified checkpoint, disclose unfinished milestones and schedule the remaining work explicitly. Do not announce all of Phase 2 complete after M2. |
| Schema startup guard and historical assertions | Rehearse 0005 before deployment. Keep revision-specific tests. Coordinate an approved migration window with Phase 3 and avoid competing 0005 revisions. |
| False certainty from dynamic dispatch | Prefer unresolved evidence and measured coverage. Expose known exclusions. No claim of exhaustive static analysis. |
| Per-file commits, simultaneous writes or external edits | Gate readers by state, generation and live bytes. Keep single-process deployment, recheck before publish and invalidate before writes. Distributed locking is deferred. |
| Full manifest hashing and global edge recomputation | Respect existing caps, batch ORM reads and measure repeated indexing on fixture projects. Optimize only after correctness. Never mark a capped scan complete. |
| Source leakage or stale embeddings | Redact before ranking and prompting, validate project and content hashes, and keep UUID-dependent embeddings ephemeral. Phase 3 must handle replacement and stale candidates. |
| Existing tests override safety settings | Restricted lane and explicit exclusions until approved. No blanket claim of a full regression rerun. |
| Frontend build network and unverified PostgreSQL | Separate environment failures from code regressions. Record SQLite and PostgreSQL outcomes independently. |

**Decision requested after planning:** approve the foundation checkpoint and follow-on schedule, or allocate additional engineering capacity for the remaining mandatory scope. No implementation is authorized by this plan alone.
