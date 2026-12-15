"""Resolve a complete, project-local set of persisted evidence. No filesystem or model calls."""

import posixpath as paths
from collections import Counter, defaultdict

from app.code_parser.identity import MODULE_NAME
from app.models import SymbolEdge, SymbolNode
from app.services import index_state

JS = {"javascript", "typescript", "tsx"}
SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


class Unresolved(Exception):
    """A syntactic reference without a unique proven target."""


def only(items, missing="unsupported"):
    if not items:
        raise Unresolved(missing)
    if len(items) != 1:
        raise Unresolved("ambiguous")
    return items[0]


def qualified(scope, name):
    return name if scope == MODULE_NAME else scope + "." + name


class Inventory:
    def __init__(self, pid, rows, modules):
        self.pid = pid
        self.files = {row.evidence["path"]: row.evidence for row in rows}
        self.modules = modules
        self.defs = defaultdict(list)
        self.ambiguous = set()
        self.bindings = defaultdict(list)
        self.imports = defaultdict(list)
        self.exports = defaultdict(list)
        self.reexports = defaultdict(list)
        self.packages = defaultdict(list)
        self.wildcards = set()
        self.nodes = []
        self.edges = []
        self.issues = defaultdict(list)
        for row in rows:
            if row.project_id != pid:
                raise ValueError("Wrong project inventory")
            data = row.evidence
            path = data["path"]
            if data["language"] == "go":
                self.packages[paths.dirname(path)].append(path)
            module = dict(symbol_id=data["module_id"], qualified_name=MODULE_NAME, kind="module",
                          start_line=1, end_line=data["line_count"], signature=None,
                          chunk_index=0 if data["module_chunk"] else None)
            for s in [module, *data["symbols"]]:
                name = s["qualified_name"]
                if s.get("ambiguous"):
                    self.ambiguous.add((path, name))
                    self.issues[path].append(dict(kind="definition", line=s["start_line"],
                                                  column=s["declaration_column"], reason="ambiguous"))
                    continue
                self.defs[path, name].append(s)
                self.nodes.append(SymbolNode(project_id=pid, file_id=row.file_id, **{
                    key: s[key] for key in ("symbol_id", "qualified_name", "kind", "signature",
                                            "start_line", "end_line", "chunk_index")
                }))
                for public in s.get("export_names", []):
                    self.exports[path, public].append(s)
            for b in data["bindings"]:
                self.bindings[path, b["scope_key"], b["name"]].append(b["kind"])
            for imp in data["imports"]:
                scope = imp["scope_key"]
                if imp.get("is_reexport"):
                    for spec in imp["bindings"]:
                        if spec["imported_name"] == "*":
                            self.wildcards.add((path, scope))
                        else:
                            self.reexports[path, spec["bound_name"]].append((imp, spec))
                if imp["is_wildcard"] and not imp["bindings"]:
                    self.wildcards.add((path, scope))
                for spec in imp["bindings"]:
                    self.imports[path, scope, spec["bound_name"]].append((imp, spec))

    def definition(self, path, name):
        if (path, name) in self.ambiguous:
            raise Unresolved("ambiguous")
        return only(self.defs[path, name], "invalid_scope")

    def checked(self, path, symbol):
        kinds = self.bindings[path, symbol["scope_key"], symbol["name"]]
        if "local" in kinds or "parameter" in kinds:
            raise Unresolved("shadowed")
        if len(kinds) != 1 or symbol["ambiguous"]:
            raise Unresolved("ambiguous")
        return symbol

    def package(self, directory):
        files = self.packages[directory]
        if not files:
            raise Unresolved("missing_module")
        names = {self.files[p]["module_name"] for p in files}
        if len(names) != 1 or None in names:
            raise Unresolved("ambiguous")
        return files

    def go_import(self, path, imp):
        applicable = [p for p in self.modules if not paths.dirname(p)
                      or path.startswith(paths.dirname(p) + "/")]
        if not applicable:
            raise Unresolved("external")
        config = max(applicable, key=len)
        prefix = self.modules[config]
        module = imp["module"]
        if not prefix or not (module == prefix or module.startswith(prefix + "/")):
            raise Unresolved("external")
        directory = paths.join(paths.dirname(config), module[len(prefix):].strip("/")).rstrip("/")
        if ".." in directory.split("/") or any(
            p != config and (directory + "/").startswith(paths.dirname(p) + "/")
            for p in self.modules if paths.dirname(p) and len(p) > len(config)
        ):
            raise Unresolved("unsupported")
        files = self.package(directory)
        if not imp["alias"] and self.files[files[0]]["module_name"] != paths.basename(module):
            raise Unresolved("unsupported")
        return files

    def go_symbol(self, files, name, public=False):
        if any((p, name) in self.ambiguous for p in files):
            raise Unresolved("ambiguous")
        matches = [(p, s) for p in files for s in self.defs[p, name]]
        path, symbol = only(matches, "external" if not public else "unsupported")
        if public and not symbol["exported"]:
            raise Unresolved("unsupported")
        return self.checked(path, symbol)

    def python_module(self, path, imp):
        level = imp["relative_level"]
        directory = paths.dirname(path).split("/") if paths.dirname(path) else []
        if level > len(directory):
            raise Unresolved("invalid_scope")
        parts = directory[:len(directory) - level + 1] if level else []
        module = imp["module"].lstrip(".")
        if module:
            parts.extend(module.split("."))
        stem = "/".join(parts)
        candidates = [p for p in (stem + ".py", stem + "/__init__.py") if p in self.files]
        return stem, candidates

    def js_module(self, path, module):
        if not module.startswith(("./", "../")):
            raise Unresolved("external")
        stem = paths.normpath(paths.join(paths.dirname(path), module))
        if stem == ".." or stem.startswith("../"):
            raise Unresolved("invalid_scope")
        candidates = [stem] if stem.endswith(SUFFIXES) else [
            base + ext for base in (stem, paths.join(stem, "index")) for ext in SUFFIXES
        ]
        return only([p for p in candidates if p in self.files and self.files[p]["language"] in JS],
                    "missing_module")

    def imported(self, path, imp, spec, member=None, _seen=None):
        if imp["type_only"] or (spec and spec["type_only"]):
            raise Unresolved("unsupported")
        lang = self.files[path]["language"]
        original = spec["imported_name"] if spec else None
        if lang == "go":
            if not spec:
                raise Unresolved("unsupported")
            files = self.go_import(path, imp)
            if member:
                return self.go_symbol(files, member, public=True)
            return self.definition(only(files), MODULE_NAME)
        if lang in JS:
            module = self.js_module(path, imp["module"])
            if member and original != "*":
                raise Unresolved("unsupported")
            if not member and original in (None, "*"):
                return self.definition(module, MODULE_NAME)
            public_name = member or original
            exports = self.exports[module, public_name]
            if exports:
                symbol = only(exports)
            else:
                seen = set() if _seen is None else _seen
                key = (module, public_name)
                if key in seen:
                    raise Unresolved("ambiguous")
                seen.add(key)
                forwarded = only(self.reexports[module, public_name], "unsupported")
                return self.imported(module, *forwarded, _seen=seen)
            if symbol["kind"] in ("interface", "type_def"):
                raise Unresolved("unsupported")
            return self.checked(module, symbol)

        stem, candidates = self.python_module(path, imp)
        if not original:
            raise Unresolved("unsupported")
        if imp["is_from"]:
            sub = stem + "/" + original
            submodules = [p for p in (sub + ".py", sub + "/__init__.py") if p in self.files]
            if submodules:
                if len(candidates) > 1 or any(self.bindings[p, MODULE_NAME, original] for p in candidates):
                    raise Unresolved("ambiguous")
                module = only(submodules)
                if not member:
                    return self.definition(module, MODULE_NAME)
            else:
                if member:
                    raise Unresolved("unsupported")
                member = original
                module = only(candidates, "missing_module" if imp["relative_level"] else "external")
        else:
            module = only(candidates, "external")
            if not member:
                return self.definition(module, MODULE_NAME)
        if (module, MODULE_NAME) in self.wildcards:
            raise Unresolved("ambiguous")
        return self.checked(module, self.definition(module, member))

    def scopes(self, path, scope):
        # Bare names inside methods do not close over the class namespace.
        initial = scope
        while scope != MODULE_NAME:
            symbol = self.definition(path, scope)
            if scope == initial or symbol["kind"] != "class":
                yield scope
            scope = MODULE_NAME if self.files[path]["language"] == "go" else symbol["scope_key"]
        yield MODULE_NAME

    def lookup(self, path, scope, name, receiver=None):
        lang = self.files[path]["language"]
        if receiver == "this" and lang in JS:
            owner = self.definition(path, scope)
            if owner["kind"] != "method":
                raise Unresolved("unsupported")
            cls = self.definition(path, owner["scope_key"])
            if cls["kind"] != "class":
                raise Unresolved("invalid_scope")
            target = self.definition(path, qualified(cls["qualified_name"], name))
            if owner["is_static"] != target["is_static"]:
                raise Unresolved("unsupported")
            return self.checked(path, target), "same_receiver", None

        key = receiver.split(".")[0] if receiver else name
        for current in self.scopes(path, scope):
            if (path, current) in self.wildcards:
                raise Unresolved("ambiguous")
            kinds = self.bindings[path, current, key]
            imported = self.imports[path, current, key]
            if not kinds and not imported:
                continue
            if len(kinds) > 1:
                raise Unresolved("shadowed" if "local" in kinds or "parameter" in kinds else "ambiguous")
            if imported:
                imp, spec = only(imported)
                if kinds and kinds != ["import"]:
                    raise Unresolved("shadowed")
                if receiver:
                    expected = key
                    if lang == "python" and not imp["is_from"] and not imp["alias"]:
                        expected = imp["module"]
                    if receiver != expected:
                        raise Unresolved("unsupported")
                target = self.imported(path, imp, spec, name if receiver else None)
                return target, "explicit_import", imp["line_number"]
            if receiver:
                owner = self.definition(path, current)
                if (current == scope and owner["kind"] == "method" and owner["receiver_name"] == receiver
                        and kinds[0] in ("parameter", "receiver")):
                    method = qualified(owner["scope_key"], name)
                    if lang == "go":
                        files = self.package(paths.dirname(path))
                        self.go_symbol(files, owner["scope_key"])
                        target = self.go_symbol(files, method)
                    else:
                        self.definition(path, owner["scope_key"])
                        target = self.checked(path, self.definition(path, method))
                    return target, "same_receiver", None
                raise Unresolved("shadowed" if kinds[0] in ("parameter", "local") else "unsupported")
            if kinds[0] == "function_name":
                return self.definition(path, current), "lexical", None
            if kinds[0] not in ("function", "class"):
                raise Unresolved("shadowed")
            if lang == "go" and current == MODULE_NAME:
                break
            return self.definition(path, qualified(current, name)), "lexical", None
        if lang == "go" and not receiver:
            return self.go_symbol(self.package(paths.dirname(path)), name), "package", None
        raise Unresolved("unsupported" if receiver else "external")

    def emit(self, path, kind, owner, site, slot=0, spec=None):
        line = site["line_number"]
        column = (spec or site).get("column", 1)
        position = dict(kind=kind, line=(spec or site)["line_number"], column=column, binding_slot=slot)
        try:
            source = self.definition(path, owner)
            if kind == "imports":
                target = self.imported(path, site, spec)
                rule, import_line = "import_binding", line
            else:
                if site.get("form") == "dynamic":
                    raise Unresolved("dynamic")
                if kind == "calls":
                    scope, name = site["qualified_scope"], site["callee_name"]
                else:
                    scope, name = source["scope_key"], site["base_name"]
                target, rule, import_line = self.lookup(path, scope, name, site["receiver"])
                if kind == "calls" and target["kind"] not in ("function", "method"):
                    raise Unresolved("unsupported")
                if kind == "inherits":
                    if target["kind"] != "class" or target == source:
                        raise Unresolved("unsupported")
                    rule = "explicit_base"
            provenance = dict(language=self.files[path]["language"], rule=rule,
                              resolver_version=index_state.RESOLVER_VERSION, import_line=import_line)
            self.edges.append(SymbolEdge(project_id=self.pid, source_id=source["symbol_id"],
                                         target_id=target["symbol_id"], provenance=provenance, **position))
        except Unresolved as issue:
            self.issues[path].append(dict(**position, reason=str(issue)))

    def resolve(self):
        for path, data in sorted(self.files.items()):
            for imp in data["imports"]:
                for slot, spec in enumerate(imp["bindings"] or [None]):
                    self.emit(path, "imports", imp["scope_key"], imp, slot, spec)
            for call in data["calls"]:
                self.emit(path, "calls", call["caller"], call)
            for base in data["bases"]:
                self.emit(path, "inherits", base["owner"], base)
        ids = {node.symbol_id for node in self.nodes}
        if len(ids) != len(self.nodes) or any(
            edge.source_id not in ids or edge.target_id not in ids for edge in self.edges
        ):
            raise ValueError("Inconsistent graph endpoints")
        return self


def resolve_project(pid, rows, modules):
    graph = Inventory(pid, rows, modules).resolve()
    counts = Counter()
    for row in rows:
        diagnostics = graph.issues[row.evidence["path"]]
        row.evidence = dict(row.evidence, unresolved=diagnostics, resolver_version=index_state.RESOLVER_VERSION)
        counts.update(item["reason"] for item in diagnostics)
    return graph.nodes, graph.edges, dict(counts)
