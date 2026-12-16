import type { GraphLink, GraphNode, ProjectGraphData } from "../api";

export type ArchitectureLevel = "overview" | "modules" | "detailed";
const role=(category:string)=>{
  if(["component","hook","context_provider","http_request"].includes(category))return "Frontend";
  if(category==="route")return "API";
  if(["function","method","service"].includes(category))return "Backend";
  if(category==="model")return "Data access";
  if(["table","field"].includes(category))return "Database";
  if(["schema","request_schema","response_schema"].includes(category))return "Contracts";
  return "Modules";
};
const colors:Record<string,string>={Frontend:"#48d9ec",API:"#50dfa4",Backend:"#ffa761","Data access":"#ba99ff",Database:"#ff8dbc",Contracts:"#e78bce",Modules:"#aab8d0"};
const readable=(value:string)=>value.replaceAll("_"," ");

export function architectureSummary(data:ProjectGraphData){
  const counts=new Map<string,number>();
  data.nodes.filter(n=>n.fact).forEach(n=>counts.set(role(n.fact!.category),(counts.get(role(n.fact!.category))??0)+1));
  const frameworks=Array.from(new Set(data.nodes.map(n=>n.fact?.framework).filter((v):v is string=>!!v))).sort();
  const layers=Array.from(counts.keys()).sort();
  const links=data.links.filter(l=>l.relationship);
  const unresolved=data.nodes.flatMap(n=>n.unresolved??[]).length;
  const modules=Array.from(new Set(data.nodes.filter(n=>n.fact).map(n=>n.fact!.source_path))).sort();
  const kinds=Array.from(new Set(links.map(l=>l.relationship!.kind))).sort();
  const languages=Array.from(new Set(data.nodes.map(n=>n.path.split(".").pop()?.toUpperCase()).filter((v):v is string=>!!v))).sort();
  const convention=data.nodes.filter(n=>n.fact?.classification_basis==="convention").length;
  const partial=data.meta?.freshness==="partial"||!!data.meta?.truncated;
  const text=`This project has ${layers.length?layers.join(", ").toLowerCase():"no detected architecture layers"}. ${data.nodes.length} facts appear in ${modules.length} source modules. ${languages.length?`File types include ${languages.join(", ")}. `:""}${frameworks.length?`Detected frameworks include ${frameworks.join(", ")}. `:"No framework was identified from the indexed facts. "}${links.length?`The index verifies ${links.length} relationships${kinds.length?` including ${kinds.map(readable).join(", ")}`:""}.`:"No verified relationships connect the loaded facts."}${unresolved?` ${unresolved} connections are unresolved.`:""}${convention?` ${convention} classifications use naming conventions.`:""}${partial?" Coverage is partial or truncated, so this summary covers only the available indexed facts.":""}`;
  return {layers,frameworks,counts,links,unresolved,modules,kinds,partial,text};
}

export function moduleKey(n:GraphNode){return `${role(n.fact!.category)} · ${n.path.split("/").at(-1)??n.path}`;}
export function architectureRole(n:GraphNode){return role(n.fact!.category);}
export function architectureColor(layer:string){return colors[layer]??colors.Modules;}

export type OverviewGroup={id:string;label:string;role:string;count:number;technologies:string[];entityIds:string[];complete:boolean};
export type OverviewConnection={source:string;target:string;count:number;types:string[];evidence:GraphLink[]};
export function systemOverview(data:ProjectGraphData){
  const groups=new Map<string,OverviewGroup>();const entityGroup=new Map<string,string>();
  const facts=new Map<string,GraphNode>();
  for(const n of data.nodes){if(!n.fact)continue;facts.set(n.id,n);const roleName=role(n.fact.category),id=`system-role:${roleName.toLowerCase().replaceAll(" ","-")}`;
    let g=groups.get(id);if(!g){g={id,label:roleName,role:roleName,count:0,technologies:[],entityIds:[],complete:!data.meta?.truncated};groups.set(id,g)}
    // Same declaration can carry compatible classifications. Count its symbol once per role.
    entityGroup.set(n.id,id);if(!g.entityIds.includes(n.fact.symbol_id)){g.entityIds.push(n.fact.symbol_id);g.count++}
    if(n.fact.framework&&!g.technologies.includes(n.fact.framework))g.technologies.push(n.fact.framework);
  }
  const bundles=new Map<string,OverviewConnection>();
  for(const link of data.links){if(!link.relationship)continue;const s=entityGroup.get(link.source),t=entityGroup.get(link.target);if(!s||!t||s===t)continue;const key=`${s}|${t}`;let b=bundles.get(key);if(!b){b={source:s,target:t,count:0,types:[],evidence:[]};bundles.set(key,b)}b.count++;if(!b.types.includes(link.relationship.kind))b.types.push(link.relationship.kind);b.evidence.push(link)}
  const ordered=Array.from(groups.values()).sort((a,b)=>["Frontend","API","Backend","Data access","Contracts","Database","Modules"].indexOf(a.role)-["Frontend","API","Backend","Data access","Contracts","Database","Modules"].indexOf(b.role)||a.role.localeCompare(b.role));
  return {groups:ordered.map(g=>({...g,entityIds:g.entityIds.sort(),technologies:g.technologies.sort()})),connections:Array.from(bundles.values()).sort((a,b)=>a.source.localeCompare(b.source)||a.target.localeCompare(b.target)).map(b=>({...b,types:b.types.sort()})),disconnected:ordered.filter(g=>!Array.from(bundles.values()).some(e=>e.source===g.id||e.target===g.id)).map(g=>g.id),partial: data.meta?.freshness==="partial"||!!data.meta?.truncated,entities:facts};
}

