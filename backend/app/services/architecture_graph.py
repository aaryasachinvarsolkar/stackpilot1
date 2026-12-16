"""Read-only G5 projection over published G3 and G4 evidence."""
from collections import defaultdict, deque

from fastapi import HTTPException
from sqlalchemy import select

from app.models import FileEvidence, ProjectIndexFileCoverage, ProjectIndexState, ProjectFile
from app.services import index_state


def neighborhood(center, depth, links):
    adjacent = defaultdict(set)
    for edge in links:
        source, target = edge["source_id"], edge["target_id"]
        adjacent[source].add(target)
        adjacent[target].add(source)
    distance = {center: 0}
    frontier = {center}
    for hop in range(1, depth + 1):
        frontier = {n for key in frontier for n in adjacent[key] if n not in distance}
        distance.update(dict.fromkeys(frontier, hop))
    return distance


def overview_order(scope, facts):
    """Interleave source roots by file so a large directory cannot hide the rest."""
    roots = defaultdict(dict)
    for key in scope:
        path = facts[key]["source_path"]
        root = path.split("/", 1)[0] if "/" in path else "."
        roots[root].setdefault(path, []).append(key)
    queues = deque(deque(files.values()) for files in roots.values())
    while queues:
        files = queues.popleft()
        yield from files.popleft()
        if files:
            queues.append(files)


async def published_evidence(db, pid, generation):
    c = ProjectIndexFileCoverage
    stored = FileEvidence.evidence
    statement = (select(stored["architecture_entities"], stored["architecture_relationships"],
                        stored["architecture_unresolved"], ProjectFile.file_path)
                 .join(ProjectFile, ProjectFile.id == FileEvidence.file_id)
                 .join(c, (c.file_path == ProjectFile.file_path) & (c.project_id == pid))
                 .where(FileEvidence.project_id == pid, ProjectFile.project_id == pid,
                        c.generation == generation, c.outcome == "parsed",
                        c.source_sha256 == FileEvidence.source_sha256)
                 .order_by(ProjectFile.file_path))
    facts, links, issues = {}, [], defaultdict(list)
    async for items, edges, unresolved, path in await db.stream(statement.execution_options(yield_per=20)):
        if not all(isinstance(values, list) for values in (items, edges, unresolved)):
            raise HTTPException(409, detail={"code": "missing_architecture_evidence"})
        for item in items:
            if item["generation"] == generation and item["source_path"] == path:
                facts[item["entity_id"]] = item
        links.extend(e for e in edges
                     if e["generation"] == generation and e["source_path"] == path)
        for issue in unresolved:
            if issue["generation"] == generation:
                issues[issue["source_id"]].append(issue)
    links = [e for e in links if e["source_id"] in facts and e["target_id"] in facts]
    return facts, links, issues


async def architecture_graph(db, project, center, depth, max_nodes, max_links, query):
    pid = project.id
    freshness = await index_state.check_freshness(project, db, persist=False)
    state = await db.get(ProjectIndexState, pid)
    if not state or freshness not in ("fresh", "partial"):
        raise HTTPException(409, detail=dict(code="index_not_fresh", freshness=freshness))
    generation = state.generation
    coverage = state.diagnostics.get("coverage")
    facts, links, issues = await published_evidence(db, pid, generation)
    if center and center not in facts:
        raise HTTPException(404, detail={"code": "entity_not_found"})
    distance = neighborhood(center, depth, links) if center else {}
    term = query.strip().casefold()
    scope = [key for key, f in facts.items() if (not center or key in distance)
             and (not term or term in " ".join((f["display_name"], f["category"],
                                                 f["source_path"], f["framework"] or "")).casefold())]
    scope.sort(key=lambda key: (distance.get(key, 0), facts[key]["source_path"],
                                facts[key]["start_line"], key))
    if not center and len(scope) > max_nodes:
        scope = list(overview_order(scope, facts))
    allowed = set(scope)
    scoped = [e for e in links if e["source_id"] in allowed and e["target_id"] in allowed]
    keys = set(scope[:max_nodes])
    nodes = []
    for key in scope[:max_nodes]:
        f = facts[key]
        nodes.append(dict(id=key, label=f["display_name"], path=f["source_path"], type=f["category"],
                          kind=f["category"], start_line=f["start_line"], end_line=f["end_line"],
                          fact=f, unresolved=issues.get(key, [])))
    edges = [dict(source=e["source_id"], target=e["target_id"], type=e["kind"], relationship=e)
             for e in scoped if e["source_id"] in keys and e["target_id"] in keys][:max_links]
    current = await index_state.check_freshness(project, db, persist=False)
    latest = await db.get(ProjectIndexState, pid, populate_existing=True)
    if not latest or latest.generation != generation or current != freshness or latest.status != freshness:
        raise HTTPException(409, detail={"code": "index_changed"})
    meta = dict(level="architecture", generation=generation, freshness=freshness,
                coverage=coverage, inventory_only=False, entity_id=center, depth=depth if center else None,
                total_nodes=len(facts), total_links=len(links), scoped_nodes=len(scope), scoped_links=len(scoped),
                returned_nodes=len(nodes), returned_links=len(edges),
                truncated=len(nodes) < len(scope) or len(edges) < len(scoped),
                unresolved_count=sum(len(issues.get(k, [])) for k in keys))
    return dict(nodes=nodes, links=edges, meta=meta, summary=f"{len(nodes)} of {len(facts)} architecture facts")
