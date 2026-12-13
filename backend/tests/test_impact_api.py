from pathlib import Path

import pytest

from app.code_parser.identity import stable_symbol_id
from app.services import changes, indexer, llm
from tests.test_index_freshness import index
from tests.test_resolution import inspect_graph, workspace

SOURCES = {
    "payments.py": """def normalize(amount): return amount
def process_payment(amount):
    api_key = 'abcdef123456'
    external(amount)
    return normalize(amount)
def unrelated(): return 'BODY_ONLY'
def recursive(): recursive()
""",
    "checkout.py": "from payments import process_payment\ndef checkout(): return process_payment(1)",
    "refunds.py": "from payments import process_payment\ndef refund(): return process_payment(-1)",
    "orders.py": "from checkout import checkout\ndef place_order(): return checkout()",
}


def target(p):
    return stable_symbol_id(p["id"], "python", "payments.py", "function", "process_payment")


async def get(client, p, expected=200, **params):
    params.setdefault("symbol_id", target(p))
    result = await client.get(f"/api/projects/{p['id']}/impact", params=params)
    assert result.status_code == expected, result.text
    assert "abcdef123456" not in result.text and "BODY_ONLY" not in result.text
    return result.json()


@pytest.fixture
async def payments(tmp_path, async_client):
    p = await workspace(tmp_path / "payments", SOURCES)
    await index(async_client, p)
    return p


async def test_payments(payments, async_client, save):
    p = payments
    names, edges = await inspect_graph(p)
    sid = target(p)
    assert names[sid] == "payments.py:process_payment"
    assert ("checkout.py:checkout", "calls", names[sid], 2, 24, 0, "explicit_import") in edges
    all_kinds = await get(async_client, p)
    assert all_kinds == await get(async_client, p)
    assert {(d["path"], d["qualified_name"]) for d in all_kinds["direct"] if d["kinds"] == ["imports"]} == {
        ("checkout.py", "<module>"), ("refunds.py", "<module>")}
    data = await get(async_client, p, kind="calls")
    assert data["generation"] == 1 and data["freshness"] == "fresh" and not data["truncated"]
    assert (data["target"]["start_line"], data["target"]["end_line"]) == (2, 5)
    assert {(d["path"], d["qualified_name"], d["distance"]) for d in data["direct"]} == {
        ("checkout.py", "checkout", 1), ("refunds.py", "refund", 1)}
    indirect, = data["indirect"]
    assert indirect["distance"] == 2 and indirect["classification"] == "indirect"
    assert [names[i] for i in indirect["path_ids"]] == ["orders.py:place_order", "checkout.py:checkout", names[sid]]
    assert [(e["path"], e["line"], e["column"], e["kind"], e["rule"]) for e in indirect["evidence"]] == [
        ("orders.py", 2, 27, "calls", "explicit_import"), ("checkout.py", 2, 24, "calls", "explicit_import")]
    assert [x["qualified_name"] for x in data["outgoing"]] == ["normalize"]
    assert set(data["affected_files"]) == {"checkout.py", "refunds.py", "orders.py"}
    assert data["unresolved_count"] >= 1 and all(not name.endswith(":external") for name in names.values())
    assert (await get(async_client, p, max_depth=1))["limit_reasons"] == ["max_depth"]
    assert (await get(async_client, p, max_nodes=1))["limit_reasons"] == ["max_nodes"]
    imported = await get(async_client, p, kind=["imports", "inherits"])
    assert [n["kinds"] for n in imported["direct"]] == [["imports"], ["imports"]]
    assert (await save(p, "payments.py", SOURCES["payments.py"].replace("normalize(amount)\n", "normalize(2)\n"))).status_code == 200
    assert (await get(async_client, p, 409))["detail"]["freshness"] == "dirty"
    await index(async_client, p)
    assert (await get(async_client, p))["generation"] == 2
    assert (await get(async_client, p, 409, index_generation=1))["detail"]["code"] == "generation_mismatch"


async def test_isolation_limits_and_external(payments, async_client, tmp_path):
    other = await workspace(tmp_path / "other", SOURCES)
    await get(async_client, other, 409)
    await index(async_client, other)
    await get(async_client, payments, 404, symbol_id=target(other))
    await get(async_client, payments, 404, symbol_id="unknown")
    for params in [dict(max_depth=0), dict(max_depth=9), dict(max_nodes=0), dict(max_nodes=501), dict(kind="invalid")]:
        await get(async_client, payments, 422, **params)
    file = Path(payments["root_path"], "checkout.py")
    file.write_bytes(file.read_bytes().replace(b"(1)", b"(2)"))
    assert (await get(async_client, payments, 409))["detail"]["code"] == "index_not_fresh"
    assert (await get(async_client, other))["generation"] == 1
    file.write_bytes(b"def broken(:")
    await index(async_client, payments)
    assert (await get(async_client, payments, 409))["detail"]["freshness"] == "incomplete"


async def test_evidence_cap(tmp_path, async_client):
    p = await workspace(tmp_path / "sites", {"payments.py": "def process_payment(): pass\ndef caller():\n"
                                             + "    process_payment()\n" * 2001})
    await index(async_client, p)
    data = await get(async_client, p)
    assert data["examined_sites"] == 2000 and data["limit_reasons"] == ["max_sites"]
    assert [d["qualified_name"] for d in data["direct"]] == ["caller"]
    assert data["direct"][0]["evidence"][0]["line"] == 3


async def test_failed(payments, async_client, monkeypatch):
    async def fail(*args):
        raise RuntimeError()
    monkeypatch.setattr(indexer, "publish_graph", fail)
    await index(async_client, payments)
    assert (await get(async_client, payments, 409))["detail"]["freshness"] == "failed"


