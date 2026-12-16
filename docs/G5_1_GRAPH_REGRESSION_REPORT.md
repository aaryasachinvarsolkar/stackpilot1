# G5.1 Developer graph recovery

Verified on 16 December 2026 on feature/architecture-graph after the owner restarted the ADMIN backend. No additional restart or replacement was performed. The listener on 127.0.0.1:8000 (PID 8744) returned healthy. The frontend on 127.0.0.1:3000 (PID 25972) returned HTTP 200. OpenAPI registered GET /api/projects/{project_id}/architecture and required parser 6 and resolver 3. Alembic remains at 0006.

The deployed API and read-only database checks agreed on every project ID, version and published generation. The developer database is `C:\Users\ADMIN\Documents\PROJECT\stackpilot1\backend\stackpilot.db`. All workspaces are under its sibling `workspaces` directory.

## Live recovery

All 14 originals required recovery. Each POST completed and its status and graph projections were checked before the next POST. M9 was also verified in Chrome before proceeding. NeuraWebCrafters-GenAI was incompatible at 5/2 and required rebuilding. The last row below is the new upload, automatically indexed without a manual POST. The 14 originals finished with 12 fresh and 2 partial indexes, no failed indexes and no parser infrastructure errors.

Counts use project-wide API totals. Files and Functions show nodes / directed relationship groups. Functions includes module symbols. Architecture shows facts / directed relationships before visual grouping. Browser cards, displayed edges and bounded inventory counts can be smaller.

| Project | Status | Parser/resolver | Files | Functions | Architecture | Coverage and limitations |
|---|---|---|---:|---:|---:|---|
| M9-Payments | fresh | 6/3 | 7 / 3 | 17 / 9 | 10 / 6 | 7/7 eligible. 17/9 baseline preserved. |
| aquaguard-main | partial | 6/3 | 69 / 58 | 234 / 232 | 202 / 165 | 67/68 eligible. frontend/app.js line 287, column 1 syntax error. Files default view loads 60/69. |
| Chatbot-X-Song-Recommender | fresh | 6/3 | 2 / 0 | 17 / 0 | 15 / 0 | 2/2 eligible. No resolved internal connections. |
| Attendance-Management-system-using-face-recognition | fresh | 6/3 | 49 / 7 | 226 / 38 | 238 / 61 | 46/46 eligible. No file failures. |
| Theft-Detection-Using-Face-Recognition | fresh | 6/3 | 3 / 0 | 6 / 3 | 3 / 0 | 3/3 eligible. No cross-file links. |
| wildsight | partial | 6/3 | 46 / 2 | 201 / 69 | 206 / 75 | 37/38 eligible. frontend/src/App.jsx line 1354, column 113 syntax error. |
| G2-Mixed-Upload | fresh | 6/3 | 5 / 1 | 10 / 2 | 6 / 2 | 5/5 eligible. GET /api/inventory has no matching route. |
| G2-React-Upload | fresh | 6/3 | 4 / 3 | 9 / 4 | 4 / 1 | 4/4 eligible. No file failures. |
| G2-Python-Upload | fresh | 6/3 | 3 / 2 | 6 / 4 | 3 / 2 | 3/3 eligible. No file failures. |
| NeuraWebCrafters-GenAI | fresh | 6/3 | 69 / 60 | 219 / 133 | 228 / 78 | 61/61 eligible. Rebuilt from 5/2. Files overview is bounded. |
| phase3-test | fresh | 6/3 | 2 / 0 | 4 / 0 | 3 / 1 | 2/2 eligible. No cross-file links. |
| e-commerce-api | fresh | 6/3 | 2 / 0 | 3 / 0 | 1 / 0 | 2/2 eligible. No cross-file links. |
| auth-microservice | fresh | 6/3 | 4 / 0 | 9 / 0 | 4 / 0 | 3/3 eligible. No cross-file links. |
| task-manager-service | fresh | 6/3 | 8 / 0 | 15 / 1 | 15 / 7 | 8/8 eligible. No cross-file links. |
| tidal-ledger-g51 | fresh | 6/3 | 4 / 1 | 12 / 4 | 20 / 10 | 4/4 eligible. Automatic ZIP generation 1. |

