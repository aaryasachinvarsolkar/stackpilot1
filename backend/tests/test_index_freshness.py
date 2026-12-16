from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import CodeChunk, Embedding, FileEvidence, Project, ProjectFile, ProjectIndexState
from app.services import changes, index_state, indexer


async def index(client, project):
    response = await client.post(f"/api/projects/{project['id']}/index")
    assert response.status_code == 200
    return response.json()


async def status(client, project):
    response = await client.get(f"/api/projects/{project['id']}/index/status")
    assert response.status_code == 200
    return response.json()


async def rows(project, path="fn.py"):
    async with AsyncSessionLocal() as db:
        pf = await db.scalar(select(ProjectFile).filter_by(project_id=project["id"], file_path=path))
        if not pf:
            return None, []
        row = await db.get(FileEvidence, (project["id"], pf.id))
        chunks = await db.scalars(select(CodeChunk).filter_by(file_id=pf.id).order_by(CodeChunk.chunk_index))
        return row, chunks.all()


@pytest.fixture
def source(project):
    path = Path(project["root_path"]) / "fn.py"
    path.write_bytes(b"from lib import read as get\ndef run(): return get(42)\n")
    return path


async def test_incremental_evidence_and_embeddings(async_client, project, source, monkeypatch):
    assert (await index(async_client, project))["status"] == "completed"
    row, chunks = await rows(project)
    data = row.evidence
    assert data["source_sha256"] == sha256(source.read_bytes()).hexdigest()
    assert data["imports"][0]["bindings"][0]["bound_name"] == "get"
    assert data["calls"][0]["callee_name"] == "get"
    assert "return get(42)" not in str(data)
    assert chunks[0].metadata_json["symbol_id"] == data["symbols"][0]["symbol_id"]
    assert chunks[0].metadata_json["qualified_name"] == "run"
    async with AsyncSessionLocal() as db:
        embedding = Embedding(chunk_id=chunks[0].id, model_name="fixture", dimensions=1, vector=[1.0])
        db.add(embedding)
        await db.commit()
    with monkeypatch.context() as patch:
        patch.setattr(indexer, "parse_isolated", lambda *_: pytest.fail("unchanged file reparsed"))
        assert (await index(async_client, project))["files_indexed"] == 0
    async with AsyncSessionLocal() as db:
        assert await db.get(Embedding, embedding.id)
    source.write_bytes(source.read_bytes().replace(b"42", b"43"))
    assert (await index(async_client, project))["files_indexed"] == 1
    updated, new = await rows(project)
    assert updated.source_sha256 != row.source_sha256 and new[0].id != chunks[0].id
    assert new[0].metadata_json["symbol_id"] == chunks[0].metadata_json["symbol_id"]


async def simulate_previous_parser(pid):
    # Change the persisted version, never the version sent to a live worker.
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState, pid)
        state.parser_version = index_state.PARSER_VERSION - 1
        for row in await db.scalars(select(FileEvidence).filter_by(project_id=pid)):
            row.parser_version = state.parser_version
            row.evidence = dict(row.evidence, parser_version=state.parser_version)
        await db.commit()


async def test_version_missing_evidence_and_damaged_chunk(async_client, project, source):
    await index(async_client, project)
    row, chunks = await rows(project)
    async with AsyncSessionLocal() as db:
        await db.delete(row)
        await db.commit()
    assert (await status(async_client, project))["freshness"] == "needs_reindex"
    assert (await index(async_client, project))["files_indexed"] == 1
    _, repaired = await rows(project)
    assert repaired[0].id != chunks[0].id
    async with AsyncSessionLocal() as db:
        chunk = await db.get(CodeChunk, repaired[0].id)
        chunk.content = "wrong"
        await db.commit()
    assert (await index(async_client, project))["files_indexed"] == 1
    await simulate_previous_parser(project["id"])
    stale = await status(async_client, project)
    assert stale["freshness"] == "needs_reindex"
    assert stale["required_parser_version"] == stale["parser_version"] + 1
    assert stale["coverage"]["coverage_complete"] is False
    result = await index(async_client, project)
    assert result["files_unchanged"] == 0
    assert (await rows(project))[0].parser_version == index_state.PARSER_VERSION


