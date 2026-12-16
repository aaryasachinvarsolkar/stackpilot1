"""Single-process coordination and durable index validity."""

import asyncio
from contextlib import asynccontextmanager

from sqlalchemy import func, select, update

from app.code_parser.models import PARSER_VERSION
from app.database import AsyncSessionLocal
from app.models import (
    FileEvidence, Project, ProjectIndexFileCoverage, ProjectIndexState, SymbolEdge, SymbolNode,
)

RESOLVER_VERSION = 3
SCHEMA_VERSION = 3
_LOCKS: dict[str, asyncio.Lock] = {}


async def get_project_lock(project_id: str) -> asyncio.Lock:
    # Access is serialized on the application event loop.
    return _LOCKS.setdefault(project_id, asyncio.Lock())


async def state_for_write(db, project_id):
    state = await db.get(ProjectIndexState, project_id, populate_existing=True)
    if state is None:
        state = ProjectIndexState(project_id=project_id)
        db.add(state)
        await db.flush()
    return state


async def invalidate_project_index(db, project_id):
    """Caller holds the project lock. Fail closed before any filesystem writes."""
    state = await state_for_write(db, project_id)
    # A pending import has no usable index yet. Keep its durable queue entry
    # so an edit before the worker acquires the lock is included in generation 1.
    if state.status != "queued":
        state.status = "dirty"
    state.mutation_epoch += 1
    await db.execute(update(Project).where(Project.id == project_id).values(is_indexed=False))
    await db.commit()


@asynccontextmanager
async def workspace_mutation(project_id):
    async with await get_project_lock(project_id):
        async with AsyncSessionLocal() as db:
            await invalidate_project_index(db, project_id)
        yield


async def run_mutation(project_id, operation, *args):
    async with workspace_mutation(project_id):
        task = asyncio.create_task(asyncio.to_thread(operation, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # A cancelled request cannot stop a worker thread already writing files.
            await task
            raise


def known_status(state, previously_indexed=False):
    if state is None:
        return "needs_reindex" if previously_indexed else "unindexed"
    if state.status in {"fresh", "partial"} and (
        state.parser_version != PARSER_VERSION or state.resolver_version != RESOLVER_VERSION
    ):
        return "needs_reindex"
    return state.status


async def check_freshness(project, db, *, persist=True):
    """Return the live status, including external edits that bypassed our write routes."""
    from app.services.indexer import read_snapshot

    pid = project.id
    state = await db.get(ProjectIndexState, pid, populate_existing=True)
    status = known_status(state, project.is_indexed)
    lock = await get_project_lock(pid)
    if status == "building" and not lock.locked():
        return "incomplete"
    published_status = status in {"fresh", "partial"}
    if not published_status:
        return status
    generation, epoch = state.generation, state.mutation_epoch
    snapshot = await asyncio.to_thread(read_snapshot, project.root_path)
    if snapshot.errors:
        status = "incomplete"
    else:
        expected_manifest = snapshot.manifest if state.diagnostics.get("coverage_manifest_version") == 2 else snapshot.legacy_manifest
        if state.manifest_sha256 != expected_manifest:
            status = "dirty"
    if status in {"fresh", "partial"}:
        expected_coverage = state.diagnostics.get("coverage")
        if expected_coverage:
            actual_coverage = await db.scalar(select(func.count()).select_from(ProjectIndexFileCoverage).where(
                ProjectIndexFileCoverage.project_id == pid,
                ProjectIndexFileCoverage.generation == generation,
            ))
            if actual_coverage != expected_coverage.get("total_discovered_files"):
                status = "needs_reindex"
        if status in {"fresh", "partial"}:
            expected_nodes = state.diagnostics.get("node_count")
            expected_edges = state.diagnostics.get("edge_count")
            for table, expected in ((FileEvidence, state.diagnostics.get("coverage", {}).get("successfully_indexed_files")),
                                    (SymbolNode, expected_nodes), (SymbolEdge, expected_edges)):
                if expected is None:
                    continue
                actual = await db.scalar(select(func.count()).select_from(table).where(table.project_id == pid))
                if actual != expected:
                    status = "needs_reindex"
                    break
    if status not in {"fresh", "partial"}:
        if not persist:
            return status
        reason = {"incomplete": "scan_failed", "dirty": "manifest_changed",
                  "needs_reindex": "inventory_mismatch"}.get(status, "index_invalid")
        result = await db.execute(update(ProjectIndexState).where(
            ProjectIndexState.project_id == pid,
            ProjectIndexState.status.in_(["fresh", "partial"]),
            ProjectIndexState.generation == generation, ProjectIndexState.mutation_epoch == epoch,
        ).values(status=status, diagnostics={"reason_counts": {reason: 1}}))
        if result.rowcount:
            await db.execute(update(Project).where(Project.id == pid).values(is_indexed=False))
        await db.commit()
    current = await db.get(ProjectIndexState, pid, populate_existing=True)
    if current and current.generation != generation:
        return "dirty"
    return known_status(current)
