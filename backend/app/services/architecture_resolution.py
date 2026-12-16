"""Resolve G3 facts for one candidate generation without changing the G2 graph."""
from collections import Counter, defaultdict
from hashlib import sha256

from app.code_parser.architecture import entities
from app.code_parser.identity import MODULE_NAME


def http_key(entity):
    meta = entity["metadata"]
    return meta["method"], meta.get("prefix", "") + meta["path"]


def display_name(entity, qualified_name):
    meta = entity["metadata"]
    category = entity["category"]
    if category in ("route", "http_request"):
        return " ".join(http_key(entity))
    if category == "field":
        return f"{meta['table']}.{meta['field']}"
    if category == "table":
        return meta["table"]
    if category == "context_provider":
        return meta["context"] + ".Provider"
    return entity["source_path"] if qualified_name == MODULE_NAME else qualified_name


def publish_relationships(rows, symbol_edges, generation, *, partial):
    """Always rebuild outgoing facts, including those of unchanged sources."""
    files = {}
    by_role = defaultdict(list)
    by_name = {}
    routes = defaultdict(list)
    tables = defaultdict(list)
    seen = set()
    for row in rows:
        data = row.evidence
        path = data["path"]
        names = {s["symbol_id"]: s["qualified_name"] for s in data["symbols"] if not s["ambiguous"]}
        names[data["module_id"]] = MODULE_NAME
        items = entities(data, generation)
        files[path] = dict(data, architecture_entities=items, architecture_relationships=[],
                           architecture_unresolved=[])
        for item in items:
            sid, role = item["symbol_id"], item["category"]
            item["display_name"] = display_name(item, names[sid])
            item["classification_basis"] = "convention" if role == "service" else "structural"
            by_role[sid, role].append(item)
            if role in ("function", "method", "class"):
                by_name[path, names[sid]] = item
            if role == "route":
                routes[http_key(item)].append(item)
            if role == "table":
                tables[sid, item["metadata"]["table"]].append(item)

    def unique(sid, role):
        matches = by_role.get((sid, role), ())
        return matches[0] if len(matches) == 1 else None

    def callable_entity(sid):
        # A hook/component is also a function. Prefer its specific role.
        return (unique(sid, "hook") or unique(sid, "component")
                or unique(sid, "method") or unique(sid, "function"))

    def issue(source, kind, reason):
        files[source["source_path"]]["architecture_unresolved"].append(dict(
            source_id=source["entity_id"], kind=kind, reason=reason, generation=generation))

    def link(source, kind, target, rule, line=None):
        key = (source["entity_id"], kind, target["entity_id"])
        if key in seen:
            return
        seen.add(key)
        files[source["source_path"]]["architecture_relationships"].append(dict(
            relationship_id=sha256("|".join(key).encode()).hexdigest(),
            source_id=key[0], kind=kind, target_id=key[2], generation=generation,
            source_path=source["source_path"], line=line or source["start_line"], evidence=rule))

    for edge in symbol_edges:
        if edge.kind == "calls":
            source, target = callable_entity(edge.source_id), callable_entity(edge.target_id)
            if source and target:
                link(source, "calls", target, edge.provenance["rule"], edge.line)

    for path, data in files.items():
        bindings = Counter(b["name"] for b in data["bindings"])
        scoped = Counter((b["scope_key"], b["name"]) for b in data["bindings"])
        for site in data["constructor_calls"]:
            cls, method = site["target"].split(".")
            source = by_name.get((path, site["caller"]))
            target = by_name.get((path, site["target"]))
            if (source and target and target["category"] == "method"
                    and bindings[cls] == scoped[cls, method] == 1):
                link(source, "calls", target, "direct_local_constructor_method", site["line"])

        callers = defaultdict(set)
        for call in data["calls"]:
            callers[call["line_number"], call["column"]].add(call["caller"])
        requests = iter(f for f in data["architecture"] if f["category"] == "http_request")
        for item in data["architecture_entities"]:
            role, sid, meta = item["category"], item["symbol_id"], item["metadata"]
            if role == "http_request":
                fact = next(requests)
                owners = callers[item["start_line"], fact["start_column"]]
                if len(owners) == 1:
                    declaration = by_name.get((path, next(iter(owners))))
                    if declaration:
                        owner = callable_entity(declaration["symbol_id"])
                        if owner:
                            link(owner, "makes_request", item, "call_site", item["start_line"])
                matches = routes.get(http_key(item), [])
                if partial:
                    issue(item, "requests", "partial_index")
                elif len(matches) == 1:
                    link(item, "requests", matches[0], "exact_method_and_path")
                else:
                    issue(item, "requests", "ambiguous_route" if matches else "no_matching_route")
            elif role == "route":
                handler = unique(sid, "function")
                if item["framework"] == "express" and meta["handler"] != "inline":
                    handler = by_name.get((path, meta["handler"]))
                if handler and handler["category"] == "function":
                    link(item, "handled_by", handler, item["evidence"])
                else:
                    issue(item, "handled_by", "no_unique_handler")
            elif role in ("request_schema", "response_schema"):
                handler = by_name.get((path, meta["handler"]))
                schema = unique(sid, "schema")
                if handler and schema:
                    link(handler, "uses_" + role, schema, item["evidence"], item["start_line"])
                else:
                    issue(item, "uses_" + role, "no_unique_declaration")
            elif role in ("model", "field"):
                candidates = tables.get((sid, meta["table"]), ())
                if len(candidates) == 1:
                    table = candidates[0]
                    if role == "model":
                        link(item, "maps_to", table, "declarative_mapping")
                    else:
                        link(table, "has_field", item, "column", item["start_line"])
                else:
                    issue(item, "maps_to" if role == "model" else "field_of", "no_unique_table")

    for row in rows:
        row.evidence = files[row.evidence["path"]]
