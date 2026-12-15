"""Read-only projections of one validated project generation."""

import asyncio
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import and_, func, literal, select, union_all
from sqlalchemy.orm import aliased

from app.api.graph_schemas import GraphLink, GraphMeta, GraphNode, GraphResponse, GraphSite
from app.models import (
    CodeChunk, ProjectFile, ProjectIndexFileCoverage, ProjectIndexState, SymbolEdge, SymbolNode,
)
from app.services import grounding, index_state
from app.services.indexer import MAX_INDEX_FILES, is_indexable_file
from app.services.workspace import file_role


def inventory(root):
    paths = set()
    for i, path in enumerate(grounding.permitted_paths(str(Path(root).resolve()))):
        if i >= MAX_INDEX_FILES:
            return paths, True
        if is_indexable_file(path.rsplit("/", 1)[-1]) or path.lower().endswith(".json"):
            paths.add(path)
    return paths, False


def neighborhood(pid, center, depth):
    """Fixed-depth SQL expansion in both directions. Deduplicate before each hop."""
    edge = SymbolEdge
    frontier = select(literal(center).label("id")).cte()
    levels = [select(frontier.c.id, literal(0).label("distance"))]
    for hop in range(1, depth + 1):
        ids = select(frontier.c.id)
        outgoing = select(edge.target_id.label("id")).where(edge.project_id == pid, edge.source_id.in_(ids))
        incoming = select(edge.source_id.label("id")).where(edge.project_id == pid, edge.target_id.in_(ids))
        frontier = outgoing.union(incoming).cte()
        levels.append(select(frontier.c.id, literal(hop).label("distance")))
    visits = union_all(*levels).cte()
    return select(visits.c.id, func.min(visits.c.distance).label("distance")).group_by(visits.c.id).cte()


async def symbols(db, pid, center, depth, limit):
    node, file, chunk = SymbolNode, ProjectFile, CodeChunk
    distance = literal(None)
    base = select(node, file.file_path, chunk.id).join(
        file, and_(file.id == node.file_id, file.project_id == node.project_id)
    ).outerjoin(chunk, and_(chunk.project_id == pid, chunk.file_id == node.file_id,
                           chunk.chunk_index == node.chunk_index, chunk.start_line == node.start_line,
                           chunk.end_line == node.end_line)).where(node.project_id == pid)
    scope = None
    if center is not None:
        if not await db.get(node, (pid, center)):
            raise HTTPException(404, detail={"code": "symbol_not_found"})
        scope = neighborhood(pid, center, depth)
        distance = scope.c.distance
        base = base.join(scope, node.symbol_id == scope.c.id).order_by(distance)
    query = base.add_columns(distance, func.count().over()).order_by(file.file_path, node.start_line, node.symbol_id)
    rows = (await db.execute(query.limit(limit))).all()
    nodes = [GraphNode(
        id=s.symbol_id, project_id=pid, path=path, type=s.kind, kind=s.kind,
        label=s.qualified_name.rsplit(".", 1)[-1], qualified_name=s.qualified_name,
        signature=grounding.safe_signature(s.signature), start_line=s.start_line, end_line=s.end_line,
        chunk_id=chunk_id, analyzed=True, distance=hops,
    ) for s, path, chunk_id, hops, _ in rows]
    return nodes, rows[0][-1] if rows else 0, scope


async def files(db, project, indexed, limit, state=None):
    paths, partial = await asyncio.to_thread(inventory, project.root_path)
    known = set()
    if indexed:
        if state and state.diagnostics.get("coverage_manifest_version") == 2:
            known = set(await db.scalars(select(ProjectIndexFileCoverage.file_path).where(
                ProjectIndexFileCoverage.project_id == project.id,
                ProjectIndexFileCoverage.generation == state.generation,
                ProjectIndexFileCoverage.outcome == "parsed",
            )))
        else:
            known = set(await db.scalars(select(ProjectFile.file_path).filter_by(project_id=project.id)))
        paths.update(known)
    return [GraphNode(id=p, label=p.rsplit("/", 1)[-1], path=p, type=file_role(p),
                      project_id=project.id, analyzed=p in known)
            for p in sorted(paths)[:limit]], len(paths), partial