### Baseline comparison

The pre-deployment backup and current database contain identical sets of symbol IDs, edge sites (source, target, kind, line, column and binding slot), and grouped relationships for each of the 14 originals. No symbol or edge site was lost. Aquaguard's 260 stored sites represent 232 distinct directed groups. Wildsight's 92 represent 69, and Neura's 153 represent 133. These are the same counts obtained by grouping the backup. Partial publication excludes failed-file evidence. A visible file in inventory need not have a successful parse. No connections were added to make disconnected graphs look complete.

### Browser evidence

Chrome used the actual developer frontend. All three modes rendered cards for each of the 14 original projects and the new ZIP. Screenshot links cover the three priority recoveries and the upload. M9's process_payment opened payments.py lines 4-5 in Monaco. For the new ZIP, reserve opened api.py lines 10-11. The two code captures show those source views.

| Project | Files | Functions | Architecture | Source |
|---|---|---|---|---|
| M9-Payments | [View](g51-screenshots/m9-files.png) | [View](g51-screenshots/m9-functions.png) | [View](g51-screenshots/m9-architecture.png) | [View](g51-screenshots/m9-source.png) |
| aquaguard-main | [View](g51-screenshots/aquaguard-files.png) | [View](g51-screenshots/aquaguard-functions.png) | [View](g51-screenshots/aquaguard-architecture.png) | - |
| Chatbot-X-Song-Recommender | [View](g51-screenshots/chatbot-files.png) | [View](g51-screenshots/chatbot-functions.png) | [View](g51-screenshots/chatbot-architecture.png) | - |
| tidal-ledger-g51 | [View](g51-screenshots/upload-files.png) | [View](g51-screenshots/upload-functions.png) | [View](g51-screenshots/upload-architecture.png) | [View](g51-screenshots/upload-source.png) |

## New imports

**Live developer frontend ZIP.** Created a previously unseen four-file React, TypeScript, FastAPI, Pydantic and SQLAlchemy source fixture. Chrome submitted tidal-ledger-g51.zip through New Project and Upload ZIP. It reached fresh generation 1 automatically, with 4/4 eligible files. The new project ID is 769fa3b2-ee43-4390-8086-4ac911d85718. The persistent directory backend/workspaces/769fa3b2-ee43-4390-8086-4ac911d85718 contains four byte-for-byte matches to the ZIP. The developer database now holds 15 projects.

The architecture view displayed 14 cards for 20 facts and 9 connectors carrying 10 relationships. Harbor calls useBerths. The nested useBerths.check function issues POST /harbor/berths, which resolves to the matching FastAPI route handled by reserve. The handler calls remaining and references BerthCount as both request and response. Dock maps to docks, with id and capacity fields. No handler-to-ORM edge was inferred. There were no unresolved architecture requests.

**Live GitHub in isolated storage.** The first network-restricted attempt returned 502. With authorized network access, the actual GitHub import handler fetched pypa/sampleproject from GitHub, returned 201 with origin git and status queued, and published fresh 6/3 automatically. All 5 eligible files were indexed. Graph totals were Files 5/0, Functions 12/1, Architecture 7/1. This used an in-process API client with a disposable database and workspace. It did not create another developer project. The earlier mocked GitHub test was separate. Imported code was never executed.

## Preservation audit

