"""Check source evidence only. No fixture source is executed."""

import pytest

from app.code_parser import (
    BaseReference, CallReference, CodeSymbol, ImportReference, ParsedFile, SymbolKind, parse_source,
)
from app.code_parser.identity import MODULE_NAME, stable_symbol_id
from tests.fixtures.phase2_cases import SOURCES


def parsed(source, path="example.py"):
    result = parse_source(source, path)
    assert result.syntax_valid, result.error
    return result


def sites(result):
    return [(c.caller, c.callee_name, c.receiver, c.line_number, c.column, c.form) for c in result.calls]


def bindings(result, scope):
    return {(b.name, b.kind) for b in result.bindings if b.scope_key == scope}


def test_legacy_positional_constructors():
    symbol = CodeSymbol("run", SymbolKind.FUNCTION, 1, 2, None, "run()", "docs")
    ref = ImportReference("lib", ["call"], False, None, 1)
    result = ParsedFile("python", [symbol], [ref], True, None)
    assert result.calls == result.bases == result.bindings == ref.bindings == []
    assert symbol.docstring == "docs" and ref.names == ["call"]


def test_python_stacked_classmethod_decorators_keep_receiver_evidence():
    result = parsed("""class C:
    @cache
    @classmethod
    def build(cls):
        cls.run()
    def run(self):
        pass
""")
    build = next(symbol for symbol in result.symbols if symbol.name == "build")
    assert build.receiver_name == "cls"
    assert sites(result) == [("C.build", "run", "cls", 5, 9, "member")]


@pytest.mark.parametrize("language,path,source", [
    ("python", "a.py", b"import lib\ndef f(): lib.run()"),
    ("typescript", "a.ts", b"import lib from 'lib'; function f() { lib.run(); }"),
    ("go", "a.go", b'package main\nimport "lib"\nfunc f() { lib.Run() }'),
])
def test_legacy_visitor_and_parse_file_interfaces(language, path, source, tmp_path):
    from app.code_parser import parse_file
    from app.code_parser.languages.go import extract_go_symbols_and_imports
    from app.code_parser.languages.python import extract_python_symbols_and_imports
    from app.code_parser.languages.typescript import extract_typescript_symbols_and_imports
    from app.code_parser.parser import _get_parser

    visitor = {
        "python": extract_python_symbols_and_imports,
        "typescript": extract_typescript_symbols_and_imports,
        "go": extract_go_symbols_and_imports,
    }[language]
    symbols, imports = visitor(_get_parser(language).parse(source).root_node, source)
    file = tmp_path / path
    file.write_bytes(source)
    result = parse_file(file)
    assert result == parsed(source, path)
    assert symbols == result.symbols and imports == result.imports
    assert result.calls[0].caller == "f" and result.calls[0].receiver == "lib"


def test_python_cross_file_cycle_and_recursion():
    alpha, beta = (parsed(SOURCES[path], path) for path in ("alpha.py", "beta.py"))
    assert sites(alpha) == [("entry", "local", None, 3, 12, "direct"),
                            ("local", "remote", None, 5, 12, "direct")]
    assert sites(beta) == [("remote", "entry", None, 3, 12, "direct"),
                           ("local", "local", None, 5, 12, "direct")]
    assert alpha.imports[0].bindings[0].bound_name == "remote"


def test_python_imports_and_shadowing():
    result = parsed("""import os.path, lib as external
from ..pkg import a as x, b as y, z
def outer(x: int, y=1, *args, **kw):
    from . import thing as t
    z = t
    return external.fetch(x(), z())
""")
    plain, alias, multiple, inner = result.imports
    assert plain.bindings[0].bound_name == "os"
    assert alias.alias == "external"
    assert (multiple.module, multiple.relative_level) == ("..pkg", 2)
    assert [(s.imported_name, s.bound_name) for s in multiple.bindings] == [("a", "x"), ("b", "y"), ("z", "z")]
    assert (inner.scope_key, inner.relative_level) == ("outer", 1)
    assert bindings(result, "outer") == {
        ("x", "parameter"), ("y", "parameter"), ("args", "parameter"), ("kw", "parameter"),
        ("t", "import"), ("z", "local"),
    }
    assert sites(result) == [("outer", "fetch", "external", 6, 12, "member"),
                             ("outer", "x", None, 6, 27, "direct"), ("outer", "z", None, 6, 32, "direct")]


def test_python_method_scope_and_nested_ownership():
    result = parsed("""class A(pkg.Base, Mix):
    field = init()
    def run(self):
        def inner():
            return self.next()
        return inner()
    @classmethod
    def build(cls):
        return cls.create()
A()
""")
    assert result.bases == [BaseReference("A", "Base", "pkg", 1, 9), BaseReference("A", "Mix", None, 1, 19)]
    assert sites(result) == [
        (MODULE_NAME, "init", None, 2, 13, "direct"),
        ("A.run.inner", "next", "self", 5, 20, "member"),
        ("A.run", "inner", None, 6, 16, "direct"),
        ("A.build", "create", "cls", 9, 16, "member"),
        (MODULE_NAME, "A", None, 10, 1, "direct"),
    ]
    assert [c.qualified_scope for c in result.calls] == ["A", "A.run.inner", "A.run", "A.build", MODULE_NAME]
    assert result.symbols[2].scope_key == "A.run"
    assert result.symbols[2].kind == SymbolKind.FUNCTION
    assert result.symbols[2].declaration_column == 13


