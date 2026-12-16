"""File-local architectural facts. Never import or evaluate workspace code."""
from collections import Counter
from contextvars import ContextVar

import hashlib
import json
import re

from .identity import MODULE_NAME

_source = ContextVar("source")
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "TRACE"}
IDENT = re.compile(r"[A-Za-z_$][\w$]{0,127}")
PATH = re.compile(r"/[\w./:{}<>~-]{0,511}")


def field(node, key):
    return node.child_by_field_name(key) if node else None


def text(node):
    if not node or node.end_byte - node.start_byte > 1024:
        return ""
    return _source.get()[node.start_byte:node.end_byte].decode("utf8", "replace")


def children(node):
    return [c for c in node.named_children if c.type != "comment"] if node else []


def literal(node):
    if node and node.type in ("string", "template_string"):
        s = text(node)
        if (len(s) >= 2 and s[0] in "'\"\x60" and s[-1] == s[0]
                and "\\" not in s and "$" not in s and s[0] not in s[1:-1]):
            return s[1:-1]
    return None


def options(node):
    result = {}
    for item in children(node):
        if item.type == "keyword_argument":
            key = text(field(item, "name"))
        elif item.type == "pair":
            k = field(item, "key")
            key = text(k) if k.type == "property_identifier" else literal(k)
        elif node.type == "argument_list" and item.type not in ("dictionary_splat", "list_splat"):
            continue
        else:
            return None
        if not key or key in result:
            return None
        result[key] = field(item, "value")
    return result


def walk(node):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(children(current)))


def extract(root, language, imports, evidence):
    token = _source.set(evidence.source)
    try:
        return _extract(root, language, imports, evidence.bindings)
    finally:
        _source.reset(token)


def _extract(root, language, imports, bindings):
    facts = []
    counts = Counter(b.name for b in bindings)
    names = {}
    for imp in imports:
        if imp.scope_key != MODULE_NAME or imp.relative_level or imp.type_only or imp.is_reexport:
            continue
        for b in imp.bindings:
            if counts[b.bound_name] == 1 and not b.type_only:
                if language == "python" and not imp.is_from:
                    names[b.bound_name] = imp.module if imp.alias else b.bound_name
                elif b.imported_name in ("*", "default"):
                    names[b.bound_name] = imp.module
                else:
                    names[b.bound_name] = imp.module + "." + b.imported_name

    def resolve(node):
        base, dot, rest = text(node).partition(".")
        return names.get(base, "") + dot + rest

    def emit(node, category, framework, evidence, owner=MODULE_NAME, **metadata):
        facts.append(dict(category=category, framework=framework, evidence=evidence, owner=owner,
                          start_column=node.start_point[1] + 1,
                          start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                          metadata=metadata))

    if language == "python":
        python_facts(root, counts, resolve, emit)
    elif language in ("javascript", "typescript", "tsx"):
        js_facts(root, counts, resolve, emit, any(i.module == "react" for i in imports))
    return facts


def assignments(block):
    for statement in children(block):
        if statement.type == "expression_statement":
            a = statement.named_children[0]
            if a.type == "assignment" and field(a, "left").type == "identifier":
                yield text(field(a, "left")), field(a, "right"), a


