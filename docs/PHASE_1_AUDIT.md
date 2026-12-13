# StackPilot Phase 1 repository audit

13 December 2026 · Git base `40a330e` · Windows working tree

## Executive assessment

StackPilot runs as a local Next.js workspace backed by FastAPI, a filesystem and a relational database. Project import, editing, lexical retrieval, cited chat and reviewed file changes have real implementations. **Three independent representations of the same project** are the central integration problem. Indexing saves syntax-derived chunks, graph requests rescan imports with regular expressions, and chat and planning rank fresh text windows. A successful index currently improves neither graph accuracy nor model context.

The first priority is to retain dependency evidence and make index freshness observable. A graph UI rewrite or a vector database alone would leave the principal correctness problems in place.

## Scope and verification

Inspected the tracked inventory (84 backend files, 64 frontend files, two operational scripts and root configuration, manifests and documentation), traced routes through implementations and checked tests and local schema state. References are relative to the repository root. Within backend sections, `api/`, `services/`, `models/`, `database/` and `code_parser/` start at `backend/app/`. Line numbers refer to the audited working tree including the pre-existing three-line edit in `frontend/editor/MonacoSurface.tsx`. No app source or dependencies changed. Local project contents and credentials are excluded from this report.

| Check | Observed result |
|---|---|
| Backend environment | Python 3.13.15 from `backend/.venv`. `python -m pip check` found no broken requirements. This is an interpreted ASGI service with no separate application compilation step. |
| Backend suite | From `backend`, `python -B -m pytest -p no:cacheprovider -q` produced **1,342 passed, 3 skipped, 7 warnings** in 79 s. Warnings included SQLite expression-index reflection and deprecated test APIs. `backend/tests/conftest.py:19–106` redirects storage, disables providers and execution by default and runs real migrations. |
| Startup | FastAPI TestClient lifespan with isolated SQLite, runtime and workspace paths migrated an empty DB through 0004. GET `/health`, `/api/health` and `/openapi.json` each returned 200. This exercised ASGI startup and shutdown in process. |
| Frontend suite | Node 24.19.0, existing modules, `npm test` produced **393 passed in 10 files**. First temporary frontend-only copy missed the backend file read by `frontend/lib/editorSession.test.ts:234–239`. Repeating with that input restored passed without code changes. `npm run typecheck -- --incremental false` exited 0. |
| Production UI | `npm run build` completed with Next 14.2.15 on a network-enabled retry. Initial restricted build stalled and was stopped. `frontend/app/layout.tsx:2–15` requests Google fonts, a build-time network dependency. The specific stall cause was unconfirmed. `next start -H 127.0.0.1 -p 38179` served GET `/` with 200 and was stopped. |

Fresh temporary copies used the working frontend files and a junction to existing node_modules. This kept `frontend/scripts/copy-monaco.mjs:9–20` from replacing existing public assets. Temporary audit outputs were left outside the repository. No install, live provider call, real project launch, Docker build, PostgreSQL run, clean dependency rebuild or full browser workflow was performed. Passing tests establish the tested local paths only.

## Feature status

“Implemented” describes a complete path for the stated scope. “Partial” identifies a real path with missing integration or material correctness limits.

