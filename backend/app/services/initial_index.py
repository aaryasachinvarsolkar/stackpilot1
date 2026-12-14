"""One consumer for the durable initial-index queue in this single-worker app."""
import asyncio
import logging
from contextlib import asynccontextmanager

from sqlalchemy import select, update

from app.database import AsyncSessionLocal
from app.models import Project, ProjectIndexState
from app.services.indexer import index_project_workspace, get_project_lock
from app.services.workspace import workspace_status

log = logging.getLogger(__name__)
_wake: asyncio.Event | None = None
MAX_STARTUP_RECOVERIES = 1


def notify():
    if _wake is not None:
        _wake.set()


async def run_pending(pid: str):
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState, pid)
        if not state or state.status != "queued":
            return
        project = await db.get(Project, pid)
        if not project:
            return
        problem = workspace_status(project.root_path)
        if problem != "available":
            state.status = "failed"
            state.diagnostics = {"errors": ["workspace_" + problem]}
            await db.commit()
            return
        lock = await get_project_lock(pid)
        if lock.locked():
            # Let a manual request or edit finish, then re-read durable state.
            async with lock:
                notify()
            return
        await index_project_workspace(project, db)


async def recover_abandoned_builds():
    """Reclaim building rows once per process start, only where no process-local owner exists."""
    async with AsyncSessionLocal() as db:
        ids = (await db.scalars(select(ProjectIndexState.project_id).where(
            ProjectIndexState.status == "building"))).all()
    for pid in ids:
        lock = await get_project_lock(pid)
        if lock.locked():
            continue
        async with lock:
            async with AsyncSessionLocal() as db:
                state = await db.get(ProjectIndexState, pid)
                project = await db.get(Project, pid)
                if not state or state.status != "building" or not project:
                    continue
                problem = workspace_status(project.root_path)
                if problem != "available":
                    state.status = "failed"
                    state.diagnostics = {"errors": ["workspace_" + problem],
                                         "recovery": "abandoned_build_workspace_unavailable"}
                else:
                    diagnostics = state.diagnostics or {}
                    attempts = int(diagnostics.get("startup_recovery_attempts", 0))
                    if attempts >= MAX_STARTUP_RECOVERIES:
                        state.status = "failed"
                        state.diagnostics = {**diagnostics,
                            "errors": ["Indexing stopped after a repeated backend interruption. Retry manually."],
                            "recovery": "startup_retry_limit_reached"}
                    else:
                        state.status = "queued"
                        state.diagnostics = {**diagnostics,
                            "startup_recovery_attempts": attempts + 1,
                            "recovery": "abandoned_build_requeued"}
                await db.commit()


async def consume(event: asyncio.Event):
    while True:
        await event.wait()
        event.clear()
        try:
            async with AsyncSessionLocal() as db:
                ids = (await db.scalars(select(ProjectIndexState.project_id).where(
                    ProjectIndexState.status == "queued"))).all()
            for pid in ids:
                await run_pending(pid)
        except Exception:
            log.exception("Could not drain initial index queue")
            await asyncio.sleep(2)
            event.set()


@asynccontextmanager
async def worker():
    global _wake
    _wake = asyncio.Event()
    await recover_abandoned_builds()
    task = asyncio.create_task(consume(_wake))
    notify()  # Resume imports committed before a restart or a lost notification.
    try:
        yield
    finally:
        _wake = None
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
