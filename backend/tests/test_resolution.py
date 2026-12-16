"""End-to-end tests use inert sources and the real migrated SQLite schema."""

import asyncio
import uuid

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.code_parser.identity import stable_symbol_id
from app.database import AsyncSessionLocal
from app.models import CodeChunk, FileEvidence, Project, ProjectFile, ProjectIndexState, SymbolEdge, SymbolNode
from app.services import index_state, indexer
from tests.fixtures.phase2_cases import SOURCES
from tests.test_index_freshness import index, rows, status, simulate_previous_parser


async def workspace(root, sources):
    root.mkdir()
    for name, contents in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents.encode())
    pid = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        db.add(Project(id=pid, name=pid, root_path=str(root)))
        await db.commit()
    return {"id": pid, "root_path": str(root)}


async def inspect_graph(project, *, fresh=True):
    pid = project["id"]
    async with AsyncSessionLocal() as db:
        state = await db.get(ProjectIndexState, pid)
        if fresh:
            assert state.status == "fresh" and state.completed_at and state.generation > 0
            assert (await db.get(Project, pid)).is_indexed
        files = {f.id: f.file_path for f in await db.scalars(select(ProjectFile).filter_by(project_id=pid))}
        evidence = {row.file_id: row.evidence for row in await db.scalars(select(FileEvidence).filter_by(project_id=pid))}
        chunks = {(c.file_id, c.chunk_index): c for c in await db.scalars(select(CodeChunk).filter_by(project_id=pid))}
        nodes = {}
        for node in await db.scalars(select(SymbolNode).filter_by(project_id=pid)):
            path = files[node.file_id]
            if fresh:
                data = evidence[node.file_id]
                assert node.symbol_id == stable_symbol_id(pid, data["language"], path, node.kind, node.qualified_name)
                if node.chunk_index is not None:
                    chunk = chunks[node.file_id, node.chunk_index]
                    assert chunk.metadata_json["symbol_id"] == node.symbol_id
                    assert (chunk.start_line, chunk.end_line) == (node.start_line, node.end_line)
            nodes[node.symbol_id] = f"{path}:{node.qualified_name}"
        edges = {}
        for edge in await db.scalars(select(SymbolEdge).filter_by(project_id=pid)):
            assert edge.provenance["resolver_version"] == state.resolver_version
            site = (nodes[edge.source_id], edge.kind, nodes[edge.target_id], edge.line, edge.column,
                    edge.binding_slot, edge.provenance["rule"])
            assert site not in edges
            edges[site] = edge.evidence_key
        if fresh:
            assert state.diagnostics["edge_count"] == len(edges)
            assert state.diagnostics["node_count"] == len(nodes)
        return nodes, edges


async def test_python_cycle_recursion_and_reverse_discovery(tmp_path, async_client, monkeypatch):
    p = await workspace(tmp_path / "cycle", SOURCES)
    original_scan = indexer.scan_workspace_files

    def reverse(root):
        found, complete, error = original_scan(root)
        return found[::-1], complete, error

    await index(async_client, p)
    nodes, edges = await inspect_graph(p)
    assert set(edges) == {
        ("alpha.py:<module>", "imports", "beta.py:remote", 1, 18, 0, "import_binding"),
        ("beta.py:<module>", "imports", "alpha.py:entry", 1, 19, 0, "import_binding"),
        ("alpha.py:entry", "calls", "alpha.py:local", 3, 12, 0, "lexical"),
        ("alpha.py:local", "calls", "beta.py:remote", 5, 12, 0, "explicit_import"),
        ("beta.py:remote", "calls", "alpha.py:entry", 3, 12, 0, "explicit_import"),
        ("beta.py:local", "calls", "beta.py:local", 5, 12, 0, "lexical"),
    }
    monkeypatch.setattr(indexer, "scan_workspace_files", reverse)
    await simulate_previous_parser(p["id"])
    await index(async_client, p)
    assert await inspect_graph(p) == (nodes, edges)