| Area | Status | Evidence and boundaries |
|---|---|---|
| Projects | Implemented for local use | `api/projects.py:182–337,394–544` creates starter workspaces, imports ZIP or GitHub archives, lists, opens and unregisters projects. Deletion preserves disk files. `services/workspace.py:60–114,193–333` checks names, paths, archives and GitHub URLs. Git import is a snapshot, with no ongoing branch sync. |
| Editor | Implemented for existing files | `frontend/components/WorkspaceView.tsx:129–329`, `frontend/editor/EditorPanel.tsx`, `MonacoSurface.tsx`, `frontend/lib/editorSession.ts` and `saveFlow.ts` maintain buffers and save state. `api/files.py:156–238,239 onward` uses content hashes and temporary-file replacement to detect conflicts. No general rename/delete file route. |
| Parsing and indexing | Implemented manual API, partial platform integration | Real Tree-sitter visitors, SHA-256 incremental skips, file/chunk persistence and metrics. No frontend index client, automatic invalidation, durable job queue or downstream semantic reader. |
| Dependency visualization | Partial | Real files and estimated links feed a clickable SVG. Missing reliable resolution, symbol references, reverse traversal, cycle analysis and completeness reporting for real projects. |
| Grounded Q&A | Implemented conditionally | Real retrieval, provider adapters, citation checks, persistence and history. Requires consent and configured provider. Each question stands alone. No conversational context reasoning or vector search. |
| Impact and edits | Partial impact, implemented review/apply/revert within a live process | Model suggests impact and risk. Backend validates target files and edits. No computed transitive impact, durable undo, automated compile/test gate or guaranteed multi-file transaction. |
| Preview and run | Implemented for supported local plans | Static serving, opt-in process management and proxying exist. Framework detection is heuristic. Host execution provides no OS-level isolation. |
| Authentication, autonomous agents, embedding retrieval | Missing | No authenticated user/ownership dependency on mounted project routes. `backend/app/{rag,agents,tools}/__init__.py:1` each contains a description only. JWT and embedding settings alone provide no such service. |

### Live versus illustrative frontend

- `frontend/app/page.tsx:9–69` distinguishes sample and real selections. `frontend/components/DashboardView.tsx:5–36,81–106` calls getProjects and separately offers an offline demo. Its line 68 claim that graph and impact only run on the sample contradicts the live workspace.
- `frontend/components/WorkspaceView.tsx:540–604` mounts AICopilotPanel, RealProjectGraph, RealImpactView, RealPreviewView and LivePreview for the corresponding real workflows. The sample uses LayerGraph, ImpactAnalysis and ModificationPreview. `frontend/lib/sampleScenario.ts:114–321,362–376,499 onward` embeds order/customer files, layers, tests and customer_id rename impacts. Sample diffs are illustrative.
- `frontend/components/DependencyGraph.tsx:50–91,219–276,351–409` initializes INITIAL_NODES and INITIAL_EDGES. Its cycle and impact controls are independent of the real graph. `frontend/components/IndexingProgressModal.tsx:19–45` increments fixed counters with a timer. Neither is the live workspace data source.
- `frontend/app/layout.tsx:17–21` advertises autonomous coding and sandboxed testing beyond observed capabilities. Default mock provider means unavailable AI, with no fabricated grounded response.

## Backend and API contract

`backend/app/main.py:24–45,53–109` coordinates runner cleanup, schema readiness, middleware and router mounting. `api/routes.py:14–53` registers seven subrouters. `api/deps.py:9–16` resolves ID first, then name. Let **P** mean `/api/projects/{project_id}`. Pydantic schemas live beside handlers. The apparent `/items` route near `api/projects.py:39–61` belongs to starter source text.

| Routes | Handler or schema evidence |
|---|---|
| GET `/health`, `/api/health`, `/api/info` | `api/routes.py:27–53` health_check, detailed_health, system_info |
| GET/POST `/api/projects`, GET/DELETE P, POST `/api/projects/upload`, `/api/projects/git` | `api/projects.py:182–236,254–350,394–544` ProjectCreateRequest, ProjectResponse, GitImportRequest. File counts measured on disk, last index formatted as text or Pending. |
| GET P`/files/tree`, GET/PUT P`/files/content` | `api/files.py:37–70,239,246,292` TreeNode, FileContentResponse, FileSaveRequest (path, content, base_sha256), FileSaveResponse |
| POST P`/index`, GET P`/index/status` | `api/indexing.py:19–84` IndexJobResponse reports counts, errors and timing. trigger_project_indexing awaits completion. Busy project returns 409. |
| GET P`/graph` | `api/projects.py:545–548` get_project_graph returns a dictionary. `frontend/lib/api.ts:170–190` defines GraphNode, GraphLink, ProjectGraphData and getProjectGraph. |
| POST P`/chat`, GET P`/chat/status`, GET/DELETE P`/chat/history` | `api/chat.py:24–82,124–217` ChatRequest, Citation, PlanStep, ChatResponse, ChatStatus. History is a list of dictionaries. |
| POST P`/changes/analyze`, `/propose`, `/apply`, `/revert` under the same changes prefix | `api/changes.py:12–73` AnalyzeRequest, ProposeRequest with PlanStep list, ApplyRequest with proposal_id and paths, RevertRequest with proposal_id. ChangeError maps to HTTP errors including 409 conflicts and 422 unusable edits. |
| GET P`/preview-info`, P`/preview/{path:path}` | `api/preview.py:32–43`, `services/preview.py:53–103 onward` resolve_served_file and describe_project |
| GET P`/run`, POST P`/run/start`, P`/run/restart`, P`/run/stop`, HTTP and WebSocket P`/app/{path:path}` | `api/run.py:43–69,104,126`. Start/restart return 202. HTTP proxy excluded from OpenAPI. |

