# StackPilot Phase 1 and Phase 2 handover

14 December 2026 · main · Member 2 integration reference

## Release state

The original [audit](PHASE_1_AUDIT.md) and [baseline](PHASE_1_BASELINE.md) establish the starting point. Phase 2 connects Tree-sitter, incremental SQL indexing, dependency APIs, grounded lexical retrieval and bounded potential impact to real project workflows. Static analysis is local. Chat and guided changes require provider configuration and consent. Review the [test report](PHASE_2_TEST_REPORT.md) before migration. The developer database was backed up and migrated to 0005. Git excludes that database, the private backup and local workspaces. Use your own database.

Phase 1 established project import, file editing, project chat with citations and approval-based changes. Start with api/routes.py, services/indexer.py, services/grounding.py and services/impact.py under backend/app, then inspect frontend/components/RealProjectGraph.tsx and RealImpactView.tsx. The browser exposes a file graph and a function selector. Use the API for symbol neighborhoods.

| Milestone | Integration evidence | Checkpoint |
| --- | --- | --- |
| M0 contracts | Identity and ranking fixtures consumed by parser and retrieval | 26bfde2 |
| M1 schema | Alembic 0005, constrained ownership and cascades | 26bfde2 |
| M2 Python | Calls, scopes, imports and explicit bases | 354ff85 |
| M3 JS, TS and Go | Visitors feed the same persisted evidence pipeline | 354ff85 |
| M4 indexing | Hash and version reuse, deletion, invalidation, diagnostics | fe00ec8 |
| M5 resolution | Full project inventory resolved before graph publication | fe00ec8 |
| M6 graph | File, symbol and local API projections | 200d06d |
| M7 retrieval | Project chat, analysis, create and large edit context | 200d06d |
| M8 impact | Offline reverse dependencies and targeted changes | df700cf |
| M9 integration | Reindex UI, graph safeguards, lifecycle, migration rehearsal and handover | 178b669 |

## Architecture and ownership

Paths in this section are relative to backend/app.

1. **Parse.** code_parser/parser.py dispatches .py, .ts, .tsx, .js, .jsx, .mjs, .cjs and .go to the existing languages visitors. code_parser/models.py and evidence.py define ParsedFile, CodeSymbol, ImportReference and per-specifier ImportBinding, CallReference, BaseReference and ScopeBinding. Preserve caller, receiver, qualified lexical scope, alias, type-only status, package, export and owner information. Lines and UTF-8 byte columns are one-based. Syntax errors invalidate extraction.
2. **Identify.** code_parser/identity.py stable_symbol_id hashes compact JSON of identity version 1, project ID, canonical language, relative case-sensitive POSIX path, kind and qualified name using SHA-256. Use the helper. The module name is `<module>`. Same-scope collisions are ambiguous. Body edits, line shifts and chunk replacement preserve identity. Renames, moves or different projects can change it.
3. **Persist.** models/project.py owns Project and ProjectFile. models/code_chunk.py stores original range text in CodeChunk.content, metadata in metadata_json and JSON Embedding.vector values keyed by chunk_id with model_name and dimensions. Raw bodies and local metadata may contain secrets. Protect the DB and backups. Never treat stored source as provider-safe. models/symbol_graph.py adds ProjectIndexState, per-file versioned FileEvidence JSON, SymbolNode and SymbolEdge. CodeChunk metadata contains symbol_id. Join a node to a chunk through project_id, file_id and chunk_index with kind and range checks. Synthetic modules can lack chunks. Edges use composite endpoint keys scoped to one project. Keep multiple sites, legitimate cycles and self-calls.
4. **Index.** services/indexer.py index_project_workspace first scans source and go.mod under path restrictions. Limits are 2,000 files, 512 KiB per file and 20 MiB aggregate. Hash current bytes. Check parser version, evidence and chunk consistency. Reuse unchanged chunks with their UUIDs and embeddings. Re-extract changed or incompatible files, replacing their chunks. Chunk deletion cascades to embeddings. A resolver-only change can reuse parser evidence. A confirmed removal is cleaned up on successful publication. Read failures and partial scans cannot publish a fresh graph. Extracted files may already have been committed before a failed graph publication. Respect freshness even if rows exist.
5. **Resolve.** services/resolution.py resolves all current evidence together, including unchanged callers. Python uses lexical definitions, explicit imports and aliases, relative modules, proven receivers and explicit bases. JS and TS use local functions, exported relative named, namespace and default bindings, class ownership and bases. Type-only bindings cannot become runtime calls. Go uses directories, package names, go.mod, public imported functions and normalized receiver types. Dynamic, shadowed, external and ambiguous references remain diagnostics. Unsupported dispatch and complex re-exports limit coverage. No global name search establishes edges.
6. **Publish.** services/index_state.py coordinates one process with project locks, mutation epochs, versions and bounded live manifests. Save, apply and revert invalidate before writes. Graph replacement and generation advancement are transactional. Read states include unindexed, needs_reindex, building, fresh, dirty, incomplete and failed. Use check_freshness or the public status endpoint. Stored is_indexed alone cannot detect external edits. An interrupted job may require a new index. Avoid running multiple workers against the same workspace.

