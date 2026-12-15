import type { GraphLink, GraphNode } from "@/lib/api";

export type GroupingMode = "auto" | "directory" | "file" | "symbols";
export type GraphGroup = {
  id: string;
  kind: "directory" | "file" | "class";
  label: string;
  path: string;
  memberIds: string[];
  internalRelationships: GraphLink[];
};
export type ViewNode = GraphNode & { presentation: "symbol" | "group"; group?: GraphGroup };
export type ViewLink = GraphLink & { relationship_count: number; underlying: GraphLink[]; internal?: boolean };

export const GROUPED_OVERVIEW_THRESHOLD = 60;
const parentPath = (path: string) => {
  const normalized = path.replaceAll("\\", "/").replace(/^\.\//, "");
  const slash = normalized.lastIndexOf("/");
  return slash < 0 ? "." : normalized.slice(0, slash) || ".";
};
const fileGroupId = (path: string) => `group:file:${encodeURIComponent(path)}`;
const directoryGroupId = (path: string) => `group:directory:${encodeURIComponent(path)}`;
const classGroupId = (id: string) => `group:class:${encodeURIComponent(id)}`;

function classMembers(nodes: GraphNode[]) {
  const result = new Map<string, GraphNode[]>();
  const classes = nodes.filter(node => node.kind === "class");
  const owned = new Map<string, GraphNode[]>();
  for (const method of nodes.filter(node => node.kind === "method")) {
    const candidates = classes.filter(cls => cls.path === method.path
      && !!method.qualified_name && method.qualified_name.startsWith(`${cls.qualified_name ?? cls.label}.`)
      && (cls.start_line == null || method.start_line == null || method.start_line >= cls.start_line)
      && (cls.end_line == null || method.end_line == null || method.end_line <= cls.end_line));
    if (candidates.length === 1) owned.set(candidates[0].id, [...(owned.get(candidates[0].id) ?? []), method]);
  }
  owned.forEach((methods, id) => {
    const cls = classes.find(candidate => candidate.id === id)!;
    result.set(id, [cls, ...methods]);
  });
  return result;
}

function makeGroup(id: string, kind: GraphGroup["kind"], label: string, path: string, members: GraphNode[]): ViewNode {
  const group: GraphGroup = { id, kind, label, path, memberIds: members.map(node => node.id).sort(), internalRelationships: [] };
  return {
    id, label, path, type: "group", analyzed: true, project_id: members[0]?.project_id,
    presentation: "group", group,
  };
}

/** Project verified API symbols into a deterministic directory → file → class → symbol view.
 * Every displayed edge is derived from a loaded API link; containment never becomes an edge.
 */
export function buildStructuralGraph(
  sourceNodes: GraphNode[], sourceLinks: GraphLink[], mode: GroupingMode, expanded: ReadonlySet<string>,
  projectSymbolCount = sourceNodes.length,
) {
  // The graph API is bounded; use its project-wide total when supplied so large
  // projects still open in a grouped view even when only the first page is loaded.
  const effective = mode === "auto" ? (projectSymbolCount > GROUPED_OVERVIEW_THRESHOLD ? "directory" : "symbols") : mode;
  const classes = classMembers(sourceNodes);
  const files = new Map<string, GraphNode[]>();
  for (const node of sourceNodes) files.set(node.path, [...(files.get(node.path) ?? []), node]);
  const directories = new Map<string, string[]>();
  Array.from(files.keys()).forEach(path => directories.set(parentPath(path), [...(directories.get(parentPath(path)) ?? []), path]));

  const visible = new Map<string, ViewNode>();
  const owner = new Map<string, string>();
  const groupById = new Map<string, ViewNode>();
  const addGroup = (group: ViewNode, members: GraphNode[]) => {
    visible.set(group.id, group); groupById.set(group.id, group);
    for (const member of members) owner.set(member.id, group.id);
  };
  const addSymbol = (node: GraphNode) => { visible.set(node.id, { ...node, presentation: "symbol" }); owner.set(node.id, node.id); };

  const addFileContents = (path: string) => {
    const members = files.get(path) ?? [];
    if (!expanded.has(fileGroupId(path))) {
      addGroup(makeGroup(fileGroupId(path), "file", path.split("/").at(-1) ?? path, path, members), members);
      return;
    }
    const memberClassIds = new Set<string>();
    classes.forEach((classNodes, classId) => {
      if (classNodes[0]?.path !== path) return;
      classNodes.forEach(node => memberClassIds.add(node.id));
      if (!expanded.has(classGroupId(classId))) {
        addGroup(makeGroup(classGroupId(classId), "class", classNodes[0].label, path, classNodes), classNodes);
      } else classNodes.forEach(addSymbol);
    });
    members.filter(node => !memberClassIds.has(node.id)).forEach(addSymbol);
  };

  if (effective === "symbols") sourceNodes.forEach(addSymbol);
  else if (effective === "file") for (const path of Array.from(files.keys()).sort()) addFileContents(path);
  else for (const dir of Array.from(directories.keys()).sort()) {
    const paths = directories.get(dir)!.sort();
    const members = paths.flatMap(path => files.get(path) ?? []);
    if (!expanded.has(directoryGroupId(dir))) addGroup(makeGroup(directoryGroupId(dir), "directory", dir === "." ? "Project root" : dir.split("/").at(-1) ?? dir, dir, members), members);
    else paths.forEach(addFileContents);
  }

  const internal = new Map<string, GraphLink[]>();
  const aggregates = new Map<string, GraphLink[]>();
  const seenRelationships = new Set<string>();
  for (const link of sourceLinks) {
    const source = owner.get(link.source), target = owner.get(link.target);
    if (!source || !target) continue;
    const signature = JSON.stringify([link.source,link.target,link.type,link.kinds??[],link.site_count??null,
      (link.sites??[]).map(site=>[site.path,site.line,site.column,site.binding_slot,site.kind])]);
    if (seenRelationships.has(signature)) continue;
    seenRelationships.add(signature);
    if (source === target) {
      if (groupById.has(source)) internal.set(source, [...(internal.get(source) ?? []), link]);
      continue;
    }
    const kinds = [...(link.kinds?.length ? link.kinds : [link.type])].sort().join(",");
    const key = `${source}\u0000${target}\u0000${kinds}`;
    aggregates.set(key, [...(aggregates.get(key) ?? []), link]);
  }
  internal.forEach((links, id) => { groupById.get(id)!.group!.internalRelationships = links; });
  const links: ViewLink[] = Array.from(aggregates.entries()).sort(([a], [b]) => a.localeCompare(b)).map(([key, underlying]) => {
    const [source, target, kindKey] = key.split("\u0000");
    const kinds = kindKey.split(",");
    const sites = underlying.flatMap(link => link.sites ?? []);
    const siteKeys = new Set<string>();
    const uniqueSites = sites.filter(site => {
      const id = `${site.path}:${site.line}:${site.column}:${site.binding_slot}:${site.kind}`;
      if (siteKeys.has(id)) return false;
      siteKeys.add(id); return true;
    });
    return {
      source, target, type: kinds.length === 1 ? kinds[0] : "dependency", kinds,
      relationship_count: underlying.length,
      site_count: underlying.reduce((sum, link) => sum + (link.site_count ?? link.sites?.length ?? 0), 0),
      sites: uniqueSites, sites_truncated: underlying.some(link => link.sites_truncated), underlying,
    };
  });
  return {
    nodes: Array.from(visible.values()), links, groups: Array.from(groupById.values()), owner,
    effectiveMode: effective,
    expansionLabels: Array.from(expanded).filter(id => groupById.has(id) || id.startsWith("group:")),
  };
}

export function groupAncestors(node: GraphNode, sourceNodes: GraphNode[]) {
  const file = fileGroupId(node.path);
  const ancestors = [file];
  ancestors.push(directoryGroupId(parentPath(node.path)));
  const classCandidates = sourceNodes.filter(candidate => candidate.kind === "class" && candidate.path === node.path
    && (candidate.id === node.id || (!!candidate.qualified_name && !!node.qualified_name
      && node.qualified_name.startsWith(`${candidate.qualified_name}.`)))
    && (candidate.start_line == null || node.start_line == null || node.start_line >= candidate.start_line)
    && (candidate.end_line == null || node.end_line == null || node.end_line <= candidate.end_line));
  const classId = classCandidates.length === 1 ? classCandidates[0].id : undefined;
  if (classId) ancestors.push(classGroupId(classId));
  return ancestors;
}

export function expandToSymbol(expanded: ReadonlySet<string>, node: GraphNode, sourceNodes: GraphNode[]) {
  return new Set([...Array.from(expanded), ...groupAncestors(node, sourceNodes)]);
}

export function groupLabelForId(id: string, nodes: GraphNode[]) {
  if (id.startsWith("group:directory:")) {
    const path = decodeURIComponent(id.slice("group:directory:".length));
    return path === "." ? "Project root" : path.split("/").at(-1) ?? path;
  }
  if (id.startsWith("group:file:")) return decodeURIComponent(id.slice("group:file:".length)).split("/").at(-1) ?? id;
  if (id.startsWith("group:class:")) {
    const symbolId = decodeURIComponent(id.slice("group:class:".length));
    const node = nodes.find(item => item.id === symbolId);
    return node?.label ?? symbolId;
  }
  return id;
}

export const groupIds = { directory: directoryGroupId, file: fileGroupId, class: classGroupId };
