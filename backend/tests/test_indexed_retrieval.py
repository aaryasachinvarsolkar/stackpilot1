"""Inert multi-language workspaces on the migrated test database."""

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from app.database import AsyncSessionLocal
from app.models import CodeChunk
from app.models.project import Project
from app.services import grounding, indexed_retrieval, llm
from app.services.retrieval_contracts import RankedCandidate
from tests.test_index_freshness import index
from tests.test_resolution import inspect_graph, workspace
from tests.test_symbol_graph_api import graph


async def search(p, question, **kwargs):
    async with AsyncSessionLocal() as db:
        return await grounding.retrieve_for_project(db, await db.get(Project, p["id"]), question, **kwargs)


@pytest.mark.parametrize("path,header,body,name", [
    ("a.py", "# pricing", "def computeTax(amount):\n    return amount * 2", "computeTax"),
    ("a.ts", "// pricing", "export function computeTax(amount: number) {\n  return amount * 2;\n}", "computeTax"),
    ("a.js", "// pricing", "const computeTax = amount => amount * 2;", "computeTax"),
    ("a.go", "package pricing", "func ComputeTax(amount int) int {\n return amount * 2\n}", "ComputeTax"),
])
async def test_complete(tmp_path, async_client, path, header, body, name):
    source = header + "\n" + body
    p = await workspace(tmp_path / "p", {path: source})
    await index(async_client, p)
    e = (await search(p, name)).excerpts[0]
    nodes, _ = await inspect_graph(p)
    assert e.complete and e.origin == "indexed" and e.chunk_id and e.generation == 1
    assert nodes[e.symbol_id] == f"{path}:{name}"
    assert e.qualified_name == name and e.text == body
    assert (e.start_line, e.end_line) == (2, len(source.splitlines()))
    assert e.file_sha256 == hashlib.sha256(source.encode()).hexdigest()


@pytest.mark.parametrize("question", ["Ledger.settle", "invoiceToken", "surcharge"])
async def test_method_signature_docs_and_overlap(tmp_path, async_client, question):
    p = await workspace(tmp_path / "p", {"ledger.py": '''class Ledger:
    def settle(self, invoiceToken):
        """Apply surcharge"""
        return invoiceToken
'''})
    await index(async_client, p)
    e, = (await search(p, question)).excerpts
    assert e.qualified_name == "Ledger.settle" and e.complete and "invoiceToken" in e.signature


async def test_mixed_disk_and_corrupt_chunk(tmp_path, async_client):
    p = await workspace(tmp_path / "p", {"README.md": "deployment handbook", "a.rs": "fn RustBinding() {}",
                                        "a.py": "def helloWorld(): return 12", "config.json": '{"region":"northeast"}'})
    assert (await search(p, "helloWorld")).excerpts[0].origin == "disk"
    await index(async_client, p)
    for query, path in [("deployment", "README.md"), ("RustBinding", "a.rs"), ("northeast", "config.json")]:
        e = (await search(p, query)).excerpts[0]
        assert e.path == path and e.origin == "disk" and not e.complete
    async with AsyncSessionLocal() as db:
        await db.execute(update(CodeChunk).where(CodeChunk.project_id == p["id"]).values(content="invented"))
        await db.commit()
    e = (await search(p, "helloWorld")).excerpts[0]
    assert e.origin == "disk" and "invented" not in e.text


async def test_boundary_and_read_failure(tmp_path, async_client, monkeypatch):
    source = "def invoiceTotal():\n" + "    # a line\n" * 50 + "    return 42"
    p = await workspace(tmp_path / "p", {"a.py": source})
    await index(async_client, p)
    e, = (await search(p, "invoiceTotal")).excerpts
    assert e.complete and e.end_line == 52 and e.text == source

    async def broken(*args):
        raise SQLAlchemyError("index unavailable")

    monkeypatch.setattr(indexed_retrieval, "_symbols", broken)
    async with AsyncSessionLocal() as db:
        project = await db.get(Project, p["id"])
        fallback = await grounding.retrieve_for_project(db, project, "invoiceTotal")
        assert fallback.excerpts[0].origin == "disk"
        assert await db.get(Project, project.id, populate_existing=True)


async def test_limits(tmp_path, async_client):
    source = "def huge():\n" + "    # padding\n" * 400 + "    return uniqueNeedle"
    files = {f"{i}.py": "\n".join(f"def useful{i}_{j}(): return {j}" for j in range(6)) for i in range(4)}
    p = await workspace(tmp_path / "p", {**files, "big.py": source})
    await index(async_client, p)
    e = (await search(p, "uniqueNeedle", max_chars=700)).excerpts[0]
    assert not e.complete and e.origin == "indexed" and "uniqueNeedle" in e.text and len(e.text) <= 700
    assert e.text == "\n".join(source.splitlines()[e.start_line-1:e.end_line])

    class All:
        def rank(self, question, candidates):
            return [RankedCandidate(c, 1, "test") for c in candidates if c.path != "big.py"]

    for budget in (100, 90000):
        result = await search(p, "useful", ranker=All(), max_chars=budget, max_excerpts=90)
        assert result.total_chars <= min(budget, 24000)
        paths = [e.path for e in result.excerpts]
        assert 0 < len(paths) <= 8 and max(paths.count(path) for path in paths) <= 3
        if budget > 100:
            assert len(paths) == 8


