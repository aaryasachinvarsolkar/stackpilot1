"""Bounded reverse reachability over one published project generation."""
from collections import defaultdict, deque

from fastapi import HTTPException
from sqlalchemy import and_, select

from app.api.impact_schemas import Dependency, ImpactResult, Site, Symbol
from app.models import ProjectFile, ProjectIndexState, SymbolEdge, SymbolNode
from app.services import grounding, index_state

KINDS = ("calls", "imports", "inherits")
MAX_SITES = 2000
MAX_OUTGOING = 100


class ReverseImpact:
    """Pure breadth-first traversal. Feed one ordered or unordered frontier batch at a time."""

    def __init__(self, target, *, kinds=KINDS, max_depth=3, max_nodes=100, max_sites=MAX_SITES):
        self.target = target
        self.kinds = tuple(sorted(set(kinds)))
        self.max_depth, self.max_nodes, self.max_sites = max_depth, max_nodes, max_sites
        self.frontier = deque([target])
        self.paths = {target: ()}
        self.outgoing = {}
        self.reasons = set()
        self.examined = self.serialized = self.depth = 0

    @property
    def remaining(self):
        return self.max_sites - self.examined

    def _ordered(self, edges):
        return sorted((e for e in edges if e.kind in self.kinds),
                      key=lambda e: (e.source_id, e.target_id, e.kind, e.line, e.column, e.binding_slot))

    def add_outgoing(self, edges):
        for edge in self._ordered(edges):
            if edge.source_id != self.target:
                continue
            if not self.remaining or self.examined >= MAX_OUTGOING:
                self.reasons.add("max_sites" if not self.remaining else "max_outgoing")
                break
            self.examined += 1
            self.outgoing.setdefault(edge.target_id, []).append(edge)
            self.serialized += 1

    def advance(self, edges):
        frontier = set(self.frontier)
        self.frontier.clear()
        for edge in self._ordered(edges):
            if edge.target_id not in frontier:
                continue
            if not self.remaining:
                self.reasons.add("max_sites")
                break
            self.examined += 1
            if edge.source_id in self.paths:
                continue
            if self.depth >= self.max_depth:
                self.reasons.add("max_depth")
                break
            if len(self.paths) - 1 >= self.max_nodes:
                self.reasons.add("max_nodes")
                break
            path = (edge,) + self.paths[edge.target_id]
            if self.serialized + len(path) > self.max_sites:
                self.reasons.add("max_sites")
                break
            self.paths[edge.source_id] = path
            self.frontier.append(edge.source_id)
            self.serialized += len(path)
        self.depth += 1
        if self.reasons - {"max_outgoing"}:
            self.frontier.clear()


async def require_fresh(db, project, generation=None):
    status = await index_state.check_freshness(project, db, persist=False)
    state = await db.get(ProjectIndexState, project.id)
    current = state.generation if state else 0
    if status != "fresh" or generation is not None and current != generation:
        raise HTTPException(409, detail={
            "code": "index_not_fresh" if status != "fresh" else "generation_mismatch",
            "freshness": status, "generation": current,
            "message": "The index or selected generation has changed. Reindex and refresh the selection.",
        })
    return state


async def _load(db, pid, walk):
    e = SymbolEdge
    base = select(e).where(e.project_id == pid, e.kind.in_(walk.kinds)).order_by(
        e.source_id, e.target_id, e.kind, e.line, e.column, e.binding_slot, e.evidence_key)
    # One lookahead row detects omitted work. Never expand through outgoing links.
    walk.add_outgoing(await db.scalars(base.where(e.source_id == walk.target).limit(MAX_OUTGOING + 1)))
    while walk.frontier:
        boundary = walk.depth == walk.max_depth or len(walk.paths) - 1 == walk.max_nodes
        query = base.where(e.target_id.in_(list(walk.frontier)), e.source_id.not_in(list(walk.paths)))
        walk.advance(await db.scalars(query.limit(1 if boundary else walk.remaining + 1)))

    n, f = SymbolNode, ProjectFile
    ids = set(walk.paths) | set(walk.outgoing)
    rows = await db.execute(select(n, f.file_path).join(f, and_(n.file_id == f.id, f.project_id == pid))
                            .where(n.project_id == pid, n.symbol_id.in_(ids)))
    return {s.symbol_id: Symbol(symbol_id=s.symbol_id, path=path, kind=s.kind,
                                qualified_name=s.qualified_name, signature=grounding.safe_signature(s.signature),
                                start_line=s.start_line, end_line=s.end_line) for s, path in rows}


def _dependency(symbols, sid, edges, classification):
    sites = [Site(source=e.source_id, target=e.target_id, kind=e.kind, path=symbols[e.source_id].path,
                  line=e.line, column=e.column, binding_slot=e.binding_slot,
                  **{k: e.provenance.get(k) for k in ("rule", "language", "resolver_version", "import_line")})
             for e in edges]
    ids = [sites[0].source, sid] if classification == "outgoing" else [sid, *(e.target_id for e in edges)]
    return Dependency(**symbols[sid].model_dump(), classification=classification, distance=len(ids)-1,
                      path_ids=ids, kinds=sorted({e.kind for e in edges}), evidence=sites)


async def impact_for_project(db, project, symbol_id, *, kinds=KINDS, max_depth=3, max_nodes=100, generation=None):
    state = await require_fresh(db, project, generation)
    version = state.generation
    if not await db.get(SymbolNode, (project.id, symbol_id)):
        raise HTTPException(404, detail={"code": "symbol_not_found"})
    walk = ReverseImpact(symbol_id, kinds=kinds, max_depth=max_depth, max_nodes=max_nodes)
    symbols = await _load(db, project.id, walk)
    state = await require_fresh(db, project, version)
    if set(symbols) != set(walk.paths) | set(walk.outgoing):
        raise HTTPException(409, detail={"code": "index_not_fresh", "freshness": "incomplete"})
    direct, indirect = [], []
    files = defaultdict(list)
    for sid, path in walk.paths.items():
        if not path:
            continue
        files[symbols[sid].path].append(sid)
        if len(path) == 1:
            direct.append(_dependency(symbols, sid, path, "direct"))
        else:
            indirect.append(_dependency(symbols, sid, path, "indirect"))
    limitations = ["Static dependencies indicate potential impact. Runtime behavior can differ.",
                   "Only resolved relationships are traversed. Each dependent shows one shortest path."]
    if walk.reasons:
        limitations.append("Traversal limits omitted some evidence or dependencies.")
    if state.diagnostics.get("excluded_count"):
        limitations.append("The index excludes some workspace files.")
    return ImpactResult(
        target=symbols[symbol_id], direct=direct, indirect=indirect,
        outgoing=[_dependency(symbols, sid, edges, "outgoing") for sid, edges in walk.outgoing.items()],
        affected_files=dict(sorted(files.items())), generation=version, freshness="fresh", kinds=list(walk.kinds),
        max_depth=max_depth, max_nodes=max_nodes, max_sites=MAX_SITES, max_outgoing=MAX_OUTGOING,
        examined_sites=walk.examined, truncated=bool(walk.reasons), limit_reasons=sorted(walk.reasons),
        unresolved_count=state.diagnostics.get("unresolved_count", 0),
        reason_counts=state.diagnostics.get("reason_counts", {}), limitations=limitations,
    )