Graph and change outputs lack explicit response models. `frontend/lib/api.ts:359–434,443–506` maintains separate TypeScript shapes. Add contract tests before changing either side. WorkspaceView line 329 passes a name to useChangeFlow while other calls use IDs. The fallback resolves common cases but canonical IDs avoid ambiguity.

## Parsing, persistence and retrieval

### Tree-sitter

`backend/app/code_parser/parser.py:15–68` maps lowercase path suffixes to cached Language and Parser objects. parse_file (159 onward) reads bytes. parse_source (69–156) accepts bytes or UTF-8 encoded strings, handles empty input, parses a whole file, reads root.has_error and dispatches recursive visitors even for a recoverable syntax error. Parser/extraction failures return structured errors. No prior tree or edit ranges are supplied. Incrementality is at file level.

`code_parser/models.py:6–42` defines SymbolKind, CodeSymbol (one-based inclusive lines, optional parent, signature and docstring), ImportReference (module, names, alias, wildcard, line) and ParsedFile. These are dataclasses. ORM models live separately.

| Language | Parser and extractor | Index coverage |
|---|---|---|
| Python | `.py`, extract_python_symbols_and_imports in `code_parser/languages/python.py:12–124 onward`. Import/from statements, classes, functions, methods, docstrings. | Yes |
| TypeScript and TSX | `.ts` and `.tsx` use separate grammars. extract_typescript_symbols_and_imports in `code_parser/languages/typescript.py:27–188 onward` handles static imports, classes, interfaces, aliases, functions, methods and variable-bound arrows/functions. | Both |
| JavaScript and JSX | `.js .jsx .mjs .cjs` share the JS grammar and TS visitor. Grammar support does not imply require or dynamic-import resolution. | Only .js and .jsx |
| Go | `.go`, extract_go_symbols_and_imports in `code_parser/languages/go.py:20–114 onward` covers imports, types, structs, interfaces, functions and receiver methods. | Yes |

`api/files.py:74–93` additionally labels JSON, Markdown, Rust, Java, SQL, HTML, CSS, text, YAML and TOML for display. These labels and generic text retrieval do not provide AST support. JSON can appear as a graph node. No cross-file identifier binding, call graph or type checker was found.

### Index lifecycle and database