def python_facts(root, counts, resolve, emit):
    routers, schemas, bases = {}, set(), set()
    factories = {"fastapi.FastAPI": ("fastapi", None),
                 "fastapi.APIRouter": ("fastapi", "prefix"),
                 "flask.Flask": ("flask", None), "flask.Blueprint": ("flask", "url_prefix")}
    for name, value, _ in assignments(root):
        if not value or value.type != "call" or counts[name] != 1:
            continue
        factory = resolve(field(value, "function"))
        args = field(value, "arguments")
        opts = options(args)
        if opts is None:
            continue
        if factory in factories:
            framework, key = factories[factory]
            prefix = literal(opts[key]) if key in opts else ""
            if prefix == "" or PATH.fullmatch(prefix or ""):
                routers[name] = framework, prefix
        elif factory in ("sqlalchemy.orm.declarative_base", "sqlalchemy.ext.declarative.declarative_base"):
            bases.add(name)
        elif factory == "sqlalchemy.Table":
            parts = children(args)
            table = literal(parts[0]) if parts else None
            if IDENT.fullmatch(table or ""):
                emit(value, "table", "sqlalchemy", "Table", table=table)
                for col in parts[2:]:
                    column_fact(col, table, "", MODULE_NAME, resolve, emit)

    # Only fold direct, unique local registrations. Blueprint registration
    # overrides its default prefix, while FastAPI combines both prefixes.
    mounted = set()
    for stmt in children(root):
        if stmt.type != "expression_statement":
            continue
        call = stmt.named_children[0]
        parent, _, operation = text(field(call, "function")).partition(".")
        if operation not in ("include_router", "register_blueprint"):
            continue
        args = field(call, "arguments")
        parts, opts = children(args), options(args)
        child = text(parts[0]) if parts else ""
        if child not in routers:
            continue
        framework, prefix = routers[child]
        key = "prefix" if framework == "fastapi" else "url_prefix"
        if parent not in routers or child in mounted or opts is None or routers[parent] != (framework, ""):
            routers.pop(child)
            continue
        mounted.add(child)
        if key in opts:
            extra = literal(opts[key])
            if extra is None or (extra and not PATH.fullmatch(extra)):
                routers.pop(child)
            else:
                routers[child] = framework, extra + prefix if framework == "fastapi" else extra

    for cls in children(root):
        if cls.type != "class_definition":
            continue
        name = text(field(cls, "name"))
        parents = children(field(cls, "superclasses"))
        if counts[name] != 1:
            continue
        if any(resolve(p) == "pydantic.BaseModel" for p in parents):
            schemas.add(name)
            emit(cls, "schema", "pydantic", "BaseModel", name)
        if any(resolve(p) == "sqlalchemy.orm.DeclarativeBase" for p in parents):
            bases.add(name)
        attrs = list(assignments(field(cls, "body")))
        tables = [literal(v) for k, v, _ in attrs if k == "__tablename__"]
        if len(tables) != 1 or not IDENT.fullmatch(tables[0] or ""):
            continue
        table = tables[0]
        if not (any(text(p) in bases for p in parents) or
                any(resolve(field(v, "function")) in COLUMNS for _, v, _ in attrs)):
            continue
        emit(cls, "model", "sqlalchemy", "declarative_mapping", name, table=table)
        for attr, value, a in attrs:
            if attr == "__tablename__":
                emit(a, "table", "sqlalchemy", "__tablename__", name, table=table)
            else:
                column_fact(value, table, attr, name, resolve, emit)

    for definition in children(root):
        if definition.type != "decorated_definition":
            continue
        fn = field(definition, "definition")
        if fn.type != "function_definition":
            continue
        handler = text(field(fn, "name"))
        for decorator in children(definition)[:-1]:
            call = decorator.named_children[0]
            receiver, _, verb = text(field(call, "function")).partition(".")
            if receiver not in routers:
                continue
            framework, prefix = routers[receiver]
            args = field(call, "arguments")
            parts, opts = children(args), options(args)
            if not parts or opts is None or counts[handler] != 1:
                continue
            path = literal(opts.get("path", opts.get("rule", parts[0])))
            if not (path == "" and prefix) and not PATH.fullmatch(path or ""):
                continue
            if verb == ("route" if framework == "flask" else "api_route"):
                methods = opts.get("methods")
                if methods and methods.type not in ("list", "tuple", "set"):
                    continue
                verbs = [literal(m) for m in children(methods)] if methods else ["GET"]
            elif verb.upper() in METHODS and verb.islower() and "methods" not in opts:
                verbs = [verb.upper()]
            else:
                continue
            if not verbs or not all(v in METHODS for v in verbs):
                continue
            for method in verbs:
                emit(decorator, "route", framework, "decorator", handler, method=method,
                     path=path, prefix=prefix, router=receiver, handler=handler)
            if framework == "fastapi":
                response = text(opts.get("response_model", field(fn, "return_type")))
                if response in schemas:
                    emit(decorator, "response_schema", "fastapi", "response_type", response, handler=handler)
                for param in children(field(fn, "parameters")):
                    schema = text(field(param, "type"))
                    if schema in schemas and not field(param, "value"):
                        emit(param, "request_schema", "fastapi", "typed_parameter", schema, handler=handler)


COLUMNS = {"sqlalchemy.Column", "sqlalchemy.orm.mapped_column"}


def column_fact(value, table, attr, owner, resolve, emit):
    if resolve(field(value, "function")) not in COLUMNS:
        return
    args = field(value, "arguments")
    opts, parts = options(args), children(args)
    if opts is None:
        return
    name = attr
    if "name" in opts:
        name = literal(opts["name"])
    elif parts and parts[0].type == "string":
        name = literal(parts[0])
    elif parts and parts[0].type not in ("identifier", "attribute", "call", "keyword_argument"):
        return
    if IDENT.fullmatch(name or ""):
        emit(value, "field", "sqlalchemy", "column", owner, table=table, field=name)


