"""Isolated real-source verification; no source code is executed or edited."""
import hashlib
import shutil
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import SymbolNode
from app.services.indexer import _PROJECT_JOBS


def source_manifest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.parts
    }


@pytest.mark.parametrize("attempt", [1, 2, 3])
async def test_invalid_aquaguard_javascript_publishes_stable_partial_index(attempt, project, async_client):
    name = "aquaguard-main"
    source_root = Path(__file__).resolve().parents[1] / "workspaces" / name
    assert source_root.is_dir()
    original_manifest = source_manifest(source_root)
    original_files = list(original_manifest)
    original_js = source_root / "frontend" / "app.js"
    source_hash = hashlib.sha256(original_js.read_bytes()).hexdigest()

    destination = Path(project["root_path"])
    for child in destination.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    shutil.copytree(source_root, destination, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))


    first = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert first["freshness"] == "partial", first
    assert first["generation"] == 1
    assert first["coverage"]["total_discovered_files"] == len(original_files)
    assert first["coverage"]["eligible_files"] == 68
    assert first["coverage"]["failed_files"] == 1
    diagnostic = next(d for d in first["file_diagnostics"] if d["path"] == "frontend/app.js")
    assert diagnostic["category"] in {"syntax_error", "parser_worker_crash"}
    if diagnostic["category"] == "syntax_error":
        assert (diagnostic["line"], diagnostic["column"]) == (287, 1)
    else:
        assert diagnostic["line"] is diagnostic["column"] is None
    file_graph = (await async_client.get(
        f"/api/projects/{project['id']}/graph", params={"level": "file", "max_nodes": 500, "max_links": 1000}
    )).json()
    symbol_graph = (await async_client.get(
        f"/api/projects/{project['id']}/graph", params={"level": "symbol", "max_nodes": 500, "max_links": 1000}
    )).json()
    assert file_graph["meta"]["freshness"] == symbol_graph["meta"]["freshness"] == "partial"
    assert symbol_graph["nodes"]
    assert symbol_graph["meta"]["total_links"] > 0
    async with AsyncSessionLocal() as db:
        first_ids = set(await db.scalars(select(SymbolNode.symbol_id).where(SymbolNode.project_id == project["id"])))

    # Repeat the full index operation and verify the malformed AST remains isolated.
    second = (await async_client.post(f"/api/projects/{project['id']}/index")).json()
    assert second["freshness"] == "partial" and second["generation"] == 2
    async with AsyncSessionLocal() as db:
        second_ids = set(await db.scalars(select(SymbolNode.symbol_id).where(SymbolNode.project_id == project["id"])))
    assert first_ids == second_ids

    # Clear process-local job state to exercise the persisted status used after restart.
    _PROJECT_JOBS.pop(project["id"], None)
    recovered_status = (await async_client.get(f"/api/projects/{project['id']}/index/status")).json()
    assert recovered_status["freshness"] == "partial" and recovered_status["generation"] == 2
    assert hashlib.sha256(original_js.read_bytes()).hexdigest() == source_hash
    assert source_manifest(source_root) == original_manifest
    print({"attempt": attempt, "first_duration_seconds": first.get("duration_seconds"),
           "second_duration_seconds": second.get("duration_seconds"),
           "diagnostic": diagnostic, "coverage": second["coverage"]})
    print({
        "name": name, "project_id": project["id"], "source_files": len(original_files),
        "coverage": second["coverage"], "generation": second["generation"],
        "file_graph_nodes": file_graph["meta"]["total_nodes"],
        "file_graph_links": file_graph["meta"]["total_links"],
        "symbol_graph_nodes": symbol_graph["meta"]["total_nodes"],
        "symbol_graph_links": symbol_graph["meta"]["total_links"],
    })