1. `services/indexer.py:44–102,117–181` filters prohibited names, ignored paths, links/reparse points, extensions and sizes. Caps are 512 KiB per file, 2,000 files and 20 MiB per scan. Status and project locks are process-local.
2. index_project_workspace (184–257) loads ProjectFile rows, reads candidates, skips NUL bytes and compares SHA-256. Matching hash plus at least one chunk skips parsing. A parser change alone cannot invalidate that cache. Root syntax errors can yield syntax_valid false with error unset. The warning condition requires both invalidity and an error string.
3. Lines 259–295 slice decoded lines per symbol, retaining kind, name, parent, signature, docstring and language. Enclosing classes and methods can overlap. Only nonblank files without symbols receive a whole-module chunk with import count and up to 20 module names. Imports in ordinary symbol-bearing files are discarded as structured evidence.
4. Lines 296–358 upsert ProjectFile, replace changed CodeChunk rows with fresh UUIDs and ordinal chunk_index, flush and commit per file. Later cleanup removes unprocessed rows when scan_complete is true. A read error can leave a previously present path unprocessed even after complete enumeration. Separate failed paths from confirmed deletions. Partial commits can mix generations. Success sets Project.is_indexed and last_indexed_at. A later edit or failed run can leave the previous success flag visible.
5. `models/project.py:13–84` defines Project and ProjectFile. `models/code_chunk.py:9–64` ties each CodeChunk to (file_id, project_id), enforces unique (file_id, chunk_index), and stores source text and JSON metadata. Embedding (65 onward) has dimensions, JSON vector and unique (chunk_id, model_name). Cascade deletion invalidates dependent rows. No embedding producer, similarity query or public chunk lookup was found. Runtime chunk reads in indexing check counts. ORM relationships expose records, but chat, graph and changes never query them.

`models/conversation.py:9,37 onward` defines Conversation and Message. `models/base.py:13–39` normalizes timestamps. `database/connection.py:25–40` enables SQLite foreign keys and checks connectivity. `database/migrations.py:36–77` upgrades empty databases and rejects existing unversioned or behind-head schemas at startup. `backend/alembic/env.py:26–68` configures migration connections.

| Under `backend/alembic/versions/` | Upgrade |
|---|---|
| `0001_baseline.py:16–61 onward` | projects, project_files, conversations, messages |
| `0002_project_metadata_and_integrity.py:23–57 onward` | metadata, duplicate preflight, case-normalized project name and project/path uniqueness |
| `0003_message_grounding.py:21–29` | nullable message status and grounding JSON |
| `0004_code_chunks_and_embeddings.py:17–81` | composite file identity, code_chunks, embeddings, cascade constraints and unique indexes |

Read-only SQLite inspection found those six domain tables and alembic_version at **0004** in `backend/stackpilot.db`. The separate root `stackpilot.db` had no tables. Verify the configured URL before maintenance. Reuse `scripts/backup.py:150,206` verify/restore and `scripts/phase3_cutover_checks.py:99–112` workspace checks for migration rehearsals.

### Retrieval and chat

`services/retrieval.py:94–118,159–280,343–377,410–512,531–727` implements retrieve over disk. It filters paths, generated and binary files, redacts likely secrets, creates temporary _Chunk windows using code/document anchors and ranks with BM25-style term scores plus path, definition, explicit mention and documentation bonuses. Defaults include 40-line windows at stride 30 for longer content. Limits include 256 KiB per file, 2,000 files, 8 MiB scanned, 8 excerpts, 3 per file and 24,000 characters. This can see recent edits and documents outside AST coverage. Large projects can be truncated differently at each stage.

`services/grounding.py:171–292,318–370 onward` parses structured output, checks citation ranges and hashes against excerpts and current files, and distinguishes stale or invalid references. answer_grounded checks send_blocker before retrieval, offloads retrieval and bounds provider time. `services/llm.py:82–140,158–198 onward` supports OpenAI, Groq and Gemini. `api/chat.py:138–217` scopes conversations to projects and persists messages, citations and grounding. Mode values agent/chat/review and empty plan_steps do not implement an agent loop. Citation validity establishes provenance, not the truth of every inference.

**Privacy implication.** Indexing stores raw source slices behind filename filters. Retrieval applies content redaction separately. Preserve consent, filtering, redaction and fresh hash checks before exposing indexed snippets to a model. A direct replacement of retrieve with a database SELECT would lose those protections.

## Graph correctness

GET P`/graph` calls `backend/app/services/workspace.py:334–424` build_project_graph directly inside the async handler. It walks the workspace, assigns relative path IDs and guesses entry/api/model/service/component/module from substrings. It reads entire files, considers the first 80 lines, emits importer → target links and deduplicates pairs.

