"""Unseen import fixtures exercise the real upload/index/graph APIs in disposable test DBs."""
import asyncio

import pytest

from app.services import initial_index
from app.services.index_state import PARSER_VERSION, RESOLVER_VERSION
from tests.conftest import app as stackpilot_app
from tests.test_git_import import FakeResponse, archive_url, import_git, install_fake
from tests.test_zip_import import make_zip, new_name, upload


async def wait_for_index(client, project_id, expected, attempts=400):
    for _ in range(attempts):
        response = await client.get(f"/api/projects/{project_id}/index/status")
        assert response.status_code == 200
        status = response.json()
        if status["freshness"] == expected:
            return status
        if status["freshness"] == "failed":
            pytest.fail(str(status))
        await asyncio.sleep(0.025)
    pytest.fail(str(status))


async def assert_uploaded_project(client, name, archive, freshness, expected_file_edges=0, expected_symbols=0):
    response = await upload(client, name, archive)
    assert response.status_code == 201, response.text
    project = response.json()
    assert project["workspace_status"] == "available"
    assert project["file_count"] > 0
    status = await wait_for_index(client, project["id"], freshness)
    assert status["generation"] == 1
    assert status["parser_version"] == PARSER_VERSION == 6
    assert status["resolver_version"] == RESOLVER_VERSION == 3
    files = (await client.get(f"/api/projects/{project['id']}/graph?level=file")).json()
    symbols = (await client.get(
        f"/api/projects/{project['id']}/graph?level=symbol&max_nodes=500&max_links=1000"
    )).json()
    assert files["meta"]["freshness"] == freshness
    assert len(files["links"]) == expected_file_edges
    assert len(symbols["nodes"]) >= expected_symbols
    assert symbols["meta"]["generation"] == 1
    return project, status, files, symbols


def assert_symbol_calls(graph, expected):
    nodes = graph["nodes"]
    for source_path, source_name, target_path, target_name in expected:
        sources = [node for node in nodes if node["path"] == source_path
                   and (node.get("qualified_name") or "").split(".")[-1] == source_name]
        targets = [node for node in nodes if node["path"] == target_path
                   and (node.get("qualified_name") or "").split(".")[-1] == target_name]
        assert len(sources) == 1, (source_path, source_name, sources)
        assert len(targets) == 1, (target_path, target_name, targets)
        assert any(link["source"] == sources[0]["id"] and link["target"] == targets[0]["id"]
                   and "calls" in link["kinds"] for link in graph["links"]), {
                       "expected": (source_path, source_name, target_path, target_name),
                       "actual": [(next((n.get("qualified_name") for n in nodes if n["id"] == link["source"]), "?"),
                                   next((n.get("qualified_name") for n in nodes if n["id"] == link["target"]), "?"),
                                   link["kinds"]) for link in graph["links"]],
                   }


