"""Import-to-publication integration using only disposable workspaces."""
import asyncio
from pathlib import Path

import pytest
from app.services import workspace
from tests.test_zip_import import make_zip, upload, new_name

ARCHIVE = make_zip([
    ("main.py", "from services import submit\ndef main(): return submit()"),
    ("services.py", "from utils import fee\ndef submit(): return fee()"),
    ("utils.py", "def fee(): return 7"),
    ("README.md", "Inert fixture"),
])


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


async def test_concurrent_duplicate_preserves_winner(async_client, sandbox):
    name = new_name()
    results = await asyncio.gather(upload(async_client,name,ARCHIVE),upload(async_client,name.upper(),ARCHIVE))
    assert sorted(r.status_code for r in results) == [201,409]
    winner = next(r.json() for r in results if r.status_code == 201)
    assert (Path(winner["root_path"]) / "main.py").is_file()
    assert not list((sandbox / "workspaces").glob(".staging-*"))


def test_configured_relative_root_is_backend_relative(monkeypatch,tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(workspace.settings, "WORKSPACES_ROOT", "local-storage")
    assert workspace.workspaces_root() == workspace.BACKEND_DIR / "local-storage"