def test_python_unicode_dynamic_and_anonymous():
    result = parsed("""def run():
    é = "fake()"; real()  # hidden()
    use(lambda: ignored())
    table[key]()
    factory()()
""")
    assert sites(result) == [
        ("run", "real", None, 2, 20, "direct"),
        ("run", "use", None, 3, 5, "direct"),
        ("run", "<dynamic>", None, 4, 5, "dynamic"),
        ("run", "<dynamic>", None, 5, 5, "dynamic"),
        ("run", "factory", None, 5, 5, "direct"),
    ]


def test_identity_uses_qualified_names_not_ranges():
    def ids(source, project="p", path="x.py"):
        return [stable_symbol_id(project, "python", path, sym.kind.value, sym.qualified_name)
                for sym in parsed(source, path).symbols]

    src = "def f(): return 1\n"
    assert ids(src) == ids("\n\ndef f(): return 99\n")
    assert ids(src) != ids(src, project="q")
    assert ids(src) != ids(src, path="y.py")
    assert ids(src * 2) == ids(src) * 2
    owners = "class A:\n    def f(self): pass\nclass B:\n    def f(self): pass\ndef g():\n    def f(): pass\n"
    assert len(set(ids(owners) + ids(src))) == 7


def test_python_root_error_is_explicit():
    result = parse_source("def broken(:\n    run()", "broken.py")
    assert not result.syntax_valid and "root.has_error" in result.error


def test_invalid_javascript_reports_one_based_location_without_extracting_broken_tree():
    source = "function goToLanding() {\n  return true;\n}\n}\n"
    results = [parse_source(source, "frontend/app.js") for _ in range(8)]
    assert all(not result.syntax_valid for result in results)
    assert all(result.error_line == 4 and result.error_column == 1 for result in results)
    assert all(result.symbols == [] and result.imports == [] for result in results)


@pytest.mark.parametrize("suffix", ["ts", "tsx", "js", "jsx", "mjs", "cjs"])
def test_ecmascript_owners_and_sites(suffix):
    result = parsed("""import api, {get as fetch, send} from './api';
import * as ns from './util';
export const run = x => fetch(x), next = function again(n) { return again(n); };
export default class Box extends ns.Base {
  open(fetch) { const send = fetch; this.save(); ns.log(); }
}
function recurse() { return recurse(); }
api();
""", f"app.{suffix}")
    assert sites(result) == [
        ("run", "fetch", None, 3, 25, "direct"),
        ("next", "again", None, 3, 69, "direct"),
        ("Box.open", "save", "this", 5, 37, "member"),
        ("Box.open", "log", "ns", 5, 50, "member"),
        ("recurse", "recurse", None, 7, 29, "direct"),
        (MODULE_NAME, "api", None, 8, 1, "direct"),
    ]
    assert result.bases == [BaseReference("Box", "Base", "ns", 4, 34)]
    assert [(b.imported_name, b.bound_name) for b in result.imports[0].bindings] == [
        ("default", "api"), ("get", "fetch"), ("send", "send"),
    ]
    assert result.imports[0].names == ["api", "get", "send"]
    assert result.imports[1].is_wildcard and result.imports[1].alias == "ns"
    assert bindings(result, "Box.open") == {("fetch", "parameter"), ("send", "local")}
    assert ("again", "function_name") in bindings(result, "next")
    assert ("x", "parameter") in bindings(result, "run")
    assert [s.qualified_name for s in result.symbols if s.exported] == ["run", "next", "Box"]
    assert result.symbols[2].default_export


def test_typescript_import_visibility_and_overloads():
    result = parsed("""import type {User as Person} from './models';
import {type Token, load as read} from './lib';
function run(x: string): void;
function run(x: Person) { read(x); }
export { run as execute };
export { unknown } from './other';
""", "a.ts")
    assert result.imports[0].type_only and result.imports[0].bindings[0].type_only
    assert [s.type_only for s in result.imports[1].bindings] == [True, False]
    assert bindings(result, MODULE_NAME) == {
        ("run", "overload"), ("run", "function"), ("read", "import"), ("unknown", "import")
    }
    assert result.imports[-1].is_reexport
    assert bindings(result, "run") == {("x", "parameter")}
    assert result.symbols[0].export_names == ("execute",)
    assert sites(result) == [("run", "read", None, 4, 27, "direct")]