- All 14 original project IDs, names, workspace paths and directories were retained. The database snapshot and live database matched row-for-row for all 4 conversations and 58 messages. SQLite integrity_check returned ok and foreign_key_check returned zero rows.
- The sandbox saw 197 files before recovery. All 197 SHA-256 hashes matched afterward. An ADMIN-readable audit enumerated 422 original files. All 252 stored source hashes from the G5.1 snapshot matched. The earlier G24-deploy-20261216-033948 manifest also matched all 335 files it covered in the current original workspaces. These checks overlap.
- Combined, the historical hashes cover 381 of 422 files. The remaining 41 are unsupported Attendance files. Their paths and sizes are covered by the identical pre/post index manifest 9e8defa5f50077a6ba6b909f4574d9c2726fef9d8c5189ea631344dd4fd959b3. None had modification times after the backup. There was no prior byte hash available for those 41. No original source edits were performed.
- No deletion, re-upload of originals, new migration, dependency installation, external model call, change to MonacoSurface.tsx, commit, push or G6 work was performed. git diff --check passed with line-ending notices.

## Manual verification

1. Open http://127.0.0.1:3000 and choose M9-Payments. In Dependency Graph, switch through Files, Functions and Architecture. Verify 7/3, 17/9 and 10/6 respectively. Click process_payment and choose Open source.
2. Open aquaguard-main and wildsight. Confirm Partial and one failed file each. In Chatbot-X-Song-Recommender verify the disconnected cards.
3. Open tidal-ledger-g51 and search Architecture for /harbor/berths. Check the request, route and handler separately. Select reserve and inspect both schema rules.
4. To read the current graph totals for any of these projects, change the PowerShell project name below. No reindex request is necessary.

~~~powershell
$api = 'http://127.0.0.1:8000/api/projects'
$project = (Invoke-RestMethod $api) | Where-Object name -eq 'M9-Payments'
$url = "$api/$($project.id)"
Invoke-RestMethod "$url/index/status" | Select-Object freshness,generation,parser_version,resolver_version,coverage
foreach ($view in @('graph?level=file','graph?level=symbol','architecture')) {
    (Invoke-RestMethod "$url/$view").meta | Select-Object level,total_nodes,total_links,freshness,generation,truncated
}
~~~

## Historical diagnosis before deployment

On 2026-12-16, port 8000 belonged to DESKTOP-JBL410N\ADMIN, Uvicorn PID 15504, parent 5732, started 17:40:31 IST with the repository virtual environment and no reload flag. The worker and version modules changed at 17:48:23 and the project API changed at 17:56:16. Health was healthy. The running OpenAPI exposed the old graph endpoint and lacked the architecture GET. Port 3000 belonged to the ADMIN Next.js process 25972.

The live file projection classified the persisted parser 5/resolver 2 NeuraWebCrafters-GenAI generation as fresh and the parser 4/resolver 2 Attendance generation as needs_reindex. The loaded coordinator therefore matches G3. The three failed records retain their prior 4/2 publication versions because the failed attempts never published.

Before the fix, a real spawned worker parsed a one-function Python fixture. Passing its JSON response through the G3 validator from 6b20b1a reproduced ValueError('parsed_file_contract_mismatch') and the identical generic infrastructure error. The parser 4 validator from c651f37 also rejected it. The matched G4 validator accepted it. The historical log suppressed the underlying message, so the precise exception text comes from reproduction. No imported project code was run.

The original protocol 1 startup handshake lacked parser identity. The worker echoed the request version, while dataclass serialization emitted the fields of the newer parser on disk. The G3 coordinator accepted architecture but rejected the new constructor_calls key on exact shape validation. G4 also adds start_column inside architecture facts. G2 lacks architecture altogether. The resolver executes in the coordinator after parsing. It cannot cause this response validation failure. Architecture route registration was absent because the old process had already imported its router.

## External SQLite snapshot

- C:\Users\ADMIN\AppData\Local\StackPilotBackups\20261216-G51-182536\stackpilot.db
- verification.json in the same directory records IDs, availability, versions and counts.
- SHA-256 3ff54f14050a50fe1e521691f0dce6d9e6b1d3c0b013afaefc1b40fbcac3eb99
- Read-only source connection and SQLite online backup. Integrity check ok, zero foreign key violations, Alembic 0006. 14 projects, 14 readable workspace directories, 4 conversations and 58 messages. This is a database snapshot only.