export function moduleArchitecture(data:ProjectGraphData, layer?:string){
  const groups=new Map<string,{id:string;label:string;role:string;path:string;entityIds:string[];technologies:string[];complete:boolean}>(), owner=new Map<string,string>();
  for(const n of data.nodes){if(!n.fact)continue;const r=role(n.fact.category);if(layer&&r!==layer)continue;const path=n.fact.source_path.replaceAll("\\","/");const file=path.split("/").at(-1)??path;const id=`module:${r.toLowerCase().replaceAll(" ","-")}:${encodeURIComponent(path)}`;let g=groups.get(id);if(!g){g={id,label:file.replace(/\.[^.]+$/,""),role:r,path,entityIds:[],technologies:[],complete:!data.meta?.truncated};groups.set(id,g)}owner.set(n.id,id);if(!g.entityIds.includes(n.id))g.entityIds.push(n.id);if(n.fact.framework&&!g.technologies.includes(n.fact.framework))g.technologies.push(n.fact.framework)}
  const edges=new Map<string,OverviewConnection>();for(const l of data.links){if(!l.relationship)continue;const s=owner.get(l.source),t=owner.get(l.target);if(!s||!t||s===t)continue;const k=`${s}|${t}`;let e=edges.get(k);if(!e){e={source:s,target:t,count:0,types:[],evidence:[]};edges.set(k,e)}e.count++;if(!e.types.includes(l.relationship.kind))e.types.push(l.relationship.kind);e.evidence.push(l)}
  return {groups:Array.from(groups.values()).map(g=>({...g,count:g.entityIds.length,entityIds:g.entityIds.sort(),technologies:g.technologies.sort()})).sort((a,b)=>a.role.localeCompare(b.role)||a.path.localeCompare(b.path)),connections:Array.from(edges.values()).sort((a,b)=>a.source.localeCompare(b.source)||a.target.localeCompare(b.target)),partial:data.meta?.freshness==="partial"||!!data.meta?.truncated,entityOwner:owner};
}
export function focusedModuleData(data:ProjectGraphData,moduleId:string,projection:ReturnType<typeof moduleArchitecture>):ProjectGraphData{
  const members=projection.groups.find(g=>g.id===moduleId)?.entityIds??[];const ids=new Set(members);const links=data.links.filter(l=>l.relationship&&(ids.has(l.source)||ids.has(l.target)));for(const l of links){ids.add(l.source);ids.add(l.target)}return {...data,nodes:data.nodes.filter(n=>ids.has(n.id)),links};
}
export function architectureInspector(data:ProjectGraphData,id:string,level:"overview"|"modules"){
  const projection=level==="overview"?systemOverview(data):moduleArchitecture(data);
  const group=projection.groups.find(g=>g.id===id);if(!group)return undefined;
  const memberIds="entityIds" in group?group.entityIds:[];
  const members=data.nodes.filter(n=>memberIds.includes(n.id)||memberIds.includes(n.fact?.symbol_id??""));
  const ids=new Set(members.map(n=>n.id));
  const incoming=data.links.filter(l=>l.relationship&&ids.has(l.target)&&!ids.has(l.source));
  const outgoing=data.links.filter(l=>l.relationship&&ids.has(l.source)&&!ids.has(l.target));
  const internal=data.links.filter(l=>l.relationship&&ids.has(l.source)&&ids.has(l.target));
  return {role:group.role,files:Array.from(new Set(members.map(n=>n.fact?.source_path).filter((x):x is string=>!!x))).sort(),members,incoming,outgoing,internal,count:group.count,partial:data.meta?.freshness==="partial"||!!data.meta?.truncated,convention:members.filter(n=>n.fact?.classification_basis==="convention").length};
}
