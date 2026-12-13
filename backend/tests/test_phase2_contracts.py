"""Lock current public shapes. No call extraction or static graph is assumed."""

from dataclasses import FrozenInstanceError, replace
from hashlib import sha256

import pytest

from app.code_parser.identity import stable_symbol_id
from app.services.retrieval import Excerpt, RetrievalResult, retrieve
from app.services.retrieval_contracts import Candidate, RankedCandidate, Ranker
from tests.fixtures.phase2_cases import SOURCES, write_workspace


async def test_existing_graph_contract(async_client, project):
    from pathlib import Path

    write_workspace(Path(project["root_path"]))
    inventory = (await async_client.get(f"/api/projects/{project['id']}/graph")).json()
    assert inventory["meta"]["inventory_only"] and inventory["links"] == []
    indexed = await async_client.post(f"/api/projects/{project['id']}/index")
    assert indexed.json()["freshness"] == "fresh"
    response = await async_client.get(f"/api/projects/{project['id']}/graph")
    assert response.status_code == 200
    graph = response.json()
    assert isinstance(graph["summary"], str)
    assert isinstance(graph["nodes"], list) and isinstance(graph["links"], list)
    assert set(SOURCES) <= {node["path"] for node in graph["nodes"]}
    for node in graph["nodes"]:
        assert all(isinstance(node[key], str) for key in ("id", "label", "type", "path"))
        assert node["id"] == node["path"]
    # Verified reciprocal imports exercise the original frontend link shape.
    assert graph["links"]
    for link in graph["links"]:
        assert all(isinstance(link[key], str) for key in ("source", "target", "type"))


def test_existing_disk_retrieval_contract(tmp_path):
    root = write_workspace(tmp_path / "one")
    result = retrieve(root, "alpha.py entry", max_excerpts=1, max_chars=512)
    assert isinstance(result, RetrievalResult)
    assert result.problem is None and not result.scan_truncated
    assert result.files_scanned == 2 and len(result.excerpts) == 1
    hit = result.excerpts[0]
    assert isinstance(hit, Excerpt) and hit.id == "E1" and hit.path == "alpha.py"
    assert hit.file_sha256 == sha256(SOURCES[hit.path].encode()).hexdigest()
    assert hit.start_line == 1 and hit.score > 0 and hit.redactions == 0
    assert hit.text == "\n".join(SOURCES[hit.path].split("\n")[:hit.end_line])
    assert "def entry()" in hit.text and result.total_chars == len(hit.text) <= 512


def test_identity_v1_and_project_isolation(tmp_path):
    def identity(project, path, name):
        return stable_symbol_id(project, "python", path, "function", name)

    for project in ("one", "two"):
        write_workspace(tmp_path / project / "src")
    key = identity("one", "src/alpha.py", "entry")
    assert key == "f808b9d046afd66bd65c6288bdcd206873185eace4df3f6be9de639c5e328aaf"
    assert identity("one", r"src\alpha.py", "entry") == key
    assert identity("two", "src/alpha.py", "entry") != key
    assert identity("one", "src/Alpha.py", "entry") != key
    assert identity("one", "src/alpha.py", "outer.entry") != key
    assert identity("one", "src/alpha.py", "local") != identity("one", "src/beta.py", "local")


@pytest.mark.parametrize("path", ["", ".", "../alpha.py", "/alpha.py", r"C:\alpha.py", r"a\..\b"])
def test_identity_requires_relative_path(path):
    with pytest.raises(ValueError):
        stable_symbol_id("one", "python", path, "function", "entry")


def test_ranker_contract_can_be_used_without_a_retrieval_adapter():
    class FixtureRanker:
        def rank(self, question, candidates):
            return [RankedCandidate(item, 1.0, "fixture") for item in candidates]

    candidate = Candidate(
        project_id="one", symbol_id=stable_symbol_id("one", "python", "alpha.py", "function", "entry"),
        chunk_id="old", path="alpha.py", start_line=2, end_line=3,
        file_sha256=sha256(SOURCES["alpha.py"].encode()).hexdigest(), generation=1,
        kind="function", origin="indexed", complete=True, text="def entry():\n    return local()",
    )
    ranker: Ranker = FixtureRanker()
    ranked, = ranker.rank("entry", (candidate,))
    assert ranked.candidate is candidate and ranked.channel == "fixture"
    assert replace(candidate, chunk_id="new").symbol_id == candidate.symbol_id
    with pytest.raises(FrozenInstanceError):
        candidate.text = "mutated"
    with pytest.raises(FrozenInstanceError):
        ranked.score = 0