async def test_python_lexical_aliases_methods_and_inheritance(tmp_path, async_client):
    p = await workspace(tmp_path / "python", {
        "pkg/base.py": "class Base: pass\ndef f(): pass",
        "pkg/main.py": """from .base import f as g, Base
import pkg.base as mod
class A(Base):
    def run(self):
        self.work()
        return g()
    def work(self): pass
    @classmethod
    def build(cls): cls.work()
    @staticmethod
    def unknown(self): self.work()
def outer():
    def inner(): mod.f()
    inner()
def f(): pass
class B:
    def f(self): pass
    def method(self): f()
""",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert ("pkg/main.py:A", "inherits", "pkg/base.py:Base", 3, 9, 0, "explicit_base") in edges
    assert ("pkg/main.py:<module>", "imports", "pkg/base.py:Base", 1, 27, 1, "import_binding") in edges
    assert {s for s in edges if s[1] == "calls"} == {
        ("pkg/main.py:A.run", "calls", "pkg/main.py:A.work", 5, 9, 0, "same_receiver"),
        ("pkg/main.py:A.run", "calls", "pkg/base.py:f", 6, 16, 0, "explicit_import"),
        ("pkg/main.py:A.build", "calls", "pkg/main.py:A.work", 9, 21, 0, "same_receiver"),
        ("pkg/main.py:outer.inner", "calls", "pkg/base.py:f", 13, 18, 0, "explicit_import"),
        ("pkg/main.py:outer", "calls", "pkg/main.py:outer.inner", 14, 5, 0, "lexical"),
        ("pkg/main.py:B.method", "calls", "pkg/main.py:f", 18, 23, 0, "lexical"),
    }


async def test_typescript_and_js(tmp_path, async_client):
    p = await workspace(tmp_path / "web", {
        "lib/index.ts": "export default function start() {}\nexport class Base {}\nexport const log = () => 1;",
        "main.ts": """import start, {log as write, Base} from './lib';
import * as ns from './lib';
import type {log as typed} from './lib';
class View extends Base {
  run() { this.draw(); }
  draw() { write(); }
}
start();
ns.log();
typed();
""",
        "main.js": "const run = () => run();\nrun();",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert ("main.ts:View", "inherits", "lib/index.ts:Base", 4, 20, 0, "explicit_base") in edges
    assert {s for s in edges if s[1] == "calls"} == {
        ("main.ts:View.run", "calls", "main.ts:View.draw", 5, 11, 0, "same_receiver"),
        ("main.ts:View.draw", "calls", "lib/index.ts:log", 6, 12, 0, "explicit_import"),
        ("main.ts:<module>", "calls", "lib/index.ts:start", 8, 1, 0, "explicit_import"),
        ("main.ts:<module>", "calls", "lib/index.ts:log", 9, 1, 0, "explicit_import"),
        ("main.js:run", "calls", "main.js:run", 1, 19, 0, "lexical"),
        ("main.js:<module>", "calls", "main.js:run", 2, 1, 0, "lexical"),
    }
    assert not any(s[0].startswith("main.ts") and s[3] in (3, 10) for s in edges)


async def test_go_package_and_receivers(tmp_path, async_client):
    p = await workspace(tmp_path / "go", {
        "go.mod": "module example.org/demo\n",
        "util/work.go": "package util\nfunc Work() {}",
        "app/main.go": """package app
import helper "example.org/demo/util"
type Repo struct {}
func (r *Repo) Run() { r.Save() }
func Start() { local(); helper.Work() }
""",
        "app/other.go": "package app\nfunc local() { local() }\nfunc (r Repo) Save() { r.Run() }",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert set(edges) == {
        ("app/main.go:<module>", "imports", "util/work.go:<module>", 2, 8, 0, "import_binding"),
        ("app/main.go:Repo.Run", "calls", "app/other.go:Repo.Save", 4, 24, 0, "same_receiver"),
        ("app/main.go:Start", "calls", "app/other.go:local", 5, 16, 0, "package"),
        ("app/main.go:Start", "calls", "util/work.go:Work", 5, 25, 0, "explicit_import"),
        ("app/other.go:local", "calls", "app/other.go:local", 2, 16, 0, "package"),
        ("app/other.go:Repo.Save", "calls", "app/main.go:Repo.Run", 3, 24, 0, "same_receiver"),
    }
    (tmp_path / "go/go.mod").write_bytes(b"module example.org/else\n")
    assert (await status(async_client, p))["freshness"] == "dirty"
    assert (await index(async_client, p))["files_indexed"] == 0
    assert not any("util/work.go" in s[2] for s in (await inspect_graph(p))[1])

@pytest.mark.parametrize("files,reason", [
    ({"a.py": "def f(): pass\ndef f(): pass\nf()"}, "ambiguous"),
    ({"a.py": "def f(): pass\ndef g(f): f()"}, "shadowed"),
    ({"a.py": "def f(): pass\ndef g():\n    f()\n    f = 1"}, "shadowed"),
    ({"a.py": "import requests\nrequests.get('private')"}, "external"),
    ({"a.py": "handlers[key]()"}, "dynamic"),
    ({"a.js": "require(name)()"}, "dynamic"),
    ({"a.js": "const go = () => 1; function run(go) { go(); }"}, "shadowed"),
    ({"a.ts": "import {x} from './b'; x()", "b.ts": "export function x(){}",
      "b.js": "export function x(){}"}, "ambiguous"),
    ({"a.ts": "import {x} from './b'; x()"}, "missing_module"),
    ({"a.ts": "import {x} from './b'; x()", "b.ts": "function x(){}"}, "unsupported"),
    ({"a.ts": "function f(x:number):void; function f(x:number){} f(1)"}, "ambiguous"),
    ({"a.ts": "class A { static run(){ this.f(); } f(){} }"}, "unsupported"),
    ({"a.js": "function run(){ if (flag) { const f=()=>0; } f(); }"}, "ambiguous"),
    ({"a.py": "def f(): pass\nclass C:\n    def run(self):\n        f = 0\n        f()"}, "shadowed"),
    ({"a.py": "class A:\n    def run(self): self.work()\n    def work(self): pass\nclass A: pass"}, "ambiguous"),
    ({"a.go": "package app\nfunc run(){ Work() }", "b.go": "package other\nfunc Work(){}"}, "ambiguous"),
    ({"a.go": "package app\nfunc run(i Interface) { i.Run() }"}, "shadowed"),
    ({"a.go": "package app\nimport . \"os\"\nfunc Run() {}\nfunc caller() { Run() }"}, "ambiguous"),
])
async def test_no_guessed_edges(tmp_path, async_client, files, reason):
    p = await workspace(tmp_path / "negative", files)
    result = await index(async_client, p)
    assert result["freshness"] == "fresh" and result["reason_counts"].get(reason)
    nodes, edges = await inspect_graph(p)
    assert not edges
    evidence, _ = await rows(p, next(iter(files)))
    assert reason in {i["reason"] for i in evidence.evidence["unresolved"]}
    assert "private" not in str(result)
    if "def f(): pass\ndef f()" in next(iter(files.values())):
        assert "a.py:f" not in nodes.values()


async def test_unchanged_callers_rebind_and_projects_are_isolated(tmp_path, async_client, monkeypatch):
    files = {"a.py": "from b import work\ndef run(): work()", "b.py": "def work(): pass"}
    p, q = [await workspace(tmp_path / name, files) for name in ("p", "q")]
    for project in (p, q):
        await index(async_client, project)
    before = await inspect_graph(q)
    nodes, edges = await inspect_graph(p)
    assert set(nodes).isdisjoint(before[0])
    assert ("a.py:run", "calls", "b.py:work", 2, 12, 0, "explicit_import") in edges
    original = (await rows(p, "a.py"))[1][0].id
    target = tmp_path / "p/b.py"
    target.write_bytes(b"def renamed(): pass")
    assert (await index(async_client, p))["files_indexed"] == 1
    assert not (await inspect_graph(p))[1]
    target.unlink()
    assert (await index(async_client, p))["files_removed"] == 1
    assert "b.py:renamed" not in (await inspect_graph(p))[0].values()
    target.write_bytes(files["b.py"].encode())
    await index(async_client, p)
    assert await inspect_graph(p) == (nodes, edges)
    assert await inspect_graph(q) == before
    next_resolver_version = index_state.RESOLVER_VERSION + 1
    monkeypatch.setattr(index_state, "RESOLVER_VERSION", next_resolver_version)
    assert (await status(async_client, p))["freshness"] == "needs_reindex"
    result = await index(async_client, p)
    assert (result["files_indexed"], result["resolver_version"], result["generation"]) == (0, next_resolver_version, 5)
    assert (await rows(p, "a.py"))[1][0].id == original
    assert await inspect_graph(p) == (nodes, edges)


async def test_failed_edge_insert_rolls_back_graph(tmp_path, async_client):
    p = await workspace(tmp_path / "failure", SOURCES)
    await index(async_client, p)
    before = await inspect_graph(p)

    def fail(session, *_):
        if any(isinstance(row, SymbolEdge) for row in session.new):
            raise RuntimeError("private source here")

    event.listen(Session, "before_flush", fail)
    try:
        result = await index(async_client, p)
    finally:
        event.remove(Session, "before_flush", fail)
    assert result["freshness"] == "failed" and result["generation"] == 1
    assert "private source" not in str(result)
    assert await inspect_graph(p, fresh=False) == before
    assert (await index(async_client, p))["generation"] == 2


@pytest.mark.parametrize("mutation", ["epoch", "source", "cancel"])
async def test_mutation_before_publication(tmp_path, async_client, monkeypatch, mutation):
    p = await workspace(tmp_path / "race", SOURCES)
    await index(async_client, p)
    original = indexer.publish_graph

    async def interleave(db, pid, *args):
        if mutation == "source":
            (tmp_path / "race/beta.py").write_bytes(b"def changed(): pass")
        elif mutation == "epoch":
            async with AsyncSessionLocal() as writer:
                await index_state.invalidate_project_index(writer, pid)
        else:
            raise asyncio.CancelledError()
        await original(db, pid, *args)

    monkeypatch.setattr(indexer, "publish_graph", interleave)
    if mutation == "cancel":
        async with AsyncSessionLocal() as db:
            with pytest.raises(asyncio.CancelledError):
                await indexer.index_project_workspace(await db.get(Project, p["id"]), db)
    else:
        await index(async_client, p)
    result = await status(async_client, p)
    assert result["generation"] == 1
    assert result["freshness"] == {"source": "incomplete", "epoch": "dirty", "cancel": "failed"}[mutation]


async def test_multiple_distinct_sites_and_repeated_publication(tmp_path, async_client):
    p = await workspace(tmp_path / "sites", {
        "use.py": "import pkg.api\nfrom pkg import api as alias\ndef run():\n    pkg.api.work(); alias.work()",
        "pkg/api.py": "def work(): pass",
    })
    await index(async_client, p)
    before = await inspect_graph(p)
    assert {s for s in before[1] if s[1] == "calls"} == {
        ("use.py:run", "calls", "pkg/api.py:work", 4, 5, 0, "explicit_import"),
        ("use.py:run", "calls", "pkg/api.py:work", 4, 21, 0, "explicit_import"),
    }
    assert (await index(async_client, p))["files_unchanged"] == 2
    assert await inspect_graph(p) == before


async def test_external_write_during_flush_cannot_publish(tmp_path, async_client):
    p = await workspace(tmp_path / "flush", SOURCES)
    await index(async_client, p)
    original = await inspect_graph(p)

    def edit_during_flush(session, *_):
        if any(isinstance(row, SymbolEdge) for row in session.new):
            (tmp_path / "flush/alpha.py").write_bytes(b"def changed(): pass")

    event.listen(Session, "before_flush", edit_during_flush)
    try:
        result = await index(async_client, p)
    finally:
        event.remove(Session, "before_flush", edit_during_flush)
    assert result["freshness"] == "incomplete" and result["generation"] == 1
    assert await inspect_graph(p, fresh=False) == original


async def test_js_explicit_extension_and_export_alias(tmp_path, async_client):
    p = await workspace(tmp_path / "js", {
        "main.ts": "import {go as work} from './lib.mjs';\nwork();",
        "lib.mjs": "const run = () => run(); export {run as go};",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert ("main.ts:<module>", "calls", "lib.mjs:run", 2, 1, 0, "explicit_import") in edges
    assert ("lib.mjs:run", "calls", "lib.mjs:run", 1, 19, 0, "lexical") in edges


async def test_javascript_commonjs_static_require_and_exports(tmp_path, async_client):
    p = await workspace(tmp_path / "commonjs", {
        "main.cjs": "const {work: run} = require('./lib');\nconst lib = require('./lib');\nrun(); lib.other();",
        "lib.js": "function work() {}\nfunction other() {}\nmodule.exports = {work, other};",
        "alias.js": "function work() {} exports.run = work;",
        "use.js": "const {run} = require('./alias'); run();",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    calls = {edge for edge in edges if edge[1] == "calls"}
    assert calls == {
        ("main.cjs:<module>", "calls", "lib.js:work", 3, 1, 0, "explicit_import"),
        ("main.cjs:<module>", "calls", "lib.js:other", 3, 8, 0, "explicit_import"),
        ("use.js:<module>", "calls", "alias.js:work", 1, 35, 0, "explicit_import"),
    }
    response = await async_client.get(
        f"/api/projects/{p['id']}/graph", params={"level": "symbol", "max_nodes": 100, "max_links": 100}
    )
    assert response.status_code == 200
    graph = response.json()
    graph_nodes = {node["id"]: (node["path"], node["qualified_name"]) for node in graph["nodes"]}
    graph_calls = {
        (graph_nodes[edge["source"]], graph_nodes[edge["target"]])
        for edge in graph["links"] if edge["type"] == "calls"
    }
    assert graph_calls == {(tuple(edge[0].split(":")), tuple(edge[2].split(":"))) for edge in calls}


async def test_commonjs_dynamic_require_stays_unresolved(tmp_path, async_client):
    p = await workspace(tmp_path / "dynamic-require", {
        "main.js": "const mod = require(moduleName); mod.run();",
        "lib.js": "function run() {} module.exports = {run};",
    })
    await index(async_client, p)
    nodes, edges = await inspect_graph(p)
    assert any(value.endswith(":run") for value in nodes.values())
    assert not edges
    evidence, _ = await rows(p, "main.js")
    assert any(item["reason"] in {"dynamic", "unsupported"} for item in evidence.evidence["unresolved"])


@pytest.mark.parametrize("main", [
    "function run(require) { const mod = require('./lib'); mod.work(); }",
    "const mod = require('./lib'); function require(path) { return path; } mod.work();",
])
async def test_shadowed_commonjs_require_is_not_resolved(tmp_path, async_client, main):
    p = await workspace(tmp_path / "shadowed-require", {
        "main.js": main,
        "lib.js": "export function work() {}",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert not edges


async def test_typescript_named_reexport_resolves_through_barrel(tmp_path, async_client):
    p = await workspace(tmp_path / "reexport", {
        "main.ts": "import {publicRun as run} from './barrel'; run();",
        "barrel.ts": "export {run as publicRun} from './impl';",
        "impl.ts": "export function run() {}",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert {edge for edge in edges if edge[1] == "calls"} == {
        ("main.ts:<module>", "calls", "impl.ts:run", 1, 44, 0, "explicit_import"),
    }
    assert ("barrel.ts:<module>", "imports", "impl.ts:run", 1, 16, 0, "import_binding") in edges


async def test_distinct_side_effect_imports(tmp_path, async_client):
    p = await workspace(tmp_path / "imports", {
        "main.js": "import './a'; import './a';", "a.js": "log();",
    })
    await index(async_client, p)
    _, edges = await inspect_graph(p)
    assert set(edges) == {
        ("main.js:<module>", "imports", "a.js:<module>", 1, 1, 0, "import_binding"),
        ("main.js:<module>", "imports", "a.js:<module>", 1, 15, 0, "import_binding"),
    }
