"""G6 exercises published evidence only, always through disposable imports."""
from pathlib import Path

from tests.test_architecture import API, UI, imported

UNSEEN = [
    ("client.ts", "export function cards(){return fetch('/library/cards')}"),
    ("library.py", """from flask import Flask
app = Flask(__name__)
@app.get('/library/cards')
def catalog(): return left() + right()
def left(): return title()
def right(): return title()
def title(): return 'shelf'
def loop_a(): return loop_b()
def loop_b(): return loop_a()
def alone(): pass
"""),
]


async def setup(client, files):
    project = await imported(client, files)
    url = f"/api/projects/{project['id']}"
    data = (await client.get(url + "/architecture")).json()
    ids = {(n["type"], n["label"]): n["id"] for n in data["nodes"]}
    return project, url, ids


async def analyze(client, url, key, **params):
    return await client.get(url + "/architecture/impact", params={
        "entity_id": key, "index_generation": 1, **params})


async def test_reverse_impact_and_aliases(async_client):
    _, url, ids = await setup(async_client, [("Display.tsx", UI), ("services/tides.py", API)])
    save = ids["function", "save"]
    route = ids["route", "POST /coast/readings"]
    request = ids["http_request", "POST /coast/readings"]
    hook = ids["hook", "useGauge"]
    result = (await analyze(async_client, url, save)).json()
    assert result["incoming"] == result["direct"] == [route]
    assert result["indirect"] == [request, hook]
    assert result["paths"][-1] == [hook, request, route, save]
    assert set(result["outgoing"]) == {ids["method", "TideService.record"], ids["schema", "Reading"]}
    assert len(result["relationships"]) == 6
    assert not result["cycle_edges"] and not result["truncated"]
    assert not {ids["model", "Tide"], ids["table", "tides"]}.intersection(result["entities"])
    schema = (await analyze(async_client, url, ids["class", "Reading"])).json()
    assert schema["target"] == ids["schema", "Reading"]
    assert schema["direct"] == [save]
    assert len([e for e in schema["relationships"] if e["source"] == save]) == 2
    for param in ("max_depth", "max_nodes"):
        short = (await analyze(async_client, url, save, **{param: 1})).json()
        assert short["limit_reasons"] == [param] and short["truncated"]
        assert short["direct"] == [route] and not short["indirect"]


async def test_flow_and_mapping(async_client):
    _, url, ids = await setup(async_client, [("Display.tsx", UI), ("services/tides.py", API)])
    flow = (await analyze(async_client, url, ids["function", "useGauge"], mode="flow", max_depth=5)).json()
    assert len(flow["paths"]) == 6 and len(flow["relationships"]) == 7
    assert flow["unresolved"][0]["reason"] == "no_matching_route"
    get = ids["http_request", "GET /coast/latest"]
    isolated = (await analyze(async_client, url, get, mode="flow")).json()
    assert not isolated["paths"] and not isolated["relationships"] and isolated["unresolved"]
    orm = (await analyze(async_client, url, ids["model", "Tide"], mode="flow")).json()
    assert [e["semantics"] for e in orm["relationships"]] == ["structural mapping", "structural membership"]
    assert orm["paths"][-1] == [ids["model", "Tide"], ids["table", "tides"], ids["field", "tides.id"]]


async def test_unseen_branches_cycles_and_disconnected(async_client):
    _, url, ids = await setup(async_client, UNSEEN)
    result = (await analyze(async_client, url, ids["function", "cards"], mode="flow", max_depth=8)).json()
    assert len(result["paths"]) == 6 and len(result["relationships"]) == 7
    assert not result["cycle_edges"] and not result["truncated"]
    assert sum(path[-1] == ids["function", "title"] for path in result["paths"]) == 1
    for mode in ("flow", "impact"):
        key = ids["function", "loop_a"]
        cycle = (await analyze(async_client, url, key, mode=mode)).json()
        assert len(cycle["cycle_edges"]) == 1 and len(cycle["paths"]) == 1
        assert key not in cycle["direct"] + cycle["indirect"]
        alone = (await analyze(async_client, url, ids["function", "alone"], mode=mode)).json()
        assert not alone["relationships"] and not alone["paths"]


async def test_stale_partial_generation_and_scope(async_client):
    p, url, ids = await setup(async_client, UNSEEN)
    key = ids["function", "cards"]
    assert (await analyze(async_client, url, key, index_generation=2)).status_code == 409
    assert (await analyze(async_client, url, "foreign")).status_code == 404
    assert (await analyze(async_client, url, key, max_depth=9)).status_code == 422
    assert (await analyze(async_client, url, key, max_nodes=501)).status_code == 422
    (Path(p["root_path"]) / "library.py").write_text("def broken(")
    assert (await analyze(async_client, url, key)).status_code == 409
    assert (await async_client.post(url + "/index")).json()["freshness"] == "partial"
    for mode in ("flow", "impact"):
        denied = await analyze(async_client, url, key, mode=mode, index_generation=2)
        assert denied.status_code == 409 and denied.json()["detail"]["freshness"] == "partial"