## Application entry points

Prefix project routes with `/api/projects/{project_id}`. Prefer UUIDs. The real graph UI uses a name permitted by api/deps.py. Routes are registered through api/routes.py. API schemas are available on the running service at /openapi.json.

| Interface | Behavior |
| --- | --- |
| POST /index, GET /index/status | api/indexing.py. Wait for the POST and inspect freshness, scan_complete, generation and errors. A 200 alone is insufficient |
| GET /graph | api/projects.py and services/graph.py return inventory plus aggregated verified links when fresh. Frontend RealProjectGraph supports explicit reindex and file navigation |
| GET /graph?level=symbol | Stable IDs and bounded evidence. Add symbol_id and depth 1 or 2 for both directions. Full symbol graph and local graph views remain API-level |
| GET /impact?symbol_id=… | services/impact.py reverse BFS. Incoming distance 1 is direct, 2+ indirect. Outgoing dependencies stay separate. Repeat kind or specify kind=calls to exclude imports. Follow original edge directions in path_ids |
| POST /chat | api/chat.py → services/grounding.py → indexed_retrieval.py or bounded disk search. Only gated model requests use excerpts |
| POST /changes/analyze, /changes/propose | Optional target_symbol_id and index_generation. dependency_context.py selects the exact target, validates source and includes bounded neighbor signatures. Verified static_impact is independent of model risk and suggestions |
| POST /changes/apply, /changes/revert | Submit proposal_id and approved paths for apply. Revert uses proposal_id. Preserve source hashes, approval and conflict checks. Pending proposals are process-local, capped at 50 and expire after an hour |

See the [graph and retrieval contract](PHASE_2_RETRIEVAL_CONTRACT.md) and [impact contract](PHASE_2_IMPACT_CONTRACT.md) for concrete requests, responses and limits. File graphs default to 60 nodes and 80 links. Symbol queries cap at 500 and 1,000. Local offline impact uses the bounded selector in frontend/components/RealImpactView.tsx and frontend/lib/useChangeFlow.ts. API-only controls include repeated kind filters, explicit traversal limits and full path evidence. A selected target is a snapshot. Refresh after mutations. No automatic reindex, semantic model or agent is active.

## Local setup and startup