def js_facts(root, counts, resolve, emit, react_import):
    routers, contexts, mounts = set(), set(), {}
    frontend = False
    for statement in children(root):
        decl = field(statement, "declaration") or statement
        for item in children(decl):
            if item.type != "variable_declarator":
                continue
            key = text(field(item, "name"))
            value = field(item, "value")
            if not IDENT.fullmatch(key) or counts[key] != 1 or not value or value.type != "call_expression":
                continue
            factory = resolve(field(value, "function"))
            if factory in ("express", "express.Router"):
                routers.add(key)
            elif factory == "react.createContext":
                contexts.add(key)
                frontend = True

    calls = []
    for node in walk(root):
        if node.type == "call_expression":
            fn = field(node, "function")
            args = children(field(node, "arguments"))
            receiver, _, verb = text(fn).partition(".")
            if receiver in routers and node.parent.type == "expression_statement" and node.parent.parent == root:
                if verb == "use" and len(args) >= 2 and text(args[-1]) in routers:
                    key = text(args[-1])
                    mounts[key] = literal(args[0]) if key not in mounts else None
                else:
                    calls.append((node, receiver, verb, args))
            elif args and ((text(fn) == "fetch" and not counts["fetch"]) or
                           resolve(fn).split(".")[0] == "axios"):
                request_fact(node, resolve(fn), args, emit)
        if node.type not in ("function_declaration", "arrow_function", "function_expression"):
            continue
        declaration = node if node.type == "function_declaration" else node.parent
        if declaration.type not in ("function_declaration", "variable_declarator"):
            continue
        name = text(field(declaration, "name"))
        if not name or counts[name] != 1:
            continue
        body = field(node, "body")
        stack = [body]
        hook = component = False
        providers = set()
        while stack:
            child = stack.pop()
            if child.type in ("function_declaration", "arrow_function", "function_expression", "method_definition"):
                continue
            if child.type == "call_expression" and re.fullmatch(r"react\.use[A-Z]\w*", resolve(field(child, "function"))):
                hook = True
            if child.type in ("jsx_element", "jsx_self_closing_element"):
                parent = child
                while parent.parent and parent.parent.type in ("parenthesized_expression", "ternary_expression", "jsx_element"):
                    parent = parent.parent
                if parent == body or parent.parent.type == "return_statement":
                    component = True
                    tag = text(field(field(child, "open_tag") or child, "name"))
                    if tag.endswith(".Provider") and tag[:-9] in contexts:
                        providers.add(tag[:-9])
            stack.extend(children(child))
        if component and name[0].isupper() and react_import:
            frontend = True
            emit(node, "component", "react", "jsx_return", name)
            for context in sorted(providers):
                emit(node, "context_provider", "react", "createContext.Provider", name, context=context)
        if hook and re.match(r"use[A-Z]", name):
            frontend = True
            emit(node, "hook", "react", "react_hook_call", name)
    if frontend:
        emit(root, "frontend_module", "react", "react_declaration")
    for node, receiver, verb, args in calls:
        prefix = mounts.get(receiver, "")
        if len(args) < 2 or verb.upper() not in METHODS or not verb.islower():
            continue
        path = literal(args[0])
        if not PATH.fullmatch(path or "") or (prefix != "" and not PATH.fullmatch(prefix or "")):
            continue
        handler = args[-1]
        inline = handler.type in ("arrow_function", "function_expression")
        if not inline and (handler.type != "identifier" or counts[text(handler)] != 1):
            continue
        emit(node, "route", "express", "router_call", method=verb.upper(), path=path,
             prefix=prefix, router=receiver, handler="inline" if inline else text(handler))


def request_fact(node, target, args, emit):
    path = literal(args[0])
    if not target and (args[0].type == "object" or len(args) > 2):
        return
    if not target or target in ("axios", "axios.request"):
        config = args[0] if args[0].type == "object" else args[1] if len(args) > 1 else None
        if config and config.type != "object":
            return
        opts = options(config)
        if opts is None:
            return
        if target and config == args[0]:
            path = literal(opts.get("url"))
        method = literal(opts["method"]) if "method" in opts else "GET"
    else:
        method = target.removeprefix("axios.")
    if method and method.upper() in METHODS and PATH.fullmatch(path or "") and not path.startswith("//"):
        emit(node, "http_request", "axios" if target else "fetch", "literal_call",
             path=path, method=method.upper())


def entities(data, generation):
    """Attach published symbol identities and generation without changing G2 nodes."""
    symbols = {s["qualified_name"]: s for s in data["symbols"] if not s["ambiguous"]}
    facts = list(data["architecture"])
    for name, symbol in symbols.items():
        kind = symbol["kind"]
        if kind not in ("function", "class", "method"):
            continue
        fact = dict(category=kind, framework=None, owner=name, start_line=symbol["start_line"],
                    end_line=symbol["end_line"], evidence="declaration", metadata={})
        facts.append(fact)
        if (kind == "class" and symbol["name"].endswith("Service")
                and "services" in data["path"].split("/")[:-1]):
            facts.append(dict(fact, category="service", evidence="services_directory_and_Service_class"))
    result = []
    occurrences = Counter()
    for fact in facts:
        item = fact.copy()
        item.pop("start_column", None)
        owner = item.pop("owner")
        if owner != MODULE_NAME and owner not in symbols:
            continue
        sid = data["module_id"] if owner == MODULE_NAME else symbols[owner]["symbol_id"]
        key = json.dumps([sid, item["category"], item["framework"], item["metadata"]], sort_keys=True)
        occurrences[key] += 1
        uid = hashlib.sha256(f"{key}:{occurrences[key]}".encode()).hexdigest()
        result.append(dict(item, entity_id=uid, symbol_id=sid, source_path=data["path"], generation=generation))
    return result