async def test_typescript_cycle(tmp_path, async_client):
    p = await workspace(tmp_path / "ts", {
        "a.ts": 'import {b} from "./b"; export function a(){ b(); }',
        "b.ts": 'import {c} from "./c"; export function b(){ c(); }',
        "c.ts": 'import {a} from "./a"; export function c(){ a(); c(); }',
    })
    await index(async_client, p)
    nodes, _ = await inspect_graph(p)
    result = await get(async_client, p, kind="calls", symbol_id=next(k for k, v in nodes.items() if v == "c.ts:c"))
    assert [d["qualified_name"] for d in result["direct"]] == ["b"]
    assert [d["qualified_name"] for d in result["indirect"]] == ["a"]
    assert {d["qualified_name"] for d in result["outgoing"]} == {"a", "c"}
    assert not result["truncated"]


async def test_targeted_change(payments, async_client, monkeypatch):
    p = payments
    url = f"/api/projects/{p['id']}/changes/"
    body = dict(request="Update processing", target_symbol_id=target(p), index_generation=1)
    prompts = []

    async def fake(system, user, **kwargs):
        prompts.append(user)
        assert "return normalize(amount)" in user and "REDACTED" in user and "abcdef123456" not in user
        assert "def checkout()" in user and "def refund()" in user and "explicit_import" in user
        assert "def normalize(amount)" in user and "BODY_ONLY" not in user and "process_payment(-1)" not in user
        assert "complete=True" in user and "imports" in user
        return {"summary": "Suggestion", "risk": "high", "static_impact": {"direct": ["fake"]},
                "content": "def helper(): pass"}

    monkeypatch.setattr(llm, "call_external_llm", fake)
    assert (await async_client.post(url + "analyze", json=body)).status_code == 503
    monkeypatch.setattr(llm, "send_blocker", lambda: None)
    for extra, status in [(dict(index_generation=2), 409), (dict(target_symbol_id="missing"), 404),
                          (dict(target_symbol_id=None), 422)]:
        assert (await async_client.post(url + "analyze", json={**body, **extra})).status_code == status
    assert not prompts
    result = (await async_client.post(url + "analyze", json=body)).json()
    assert result["risk"] == "high" and result["assessment_source"] == "model"
    assert result["static_impact"] == await get(async_client, p)
    assert result["target_context"]["complete"]
    body["steps"] = [{"action": "create", "path": "helper.py", "what": "add a helper"}]
    proposal = await async_client.post(url + "propose", json=body)
    assert proposal.status_code == 200 and len(prompts) == 2
    assert proposal.json()["static_impact"] == result["static_impact"]
    assert not Path(p["root_path"], "helper.py").exists()


async def test_modify_and_midflight_edit(tmp_path, async_client, monkeypatch):
    source = "def process_payment(amount): return amount\ndef unrelated(): return 999"
    p = await workspace(tmp_path / "edit", {**SOURCES, "payments.py": source})
    await index(async_client, p)
    path = Path(p["root_path"], "payments.py")
    url = f"/api/projects/{p['id']}/changes/propose"
    body = dict(request="double payment", target_symbol_id=target(p), index_generation=1,
                steps=[dict(action="modify", path="payments.py", what="double payment")])
    calls = []

    async def fake(system, user, **kwargs):
        calls.append(user)
        assert "def process_payment" in user and "unrelated" not in user and "def checkout" in user
        return {"edits": [{"old": "return amount", "new": "return amount * 2"}]}

    monkeypatch.setattr(llm, "send_blocker", lambda: None)
    monkeypatch.setattr(llm, "call_external_llm", fake)
    result = await async_client.post(url, json=body)
    assert result.status_code == 200 and "return amount * 2" in result.json()["files"][0]["diff"]
    assert path.read_text() == source
    prepare = changes._prepare_step

    async def edit(*args):
        messages = await prepare(*args)
        path.write_bytes(source.replace("999", "888").encode())
        return messages

    monkeypatch.setattr(changes, "_prepare_step", edit)
    result = await async_client.post(url, json=body)
    assert result.status_code == 409 and len(calls) == 1


async def test_partial_target_and_bounded_neighbors(tmp_path, async_client, monkeypatch):
    source = "def process_payment(amount):\n" + "    # padding\n" * 400 + "    return amount"
    callers = "\n".join(f"def caller{i}(): process_payment({i})" for i in range(12))
    p = await workspace(tmp_path / "big", {"payments.py": source + "\n" + callers})
    await index(async_client, p)

    async def fake(system, user, **kwargs):
        assert "complete=False" in user and user.count("def caller") == 4
        assert "process_payment(11)" not in user
        return {"summary": "review"}

    monkeypatch.setattr(llm, "send_blocker", lambda: None)
    monkeypatch.setattr(llm, "call_external_llm", fake)
    result = await async_client.post(f"/api/projects/{p['id']}/changes/analyze", json={
        "request": "payment amount", "target_symbol_id": target(p)})
    assert result.status_code == 200 and not result.json()["target_context"]["complete"]
    assert len(result.json()["static_impact"]["direct"]) == 12


async def test_inheritance_and_isolated_symbol(tmp_path, async_client):
    p = await workspace(tmp_path / "classes", {"a.py": "class Base: pass\nclass Derived(Base): pass\ndef solo(): pass"})
    await index(async_client, p)
    names, _ = await inspect_graph(p)
    ids = {v: k for k, v in names.items()}
    result = await get(async_client, p, symbol_id=ids["a.py:Base"], kind="inherits")
    derived, = result["direct"]
    assert derived["qualified_name"] == "Derived" and derived["kinds"] == ["inherits"]
    empty = await get(async_client, p, symbol_id=ids["a.py:solo"])
    assert not empty["direct"] and not empty["outgoing"] and not empty["truncated"]