The following are retained database rows from the snapshot. File counts are project_files, symbols are symbol_nodes and edges are symbol_edges. These are historical counts, not newly verified graph responses. Live status reflects the running 5/2 version check. All 11 previously fresh or partial publications have older versions than 6/3.

| Project | ID | Live status | Stored parser/resolver | Files | Symbols | Edges |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Attendance-Management-system-using-face-recognition | 071c1d36-a1e1-41c2-874f-7c110a9fea4d | needs_reindex | 4/2 | 46 | 226 | 42 |
| Chatbot-X-Song-Recommender | 4d1426fb-2249-4a73-bcd5-2bcc320d55a4 | failed | 4/2 | 2 | 17 | 0 |
| G2-Mixed-Upload | c9af9c81-b5a1-4dbf-b182-2f350690efaf | needs_reindex | 1/1 | 5 | 10 | 2 |
| G2-Python-Upload | b710fa11-4365-47d0-871d-d525043f9545 | needs_reindex | 1/1 | 3 | 6 | 4 |
| G2-React-Upload | c215c82e-8e3f-4507-b9dd-49c390de19ee | needs_reindex | 1/1 | 4 | 9 | 4 |
| M9-Payments | 893ecf13-0900-4a5e-be17-12c1cc932232 | failed | 4/2 | 7 | 17 | 9 |
| NeuraWebCrafters-GenAI | 72509e3f-6bb8-4974-a220-dfb14ac87e6f | fresh | 5/2 | 61 | 219 | 153 |
| Theft-Detection-Using-Face-Recognition | 4c408fc5-c55b-4451-bb5e-2d7eb4cdb1c2 | needs_reindex | 1/1 | 3 | 6 | 7 |
| aquaguard-main | 39e5b2da-229b-49fb-83fc-392326087e12 | failed | 4/2 | 68 | 234 | 260 |
| auth-microservice | e0b23a1c-9ee2-4aa5-bc67-4c547c75ab80 | needs_reindex | 1/1 | 3 | 9 | 0 |
| e-commerce-api | de9c9451-dca5-48a9-ad0f-c3740a6e0eff | needs_reindex | 1/1 | 2 | 3 | 0 |
| phase3-test | 8d5922eb-fdb7-4a30-aaf0-56a15608c362 | needs_reindex | 1/1 | 2 | 4 | 0 |
| task-manager-service | 8c421f17-5b3f-4253-9ba5-381658112dff | needs_reindex | 1/1 | 8 | 15 | 1 |
| wildsight | 984687ed-334e-4ef3-9764-c64efbbb05fa | needs_reindex | 4/2 | 38 | 201 | 92 |

## Reliability changes

- Protocol 2 advertises the independently loaded parser version before dispatch. The worker validates the request version. An incompatible worker is discarded with a bounded restart diagnostic. Validation still fails closed. Shared parser 6 and resolver 3 remain unchanged.
- Both ZIP and GitHub imports use the existing automatic index queue. Matched versions publish normally. No automatic retry of incompatible code or silent acceptance of unknown fields was added.
- Discovery previously initialized coverage_complete from scan errors before parsing. Failure persisted that provisional flag even though the status API set scan_complete false. The failed records show 7, 68 and 2 eligible files for M9, Aquaguard and Chatbot respectively, each with zero successes and zero file failures. The failure occurred at coordinator level.
- Coverage now starts false. Rollback clears successful coverage. The status API normalizes historical records read-only in its response and reports the required versions beside published versions. UI guidance distinguishes a version upgrade, infrastructure failure, stale source, partial publication and an indexed graph without connections. Retrieval and embedding freshness rules were left intact.

## Focused verification before deployment

21 backend tests and 3 frontend status tests passed. TypeScript and git diff --check passed. The tests used disposable storage, a mocked GitHub archive and no external AI provider. An unseen React/FastAPI ZIP automatically published fresh and the new OpenAPI contained the architecture GET. Files returned 2 nodes and 0 relationships, Functions 6 and 1, Architecture 8 and 4. All three endpoints returned 200 at the same generation.
