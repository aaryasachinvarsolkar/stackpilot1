"""Import-to-publication integration using only disposable workspaces."""
import asyncio
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.database import AsyncSessionLocal
from app.models import CodeChunk, FileEvidence, ProjectIndexState, SymbolNode, SymbolEdge
from app.services import index_state, initial_index, workspace
from tests.test_git_import import install_fake, FakeResponse, archive_url, import_git
from tests.test_zip_import import make_zip, upload, new_name

ARCHIVE = make_zip([
    ("main.py", "from services import submit\ndef main(): return submit()"),
    ("services.py", "from utils import fee\ndef submit(): return fee()"),
    ("utils.py", "def fee(): return 7"),
    ("README.md", "Inert fixture"),
])


async def wait_for(client, pid, expected="fresh", attempts=200):
    for _ in range(attempts):
        job = (await client.get(f"/api/projects/{pid}/index/status")).json()
        if job["freshness"] == expected:
            return job
        await asyncio.sleep(.05)
    pytest.fail(str(job))


async def test_import_rejects_temporary_managed_storage(async_client, monkeypatch, sandbox):
    monkeypatch.setattr(workspace.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(workspace.settings, "WORKSPACES_ROOT", str(sandbox / "temporary-imports"))
    result = await upload(async_client, new_name(), ARCHIVE)
    assert result.status_code == 503 and "WORKSPACES_ROOT" in result.text
    assert not (sandbox / "temporary-imports").exists()


async def test_unavailable_publication_rolls_back(async_client, sandbox, monkeypatch):
    from app.api import projects

    name = new_name()
    root = sandbox / "workspaces"
    before = set(root.glob("*"))
    with monkeypatch.context() as patch:
        patch.setattr(projects, "workspace_status", lambda path: "inaccessible")
        result = await upload(async_client, name, ARCHIVE)
    assert result.status_code == 503
    assert (await async_client.get(f"/api/projects/{name}")).status_code == 404
    assert set(root.glob("*")) == before


async def test_edit_while_waiting_does_not_cancel_initial_index(async_client):
    p = (await upload(async_client, new_name(), ARCHIVE)).json()
    async with index_state.workspace_mutation(p["id"]):
        (Path(p["root_path"]) / "utils.py").write_bytes(b"def fee(): return 12")
    async with initial_index.worker():
        job = await wait_for(async_client, p["id"], attempts=1200)
        assert job["generation"] == 1 and job["mutation_epoch"] == 1


async def test_pending_import_resumes_and_graph_is_published(async_client, sandbox):
    p = (await upload(async_client, new_name(), ARCHIVE)).json()
    pid = p["id"]
    assert p["index_status"] == "queued"
    root = Path(p["root_path"])
    assert root == sandbox / "workspaces" / pid
    assert not list(root.parent.glob(".staging-*"))
    assert (root / "utils.py").is_file()
    async with initial_index.worker():
        assert (await wait_for(async_client, pid))["generation"] == 1
    async with AsyncSessionLocal() as db:
        for table in [CodeChunk, FileEvidence, SymbolNode, SymbolEdge]:
            assert await db.scalar(select(func.count()).select_from(table).where(table.project_id == pid))
    url = f"/api/projects/{pid}"
    graph = (await async_client.get(url + "/graph")).json()
    assert {(e["source"], e["target"]) for e in graph["links"]} == {
        ("main.py", "services.py"), ("services.py", "utils.py")}
    symbols = (await async_client.get(url + "/graph?level=symbol")).json()
    sid = next(n["id"] for n in symbols["nodes"] if n["label"] == "fee")
    impact = (await async_client.get(url + "/impact?kind=calls&symbol_id=" + sid)).json()
    assert [n["qualified_name"] for n in impact["indirect"]] == ["main"]


async def test_restore_preserves_identity_and_chat(async_client):
    async with initial_index.worker():
        p = (await upload(async_client, new_name(), ARCHIVE)).json()
        await wait_for(async_client, p["id"])
        url = "/api/projects/" + p["id"]
        assert (await async_client.post(url + "/chat", json={"message":"offline check"})).status_code == 200
        history = (await async_client.get(url + "/chat/history")).json()
        assert history
        root = Path(p["root_path"])
        root.rename(root.with_suffix(".offline"))
        assert (await async_client.get(url)).json()["workspace_status"] == "missing"
        assert (await async_client.post(url + "/index")).status_code == 409
        assert (await async_client.get(url + "/graph")).json()["detail"]["code"] == "workspace_missing"

        async def restore(data, name=p["name"]):
            return await async_client.post(url+"/restore-source", data={"confirm_name": name},
                                           files={"file": ("restore.zip", data, "application/zip")})

        assert (await restore(ARCHIVE, "other")).status_code == 422
        assert (await restore(make_zip([("unrelated.py","x")]))).status_code == 409
        assert (await restore(make_zip([("../escape","x")]))).status_code == 400
        assert not root.exists()
        response = await restore(ARCHIVE)
        assert response.status_code == 200 and response.json()["id"] == p["id"]
        assert (await wait_for(async_client, p["id"]))["generation"] == 2
        assert (await async_client.get(url + "/chat/history")).json() == history
        assert (await restore(ARCHIVE)).status_code == 409


async def test_automatic_github_and_template(async_client, monkeypatch):
    install_fake(monkeypatch, {archive_url(): FakeResponse(200, [ARCHIVE])})
    async with initial_index.worker():
        for response in [await import_git(async_client), await async_client.post("/api/projects", json={"name":new_name()})]:
            assert response.status_code == 201
            assert (await wait_for(async_client, response.json()["id"]))["generation"] == 1


async def test_concurrent_duplicate_preserves_winner(async_client, sandbox):
    name = new_name()
    results = await asyncio.gather(upload(async_client,name,ARCHIVE),upload(async_client,name.upper(),ARCHIVE))
    assert sorted(r.status_code for r in results) == [201,409]
    winner = next(r.json() for r in results if r.status_code == 201)
    assert (Path(winner["root_path"]) / "main.py").is_file()
    assert not list((sandbox / "workspaces").glob(".staging-*"))


async def test_interrupted_job_is_retryable(async_client):
    pid = (await upload(async_client,new_name(),ARCHIVE)).json()["id"]
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState, pid)
        state.status = "building"  # simulate a crash after the durable claim
        await db.commit()
    async with initial_index.worker():
        job = await wait_for(async_client,pid,"fresh")
    assert job["generation"] == 1
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,pid)
        assert state.diagnostics["startup_recovery_attempts"] == 1
        assert state.diagnostics["recovery"] == "abandoned_build_requeued"


