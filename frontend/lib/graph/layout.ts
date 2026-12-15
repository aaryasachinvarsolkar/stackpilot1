import type { GraphLink, GraphNode, ProjectGraphData } from "@/lib/api";

export type GraphMode = "files" | "functions" | "architecture";
export const WIDTH = 232, HEIGHT = 100;
export const graphEntityName = (mode: GraphMode) => mode === "functions" ? "symbols" : "files";
type Arc = Pick<GraphLink, "source" | "target">;
type Point = { x: number; y: number };

// Collapse strongly connected components for ranking only. Every real node and arc survives.
export function layout(ids: string[], links: Arc[], columns = 4, nodeWidth = WIDTH, nodeHeight = HEIGHT) {
  const sorted = [...ids].sort();
  const next = new Map(sorted.map(id => [id, [] as string[]]));
  const neighbors = new Map(sorted.map(id => [id, [] as string[]]));
  for (const {source, target} of links) {
    if (!next.has(source) || !next.has(target)) continue;
    next.get(source)!.push(target);
    neighbors.get(source)!.push(target);
    neighbors.get(target)!.push(source);
  }
  next.forEach(list => list.sort());
  const order = new Map<string, number>(), low = new Map<string, number>();
  const stack: string[] = [], active = new Set<string>(), group = new Map<string, string>();
  function visit(id: string) {
    low.set(id, order.size);
    order.set(id, order.size);
    stack.push(id);
    active.add(id);
    for (const to of next.get(id)!) {
      if (!order.has(to)) {
        visit(to);
        low.set(id, Math.min(low.get(id)!, low.get(to)!));
      } else if (active.has(to)) low.set(id, Math.min(low.get(id)!, order.get(to)!));
    }
    if (low.get(id) !== order.get(id)) return;
    let member: string;
    do {
      member = stack.pop()!;
      active.delete(member);
      group.set(member, id);
    } while (member !== id);
  }
  sorted.forEach(id => { if (!order.has(id)) visit(id); });
  // Work backwards from sinks so short branches join a shared dependency
  // from the adjacent column instead of crossing the longer caller chain.
  const children = new Map(sorted.map(id => [id, new Set<string>()]));
  next.forEach((targets, id) => targets.forEach(to => {
    if (group.get(to) !== group.get(id)) children.get(group.get(id)!)!.add(group.get(to)!);
  }));
  const ranks = new Map<string, number>();
  function rank(id: string): number {
    if (!ranks.has(id)) ranks.set(id, Math.max(0, ...Array.from(children.get(id)!, p => rank(p) + 1)));
    return ranks.get(id)!;
  }

  const points = new Map<string, Point>(), seen = new Set<string>();
  const single: string[] = [];
  const dx = nodeWidth + 146, dy = nodeHeight + 52;
  let top = 0, widest = 0;
  for (const id of sorted) {
    if (seen.has(id)) continue;
    const component = [id];
    seen.add(id);
    for (const node of component) {
      for (const adjacent of neighbors.get(node)!) {
        if (!seen.has(adjacent)) { seen.add(adjacent); component.push(adjacent); }
      }
    }
    if (component.length === 1) { single.push(id); continue; }
    const tiers: string[][] = [];
    for (const node of component.sort()) (tiers[rank(group.get(node)!)] ??= []).push(node);
    tiers.reverse();
    const height = Math.max(...tiers.map(tier => tier.length));
    tiers.forEach((tier, col) => tier.forEach((node, row) => {
      points.set(node, { x: col * dx, y: top + (row + (height - tier.length) / 2) * dy });
    }));
    top += height * dy + 20;
    widest = Math.max(widest, tiers.length);
  }
  const wrap = Math.max(1, Math.min(widest || Math.ceil(Math.sqrt(single.length)), columns));
  single.forEach((id, i) => points.set(id, { x: (i % wrap) * dx, y: top + Math.floor(i / wrap) * dy }));
  return points;
}

export function visibleLinks(data: ProjectGraphData) {
  if (!data.meta || data.meta.inventory_only || !["fresh", "partial"].includes(data.meta.freshness)) return [];
  const ids = new Set(data.nodes.map(n => n.id));
  return data.links.filter(l => ids.has(l.source) && ids.has(l.target));
}

export const relation = (link: GraphLink) => link.kinds?.join(" · ") || link.type;
export function searchFiles(nodes: GraphNode[], query: string) {
  const q = query.trim().toLowerCase();
  return nodes.filter(n => !q || [n.label,n.path,n.qualified_name ?? "",n.signature ?? ""]
    .some(value => value.toLowerCase().includes(q)));
}

export function connections(id: string, links: GraphLink[]) {
  return { incoming: links.filter(l => l.target === id), outgoing: links.filter(l => l.source === id) };
}
