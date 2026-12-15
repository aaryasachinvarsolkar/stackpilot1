from pathlib import Path

import pytest

from app.code_parser.identity import stable_symbol_id
from app.services import indexer
from tests.test_index_freshness import index
from tests.test_resolution import workspace


SOURCES = {
    "a.py": "from b import mid\ndef entry():\n    mid(); mid()\n    return 'PRIVATE_BODY'",
    "b.py": "from c import leaf\ndef mid(): leaf()",
    "c.py": "from a import entry\ndef leaf(): entry(); leaf()",
    "data.json": "{}",
}


def sid(project, name):
    path = {"entry": "a.py", "mid": "b.py", "leaf": "c.py"}[name]
    return stable_symbol_id(project["id"], "python", path, "function", name)


async def graph(client, project, code=200, **params):
    response = await client.get(f"/api/projects/{project['id']}/graph", params=params)
    assert response.status_code == code, response.text
    body = response.json()
    if code == 200:
        ids = {node["id"] for node in body["nodes"]}
        assert all({link["source"], link["target"]} <= ids for link in body["links"])
        assert len(ids) == body["meta"]["returned_nodes"]
        assert len(body["links"]) == body["meta"]["returned_links"]
        assert "PRIVATE_BODY" not in response.text
    return body


@pytest.fixture
async def indexed(tmp_path, async_client):
    project = await workspace(tmp_path / "graph", SOURCES)
    assert (await index(async_client, project))["freshness"] == "fresh"
    return project


async def test_file_projection(indexed, async_client, monkeypatch):
    monkeypatch.setattr(indexer, "parse_isolated", lambda *_: pytest.fail("graph reparsed files"))
    result = await graph(async_client, indexed)
    assert {n["path"] for n in result["nodes"]} == set(SOURCES)
    assert not next(n for n in result["nodes"] if n["path"] == "data.json")["analyzed"]
    assert [(e["source"], e["target"], e["type"], e["site_count"]) for e in result["links"]] == [
        ("a.py", "b.py", "import", 3), ("b.py", "c.py", "import", 2), ("c.py", "a.py", "import", 2),
    ]
    assert result["links"][0]["kinds"] == ["imports", "calls"]
    assert result == await graph(async_client, indexed)


async def test_symbols_and_sites(indexed, async_client):
    data = await graph(async_client, indexed, level="symbol")
    node = next(n for n in data["nodes"] if n["id"] == sid(indexed, "entry"))
    assert node["project_id"] == indexed["id"] and node["chunk_id"]
    assert (node["qualified_name"], node["kind"], node["path"], node["start_line"], node["end_line"]) == (
        "entry", "function", "a.py", 2, 4)
    assert node["signature"] == "def entry()"
    link = next(e for e in data["links"] if e["source"] == node["id"])
    assert (link["target"], link["type"], link["site_count"]) == (sid(indexed, "mid"), "calls", 2)
    assert [(s["path"], s["line"], s["column"], s["rule"], s["import_line"]) for s in link["sites"]] == [
        ("a.py", 3, 5, "explicit_import", 1), ("a.py", 3, 12, "explicit_import", 1)]
    assert any(e["target"] == e["source"] == sid(indexed, "leaf") for e in data["links"])
    assert data == await graph(async_client, indexed, level="symbol")


async def test_duplicate_symbol_names_keep_file_scoped_ids_and_edges(tmp_path, async_client):
    p = await workspace(tmp_path / "duplicate-names", {
        "caller.py": "from selected import process\ndef caller(): process()\ndef disconnected(): pass",
        "selected.py": "def process(): pass",
        "other.py": "def process(): pass",
    })
    await index(async_client, p)
    data = await graph(async_client, p, level="symbol")
    duplicates = [n for n in data["nodes"] if n["qualified_name"] == "process"]
    assert {(n["path"], n["kind"]) for n in duplicates} == {
        ("selected.py", "function"), ("other.py", "function")
    }
    assert len({n["id"] for n in duplicates}) == 2
    caller = next(n for n in data["nodes"] if n["qualified_name"] == "caller")
    selected = next(n for n in duplicates if n["path"] == "selected.py")
    assert any(e["source"] == caller["id"] and e["target"] == selected["id"] and e["type"] == "calls"
               for e in data["links"])
    disconnected = next(n for n in data["nodes"] if n["qualified_name"] == "disconnected")
    assert all(e["source"] != disconnected["id"] and e["target"] != disconnected["id"] for e in data["links"])


async def test_local_bidirectional_and_cycles(tmp_path, async_client):
    p = await workspace(tmp_path / "local", {"x.py": """def first(): second()
def second(): center()
def center(): third()
def third(): fourth()
def fourth(): first()
def other(): pass"""})
    center = stable_symbol_id(p["id"], "python", "x.py", "function", "center")
    await index(async_client, p)
    for depth, expected in [(1, {"center", "second", "third"}), (2, {"center", "second", "third", "first", "fourth"})]:
        data = await graph(async_client, p, level="symbol", symbol_id=center, depth=depth)
        assert data["nodes"][0]["id"] == center
        assert {n["label"] for n in data["nodes"]} == expected
        assert data["meta"]["total_nodes"] == len(expected)
        assert len(data["links"]) == (2 if depth == 1 else 5)
    small = await graph(async_client, p, level="symbol", symbol_id=center, depth=2, max_nodes=1)
    assert small["nodes"][0]["id"] == center and not small["links"]
    assert small["meta"]["omitted_nodes"] == 4


