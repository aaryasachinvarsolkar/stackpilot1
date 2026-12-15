"""Partial coverage publication and strict-consumer safeguards on disposable projects."""
import shutil
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import (
    CodeChunk, FileEvidence, Project, ProjectFile, ProjectIndexFileCoverage,
    SymbolEdge, SymbolNode,
)
from app.services import indexer


def clear_workspace(root: Path):
    for child in root.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


async def make_fixture_project(client, project, root):
    clear_workspace(root)
    (root / "README.md").write_text("partial index fixture\n", encoding="utf-8")
    (root / "main.py").write_text(
        "from services import checkout\n\ndef place_order():\n    return checkout()\n", encoding="utf-8")
    (root / "services.py").write_text(
        "from utils import process_payment\n\ndef checkout():\n    return process_payment()\n", encoding="utf-8")
    (root / "utils.py").write_text("def process_payment():\n    return True\n", encoding="utf-8")
    (root / "broken.py").write_text("def broken(:\n    return None\n", encoding="utf-8")


async def graph(client, project, level):
    response = await client.get(f"/api/projects/{project['id']}/graph", params={
        "level": level, "max_nodes": 500, "max_links": 1000,
    })
    return response


async def test_partial_index_publishes_verified_coverage_and_transitions_to_fresh(async_client, project):
    root = Path(project["root_path"])
    await make_fixture_project(async_client, project, root)
    result = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert result["freshness"] == "partial" and result["generation"] == 1, (result.get("errors"), result.get("file_diagnostics"), result)
    assert result["status"] == "completed_with_errors" and result["scan_complete"] is True
    assert result["coverage"]["eligible_files"] == 4
    assert result["coverage"]["successfully_indexed_files"] == 3
    assert result["coverage"]["failed_files"] == 1
    assert result["coverage"]["unsupported_files"] >= 1
    assert result["coverage"]["coverage_complete"] is False
    assert result["file_diagnostics"][0]["path"] == "broken.py"
    assert result["file_diagnostics"][0]["category"] == "syntax_error"
    assert result["file_diagnostics"][0]["line"] == 1

    symbol_response = await graph(async_client, project, "symbol")
    file_response = await graph(async_client, project, "file")
    assert symbol_response.status_code == file_response.status_code == 200
    symbols, files = symbol_response.json(), file_response.json()
    assert symbols["meta"]["freshness"] == "partial"
    assert symbols["meta"]["inventory_only"] is False
    assert symbols["meta"]["coverage"]["successfully_indexed_files"] == 3
    assert any(n["label"] == "place_order" for n in symbols["nodes"])
    assert not any(n["path"] == "broken.py" for n in symbols["nodes"])
    assert any(e["type"] == "calls" for e in symbols["links"])
    assert any(n["path"] == "broken.py" and not n["analyzed"] for n in files["nodes"])
    assert file_response.json()["meta"]["freshness"] == "partial"

    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(ProjectIndexFileCoverage).where(
            ProjectIndexFileCoverage.project_id == project["id"],
            ProjectIndexFileCoverage.generation == 1,
        ))).all()
        assert {r.outcome for r in rows} == {"parsed", "failed", "unsupported"}
        stale_path = await db.scalar(select(ProjectFile.id).where(
            ProjectFile.project_id == project["id"], ProjectFile.file_path == "broken.py"))
        assert stale_path is not None
        assert await db.scalar(select(FileEvidence.file_id).where(
            FileEvidence.project_id == project["id"], FileEvidence.file_id == stale_path)) is None
        nodes = (await db.scalars(select(SymbolNode).where(SymbolNode.project_id == project["id"]))).all()
        edges = (await db.scalars(select(SymbolEdge).where(SymbolEdge.project_id == project["id"]))).all()
        assert nodes and edges

    # Retrieval and impact retain their existing strict contract on partial indexes.
    async with AsyncSessionLocal() as db:
        p = await db.get(Project, project["id"])
        assert await indexer.index_state.check_freshness(p, db, persist=False) == "partial"
    impacted = await async_client.get(f"/api/projects/{project['id']}/impact", params={"symbol_id": symbols["nodes"][0]["id"]})
    assert impacted.status_code == 409

    # Restart-style status reads use persisted coverage, not process-local job state.
    indexer._PROJECT_JOBS.pop(project["id"], None)
    status = (await async_client.get(f"/api/projects/{project['id']}/index/status")).json()
    assert status["freshness"] == "partial" and status["generation"] == 1
    assert status["coverage"] == result["coverage"]

    (root / "broken.py").write_text("def repaired():\n    return 1\n", encoding="utf-8")
    repaired = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert repaired["freshness"] == "fresh" and repaired["generation"] == 2
    assert repaired["coverage"]["failed_files"] == 0
    assert repaired["coverage"]["coverage_complete"] is True
    fresh_graph = (await graph(async_client, project, "symbol")).json()
    assert fresh_graph["meta"]["freshness"] == "fresh"
    assert any(n["label"] == "repaired" for n in fresh_graph["nodes"])

    # A formerly valid file that becomes invalid is removed from current evidence;
    # unaffected parsed files remain available in the next partial generation.
    (root / "services.py").write_text("def broken(:\n", encoding="utf-8")
    degraded = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert degraded["freshness"] == "partial" and degraded["generation"] == 3
    current_graph = (await graph(async_client, project, "symbol")).json()
    assert not any(n["path"] == "services.py" for n in current_graph["nodes"])
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(FileEvidence.file_id).join(
            ProjectIndexFileCoverage,
            (ProjectIndexFileCoverage.project_id == FileEvidence.project_id)
            & (ProjectIndexFileCoverage.file_path == "services.py")
            & (ProjectIndexFileCoverage.generation == 3)
            & (ProjectIndexFileCoverage.outcome == "parsed"),
        ).where(FileEvidence.project_id == project["id"])) is None