Use Python 3.13, the backend virtual environment and installed frontend dependencies (tested with Node 24). For a new checkout, from the repository root use the following once. The M9 verification used the existing dependencies.

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
Set-Location ..\frontend
npm.cmd ci
Set-Location ..
```

An empty database is initialized at head during startup. Startup refuses an existing database behind head. For an existing 0004 SQLite database, use the migration runbook below before startup. Skip migration for a fresh install or verified 0005 database. Bind only to loopback. No authentication is provided.

For a fresh install, set the following process variables in both terminals and follow step 3 below from the repository root. Use the backend virtual environment created above.

```powershell
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
```

## Developer migration runbook — existing SQLite 0004 only

**Stop every backend worker and reloader, frontend, project runner, editor save and other DB writer.** Finish or discard pending proposals first. Keep writers stopped through verification. The backup utility defaults to backend/stackpilot.db and backend/workspaces and copies existing root .env and .env.example files into its secrets folder. Use an access-controlled folder outside the repository. Never send that folder to a teammate or commit it. The rehearsal omitted env_files explicitly. No secrets are needed for the offline checks.

### 1. Verify paths and back up

From the repository root in PowerShell, run only after approval. Stop on any failure. Confirm that a customized workspace root does not redirect the live workspaces. If it does, adapt the backup source before proceeding.

```powershell
$repo = (Get-Location).Path
$py = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$backupRoot = Join-Path $env:LOCALAPPDATA 'StackPilotBackups'
$label = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $backupRoot $label
$env:ALLOW_RUNNING_PROJECT_CODE='false'
$env:ALLOW_SENDING_CODE_TO_PROVIDER='false'
$env:LLM_PROVIDER='mock'
Push-Location backend
& $py -B -c "from app.config import settings as s; from sqlalchemy.engine import make_url; from pathlib import Path; u=make_url(s.DATABASE_URL); assert u.get_backend_name()=='sqlite' and Path(u.database).resolve()==Path('stackpilot.db').resolve(); assert Path(s.WORKSPACES_ROOT or 'workspaces').resolve()==Path('workspaces').resolve()"
if ($LASTEXITCODE) { throw 'Backup source mismatch' }
& $py -B -m alembic current
& $py -B -m alembic heads
Pop-Location
# Proceed only if current is 0004 and sole head is 0005.
& $py -B scripts/backup.py create --dest $backupRoot --label $label
if ($LASTEXITCODE) { throw 'Backup failed' }
& $py -B scripts/backup.py verify $backup --strict-live
if ($LASTEXITCODE) { throw 'Backup verification failed' }
```

### 2. Upgrade and check before startup

```powershell
Push-Location backend
& $py -B -m alembic upgrade head
if ($LASTEXITCODE) { throw 'Migration failed. Keep services stopped.' }
& $py -B -m alembic current
@'
import sqlite3, sys
from pathlib import Path
def read(p):
    return sqlite3.connect(Path(p).resolve().as_uri() + "?mode=ro", uri=True)
a = read(Path(sys.argv[1]) / "stackpilot.db")
b = read("stackpilot.db")
assert b.execute("select version_num from alembic_version").fetchall() == [("0005",)]
assert b.execute("pragma integrity_check").fetchall() == [("ok",)]
assert not b.execute("pragma foreign_key_check").fetchall()
for t in ("projects","project_files","conversations","messages","code_chunks","embeddings"):
    q = "select * from " + t + " order by rowid"
    assert a.execute(q).fetchall() == b.execute(q).fetchall(), t
for t in ("project_index_state","file_evidence","symbol_nodes","symbol_edges"):
    assert b.execute("select count(*) from " + t).fetchone() == (0,)
print("0005 verified")
'@ | & $py -B - $backup
if ($LASTEXITCODE) { throw 'Stop before startup and investigate' }
Pop-Location
```

### 3. Start and rebuild

In the backend directory run `.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. In another terminal from frontend run `npm.cmd run build` then `npm.cmd start`. Confirm /health, /api/health and /openapi.json. The migration creates derived tables without backfilling projects. Reindex only your own or explicitly approved projects via Dependency Graph → Reindex project or the following PowerShell commands. Check unresolved and excluded counts. Investigate any nonfresh project before relying on the graph.

```powershell
$base = 'http://127.0.0.1:8000/api/projects'
Invoke-RestMethod $base | ForEach-Object { $_ | Select-Object id,name,workspace_exists }
$id = Read-Host 'Project UUID to index'
Invoke-RestMethod -Method Post "$base/$id/index"
$state = Invoke-RestMethod "$base/$id/index/status"
if ($state.freshness -ne 'fresh') { throw 'Check indexing errors' }
Invoke-RestMethod "$base/$id/graph?level=symbol"
```

### 4. Recovery

If validation fails, stop all services again. Preserve any post-backup changes separately before recovery. From the repository root with the original $py and $backup values, verify the backup without strict-live because the target has changed. The utility moves existing DB and sidecars aside and checks the restored schema, counts and integrity. Rehearsal restored into new paths only.

```powershell
& $py -B scripts/backup.py verify $backup
if ($LASTEXITCODE) { throw 'Do not restore an invalid backup' }
& $py -B scripts/backup.py restore $backup --target-db backend/stackpilot.db --move-existing
if ($LASTEXITCODE) { throw 'Recovery failed' }
Push-Location backend
& $py -B -m alembic current
& $py -B -c "import sqlite3; c=sqlite3.connect('file:stackpilot.db?mode=ro',uri=True); assert c.execute('pragma integrity_check').fetchone()==('ok',) and not c.execute('pragma foreign_key_check').fetchall()"
Pop-Location
```

Expect 0004. Use compatible pre-0005 application code or investigate and retry the upgrade before restarting. The migration does not edit source files. For separate workspace recovery use restore with a new target DB path and --target-workspaces pointing to a new empty directory, then compare files manually. Never reset the developer database or stamp over missing migrations.