def test_js_dynamic_anonymous_and_nested():
    result = parsed("""function outer() {
  const é = 'fake()'; work(); // pretend()
  const inner = () => nested();
  use(() => ignored(), function() { skipped(); });
  obj[key](); require(path); this.unknown();
}
""", "test.js")
    assert sites(result) == [
        ("outer", "work", None, 2, 24, "direct"),
        ("outer.inner", "nested", None, 3, 23, "direct"),
        ("outer", "use", None, 4, 3, "direct"),
        ("outer", "<dynamic>", None, 5, 3, "dynamic"),
        ("outer", "require", None, 5, 15, "dynamic"),
        ("outer", "unknown", "this", 5, 30, "dynamic"),
    ]


def test_go_package_receivers_and_bindings():
    result = parsed("""package repo
import (
    db "example.org/database"
    "fmt"
    . "unknown"
    _ "sideeffects"
)
type Repo struct { Base }
var initial = start()
func start() { start() }
func (r *Repo) Load(a, b int) (err error) {
    x, y := db.Read(), r.Load(a, b)
    var fmt int
    cb := func() { ignored() }
    return
}
func (r Repo) Save() { r.Load(1, 2) }
""", "repo.go")
    assert result.module_name == "repo" and result.bases == []
    assert [(i.module, i.alias) for i in result.imports] == [
        ("example.org/database", "db"), ("fmt", None), ("unknown", "."), ("sideeffects", "_"),
    ]
    assert [b.bound_name for i in result.imports for b in i.bindings] == ["db", "fmt"]
    assert result.imports[2].is_wildcard
    assert sites(result) == [
        (MODULE_NAME, "start", None, 9, 15, "direct"),
        ("start", "start", None, 10, 16, "direct"),
        ("Repo.Load", "Read", "db", 12, 13, "member"),
        ("Repo.Load", "Load", "r", 12, 24, "member"),
        ("Repo.Save", "Load", "r", 17, 24, "member"),
    ]
    assert bindings(result, "Repo.Load") == {
        ("r", "receiver"), ("a", "parameter"), ("b", "parameter"), ("err", "result"),
        ("x", "local"), ("y", "local"), ("fmt", "local"), ("cb", "local"),
    }
    assert [(s.qualified_name, s.receiver_type, s.receiver_name, s.receiver_pointer)
            for s in result.symbols if s.kind == SymbolKind.METHOD] == [
        ("Repo.Load", "Repo", "r", True), ("Repo.Save", "Repo", "r", False),
    ]


@pytest.mark.parametrize("receiver", ["r Repo", "r *Repo", "r *Repo[T]", "Repo"])
def test_go_receiver_identity(receiver):
    result = parsed(f"package lib\nfunc ({receiver}) Run() {{ work() }}", "lib.go")
    assert result.symbols[0].qualified_name == result.calls[0].caller == "Repo.Run"
    assert result.symbols[0].receiver_pointer == ("*" in receiver)


def test_go_unknown_selector_and_dynamic_target():
    result = parsed("""package lib
func run(i Interface) {
    é := "fake()"; i.Call() // ignored()
    handlers[key]()
}
""", "lib.go")
    assert sites(result) == [("run", "Call", "i", 3, 21, "member"),
                             ("run", "<dynamic>", None, 4, 5, "dynamic")]
    assert ("i", "parameter") in bindings(result, "run")


@pytest.mark.parametrize("suffix", ["tsx", "jsx"])
def test_jsx_named_owners_and_anonymous_callbacks(suffix):
    result = parsed("""const actions = { run() { return go(); } };
class View {
  render = () => <Button onClick={() => skip()}>{this.title()}</Button>;
}
""", f"view.{suffix}")
    assert sites(result) == [
        ("actions.run", "go", None, 1, 34, "direct"),
        ("View.render", "title", "this", 3, 50, "member"),
    ]
    assert [s.qualified_name for s in result.symbols] == ["actions.run", "View", "View.render"]


@pytest.mark.parametrize("path,source", [
    ("broken.ts", "function bad( {"),
    ("broken.go", "package test\nfunc broken( {"),
])
def test_other_grammar_errors_are_explicit(path, source):
    result = parse_source(source, path)
    assert not result.syntax_valid and "root.has_error" in result.error


def test_python_defaults_and_rebindings():
    result = parsed("""def launch(x: int = prepare()):
    with session() as reader:
        return reader.read(x)
""")
    assert sites(result) == [
        (MODULE_NAME, "prepare", None, 1, 21, "direct"),
        ("launch", "session", None, 2, 10, "direct"),
        ("launch", "read", "reader", 3, 16, "member"),
    ]
    assert bindings(result, "launch") == {("x", "parameter"), ("reader", "local")}


def test_same_scope_duplicates_and_unicode_import_positions():
    result = parsed("from lib import é as first, item as second\ndef f(): pass\ndef f(): pass")
    assert [(b.name, b.line_number, b.column) for b in result.bindings] == [
        ("first", 1, 23), ("second", 1, 38), ("f", 2, 5), ("f", 3, 5),
    ]
    assert result.imports[0].names == ["first", "second"]
    assert [symbol.qualified_name for symbol in result.symbols] == ["f", "f"]