async def test_all_eligible_files_failing_never_publishes_partial_or_fresh(async_client, project):
    root = Path(project["root_path"])
    clear_workspace(root)
    (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    result = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert result["freshness"] == "incomplete" and result["generation"] == 0
    assert result["coverage"]["successfully_indexed_files"] == 0
    assert result["coverage"]["failed_files"] == 1
    assert (await graph(async_client, project, "symbol")).status_code == 409


async def test_publication_exception_rolls_back_candidate_and_preserves_previous_generation(
    async_client, project, monkeypatch,
):
    root = Path(project["root_path"])
    clear_workspace(root)
    source = root / "main.py"
    source.write_text("def value():\n    return 1\n", encoding="utf-8")
    first = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert first["freshness"] == "fresh" and first["generation"] == 1, first
    async with AsyncSessionLocal() as db:
        before_nodes = (await db.scalars(select(SymbolNode).where(SymbolNode.project_id == project["id"]))).all()
        before_chunks = (await db.scalars(select(CodeChunk).where(CodeChunk.project_id == project["id"]))).all()
        before_ids = {n.symbol_id for n in before_nodes}
        before_chunk_ids = {c.id for c in before_chunks}
    source.write_text("def changed():\n    return 2\n", encoding="utf-8")

    def fail_resolution(*_args, **_kwargs):
        raise RuntimeError("controlled resolver failure")

    monkeypatch.setattr(indexer.resolution, "resolve_project", fail_resolution)
    failed = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert failed["freshness"] == "failed" and failed["generation"] == 1
    async with AsyncSessionLocal() as db:
        after_nodes = (await db.scalars(select(SymbolNode).where(SymbolNode.project_id == project["id"]))).all()
        after_chunks = (await db.scalars(select(CodeChunk).where(CodeChunk.project_id == project["id"]))).all()
        assert {n.symbol_id for n in after_nodes} == before_ids
        assert {c.id for c in after_chunks} == before_chunk_ids
