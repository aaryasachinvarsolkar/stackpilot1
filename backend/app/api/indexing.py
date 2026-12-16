from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_project_or_404
from app.database import get_db
from app.models.project import Project
from app.models import ProjectIndexState
from app.services import index_state
from app.services.workspace import workspace_status
from app.services.indexer import (
    IndexingJobStatus,
    get_current_job_status,
    get_project_lock,
    index_project_workspace,
)

router = APIRouter(prefix="/api/projects/{project_id}/index", tags=["indexing"])


class IndexJobResponse(BaseModel):
    project_id: str
    status: str
    files_scanned: int
    files_indexed: int
    files_unchanged: int
    files_removed: int
    chunks_created: int
    errors: List[str]
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    workspace_status: str = "available"
    freshness: str = "unindexed"
    generation: int = 0
    mutation_epoch: int = 0
    parser_version: int = 0
    resolver_version: int = 0
    required_parser_version: int = index_state.PARSER_VERSION
    required_resolver_version: int = index_state.RESOLVER_VERSION
    scan_complete: bool = False
    files_failed: int = 0
    excluded_count: int = 0
    unresolved_count: int = 0
    reason_counts: dict[str, int] = Field(default_factory=dict)
    coverage: dict[str, int | bool] | None = None
    file_diagnostics: List[dict] = Field(default_factory=list)

    @classmethod
    def from_job_status(cls, job: IndexingJobStatus, state=None, freshness=None) -> "IndexJobResponse":
        info = state.diagnostics if state else {}
        freshness = freshness or index_state.known_status(state)
        restored = job.status == "idle" and state is not None
        persisted_status = {
            "fresh": "completed", "partial": "completed_with_errors", "incomplete": "completed_with_errors",
            "queued": "queued", "building": "running", "failed": "failed",
        }
        scan_complete = freshness in {"fresh", "partial"} and info.get("scan_complete", job.scan_complete)
        coverage = info.get("coverage", job.coverage)
        # Normalize historical failed attempts without modifying persisted diagnostics.
        if coverage is not None:
            complete = bool(scan_complete and freshness == "fresh" and coverage.get("coverage_complete")
                            and coverage.get("eligible_files", 0) > 0 and not coverage.get("failed_files")
                            and coverage.get("successfully_indexed_files") == coverage["eligible_files"])
            coverage = dict(coverage, coverage_complete=complete)
        return cls(
            freshness=freshness,
            required_parser_version=index_state.PARSER_VERSION,
            required_resolver_version=index_state.RESOLVER_VERSION,
            generation=state.generation if state else 0,
            mutation_epoch=state.mutation_epoch if state else 0,
            parser_version=state.parser_version if state else 0,
            resolver_version=state.resolver_version if state else 0,
            scan_complete=scan_complete,
            files_failed=info.get("files_failed", job.files_failed),
            excluded_count=info.get("excluded_count", job.excluded_count),
            unresolved_count=info.get("unresolved_count", 0),
            reason_counts=info.get("reason_counts", {}),
            coverage=coverage,
            file_diagnostics=info.get("file_diagnostics", job.file_diagnostics),
            project_id=job.project_id,
            status=persisted_status.get(freshness, job.status) if restored else job.status,
            files_scanned=info.get("files_scanned", job.files_scanned),
            files_indexed=info.get("files_indexed", job.files_indexed),
            files_unchanged=info.get("files_unchanged", job.files_unchanged),
            files_removed=info.get("files_removed", job.files_removed),
            chunks_created=info.get("chunks_created", job.chunks_created),
            errors=info.get("errors", []) if restored else job.errors,
            started_at=job.started_at,
            completed_at=state.completed_at.isoformat() if restored and state.completed_at else job.completed_at,
            duration_seconds=job.duration_seconds,
        )


@router.post("", response_model=IndexJobResponse, summary="Trigger Project Codebase Indexing")
async def trigger_project_indexing(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
):
    """Index supported source files with AST symbol parsing.

    Returns 409 if an indexing job is already in progress for this project.
    """
    if workspace_status(project.root_path) != "available":
        raise HTTPException(409, "Project source is unavailable. Restore the source before indexing.")
    lock = await get_project_lock(project.id)
    if lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An indexing job is already in progress for this project.",
        )

    try:
        state = await db.get(ProjectIndexState, project.id)
        if state:
            state.diagnostics = {k: v for k, v in (state.diagnostics or {}).items()
                                 if k not in {"startup_recovery_attempts", "recovery"}}
        job = await index_project_workspace(project, db)
    except RuntimeError as r_exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(r_exc),
        )

    state = await db.get(ProjectIndexState, job.project_id, populate_existing=True)
    return IndexJobResponse.from_job_status(job, state)


@router.get("/status", response_model=IndexJobResponse, summary="Get Indexing Job Status")
async def get_project_indexing_status(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
):
    """Return the status and metrics of the current or most recent indexing job."""
    job = get_current_job_status(project.id)
    folder = workspace_status(project.root_path)
    freshness = await index_state.check_freshness(project, db) if folder == "available" else folder
    state = await db.get(ProjectIndexState, project.id)
    result = IndexJobResponse.from_job_status(job, state, freshness)
    result.workspace_status = folder
    if state and state.status == "building" and freshness == "incomplete":
        result.errors = ["Indexing interrupted. Reindex to retry."]
    if state and state.diagnostics.get("recovery") == "startup_retry_limit_reached":
        result.errors = state.diagnostics.get("errors", result.errors)
    if freshness == "queued":
        result.status, result.errors = "queued", []
    return result