async def test_recovery_preserves_committed_generation_and_symbol_ids(async_client):
    async with initial_index.worker():
        p = (await upload(async_client,new_name(),ARCHIVE)).json()
        await wait_for(async_client,p["id"])
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,p["id"])
        state.status = "building"
        await db.commit()
        before = (await db.scalars(select(SymbolNode.symbol_id).where(SymbolNode.project_id == p["id"]))).all()
    async with initial_index.worker():
        result = await wait_for(async_client,p["id"])
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,p["id"])
        after = (await db.scalars(select(SymbolNode.symbol_id).where(SymbolNode.project_id == p["id"]))).all()
        assert state.generation == 2 and sorted(before) == sorted(after)
        assert result["freshness"] == "fresh"


async def test_recovery_missing_workspace_and_retry_limit(async_client, monkeypatch):
    from app.services import initial_index
    p = (await upload(async_client,new_name(),ARCHIVE)).json()
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,p["id"])
        state.status = "building"
        await db.commit()
    root = Path(p["root_path"])
    root.rename(root.with_suffix(".missing"))
    async with initial_index.worker():
        status = (await async_client.get(f"/api/projects/{p['id']}/index/status")).json()
        assert status["freshness"] == "missing"
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,p["id"])
        assert state.status == "failed" and state.diagnostics["errors"] == ["workspace_missing"]
    root.with_suffix(".missing").rename(root)

    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState,p["id"])
        state.status = "building"
        state.diagnostics = {"startup_recovery_attempts": 1}
        await db.commit()
    async with initial_index.worker():
        status = (await async_client.get(f"/api/projects/{p['id']}/index/status")).json()
        assert status["freshness"] == "failed"
        assert "repeated backend interruption" in status["errors"][0]
    assert (await async_client.post(f"/api/projects/{p['id']}/index")).json()["freshness"] == "fresh"


async def test_recovery_does_not_queue_an_active_local_job(async_client):
    from app.services.indexer import get_project_lock
    p = (await upload(async_client,new_name(),ARCHIVE)).json()
    lock = await get_project_lock(p["id"])
    await lock.acquire()
    try:
        async with AsyncSessionLocal() as db:
            state = await db.get(ProjectIndexState,p["id"])
            state.status = "building"
            await db.commit()
        await initial_index.recover_abandoned_builds()
        async with AsyncSessionLocal() as db:
            assert (await db.get(ProjectIndexState,p["id"])).status == "building"
    finally:
        lock.release()


async def test_index_failure_keeps_files_and_diagnostics(async_client):
    async with initial_index.worker():
        p = (await upload(async_client,new_name(),make_zip([("broken.py","def broken(:")]))).json()
        job = await wait_for(async_client,p["id"],"incomplete")
        assert job["errors"] and (Path(p["root_path"]) / "broken.py").is_file()
        async with AsyncSessionLocal() as db:
            assert (await db.get(ProjectIndexState,p["id"])).diagnostics["errors"]


def test_configured_relative_root_is_backend_relative(monkeypatch,tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(workspace.settings, "WORKSPACES_ROOT", "local-storage")
    assert workspace.workspaces_root() == workspace.BACKEND_DIR / "local-storage"
