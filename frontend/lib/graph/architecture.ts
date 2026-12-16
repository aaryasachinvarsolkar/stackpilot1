import type { GraphLink, GraphNode, ProjectGraphData } from "../api";
import { layout, visibleLinks } from "./layout";
import { buildStructuralGraph, type GroupingMode } from "./structure";

export const palette = {
  Frontend: "#48d9ec", API: "#50dfa4", Backend: "#ffa761",
  "Modules & models": "#ba99ff", Database: "#ff8dbc",
};
export function family(kind: string) {
  if (["component","hook","context_provider","http_request"].includes(kind)) return "Frontend";
  if (kind==="route") return "API";
  if (["method","function"].includes(kind)) return "Backend";
  if (["field","table"].includes(kind)) return "Database";
  return "Modules & models";
}

const roles = ["component","hook","service","model","schema","context_provider","function","class","method","request_schema","response_schema"];
export const cardWidth = 264, cardHeight = 114;
export const readable = (value:string) => value.replaceAll("_"," ");

// Presentation only. Keep each original fact and relationship for inspection.
export function architectureView(data:ProjectGraphData, filter:string, mode:GroupingMode, expanded:ReadonlySet<string>) {
  const buckets = new Map<string,GraphNode[]>();
  for (const node of data.nodes) {
    const fact = node.fact!;
    const key = roles.includes(fact.category) ? fact.symbol_id : node.id;
    const bucket = buckets.get(key) ?? [];
    bucket.push(node);
    buckets.set(key,bucket);
  }
  const facts = new Map<string,GraphNode[]>(), owners = new Map<string,string>();
  const cards:GraphNode[] = [];
  for (const members of Array.from(buckets.values())) {
    if(filter!=="all" && !members.some(n=>n.type===filter)) continue;
    members.sort((a,b)=>roles.indexOf(a.type)-roles.indexOf(b.type)||a.id.localeCompare(b.id));
    const primary = members.find(n=>n.type===filter) ?? members[0];
    const cls = members.find(n=>n.type==="class");
    cards.push({...primary, kind:cls?"class":primary.type, qualified_name:primary.label});
    facts.set(primary.id,members);
    for(const n of members) owners.set(n.id,primary.id);
  }
  const raw = visibleLinks(data).filter(l=>owners.has(l.source)&&owners.has(l.target));
  const structure = buildStructuralGraph(cards,[],mode,expanded,cards.length);
  const owner = (id:string)=>structure.owner.get(owners.get(id)!)!;
  const bundles = new Map<string,{source:string;target:string;items:GraphLink[]}>();
  const internal = new Map<string,GraphLink[]>();
  for(const link of raw) {
    const source=owner(link.source), target=owner(link.target);
    if(source===target && source.startsWith("group:")) {
      const list=internal.get(source)??[];
      list.push(link); internal.set(source,list);
      continue;
    }
    const key=source+"|"+target;
    const bundle=bundles.get(key)??{source,target,items:[] as GraphLink[]};
    bundle.items.push(link); bundles.set(key,bundle);
  }
  const links=Array.from(bundles.values());
  const nodes=structure.nodes;
  // Rank forward from callers so short branches stay near their source.
  // Reuse the shared SCC layout for cycles and disconnected components.
  const ordered=[...nodes].sort((a,b)=>a.path.localeCompare(b.path)||(a.start_line??0)-(b.start_line??0)||a.id.localeCompare(b.id));
  const order=new Map(ordered.map((n,i)=>[n.id,String(i).padStart(5,"0")]));
  const ids=Array.from(order.values());
  const ranked=layout(ids,links.map(l=>({source:order.get(l.target)!,target:order.get(l.source)!})),4,cardWidth,cardHeight);
  const right=Math.max(0,...Array.from(ranked.values(),p=>p.x));
  const connected=new Set(links.flatMap(l=>[l.source,l.target]));
  const positions=new Map(nodes.map(n=>{
    const p=ranked.get(order.get(n.id)!)!;
    return [n.id,{x:connected.has(n.id)?right-p.x:p.x,y:p.y}];
  }));
  return {nodes,links,raw,internal,positions,cards,facts,owners,owner};
}

export type ArchitectureViewModel = ReturnType<typeof architectureView>;