async def test_add_remove_and_zero_symbols(async_client, project, source):
    await index(async_client, project)
    source.unlink()
    for name, body in {"a.mjs": "import './lib';", "b.cjs": "log();", "blank.py": ""}.items():
        (source.parent / name).write_bytes(body.encode())
    result = await index(async_client, project)
    assert (result["files_removed"], result["files_indexed"]) == (1, 3)
    assert await rows(project) == (None, [])
    for name in ("a.mjs", "b.cjs", "blank.py"):
        row, chunks = await rows(project, name)
        assert row.evidence["symbols"] == []
        assert len(chunks) == (0 if name == "blank.py" else 1)
    assert (await index(async_client, project))["files_indexed"] == 0


async def test_failed_read_and_syntax_exclude_stale_rows_from_partial_generation(async_client, project, source, monkeypatch):
    await index(async_client, project)
    original = Path.read_bytes

    def denied(path):
        if path == source:
            raise PermissionError("sensitive text")
        return original(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", denied)
        result = await index(async_client, project)
        assert result["freshness"] == "partial" and result["files_failed"] == 1
        assert "sensitive text" not in str(result)
        assert "fn.py" in str(result["file_diagnostics"])
        assert (await rows(project)) == (None, [])
    source.write_bytes(b"def bad(: secret_text")
    result = await index(async_client, project)
    assert result["freshness"] == "partial"
    assert result["file_diagnostics"][0]["category"] == "syntax_error"
    assert "secret_text" not in str(result)
    assert (await rows(project)) == (None, [])


async def test_cap_and_inaccessible_scan(async_client, project, source, monkeypatch):
    await index(async_client, project)
    monkeypatch.setattr(indexer, "MAX_INDEX_FILES", 0)
    result = await index(async_client, project)
    assert result["freshness"] == "incomplete" and not result["scan_complete"]
    assert (await rows(project))[0]
    monkeypatch.setattr(indexer, "scan_workspace_files", lambda root: ([], False, "walk_failed"))
    assert (await index(async_client, project))["freshness"] == "incomplete"
    assert (await rows(project))[0]


async def test_legacy_and_external_same_size(async_client, project, source):
    async with AsyncSessionLocal() as db:
        p = await db.get(Project, project["id"])
        # Simulate an old project that predates the durable import queue.
        await db.delete(await db.get(ProjectIndexState, project["id"]))
        p.is_indexed = True
        await db.commit()
    assert (await status(async_client, project))["freshness"] == "needs_reindex"
    await index(async_client, project)
    assert (await status(async_client, project))["freshness"] == "fresh"
    source.write_bytes(source.read_bytes().replace(b"42", b"44"))
    assert (await status(async_client, project))["freshness"] == "dirty"


async def test_save_apply_revert_and_isolation(async_client, project, source, save):
    other = (await async_client.post("/api/projects", json={"name": "separate-" + project["id"]})).json()
    await index(async_client, other)
    before = await status(async_client, other)
    await index(async_client, project)
    assert (await save(project, "fn.py", "x = 1")).status_code == 200
    assert (await status(async_client, project))["freshness"] == "dirty"
    old, new = source.read_bytes(), b"x = 2"
    change = changes.FileChange("fn.py", False, sha256(old).hexdigest(), sha256(new).hexdigest(),
                                old, new, "", "", 1, 1)
    pid = project["id"]
    changes._remember(changes.Proposal(pid, pid, "fixture", "", {"fn.py": change}, {}))
    for epoch, operation in enumerate(("apply", "revert"), start=2):
        await index(async_client, project)
        response = await async_client.post(f"/api/projects/{pid}/changes/{operation}",
                                           json={"proposal_id": pid, "paths": ["fn.py"]})
        assert response.status_code == 200
        result = await status(async_client, project)
        assert (result["freshness"], result["mutation_epoch"]) == ("dirty", epoch)
    assert source.read_bytes() == old
    assert await status(async_client, other) == before


async def test_restart_restores_published_metrics(async_client, project, source):
    result = await index(async_client, project)
    indexer._PROJECT_JOBS.pop(project["id"])
    restored = await status(async_client, project)
    for field in ("status", "freshness", "generation", "files_scanned", "files_indexed",
                  "chunks_created", "unresolved_count", "reason_counts"):
        assert restored[field] == result[field]
    assert restored["completed_at"]
    async with AsyncSessionLocal() as db:
        state = await index_state.state_for_write(db, project["id"])
        state.status = "building"
        await db.commit()
    assert (await status(async_client, project))["freshness"] == "incomplete"
    assert (await index(async_client, project))["freshness"] == "fresh"


async def test_stale_file_conflict_is_conservatively_dirty(async_client, project, source, save):
    await index(async_client, project)
    old = source.read_bytes()
    response = await save(project, "fn.py", "new", base_sha256="0" * 64)
    assert response.status_code == 409 and source.read_bytes() == old
    assert (await status(async_client, project))["freshness"] == "dirty"
    assert not (await async_client.get(f"/api/projects/{project['id']}")).json()["is_indexed"]


async def test_invalidations_fail_closed(async_client, project, source, save, monkeypatch):
    await index(async_client, project)
    original = source.read_bytes()

    async def unavailable(*args):
        raise RuntimeError("database offline")

    monkeypatch.setattr(index_state, "invalidate_project_index", unavailable)
    with pytest.raises(RuntimeError, match="database offline"):
        await save(project, "fn.py", "changed")
    assert source.read_bytes() == original


async def test_failed_apply_rolls_back_and_stays_dirty(async_client, project, source, monkeypatch):
    await index(async_client, project)
    original = source.read_bytes()
    change = changes.FileChange("fn.py", False, sha256(original).hexdigest(), sha256(b"first").hexdigest(),
                                original, b"first", "", "", 1, 1)
    create = changes.FileChange("added.py", True, "", sha256(b"second").hexdigest(), b"", b"second", "", "", 1, 0)
    pid = project["id"]
    changes._remember(changes.Proposal(pid, pid, "fixture", "", {"fn.py": change, "added.py": create}, {}))

    def fail(*args):
        raise OSError("synthetic write error")

    monkeypatch.setattr(changes, "_create_file", fail)
    response = await async_client.post(f"/api/projects/{pid}/changes/apply",
                                       json={"proposal_id": pid, "paths": ["fn.py", "added.py"]})
    assert response.status_code == 409
    assert source.read_bytes() == original
    assert (await status(async_client, project))["freshness"] == "dirty"


async def test_worker_failure_and_legacy_diagnostics_never_claim_complete_coverage(
    async_client, project, source, monkeypatch
):
    def skew(*args):
        raise indexer.ParserWorkerInfrastructureError("Worker handshake mismatch. Restart the backend.")

    with monkeypatch.context() as patch:
        patch.setattr(indexer, "parse_isolated", skew)
        failed = await index(async_client, project)
    assert failed["freshness"] == "failed"
    assert failed["scan_complete"] is False and failed["coverage"]["coverage_complete"] is False
    assert failed["coverage"]["successfully_indexed_files"] == failed["files_failed"] == 0
    assert "Restart the backend" in failed["errors"][0]
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState, project["id"])
        assert state.diagnostics["coverage"]["coverage_complete"] is False
        state.diagnostics = dict(state.diagnostics, coverage=dict(state.diagnostics["coverage"], coverage_complete=True))
        await db.commit()
    assert (await status(async_client, project))["coverage"]["coverage_complete"] is False
    recovered = await index(async_client, project)
    assert recovered["freshness"] == "fresh" and recovered["coverage"]["coverage_complete"] is True