@pytest.mark.parametrize("level", ["file", "symbol"])
async def test_limits(async_client, indexed, level):
    for cap in ({"max_nodes": 1}, {"max_links": 1}):
        result = await graph(async_client, indexed, level=level, **cap)
        assert result["meta"]["truncated"] and result["meta"]["omitted_links"] > 0
        assert len(result["links"]) <= 1
    for invalid in ({"max_nodes": 501}, {"max_links": 1001}, {"depth": 3}, {"max_nodes": 0}):
        await graph(async_client, indexed, 422, level=level, **invalid)


async def test_bounded_inventory(tmp_path, async_client, monkeypatch):
    from app.services import graph as service
    p = await workspace(tmp_path / "inventory", SOURCES)
    monkeypatch.setattr(service, "MAX_INDEX_FILES", 2)
    result = await graph(async_client, p)
    assert result["meta"]["inventory_truncated"] and result["meta"]["truncated"]
    assert len(result["nodes"]) == 2 and result["links"] == []


@pytest.mark.parametrize("level", ["file", "symbol"])
async def test_external_edit_during_projection(indexed, async_client, monkeypatch, level):
    from app.services import graph as service
    project_links = service.relationships

    async def edit(*args):
        result = await project_links(*args)
        Path(indexed["root_path"], "a.py").write_bytes(b"def entry(): pass")
        return result

    monkeypatch.setattr(service, "relationships", edit)
    if level == "symbol":
        assert (await graph(async_client, indexed, 409, level=level))["detail"]["freshness"] == "dirty"
    else:
        response = await graph(async_client, indexed)
        assert response["meta"]["inventory_only"] and not response["links"]


async def test_default_caps(tmp_path, async_client):
    sources = {f"m{i:02}.py": f"import m{(i+1)%65:02}\nimport m{(i+2)%65:02}" for i in range(65)}
    p = await workspace(tmp_path / "many", sources)
    await index(async_client, p)
    result = await graph(async_client, p)
    assert len(result["nodes"]) == 60 and len(result["links"]) == 80
    assert result["meta"]["total_nodes"] == 65 and result["meta"]["total_links"] == 130
    assert result["meta"]["truncated"]


async def test_unknown_and_foreign(indexed, async_client, project):
    for value in ("unknown", sid(project, "entry")):
        await graph(async_client, indexed, 404, level="symbol", symbol_id=value)
    await graph(async_client, indexed, 422, symbol_id=sid(indexed, "entry"))


@pytest.mark.parametrize("state", ["unindexed", "dirty", "external", "incomplete", "failed"])
async def test_inventory_only_or_partial(tmp_path, async_client, save, monkeypatch, state):
    p = await workspace(tmp_path / "states", SOURCES)
    if state != "unindexed":
        await index(async_client, p)
    if state == "dirty":
        await save(p, "a.py", "x = 1")
    elif state == "external":
        (tmp_path / "states/a.py").write_bytes(SOURCES["a.py"].replace("mid", "new").encode())
    elif state == "incomplete":
        (tmp_path / "states/a.py").write_bytes(b"def broken(:")
        await index(async_client, p)
    elif state == "failed":
        async def fail(*args):
            raise RuntimeError()
        monkeypatch.setattr(indexer, "publish_graph", fail)
        await index(async_client, p)
    file = await graph(async_client, p)
    if state == "incomplete":
        assert file["meta"]["status"] == "partial"
        assert file["meta"]["coverage"]["failed_files"] == 1
        assert file["links"] and not file["meta"]["inventory_only"]
        symbols = await graph(async_client, p, level="symbol")
        assert symbols["meta"]["freshness"] == "partial"
        assert symbols["nodes"] and symbols["links"]
        return
    assert file["nodes"] and not file["links"] and file["meta"]["inventory_only"]
    error = await graph(async_client, p, 409, level="symbol")
    assert error["detail"]["code"] == "index_not_fresh"
    assert error["detail"]["freshness"] == ("dirty" if state == "external" else state)


async def test_no_defaults_or_raw_bodies(tmp_path, async_client):
    p = await workspace(tmp_path / "safe", {"x.py": "def f(token='PRIVATE_BODY'):\n    f(); f(); f(); f(); f(); f()"})
    await index(async_client, p)
    result = await graph(async_client, p, level="symbol")
    assert all(not n["signature"] for n in result["nodes"])
    assert result["links"][0]["site_count"] == 6 and result["links"][0]["sites_truncated"]
    assert len(result["links"][0]["sites"]) == 5
