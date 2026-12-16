from pathlib import Path

from tests.test_architecture import API, UI, imported


async def test_coast_projection(async_client):
    p = await imported(async_client, [("Display.tsx", UI), ("services/tides.py", API)])
    url = f"/api/projects/{p['id']}/architecture"
    data = (await async_client.get(url)).json()
    nodes = {n["id"]: n for n in data["nodes"]}
    assert len(nodes) == data["meta"]["total_nodes"] == 21
    assert data["meta"]["unresolved_count"] == 1 and data["meta"]["coverage"]["coverage_complete"]
    assert len(data["links"]) == 9
    triples = {(nodes[e["source"]]["label"], e["type"], nodes[e["target"]]["label"]) for e in data["links"]}
    assert ("POST /coast/readings", "requests", "POST /coast/readings") in triples
    assert ("POST /coast/readings", "handled_by", "save") in triples
    assert ("save", "calls", "TideService.record") in triples
    assert ("Tide", "maps_to", "tides") in triples
    assert ("save", "uses_response_schema", "Reading") in triples
    assert ("save", "uses_request_schema", "Reading") in triples
    assert not any(a == "TideService.record" for a, _, _ in triples)
    assert [(n["label"], i["reason"]) for n in nodes.values() for i in n["unresolved"]] == [
        ("GET /coast/latest", "no_matching_route")]
    center = next(n["id"] for n in nodes.values() if n["label"] == "save")
    local = (await async_client.get(url, params={"entity_id": center, "depth": 1})).json()
    assert local["nodes"][0]["id"] == center and len(local["links"]) == 4
    assert local["meta"]["total_nodes"] == 21 and not local["meta"]["truncated"]
    limited = (await async_client.get(url + "?max_nodes=3&max_links=1")).json()
    assert limited["meta"]["truncated"] and len(limited["nodes"]) == 3
    assert (await async_client.get(url + "?max_nodes=501")).status_code == 422
    assert (await async_client.get(url + "?entity_id=missing")).status_code == 404
    assert len((await async_client.get(url + "?q=coast")).json()["nodes"]) == 3
    for level in ("file", "symbol"):
        assert (await async_client.get(url.replace("/architecture", "/graph?level=" + level))).status_code == 200
    (Path(p["root_path"]) / "services/tides.py").write_text("def broken(")
    assert (await async_client.get(url)).status_code == 409
    await async_client.post(url.replace("/architecture", "/index"))
    partial = (await async_client.get(url)).json()
    assert partial["meta"]["freshness"] == "partial" and partial["meta"]["coverage"]["failed_files"] == 1
    assert all(n["path"] == "Display.tsx" for n in partial["nodes"])
    assert all(e["relationship"]["generation"] == 2 for e in partial["links"])


async def test_new_zip_and_disconnected(async_client):
    p = await imported(async_client, [
        ("client.ts", "export function load(){return fetch('/v3/wind')}"),
        ("weather.py", """from flask import Blueprint
bp = Blueprint('wind', __name__, url_prefix='/v3')
@bp.get('/wind')
def wind(): return 0"""),
        ("unit.go", "package unit\nfunc Scale() int { return 1 }"),
    ])
    data = (await async_client.get(f"/api/projects/{p['id']}/architecture")).json()
    assert {e["type"] for e in data["links"]} == {"makes_request", "requests", "handled_by"}
    scale = next(n for n in data["nodes"] if n["label"] == "Scale")
    assert all(scale["id"] not in (e["source"], e["target"]) for e in data["links"])
    empty = await imported(async_client, [("values.py", "COUNT = 1")])
    response = (await async_client.get(f"/api/projects/{empty['id']}/architecture")).json()
    assert response["nodes"] == response["links"] == []


async def test_current_worker_upload_exposes_three_modes(async_client):
    paths = (await async_client.get("/openapi.json")).json()["paths"]
    assert "get" in paths["/api/projects/{project_id}/architecture"]
    project = await imported(async_client, [
        ("Beacon.tsx", """import React from 'react'
export function Beacon(){return <button>Check</button>}
export function refresh(){return fetch('/harbor/flags')}"""),
        ("flags.py", """from fastapi import FastAPI
app = FastAPI()
@app.get('/harbor/flags')
def flags(): return current()
def current(): return 1"""),
    ])
    base = f"/api/projects/{project['id']}"
    status = (await async_client.get(base + "/index/status")).json()
    assert status["freshness"] == "fresh" and status["coverage"]["coverage_complete"]
    assert status["parser_version"] == status["required_parser_version"]
    assert status["resolver_version"] == status["required_resolver_version"]
    for path in ("/graph?level=file", "/graph?level=symbol", "/architecture"):
        result = await async_client.get(base + path)
        assert result.status_code == 200
        graph = result.json()
        assert graph["meta"]["generation"] == status["generation"]
        print(path, len(graph["nodes"]), len(graph["links"]))
    assert {e["type"] for e in graph["links"]} == {"makes_request", "requests", "handled_by", "calls"}