| Finding | Consequence |
|---|---|
| Only previously encountered node_ids participate in matching (346–405). | A dependency visited later disappears. With self-links excluded, all edges point backward in discovery order, so even a genuine cycle cannot survive. |
| The first branch accepts every line beginning with import. The following JS/TS elif also requires import (383–405). | The JS/TS branch is unreachable. A named JS import can be missed entirely, and a default binding can be mistaken for a module. Python dotted-name substring matching can select unrelated paths. No Go package resolver exists. |
| Read errors are suppressed. Nodes and links are independently sliced to 60 and 80 while summary counts use full totals (406–424). | Links can point outside the returned node set. Ordering, missing files and truncation are opaque to consumers. |
| File reads occur during request processing without the indexer's full eligibility and byte budget. | Repeated synchronous I/O and candidate comparisons can block the event loop. File-link handling and exclusions diverge from retrieval. |

`frontend/components/RealProjectGraph.tsx:28–75,125,276–278` fetches on project ID change, computes four columns from server types and opens a selected path. Fetch failure has no dedicated error assignment in the loading effect. Reuse selection, layout and navigation. Add explicit empty, failed, stale and truncated states and refresh by index revision. RealImpactView's graph button changes tabs without providing a dependency traversal.

## Impact, proposals and execution

1. `frontend/lib/useChangeFlow.ts:20–57,65–154` owns request, notes, stage, selected steps, approved paths, proposal and undo state. Generation checks discard outdated async results. `frontend/components/RealImpactView.tsx:20–61,196–205` gates model access and advances to review. RealPreviewView receives the same flow in WorkspaceView line 604.
2. `services/changes.py:45–62,190–310` analyze sends a bounded file list (150) and up to six matching excerpts (9,000 characters) to a model. It filters invented or disallowed paths, flags redacted files, validates actions and deduplicates steps. Direct/indirect labels, explanations, questions and low/medium/high risk are model judgments. Checking that a file exists cannot establish a dependency. The UI wording about sending only excerpts omits the path list.
3. propose (`services/changes.py:320–398,421–549`) rechecks selected modify/create steps, supplies whole small files or matching windows, prepares new content and diffs, and reports skipped work. _apply_edits (398–420) requires nonempty old text matching exactly once per sequential replacement. Limits include eight plan steps and 20 edits per file. This is text editing without AST rewrite, rename or delete operations.
4. FileChange and Proposal (75–122) retain originals and hashes in memory with a 3,600-second TTL and 50-proposal cap. _apply_sync and apply (592–647) preflight approved paths, check hashes and use exclusive creation or replace_existing_file. Rollback is best effort. A failed undo is logged even though the returned error claims nothing changed. _revert_sync and revert (648 onward) guard against subsequent edits before restoring originals or removing created files. Restarts, expiry and worker changes can break continuity. No durable journal, test execution or index refresh is attached.
5. `services/runner.py:179–304,342–399,415–516,539–685,712 onward` detects custom stackpilot.json commands first, then Python (including FastAPI, Flask, Django), Go or Node plans. It manages environment, ports, install fingerprints, subprocesses, logs, shutdown and origin rewriting. `frontend/components/LivePreview.tsx` consumes the preview/run client. Running a project can invoke its own install and start commands on the host. Keep opt-in execution separate from code analysis and require isolation before handling untrusted workloads.

## Configuration and operational risks

