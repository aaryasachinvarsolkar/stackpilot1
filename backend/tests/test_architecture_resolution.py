"""G4 integration checks against disposable automatic imports only."""
from pathlib import Path

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import FileEvidence
from tests.test_architecture import API, UI, imported


async def graph(pid, generation):
    async with AsyncSessionLocal() as db:
        rows = await db.scalars(select(FileEvidence).where(FileEvidence.project_id == pid))
        files = [row.evidence for row in rows]
    items = {e["entity_id"]: e for f in files for e in f["architecture_entities"]}
    links = [e for f in files for e in f["architecture_relationships"]]
    issues = [e for f in files for e in f["architecture_unresolved"]]
    assert all(e["generation"] == generation for e in [*items.values(), *links, *issues])
    assert len({e["relationship_id"] for e in links}) == len(links)

    def label(key):
        e = items[key]
        return e["category"] + " " + e["display_name"]

    triples = {(label(e["source_id"]), e["kind"], label(e["target_id"])) for e in links}
    unresolved = {(label(e["source_id"]), e["reason"]) for e in issues}
    return items, links, triples, unresolved


async def test_coast_relationships(async_client):
    p = await imported(async_client, [("Display.tsx", UI), ("services/tides.py", API)])
    pid = p["id"]
    items, links, triples, unresolved = await graph(pid, 1)
    print(*sorted(triples), *sorted(unresolved), sep="\n")
    assert len(links) == len(triples) == 9
    assert triples == {
        ("hook useGauge", "makes_request", "http_request POST /coast/readings"),
        ("hook useGauge", "makes_request", "http_request GET /coast/latest"),
        ("http_request POST /coast/readings", "requests", "route POST /coast/readings"),
        ("route POST /coast/readings", "handled_by", "function save"),
        ("function save", "calls", "method TideService.record"),
        ("function save", "uses_request_schema", "schema Reading"),
        ("function save", "uses_response_schema", "schema Reading"),
        ("model Tide", "maps_to", "table tides"),
        ("table tides", "has_field", "field tides.id"),
    }
    assert unresolved == {("http_request GET /coast/latest", "no_matching_route")}
    assert [e["category"] for e in items.values() if e["classification_basis"] == "convention"] == ["service"]
    url = f"/api/projects/{pid}/index"
    api = Path(p["root_path"]) / "services/tides.py"
    api.write_text("\n" + API)
    result = (await async_client.post(url)).json()
    assert result["files_unchanged"] == 1
    next_items, next_links, _, _ = await graph(pid, 2)
    assert items.keys() == next_items.keys()
    assert {e["relationship_id"] for e in links} == {e["relationship_id"] for e in next_links}
    api.write_text(API.replace("router.post", "router.get"))
    await async_client.post(url)
    _, _, changed, missing = await graph(pid, 3)
    assert not any(kind == "requests" for _, kind, _ in changed)
    assert ("http_request POST /coast/readings", "no_matching_route") in missing
    api.write_text("def broken(:")
    assert (await async_client.post(url)).json()["freshness"] == "partial"
    _, _, partial, issues = await graph(pid, 4)
    assert len(partial) == 2 and {reason for _, reason in issues} == {"partial_index"}
    api.write_text(API)
    assert (await async_client.post(url)).json()["freshness"] == "fresh"
    assert (await graph(pid, 5))[2:] == (triples, unresolved)


async def test_duplicate_routes_and_shadowing(async_client):
    shadow = API.replace("def save(value: Reading)", "def save(value: Reading, TideService)")
    p = await imported(async_client, [("ui.tsx", UI), ("a.py", shadow), ("b.py", shadow)])
    _, _, triples, issues = await graph(p["id"], 1)
    assert ("http_request POST /coast/readings", "ambiguous_route") in issues
    assert not any(kind in ("requests", "calls") for _, kind, _ in triples)


async def test_cross_file_calls_and_explicit_tables(async_client):
    p = await imported(async_client, [
        ("a.py", "from b import run\ndef main():\n    run()\n    run()"),
        ("b.py", "def run(): pass"),
        ("db.py", """import sqlalchemy as sa
a = sa.Table('a', meta, sa.Column('id', sa.Integer))
b = sa.Table('b', meta, sa.Column('title', sa.String))
"""),
    ])
    _, links, triples, _ = await graph(p["id"], 1)
    assert sum(e["kind"] == "calls" for e in links) == 1
    assert ("function main", "calls", "function run") in triples
    assert ("table a", "has_field", "field a.id") in triples
    assert ("table b", "has_field", "field b.title") in triples


async def test_flask_express_and_partial_ambiguity(async_client):
    p = await imported(async_client, [
        ("ui.js", "fetch('/v1/events'); fetch('/v2/events');"),
        ("flask_api.py", """from flask import Blueprint
bp = Blueprint('events', __name__, url_prefix='/v1')
@bp.get('/events')
def history(): pass
"""),
        ("server.js", """const express = require('express')
const app = express()
const r = express.Router()
function recent(req, res) {}
app.use('/v2', r)
r.get('/events', recent)
"""),
    ])
    _, _, triples, issues = await graph(p["id"], 1)
    assert not issues
    assert len(triples) == 4
    for version, name in (("v1", "history"), ("v2", "recent")):
        route = f"GET /{version}/events"
        assert ("http_request " + route, "requests", "route " + route) in triples
        assert ("route " + route, "handled_by", "function " + name) in triples
    (Path(p["root_path"]) / "other.py").write_text("def incomplete(")
    await async_client.post(f"/api/projects/{p['id']}/index")
    _, _, triples, issues = await graph(p["id"], 2)
    assert len(issues) == 2 and all(reason == "partial_index" for _, reason in issues)
    assert {kind for _, kind, _ in triples} == {"handled_by"}
