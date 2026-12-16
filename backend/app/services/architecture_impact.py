"""Bounded static dependency paths over the complete, fresh G4 publication."""
from collections import defaultdict, deque

from fastapi import HTTPException

from app.services.architecture_graph import published_evidence
from app.services.impact import MAX_OUTGOING, MAX_SITES, require_fresh


SEMANTICS = {
    "calls": "call",
    "makes_request": "request site",
    "requests": "HTTP match",
    "handled_by": "route binding",
    "uses_request_schema": "schema reference",
    "uses_response_schema": "schema reference",
    "maps_to": "structural mapping",
    "has_field": "structural membership",
}

# Only declaration aliases share an identity. A route, table or request may
# have the same symbol anchor without denoting the declaration itself.
ROLES = ("component", "hook", "service", "model", "schema", "context_provider",
         "function", "class", "method", "request_schema", "response_schema")


def representatives(facts):
    primary = {}
    for key, fact in facts.items():
        if fact["category"] in ROLES:
            symbol = fact["symbol_id"]
            candidate = (ROLES.index(fact["category"]), key)
            primary[symbol] = min(candidate, primary.get(symbol, candidate))
    return {key: primary[f["symbol_id"]][1] if f["category"] in ROLES else key
            for key, f in facts.items()}


def cycle_closures(edges):
    """DFS back edges only. A second path to a shared dependency is not a cycle."""
    graph = defaultdict(list)
    for edge in edges:
        graph[edge["source"]].append(edge)
    active, visited, closures = set(), set(), []

    def visit(node):
        visited.add(node)
        active.add(node)
        for edge in graph.get(node, ()):
            target = edge["target"]
            if target in active:
                closures.append(edge["relationship_id"])
            elif target not in visited:
                visit(target)
        active.remove(node)

    for node in sorted(graph):
        if node not in visited:
            visit(node)
    return closures


def traverse(facts, links, issues, entity_id, mode, max_depth, max_nodes):
    if entity_id not in facts:
        raise HTTPException(404, detail={"code": "entity_not_found"})
    owner = representatives(facts)
    root = owner[entity_id]
    reverse = mode == "impact"
    adjacent = defaultdict(list)
    context = []
    for link in links:
        kind = link["kind"]
        if kind not in SEMANTICS:
            continue
        source, target = owner[link["source_id"]], owner[link["target_id"]]
        edge = dict(link, source=source, target=target, semantics=SEMANTICS[kind])
        adjacent[target if reverse else source].append(edge)
        if reverse and source == root:
            context.append(edge)

    def order(edge):
        return (edge["source"], edge["target"], edge["kind"], edge["line"], edge["relationship_id"])

    reasons = set()
    paths = {root: [root]}
    queue = deque([root])
    retained = {}
    examined = 0
    while queue:
        node = queue.popleft()
        path = paths[node]
        for edge in sorted(adjacent[node], key=order):
            if examined >= MAX_SITES:
                reasons.add("max_sites")
                queue.clear()
                break
            examined += 1
            neighbor = edge["source" if reverse else "target"]
            if neighbor not in paths:
                if len(path) > max_depth:
                    reasons.add("max_depth")
                    continue
                if len(paths) - 1 >= max_nodes:
                    reasons.add("max_nodes")
                    continue
                paths[neighbor] = [neighbor, *path] if reverse else [*path, neighbor]
                queue.append(neighbor)
            retained[edge["relationship_id"]] = edge

    cycles = cycle_closures(retained.values())
    traversed_ids = list(retained)
    # Impact lists one-hop dependencies for context, never as affected nodes.
    if len(context) > MAX_OUTGOING:
        reasons.add("max_outgoing")
    for edge in sorted(context, key=order)[:MAX_OUTGOING]:
        if edge["relationship_id"] in retained:
            continue
        if examined >= MAX_SITES:
            reasons.add("max_sites")
            break
        examined += 1
        retained[edge["relationship_id"]] = edge

    edges = list(retained.values())
    incoming = sorted({e["source"] for e in edges if e["target"] == root and e["source"] != root})
    outgoing = sorted({e["target"] for e in edges if e["source"] == root})
    included = set(paths).union(outgoing)
    # Return only selected facts, reached representatives and actual evidence
    # endpoints. Paths reference this dictionary, avoiding repeated payloads.
    selected = included | {entity_id} | {e[k] for e in edges for k in ("source_id", "target_id")}
    return dict(
        mode=mode, entity_id=entity_id, target=root,
        entities={key: facts[key] for key in sorted(selected)},
        relationships=edges, traversed_ids=traversed_ids, cycle_edges=cycles,
        incoming=incoming, outgoing=outgoing,
        direct=incoming if reverse else [],
        indirect=[k for k, path in paths.items() if len(path) > 2] if reverse else [],
        paths=[path for path in paths.values() if len(path) > 1],
        unresolved=[issue for k in sorted(included) for issue in issues.get(k, ())],
        truncated=bool(reasons), limit_reasons=sorted(reasons),
        max_depth=max_depth, max_nodes=max_nodes, examined_sites=examined,
    )


async def architecture_analysis(db, project, entity_id, generation, mode, max_depth, max_nodes):
    state = await require_fresh(db, project, generation)
    version = state.generation
    facts, links, issues = await published_evidence(db, project.id, version)
    result = traverse(facts, links, issues, entity_id, mode, max_depth, max_nodes)
    await require_fresh(db, project, version)
    return dict(result, generation=version, freshness="fresh")