async def test_ranker_isolation_redaction_and_validation(tmp_path, async_client):
    other = await workspace(tmp_path / "q", {"a.py": "def xenoforeignmarker(): pass"})
    await index(async_client, other)
    p = await workspace(tmp_path / "p", {"a.py": '''def payment():
    api_key = 'abcdef123456'
    key = """-----BEGIN PRIVATE KEY-----
hiddenmaterial
-----END PRIVATE KEY-----"""
    return 42
'''})
    await index(async_client, p)

    class Check:
        def rank(self, question, candidates):
            c, = candidates
            assert c.project_id == p["id"] and c.complete and c.origin == "indexed"
            assert "abcdef123456" not in c.text and "hiddenmaterial" not in c.text and "REDACTED" in c.text
            for edit in (dict(project_id=other["id"]), dict(text="invented"), dict(start_line=0),
                         dict(generation=0), dict(symbol_id="unknown")):
                yield RankedCandidate(replace(c, **edit), 20, "bad")
            yield RankedCandidate(c, 5, "test")

    e, = (await search(p, "payment", ranker=Check())).excerpts
    assert e.score == 5 and e.redactions and "hiddenmaterial" not in e.text
    assert not (await search(p, "xenoforeignmarker")).excerpts


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, "4", None])
async def test_scores(tmp_path, async_client, bad):
    p = await workspace(tmp_path / "p", {"a.py": "def payment(): pass"})
    await index(async_client, p)

    class Bad:
        def rank(self, question, candidates):
            return [RankedCandidate(candidates[0], bad, "test")]

    assert not (await search(p, "payment", ranker=Bad())).excerpts


async def test_external_edit_during_ranking(tmp_path, async_client):
    p = await workspace(tmp_path / "p", {"a.py": "def payment(): return 1"})
    await index(async_client, p)

    class Edit:
        def rank(self, question, candidates):
            Path(p["root_path"], "a.py").write_bytes(b"def payment(): return 2")
            return [RankedCandidate(candidates[0], 1, "test")]

    e, = (await search(p, "payment", ranker=Edit())).excerpts
    assert e.origin == "disk" and "return 2" in e.text
    assert (await search(p, "payment")).excerpts[0].origin == "disk"


async def test_indexed_chat_and_changes(tmp_path, async_client, monkeypatch):
    p = await workspace(tmp_path / "p", {"a.py": "def invoiceTotal(): return 42\ndef unrelated(): pass"})
    await index(async_client, p)
    url = f"/api/projects/{p['id']}"
    calls = []

    async def fake_model(system, user, **kwargs):
        calls.append(user)
        assert "def invoiceTotal()" in user and "def unrelated()" not in user
        return {"answerable": True, "answer": "42", "citations": [
            {"excerpt_id": "E1", "line_start": 1, "line_end": 1}
        ], "summary": "invoice", "content": "def another(): pass"}

    monkeypatch.setattr(llm, "call_external_llm", fake_model)
    monkeypatch.setattr(llm, "send_blocker", lambda: None)
    chat = await async_client.post(url + "/chat", json={"message": "invoiceTotal"})
    assert chat.json()["status"] == "answered_verified"
    analysis = await async_client.post(url + "/changes/analyze", json={"request": "invoiceTotal"})
    assert analysis.json()["status"] == "analyzed"
    proposal = await async_client.post(url + "/changes/propose", json={
        "request": "invoiceTotal", "steps": [{"action": "create", "path": "new.py", "what": "invoiceTotal"}],
    })
    assert proposal.status_code == 200 and len(calls) == 3
    assert not Path(p["root_path"], "new.py").exists()


async def test_round_trip(tmp_path, async_client, save):
    body = "def calculate_tax(amount):\n    return amount * 2"
    p = await workspace(tmp_path / "demo", {
        "app.py": "from fees import calculate_tax\ndef checkout(): return calculate_tax(10)",
        "fees.py": body,
    })
    await index(async_client, p)
    nodes, edges = await inspect_graph(p)
    assert any(site[:3] == ("app.py:checkout", "calls", "fees.py:calculate_tax") for site in edges)
    files = await graph(async_client, p)
    link, = files["links"]
    assert (link["source"], link["target"], link["site_count"]) == ("app.py", "fees.py", 2)
    symbols = await graph(async_client, p, level="symbol")
    call, = [e for e in symbols["links"] if e["type"] == "calls"]
    assert nodes[call["source"]] == "app.py:checkout" and nodes[call["target"]] == "fees.py:calculate_tax"
    local = await graph(async_client, p, level="symbol", symbol_id=call["source"], depth=1)
    assert local["links"] == [call] and len(local["nodes"]) == 2
    question = "How does calculate_tax compute the amount?"
    first = (await search(p, question)).excerpts[0]
    assert first.symbol_id == call["target"] and first.complete and first.text == body
    citation = {"excerpt_id": "E1", "line_start": 1, "line_end": 2}
    assert grounding.validate_citations([citation], [first], p["root_path"])[0].status == "verified"
    assert (await save(p, "fees.py", body.replace("* 2", "* 3"))).status_code == 200
    assert (await graph(async_client, p, 409, level="symbol"))["detail"]["freshness"] == "dirty"
    assert not (await graph(async_client, p))["links"]
    assert grounding.validate_citations([citation], [first], p["root_path"])[0].status == "stale"
    fallback = (await search(p, question)).excerpts[0]
    assert fallback.origin == "disk" and "* 3" in fallback.text
    await index(async_client, p)
    restored = (await search(p, question)).excerpts[0]
    assert restored.complete and restored.symbol_id == first.symbol_id and restored.generation == 2
    assert "* 3" in restored.text and (await graph(async_client, p, level="symbol"))["links"] == symbols["links"]