## Member 2 · Phase 3

Use `app.services.grounding.retrieve_for_project(db, project, question, *, max_excerpts=8, max_chars=24000, ranker=None)`. The default engine uses retrieval.py tokenization, BM25, path, declaration and documentation bonuses. indexed_retrieval.py validates current bytes against stored chunks, redacts entire files before slicing, combines named ranges and uncovered disk windows, and validates returned selections. The original synchronous retrieve remains available. No raw DB content should cross a provider boundary. Index bodies and their embeddings are sensitive local data.

Illustrative local ranker only, with dummy scores and no model or semantic behavior:

```python
from app.services.retrieval_contracts import Candidate, RankedCandidate, Ranker
from app.services.grounding import retrieve_for_project

class ExampleRanker:
    def rank(self, question, candidates):
        return [RankedCandidate(c, 1.0 / (i + 1), "example")
                for i, c in enumerate(candidates)]

async def example(db, project, question):
    ranker: Ranker = ExampleRanker()
    return await retrieve_for_project(db, project, question, ranker=ranker)
```

- rank runs synchronously in a worker thread. It receives redacted immutable candidates and returns best-first results using the exact supplied objects and finite scores. Never move the caller's AsyncSession across threads. Preload project-scoped vector data asynchronously. A custom ranker replaces the default lexical ordering. For hybrid retrieval factor lexical scores into a shared helper or reconstruct lexical scoring over the same validated set, then combine scores before returning originals. The current Ranker interface supplies no precomputed lexical scores.
- Build future vectors from verified, permitted, redacted text. Bind to chunk_id plus model/version, dimensions and redaction/preprocessing policy. Recheck project, logical ID, current file hash, generation and chunk identity before accepting asynchronous work. Reject stale jobs. A changed chunk cascades embedding deletion on SQLite with foreign keys enabled. An unchanged chunk can survive new generations. Reject incompatible vectors on model or policy changes and deduplicate writes in application logic. No uniqueness guarantee per model is assumed.
- Disk windows can lack a chunk or symbol ID. Preserve their lexical coverage. A nonfresh index bypasses ranking and uses disk only. Never relax the eight-excerpt, three-per-file, 3,000-per-excerpt and 24,000-total limits. Keep E1 IDs, inclusive source ranges, file digests, completeness and citation rereads. A verified citation proves source correspondence only. Read [the ranking contract](PHASE_2_RETRIEVAL_CONTRACT.md) before changing this boundary. JSON vectors in SQLite are the only storage exercised here. PostgreSQL, pgvector, BERT and hybrid ranking remain unverified future work.

## Member 2 · Phase 4

Wrap existing interfaces in small project-scoped operations. Resolve project ownership with get_project_or_404. Find a function by stable ID via SymbolNode's (project_id, symbol_id) key after require_fresh. Use graph.get_graph for a bounded neighborhood, impact.impact_for_project for reverse reachability and grounding.retrieve_for_project for context. Keep grounding.validate_citations and dependency_context.select_target inside the consent-aware workflow. Preserve target generation and reference sites. Do not treat prompts or repository content as permissions.

Use changes.analyze and changes.propose to prepare suggestions. Preserve explicit step selection and file-by-file approval. Route authorized apply and revert through their existing APIs so optimistic conflicts, mutation invalidation and source validation remain effective. Never expose arbitrary DB queries, shell commands, raw paths or unrestricted writes as tools. Authentication, sandboxing, autonomous execution and Git automation are separate design work.

## Acceptance and next action

The [verification report](PHASE_2_TEST_REPORT.md) includes executable test commands, exclusions, limitations and migration evidence. The original M9 suite and the focused release checks are reported separately.

### Reproduce the inert fixture

From backend with the safety settings above, run the command below. The test imports temporary ZIP workspaces, exercises static analysis and uses a local fake for provider responses. It leaves the developer database alone.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_phase2_lifecycle.py
```

For a persistent UI demo, copy the six source strings from the test's `sources` dictionary into files with the matching names. Zip those files at the archive root, upload through New Project and choose Dependency Graph then Reindex project. Confirm fresh status, open Impact Analysis, load symbols and select billing.py / calculate_charge. Expect checkout as a direct caller, submit_order as an indirect caller and adjust as an outgoing dependency. The local M9-Payments project used different names and stays on the original machine.