async def relationships(db, pid, level, nodes, scope, limit):
    """Count all groups, select visible groups, then fetch at most five sites per group."""
    if not nodes:
        return [], 0
    edge = SymbolEdge
    src, dst = aliased(SymbolNode), aliased(SymbolNode)
    origin, end = aliased(ProjectFile), aliased(ProjectFile)
    source, target = edge.source_id, edge.target_id
    query = select(edge.kind, edge.line, edge.column, edge.binding_slot, edge.provenance,
                   origin.file_path.label("path")).select_from(edge).join(
        src, and_(src.project_id == edge.project_id, src.symbol_id == edge.source_id)
    ).join(origin, origin.id == src.file_id).where(edge.project_id == pid)
    if level == "file":
        query = query.join(dst, and_(dst.project_id == pid, dst.symbol_id == edge.target_id)).join(
            end, end.id == dst.file_id
        ).where(src.file_id != dst.file_id)
        source, target = origin.file_path, end.file_path
    elif scope is not None:
        ids = select(scope.c.id)
        query = query.where(source.in_(ids), target.in_(ids))
    sites = query.add_columns(source.label("source"), target.label("target")).cte()
    keys = ["source", "target"] + (["kind"] if level == "symbol" else [])
    group = [sites.c[k] for k in keys]
    grouped = select(*group, func.count().label("n"), *[
        func.count().filter(sites.c.kind == kind).label(kind) for kind in ("calls", "imports", "inherits")
    ]).group_by(*group).cte()
    total = await db.scalar(select(func.count()).select_from(grouped))
    visible = [n.id for n in nodes]
    selected = select(grouped).where(grouped.c.source.in_(visible), grouped.c.target.in_(visible)).order_by(
        *(grouped.c[k] for k in keys)
    ).limit(limit).cte()
    order = [sites.c.path, sites.c.line, sites.c.column, sites.c.binding_slot, sites.c.kind]
    ranked = select(sites, selected.c.n, selected.c.calls, selected.c.imports, selected.c.inherits,
                    func.row_number().over(partition_by=group, order_by=order).label("rank")).join(
        selected, and_(*(selected.c[k] == sites.c[k] for k in keys))
    ).cte()
    result = await db.execute(select(ranked).where(ranked.c.rank <= 5).order_by(
        *(ranked.c[k] for k in keys), ranked.c.rank
    ))
    links = []
    for row in result.mappings():
        if row["rank"] == 1:
            kinds = [k for k in ("imports", "calls", "inherits") if row[k]]
            links.append(GraphLink(source=row["source"], target=row["target"], kinds=kinds,
                                   type="import" if level == "file" and row["imports"] else kinds[0],
                                   site_count=row["n"], sites=[], sites_truncated=row["n"] > 5))
        links[-1].sites.append(GraphSite(
            **{k: row[k] for k in ("path", "line", "column", "binding_slot", "kind")},
            **{k: row["provenance"].get(k) for k in ("rule", "language", "resolver_version", "import_line")},
        ))
    return links, total


async def get_graph(db, project, level, symbol_id, depth, max_nodes, max_links):
    if symbol_id is not None and level != "symbol":
        raise HTTPException(422, detail={"code": "symbol_level_required"})
    pid = project.id
    freshness = await index_state.check_freshness(project, db, persist=False)
    state = await db.get(ProjectIndexState, pid)
    generation = state.generation if state else 0
    indexed = freshness in {"fresh", "partial"}
    fresh = indexed
    links, total_links, scope = [], 0, None
    partial = False
    if level == "symbol" and indexed:
        nodes, total_nodes, scope = await symbols(db, pid, symbol_id, depth, max_nodes)
    elif level == "file":
        nodes, total_nodes, partial = await files(db, project, indexed, max_nodes, state)
    if indexed:
        links, total_links = await relationships(db, pid, level, nodes, scope, max_links)
        # External editors do not advance the database generation during projection.
        current_status = await index_state.check_freshness(project, db, persist=False)
        current = await db.get(ProjectIndexState, pid, populate_existing=True)
        if not current or current.generation != generation or current_status != freshness or current.status != freshness:
            freshness = current_status if current_status != "fresh" else "dirty"
            indexed = fresh = False
            if level == "file":
                nodes, total_nodes, partial = await files(db, project, False, max_nodes, state)
                links, total_links = [], 0
    if not indexed and level == "symbol":
        raise HTTPException(409, detail={"code": "index_not_fresh", "freshness": freshness,
                                         "generation": generation})
    diagnostics = state.diagnostics if fresh else {}
    coverage = diagnostics.get("coverage")
    file_diagnostics = []
    if coverage and state:
        rows = await db.scalars(select(ProjectIndexFileCoverage).where(
            ProjectIndexFileCoverage.project_id == pid,
            ProjectIndexFileCoverage.generation == generation,
            ProjectIndexFileCoverage.outcome == "failed",
        ).order_by(ProjectIndexFileCoverage.file_path))
        file_diagnostics = [
            {"path": row.file_path, "language": row.language,
             "category": row.diagnostic_category, "message": row.diagnostic_message,
             "line": row.diagnostic_line, "column": row.diagnostic_column}
            for row in rows
        ]
    meta = GraphMeta(
        level=level, freshness=freshness, generation=generation, inventory_only=not indexed,
        total_nodes=total_nodes, total_links=total_links, returned_nodes=len(nodes), returned_links=len(links),
        omitted_nodes=total_nodes-len(nodes), omitted_links=total_links-len(links),
        inventory_truncated=partial, truncated=partial or total_nodes > len(nodes) or total_links > len(links),
        unresolved_count=diagnostics.get("unresolved_count", 0), reason_counts=diagnostics.get("reason_counts", {}),
        status=state.status if state else "unindexed", coverage=coverage, file_diagnostics=file_diagnostics,
        symbol_id=symbol_id, depth=depth if symbol_id else None,
    )
    summary = (f"{len(nodes)} of {total_nodes} nodes, {len(links)} of {total_links} relationships"
               if indexed else f"File inventory only ({freshness}). Index the project to view dependencies.")
    return GraphResponse(nodes=nodes, links=links, summary=summary, meta=meta)
