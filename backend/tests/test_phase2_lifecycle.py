"""Inert handover fixture. No model transport or project execution."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from app.services import grounding, llm
from tests.test_index_freshness import index, rows, status
from tests.test_indexed_retrieval import search
from tests.test_resolution import inspect_graph
from tests.test_symbol_graph_api import graph
from tests.test_zip_import import make_zip, upload


async def test_phase2_lifecycle(async_client, monkeypatch):
    client = async_client
    old = "def calculate_charge(amount):\n    return adjust(amount)"
    new = "# updated formula\ndef calculate_charge(amount):\n    return amount * 3"
    prefix = "def adjust(amount): return amount * 2\n"
    sources = {
        "billing.py": prefix + old,
        "cart.py": "from billing import calculate_charge\ndef checkout(): return calculate_charge(7)",
        "orders.py": "from cart import checkout\ndef submit_order(): return checkout()",
        "tax.ts": "export function tax(n: number) { return n * 2; }",
        "discount.js": "export const discount = n => n / 2;",
        "total.go": "package price\nfunc Total(n int) int { return n }",
    }
    archive = make_zip(list(sources.items()))

    async def imported():
        reply = await upload(client, "handover-" + uuid4().hex, archive)
        assert reply.status_code == 201
        p = reply.json()
        assert (await index(client, p))["freshness"] == "fresh"
        return p

    p, other = await imported(), await imported()
    other_before = await inspect_graph(other)
    url = f"/api/projects/{p['id']}"
    path = Path(p["root_path"], "billing.py")
    original = path.read_bytes()
    names, edges = await inspect_graph(p)
    ids = {v: k for k, v in names.items()}
    sid = ids["billing.py:calculate_charge"]
    assert sid not in other_before[0]
    for file, name in [("tax.ts", "tax"), ("discount.js", "discount"), ("total.go", "Total"),
                       ("billing.py", "calculate_charge")]:
        evidence, chunks = await rows(p, file)
        assert evidence.source_sha256 == sha256(sources[file].encode()).hexdigest()
        assert any(c.metadata_json["symbol_id"] == ids[f"{file}:{name}"] for c in chunks)
    files = await graph(client, p)
    assert {(e["source"], e["target"]) for e in files["links"]} == {
        ("orders.py", "cart.py"), ("cart.py", "billing.py")}
    local = await graph(client, p, level="symbol", symbol_id=sid, depth=1)
    assert {sid, ids["cart.py:checkout"], ids["billing.py:adjust"]} <= {n["id"] for n in local["nodes"]}
    assert ids["orders.py:submit_order"] not in {n["id"] for n in local["nodes"]}
    question = "How does calculate_charge compute the amount?"
    citation = {"excerpt_id": "E1", "line_start": 2, "line_end": 3}

    async def check(version, body, start):
        symbols = await graph(client, p, level="symbol")
        assert symbols["meta"]["generation"] == version
        assert any(e["source"] == sid and e["target"] == ids["billing.py:adjust"]
                   for e in symbols["links"]) == (version != 2)
        result = await client.get(url + "/impact", params={"symbol_id": sid, "kind": "calls"})
        impact = result.json()
        assert impact["generation"] == version
        assert [n["qualified_name"] for n in impact["direct"]] == ["checkout"]
        assert [n["qualified_name"] for n in impact["indirect"]] == ["submit_order"]
        e = (await search(p, question)).excerpts[0]
        assert e.symbol_id == sid and e.complete and e.generation == version and e.text == body
        assert e.file_sha256 == sha256(path.read_bytes()).hexdigest() and e.start_line == start
        cite = dict(citation, line_start=start, line_end=start+1)
        assert grounding.validate_citations([cite], [e], p["root_path"])[0].status == "verified"
        assert await inspect_graph(other) == other_before
        return e

    async def dirty(previous, expected):
        assert (await status(client, p))["freshness"] == "dirty"
        await graph(client, p, 409, level="symbol")
        assert not (await graph(client, p))["links"]
        assert (await client.get(url + "/impact", params={"symbol_id": sid})).status_code == 409
        fallback = (await search(p, question)).excerpts
        assert all(e.origin == "disk" for e in fallback)
        e = next(e for e in fallback if e.path == "billing.py")
        assert expected in e.text and e.file_sha256 == sha256(path.read_bytes()).hexdigest()
        cite = dict(citation, line_start=previous.start_line, line_end=previous.end_line)
        assert grounding.validate_citations([cite], [previous], p["root_path"])[0].status == "stale"
        assert (await status(client, other))["freshness"] == "fresh"
        assert (await index(client, p))["freshness"] == "fresh"

    first = await check(1, old, 2)

    async def fake(system, user, **kwargs):
        assert "return adjust(amount)" in user
        if "STATIC" in system:
            assert "def checkout()" in user
        return {"answerable": True, "answer": "Calls adjust.", "citations": [citation],
                "summary": "Replace the helper", "edits": [{"old": old, "new": new}]}

    monkeypatch.setattr(llm, "call_external_llm", fake)
    monkeypatch.setattr(llm, "send_blocker", lambda: None)
    chat = await client.post(url + "/chat", json={"message": question})
    assert chat.json()["status"] == "answered_verified"
    payload = dict(request="Update calculate_charge", target_symbol_id=sid, index_generation=1)
    result = await client.post(url + "/changes/analyze", json=payload)
    assert result.json()["static_impact"]["target"]["symbol_id"] == sid
    payload["steps"] = [dict(action="modify", path="billing.py", what="Change the formula")]
    proposal = (await client.post(url + "/changes/propose", json=payload)).json()
    assert proposal["status"] == "proposed" and "amount * 3" in proposal["files"][0]["diff"]
    approval = dict(proposal_id=proposal["proposal_id"])
    assert (await client.post(url + "/changes/apply", json=dict(approval, paths=[]))).status_code == 400
    assert path.read_bytes() == original
    assert (await client.post(url + "/changes/apply", json=dict(approval, paths=["billing.py"]))).status_code == 200
    await dirty(first, "amount * 3")
    second = await check(2, new.split("\n", 1)[1], 3)
    assert second.chunk_id != first.chunk_id
    assert (await client.post(url + "/changes/revert", json=approval)).status_code == 200
    assert path.read_bytes() == original
    await dirty(second, "return adjust(amount)")
    await check(3, old, 2)
    assert await inspect_graph(p) == (names, edges)