async def test_unseen_project_shapes_are_imported_and_indexed_generically(async_client, monkeypatch):
    fixtures = [
        ("python", make_zip([
            ("main.py", "from services import submit\ndef main(): return submit()\n"),
            ("services.py", "from utils import fee\ndef submit(): return fee()\n"),
            ("utils.py", "def fee(): return 1\n"), ("README.md", "Python project"),
        ]), "fresh", 2, 3),
        ("js-ts", make_zip([
            ("src/main.ts", "import { run } from './service';\nexport function start(){ return run(); }\n"),
            ("src/service.ts", "export function run(){ return new Box().work(); }\nexport class Box { work(){ return 1; } }\n"),
            ("README.md", "JS and TS project"),
        ]), "fresh", 1, 3),
        ("mixed", make_zip([
            ("api/main.py", "from api.service import handle\ndef endpoint(): return handle()\n"),
            ("api/service.py", "def handle(): return True\n"),
            ("web/main.ts", "import { paint } from './ui';\nexport function render(){ return paint(); }\n"),
            ("web/ui.ts", "export function paint(){ return 'ok'; }\n"),
        ]), "fresh", 2, 4),
        ("disconnected", make_zip([
            ("one.py", "def alpha(): return 1\n"), ("two.py", "def beta(): return 2\n"),
        ]), "fresh", 0, 2),
        ("partial", make_zip([
            ("main.py", "from service import run\ndef main(): return run()\n"),
            ("service.py", "def run(): return True\n"), ("broken.py", "def invalid(:\n"),
        ]), "partial", 1, 2),
        ("large", make_zip([
            ("src/models.py", "def validate(): return True\nclass Record:\n    def save(self): return validate()\n"),
            ("src/helpers.py", "def validate(): return True\n"),
            *[(f"src/modules/m{i}.py", f"def action_{i}(): return {i}\n") for i in range(28)],
            ("README.md", "Multi-directory project"),
        ]), "fresh", 0, 31),
        ("go", make_zip([
            ("go.mod", "module fixture.example/demo\ngo 1.22\n"),
            ("main.go", "package main\nfunc main(){ helper() }\n"),
            ("helper.go", "package main\nfunc helper(){}\n"),
        ]), "fresh", 1, 2),
    ]
    source_paths = {
        "python": "main.py", "js-ts": "src/main.ts", "mixed": "api/main.py",
        "disconnected": "one.py", "partial": "main.py", "large": "src/models.py",
        "go": "main.go", "github-mock": "main.py",
    }
    results = []
    async with initial_index.worker():
        for label, archive, freshness, file_edges, symbol_minimum in fixtures:
            project, status, files, symbols = await assert_uploaded_project(
                async_client, new_name(), archive, freshness, file_edges, symbol_minimum,
            )
            results.append((label, project, status, files, symbols))

        # A controlled GitHub archive fixture verifies that the supported GitHub import path
        # shares the same persistent-workspace and automatic-index publication lifecycle.
        github_archive = fixtures[0][1]
        install_fake(monkeypatch, {archive_url(): FakeResponse(200, [github_archive])})
        git_response = await import_git(async_client)
        assert git_response.status_code == 201, git_response.text
        git_project = git_response.json()
        git_status = await wait_for_index(async_client, git_project["id"], "fresh")
        assert git_status["generation"] == 1
        assert git_status["parser_version"] == PARSER_VERSION and git_status["resolver_version"] == RESOLVER_VERSION
        git_files = (await async_client.get(
            f"/api/projects/{git_project['id']}/graph?level=file&max_nodes=500&max_links=1000"
        )).json()
        git_symbols = (await async_client.get(
            f"/api/projects/{git_project['id']}/graph?level=symbol&max_nodes=500&max_links=1000"
        )).json()
        results.append(("github-mock", git_project, git_status, git_files, git_symbols))

    for label, project, status, file_graph, symbol_graph in results:
        project_id = project["id"]
        path = source_paths[label]
        source = await async_client.get(f"/api/projects/{project_id}/files/content", params={"path": path})
        assert source.status_code == 200
        assert (await async_client.get(f"/api/projects/{project_id}/index/status")).json()["generation"] == 1
        architecture = await async_client.get(f"/api/projects/{project_id}/architecture")
        assert architecture.status_code == 200, architecture.text
        architecture_graph = architecture.json()
        assert architecture_graph["meta"]["generation"] == 1
        assert architecture_graph["meta"]["freshness"] == status["freshness"]
        assert project["id"]
        expected_calls = {
            "python": [("main.py", "main", "services.py", "submit"),
                       ("services.py", "submit", "utils.py", "fee")],
            "js-ts": [("src/main.ts", "start", "src/service.ts", "run")],
            "mixed": [("api/main.py", "endpoint", "api/service.py", "handle"),
                      ("web/main.ts", "render", "web/ui.ts", "paint")],
            "large": [("src/models.py", "save", "src/models.py", "validate")],
            "go": [("main.go", "main", "helper.go", "helper")],
        }.get(label, [])
        if expected_calls:
            assert_symbol_calls(symbol_graph, expected_calls)
        if file_graph:
            assert file_graph["meta"]["returned_nodes"] > 0
            if label == "disconnected":
                symbols_only = [node for node in symbol_graph["nodes"] if node["type"] != "module"]
                assert len(symbols_only) == 2 and len(symbol_graph["links"]) == 0
            if label == "partial":
                assert status["coverage"]["failed_files"] == 1
                assert status["file_diagnostics"][0]["path"] == "broken.py"

    # Re-enter the real FastAPI startup/shutdown lifecycle against the same
    # disposable database and workspace root, then verify published data again.
    project_ids = [project["id"] for _, project, *_ in results]
    assert len(project_ids) == len(set(project_ids))
    async with stackpilot_app.router.lifespan_context(stackpilot_app):
        for label, project, previous_status, previous_files, previous_symbols in results:
            pid = project["id"]
            reopened = (await async_client.get(f"/api/projects/{pid}")).json()
            assert reopened["id"] == pid and reopened["workspace_status"] == "available"
            status = (await async_client.get(f"/api/projects/{pid}/index/status")).json()
            assert status["generation"] == 1 and status["freshness"] == previous_status["freshness"]
            path = source_paths[label]
            content = await async_client.get(f"/api/projects/{pid}/files/content", params={"path": path})
            assert content.status_code == 200
            graph = await async_client.get(f"/api/projects/{pid}/graph?level=symbol&max_nodes=500&max_links=1000")
            assert graph.status_code == 200
            assert graph.json()["meta"]["generation"] == 1
            assert len(graph.json()["nodes"]) == len(previous_symbols["nodes"])
            assert len(graph.json()["links"]) == len(previous_symbols["links"])

