import type { ArchitectureAnalysis, GraphLink, GraphNode, ProjectGraphData } from "../api";

// The overview can be filtered, grouped or bounded. Overlay only certified
// endpoints from the same generation. Never infer edges from adjacent labels.
export function withAnalysis(data:ProjectGraphData, result?:ArchitectureAnalysis):ProjectGraphData {
  if(!result || data.meta?.freshness!=="fresh" || data.meta.generation!==result.generation) return data;
  const ids=new Set(Object.keys(result.entities));
  const symbols=new Set(Object.values(result.entities).map(f=>f.symbol_id));
  const nodes=new Map<string,GraphNode>();
  const links=new Map<string,GraphLink>();
  for(const node of data.nodes) {
    if(data.nodes.length<=80 || ids.has(node.id) || symbols.has(node.fact!.symbol_id)) nodes.set(node.id,node);
  }
  for(const [id,fact] of Object.entries(result.entities)) {
    if(!nodes.has(id)) nodes.set(id,{id,fact,type:fact.category,kind:fact.category,label:fact.display_name,
      path:fact.source_path,start_line:fact.start_line,end_line:fact.end_line,
      unresolved:result.unresolved.filter(issue=>issue.source_id===id)});
  }
  for(const link of data.links) {
    if(nodes.has(link.source)&&nodes.has(link.target)) links.set(link.relationship!.relationship_id,link);
  }
  for(const e of result.relationships) links.set(e.relationship_id,
    {source:e.source_id,target:e.target_id,type:e.kind,relationship:e});
  return {...data,nodes:Array.from(nodes.values()),links:Array.from(links.values())};
}

export function markedPath(result:ArchitectureAnalysis, path?:string[]) {
  if(!path) return new Set(result.traversed_ids);
  return new Set(result.relationships.filter(e=>path.some((id,i)=>id===e.source&&path[i+1]===e.target))
    .map(e=>e.relationship_id));
}

// Keep every reachable entity in the counts, but avoid listing all prefixes of
// a long path. Non-tree links and cycle closures remain in the evidence list.
export function branchPaths(paths:string[][], mode:ArchitectureAnalysis["mode"]) {
  const prefixes=new Set(paths.map(path=>(mode==="flow"?path.slice(0,-1):path.slice(1)).join("/")));
  return paths.filter(path=>!prefixes.has(path.join("/")));
}