- `package.json:6–12` delegates to frontend scripts and a Windows PowerShell backend command. `frontend/package.json:5–38` and package-lock.json specify Next 14.2.15, React 18, TypeScript 5, Tailwind 3, Monaco 0.52, @monaco-editor/react 4.7, lucide-react and Vitest 2. Graph rendering uses React/SVG. `frontend/services/api.ts:23–49` defaults health/info to localhost while `frontend/lib/api.ts:1` defaults projects to 127.0.0.1.
- `backend/requirements.txt:2–16` pins FastAPI 0.141.1, Uvicorn 0.53.0, Pydantic 2.13.5, pydantic-settings 2.15.0, SQLAlchemy 2.0.54, Alembic 1.20.0, aiosqlite, asyncpg, httpx, python-dotenv, tree-sitter 0.26.0 and Python 0.25.0, TypeScript 0.23.2, JavaScript/Go 0.25.0 grammars. `requirements-dev.txt` adds pytest 9.1.1 and pytest-asyncio 1.4.0. Runtime and dev lock files exist. `backend/Dockerfile:1–24` installs requirements.txt.
- `backend/app/config.py:7–58` defaults to backend SQLite, loopback, a 2 MiB editor limit, 50 MiB archive, 200 MiB expanded and 5,000 entries. ALLOW_SENDING_CODE_TO_PROVIDER and ALLOW_RUNNING_PROJECT_CODE default false. Keep single-user loopback scope while authentication is absent. In-memory runs, locks and proposals assume one backend process.
- `docker-compose.yml:3–69` uses PostgreSQL 16 with a pgvector image and loopback-published ports. Embedding.vector is JSON. No vector extension migration, distance index or semantic ranking was found. `frontend/Dockerfile:16–41` starts npm start, whose package script forces 127.0.0.1 inside the container despite HOSTNAME=0.0.0.0. This likely prevents published-port access. NEXT_PUBLIC_API_URL is supplied at runtime while browser code is built earlier. Confirm the compiled API origin and CORS together in Compose.

## Test evidence and Phase 2 sequence

`backend/tests/test_code_parser.py:14 onward` covers language recognition and extraction. `test_indexer.py:96–343 onward` covers multilingual indexing, fallback, repeat runs, updates, deletions, exclusions, status, contention and read failures. Other relevant suites include test_migrations.py, test_integrity.py, test_retrieval.py, test_grounding.py, test_citation_validation.py, test_chat_grounded_flow.py, test_changes.py, test_file_conflicts.py, test_preview.py, test_run.py and import/isolation tests. `frontend/lib/` includes api, realViews, honesty, livePreview, chatGrounding, chatIntegration, editorSession, editorWiring, monacoCancellation and saveFlow tests. Some read source text or render components without a browser. No backend graph correctness tests appeared in the repository search.

| Order | Reuse and deliver | Acceptance check |
|---|---|---|
| 1. Capture current behavior | Add graph fixtures and client/server contract tests before replacing heuristics. Reuse isolated pytest projects and Vitest. | Reversed discovery order, mutual imports, duplicate basenames, JS aliases, late imports and over-limit projects have explicit expected outcomes. |
| 2. Establish index freshness | Extend ProjectFile, parser visitors and index_project_workspace. Add a migration after 0004 for stable symbol/import evidence and revision tracking. Unify file policy, retain failed paths, invalidate on save/apply/revert and detect external changes. Wire real status to the UI. | Unchanged files skip safely, parser upgrades force rebuild, partial scans expose stale state, and failed reads preserve previous evidence. |
| 3. Resolve and serve dependencies | Collect all nodes first, then resolve language-specific imports with locations, unresolved reasons and reverse indexes. Reuse getProjectGraph and RealProjectGraph with typed paginated or scoped responses. | Deterministic edges, real cycles, no dangling IDs and explicit completeness. Test Python packages, TS/JS module conventions and Go package boundaries separately. |
| 4. Compute impact | Traverse reverse dependencies from selected files/symbols. Show evidence paths and distinguish inferred suggestions. Feed these into existing analyze, RealImpactView and useChangeFlow. | Direct and transitive impacts are reproducible offline and linked to source. Model suggestions remain separately labeled. |
| 5. Integrate retrieval and edits | Blend fresh indexed symbols with lexical retrieval, preserving privacy and citations. Reuse proposal validation and hash guards. Add durable recovery and opt-in isolated verification. Evaluate embeddings only against measured retrieval gaps. | Test stale citations, redaction, multi-file rollback failures, restart recovery and editor → apply → reindex → revert in a browser. |

Before broader deployment, test Compose networking and PostgreSQL migrations, then address authentication, project isolation and shared job ownership. Phase 1 ends with this report. No Phase 2 changes were made.
