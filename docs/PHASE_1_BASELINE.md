# Phase 1 verification baseline

**Recorded 13 December 2026 · StackPilot · Windows · Git base `40a330e`**

These are the results already collected for [the Phase 1 audit](PHASE_1_AUDIT.md). No checks were rerun to prepare this baseline. The audited working tree included an existing three-line change in `frontend/editor/MonacoSurface.tsx`. Preserve it. The measurements describe that working tree with installed dependencies.

## Recorded checks

| Area | Environment and procedure | Recorded outcome |
|---|---|---|
| Python dependencies | Python 3.13.15 in `backend/.venv`, `python -m pip check` | No broken requirements |
| Backend regression suite | From `backend`, `python -B -m pytest -p no:cacheprovider -q` | **1,342 passed, 3 skipped, 7 warnings** in 79.05 seconds. Warnings included expression-index reflection and test API deprecations. The captured summary did not establish individual skip reasons. |
| Backend lifespan | FastAPI TestClient, isolated SQLite, workspace and runtime directories | Empty schema migrated to 0004. GET `/health`, `/api/health` and `/openapi.json` each returned HTTP 200. Shutdown completed. |
| Local schema | Read-only inspection of SQLite files | `backend/stackpilot.db` had projects, project_files, conversations, messages, code_chunks, embeddings and alembic_version at **0004**. Root `stackpilot.db` contained no tables. Neither was upgraded. |
| Frontend regression suite | Node 24.19.0, installed modules, `npm test` from temporary frontend copy | **393 passed across 10 test files**. First run passed 392 and failed one because the copy lacked `backend/app/api/files.py`, read by `frontend/lib/editorSession.test.ts:234–239`. Restoring that input resolved the failure without a code change. |
| TypeScript | `npm run typecheck -- --incremental false` | Exit 0 |
| Frontend production build | Next.js 14.2.15, `npm run build` | Initial restricted attempt stalled and was stopped. Network-enabled retry succeeded, generating four static pages. Google Fonts are imported in `frontend/app/layout.tsx:2–15`. The cause of the stall was not established. |
| Frontend start | `next start -H 127.0.0.1 -p 38179` against the successful build | GET `/` returned HTTP 200. Temporary server stopped. |

Temporary frontend copies used a junction to existing node_modules. This isolated the Monaco prebuild copy from existing public assets. The backend is interpreted. Startup, dependency consistency and tests were the backend build-readiness checks.

## Checks outside the evidence

- No clean installation, lockfile reproducibility check, standalone lint run, production Python packaging or separate Uvicorn socket smoke test.
- No Docker/Compose build, PostgreSQL migration run, production deployment, backup restoration of the developer database or upgrade of real data.
- No live AI provider calls, real user project launch, browser-driven end-to-end editing session, large-repository performance measurement or accuracy benchmark for graph, impact or retrieval.
- The suite used temporary fixtures. `backend/tests/conftest.py:19–106` disables sending and execution by default. Some existing tests override settings, including `backend/tests/test_run.py:60,278` for synthetic runner projects. The historical suite result is not evidence that all tests ran with those switches permanently off.

## Regression rule for Phase 2

Keep all existing assertions except expectations legitimately changed by the new migration head or explicitly additive contract. Preserve tests targeting specific historical revisions. Record new tests, regressions, skips, warnings and policy exclusions separately. Compare test identities as well as counts. Do not report an excluded test as passed. Keep project execution and live provider access disabled. A full rerun that requires enabling project execution awaits explicit approval. See [the implementation plan](PHASE_2_IMPLEMENTATION_PLAN.md) for the restricted verification strategy.
