import { useEffect, useMemo, useRef, useState, type ComponentType, type CSSProperties } from "react";
import { Background, Handle, MarkerType, MiniMap, Position, ReactFlow, useNodesState, useReactFlow, type Node, type NodeProps, type Edge } from "@xyflow/react";
import { ArrowRight, Boxes, Braces, Database, Globe, Layers, Search, Workflow, X } from "lucide-react";
import { getArchitectureGraph, type GraphLink, type GraphNode, type ProjectGraphData } from "@/lib/api";
import { architectureView, family, palette, readable, cardWidth, cardHeight } from "@/lib/graph/architecture";
import { expandToSymbol, groupLabelForId, type GroupingMode, type ViewNode } from "@/lib/graph/structure";
import { markedPath, withAnalysis } from "@/lib/graph/analysis";
import { AnalysisPanel, useAnalysis } from "./AnalysisPanel";
import { RelationshipEdge } from "./GraphElements";
import { SystemArchitectureDiagram } from "./SystemArchitectureDiagram";
import { architectureSummary, systemOverview, moduleArchitecture, focusedModuleData, architectureInspector, architectureColor } from "@/lib/graph/systemArchitecture";

type Props = {
  projectId:string; data:ProjectGraphData; controls:ComponentType<{reset:()=>void}>;
  onOpen?:(path:string,line?:number,end?:number)=>void;
  onExplore?:(id:string)=>void; onResetOverview?:()=>void;
};
type Card = Node<{item:ViewNode; color:string; members:GraphNode[]; internal:number; muted?:boolean;
  active?:boolean; mark?:string; external?:boolean; expand:()=>void}, "architecture">;
const icons = {Frontend:Globe, API:Workflow, Backend:Braces, "Modules & models":Boxes, Database};
const fitOptions={padding:{top:"65px", bottom:"115px", x:"4%"}, maxZoom:1.12} as const;

function ArchitectureCard({data}:NodeProps<Card>) {
  const {item, members, color, active, muted}=data;
  const group=item.group;
  const Icon=group?Layers:icons[family(item.type)];
  const reason=members.find(n=>n.unresolved?.length)?.unresolved?.[0].reason;
  return <div className={["g-card a-card",active?"active":"",muted?"muted":"",data.external?"a-external":""].join(" ")}
      style={{"--accent":color} as CSSProperties} title={item.label+" | "+item.path}>
    <Handle type="target" position={Position.Left}/>
    {data.mark&&<div className="a-mark" data-mark={data.mark}>{data.mark}</div>}
    <div className="g-kicker"><Icon size={16}/>{readable(group?.kind ?? item.type)}
      <span>{group ? group.memberIds.length+" cards" : item.fact?.framework ?? item.fact?.classification_basis}</span></div>
    <strong>{item.label}</strong>
    <code>{item.path}{item.start_line?" #"+item.start_line:""}</code>
    {group?<div className="a-sub">{data.internal} internal relationships
      <button className="g-group-toggle nodrag" onClick={e=>{e.stopPropagation();data.expand();}}>Expand</button></div>
      :reason?<div className="a-warning">Unresolved &middot; {readable(reason)}</div>
      :<div className="a-sub">{members.length>1?members.filter(n=>n.id!==item.id).map(n=>readable(n.type)).join(" / "):readable(item.fact!.evidence)}</div>}
    <Handle type="source" position={Position.Right}/>
  </div>;
}
const nodeTypes={architecture:ArchitectureCard};
const edgeTypes={relationship:RelationshipEdge};

function edgeLabel(items:GraphLink[]) {
  const kinds=Array.from(new Set(items.map(l=>l.type)));
  if(kinds.length===2&&kinds.includes("uses_request_schema")&&kinds.includes("uses_response_schema")) return "request + response";
  return kinds.length>1?items.length+" relationships":readable(kinds[0])+(items.length>1?" x"+items.length:"");
}

export function ArchitectureView({projectId,data:overview,controls:Controls,onOpen,onExplore,onResetOverview}:Props) {
  const meta=overview.meta!;
  const {fitView,setCenter,getNode}=useReactFlow<Card>();
  const surface=useRef<HTMLDivElement>(null);
  const [filter,setFilter]=useState("all");
  const [grouping,setGrouping]=useState<GroupingMode>("auto");
  const [level,setLevel]=useState<"overview"|"modules"|"detailed">("overview");
  const [showSummary,setShowSummary]=useState(false);
  const [moduleLayer,setModuleLayer]=useState<string>();
  const [focusedModule,setFocusedModule]=useState<string>();
  const projectKey=useRef(projectId);
  useEffect(()=>{if(projectKey.current!==projectId){projectKey.current=projectId;setLevel("overview");setModuleLayer(undefined);setFocusedModule(undefined);select(null);pick([]);setExpanded(new Set());}},[projectId]);
  const [expanded,setExpanded]=useState(new Set<string>());
  const [query,setQuery]=useState("");
  const [remote,setRemote]=useState<GraphNode[]>([]);
  const [selected,select]=useState<string|null>(meta.entity_id ?? null);
  const [picked,pick]=useState<GraphLink[]>([]);
  const [jump,setJump]=useState("");
  const analysis=useAnalysis(projectId,meta.generation,meta.freshness,selected);
  const result=analysis.result;
  const data=useMemo(()=>withAnalysis(overview,result),[overview,result]);
  const summary=useMemo(()=>architectureSummary(data),[data]);
  const overviewProjection=useMemo(()=>systemOverview(data),[data]);
  const moduleProjection=useMemo(()=>moduleArchitecture(data,moduleLayer),[data,moduleLayer]);
  const projectedGroups=level==="modules"?moduleProjection.groups:overviewProjection.groups;
  const projectedConnections=level==="modules"?moduleProjection.connections:overviewProjection.connections;
  const overviewData=useMemo<ProjectGraphData>(()=>{
    const nodes:GraphNode[]=projectedGroups.map(g=>({id:g.id,label:g.label,path:("path" in g?String(g.path):"Project architecture"),type:"module",kind:"module",start_line:null,end_line:null,
      fact:{entity_id:g.id,symbol_id:g.id,category:"module",display_name:g.label,source_path:"Project architecture",start_line:0,end_line:0,generation:meta.generation,framework:g.technologies.join(", ")||null,classification_basis:"structural",evidence:`${g.count} verified entities`,metadata:{role:g.role,count:String(g.count),technologies:g.technologies.join(", ")}}}));
    const links:GraphLink[]=projectedConnections.flatMap(c=>c.evidence.slice(0,1).map(e=>({source:c.source,target:c.target,type:`${c.types.map(readable).join(" + ")} | ${c.count}`,relationship:e.relationship,relationship_count:c.count})));
    return {...data,nodes,links,summary:`${nodes.length} supported architecture roles`};
  },[projectedGroups,projectedConnections,data,meta.generation]);
  const focused=useMemo(()=>!focusedModule||level!=="detailed"?data:focusedModuleData(data,focusedModule,moduleProjection),[data,focusedModule,level,moduleProjection]);
  const displayData=!result&&level==="overview"?overviewData:!result&&level==="modules"?overviewData:focused;
  const effectiveGrouping:GroupingMode=result||level==="detailed"||level==="modules"?"symbols":grouping;
  const model=useMemo(()=>architectureView(displayData,result?"all":filter,effectiveGrouping,expanded),
    [displayData,result,filter,effectiveGrouping,expanded]);
  const lookup=useMemo(()=>new Map(data.nodes.map(n=>[n.id,n])),[data]);
  const selectedId=selected && (model.owners.get(selected) ?? selected);
  const chosen=picked.length?undefined:model.nodes.find(n=>n.id===selectedId);
  const groupInfo=chosen&&chosen.fact?.metadata.role?architectureInspector(data,chosen.id,level==="overview"?"overview":"modules"):undefined;
  const kinds=useMemo(()=>Array.from(new Set(data.nodes.map(n=>n.type))).sort(),[data]);
  const clear=()=>{analysis.setMode(undefined);select(null);pick([]);setQuery("");};
  function toggle(id:string) {
    clear();
    setExpanded(current=>{const next=new Set(Array.from(current)); if(next.has(id))next.delete(id);else next.add(id);return next;});
  }
  const initial=useMemo(()=>model.nodes.map<Card>(item=>({
    id:item.id,type:"architecture",width:cardWidth,height:cardHeight,position:model.positions.get(item.id)!,
    ariaLabel:readable(item.type)+" "+item.label,
      data:{item,color:level==="overview"&&!result?architectureColor(item.fact?.metadata.role ?? "Modules"):palette[family(item.type)],members:model.facts.get(item.id) ?? [],external:!!focusedModule&&level==="detailed"&&!moduleProjection.groups.find(g=>g.id===focusedModule)?.entityIds.includes(item.id),
      internal:model.internal.get(item.id)?.length ?? 0,expand:()=>toggle(item.id)}
  })),[model,level,result]);
  const [nodes,setNodes,onNodesChange]=useNodesState(initial);
  useEffect(()=>{
    setNodes(initial);
    const frame=requestAnimationFrame(()=>void fitView(fitOptions));
    return ()=>cancelAnimationFrame(frame);
  },[initial,fitView,setNodes]);
  useEffect(()=>{
    const observer=new ResizeObserver(()=>void fitView(fitOptions));
    if(surface.current)observer.observe(surface.current);
    return ()=>observer.disconnect();
  },[fitView]);
  useEffect(()=>{
    if(!jump)return;
    const timer=window.setTimeout(()=>{
      const node=getNode(jump);
      if(node)void setCenter(node.position.x+cardWidth/2,node.position.y+cardHeight/2,{zoom:1,duration:200});
      setJump("");
    },180);
    return ()=>clearTimeout(timer);
  },[jump,getNode]);
  const term=query.trim().toLowerCase();
  useEffect(()=>{
    setRemote([]);
    if(!term||(!meta.truncated&&!meta.entity_id))return;
    const c=new AbortController();
    const timer=setTimeout(()=>void getArchitectureGraph(projectId,c.signal,undefined,term).then(result=>{
      if(!c.signal.aborted&&result.data?.meta?.generation===meta.generation)setRemote(result.data.nodes);
    }),240);
    return ()=>{clearTimeout(timer);c.abort();};
  },[term,meta.truncated,meta.entity_id,meta.generation,projectId]);
  const matches=[...data.nodes,...remote.filter(n=>!lookup.has(n.id))].filter(n=>
    (filter==="all"||filter===n.type)&&[n.label,n.type,readable(n.type),n.path,n.fact?.framework ?? ""].some(v=>v.toLowerCase().includes(term)));
  function choose(id:string) {
    clear();
    if(result&&!overview.nodes.some(n=>n.id===id)){onExplore?.(id);return;}
    const card=model.cards.find(n=>n.id===(model.owners.get(id) ?? id));
    if(!card){onExplore?.(id);return;}
    if(model.owner(card.id)!==card.id)setExpanded(expandToSymbol(expanded,card,model.cards));
    select(card.id);setJump(card.id);
  }
  const marked=result?markedPath(result,analysis.path):new Set<string>();
  const connected=new Set([selectedId]);
  const direct=new Set(result?.direct);
  const indirect=new Set(result?.indirect);
  const edges=model.links.map<Edge<{items:GraphLink[]}>>(({source,target,items})=>{
    const incoming=selectedId===target,outgoing=selectedId===source;
    const traced=items.some(item=>item.relationship&&marked.has(item.relationship.relationship_id));
    const highlight=result?traced:incoming||outgoing;
    if(highlight){connected.add(source);connected.add(target);}
    const color=picked===items?"#fbbf24":result?traced?
      result.mode==="flow"?"#65dffa":direct.has(source)?"#fbbf24":"#c4b5fd":"#97afd4":
      incoming?"#5eead4":outgoing?"#c4b5fd":"#97afd4";
    return {id:source+"|"+target,source,target,type:"relationship",label:edgeLabel(items),data:{items},
      ariaLabel:edgeLabel(items),markerEnd:{type:MarkerType.ArrowClosed,width:18,height:18,color},
      style:{stroke:color,strokeWidth:highlight?2.8:1.8,opacity:selectedId && !highlight ? .15 : 1}};
  });
  const painted=nodes.map(n=>{
    const mark=!result || !connected.has(n.id)?undefined:n.id===selectedId?"Selected":
      result.mode==="flow"?"Flow":direct.has(n.id)?"Direct":indirect.has(n.id)?"Indirect":undefined;
    return {...n,data:{...n.data,mark,active:n.id===selectedId,muted:!!selectedId&&!connected.has(n.id)}};
  });
  const belongs=(id:string)=>model.owner(id)===selectedId;
  const incoming=model.raw.filter(l=>belongs(l.target)&&!belongs(l.source));
  const outgoing=model.raw.filter(l=>belongs(l.source)&&!belongs(l.target));
  const internal=model.raw.filter(l=>belongs(l.source)&&belongs(l.target));
  function evidence(link:GraphLink) {
    const e=link.relationship!, a=lookup.get(link.source)!, b=lookup.get(link.target)!;
    if(!a||!b)return null;
    return <section key={e.relationship_id} className="a-proof">
      <strong>{e.kind}</strong>
      <button onClick={()=>choose(a.id)}>{readable(a.type)} &middot; {a.label}</button>
      <button onClick={()=>choose(b.id)}><ArrowRight size={12}/> {readable(b.type)} &middot; {b.label}</button>
      <small>Rule &middot; {e.evidence}</small>
      <button onClick={()=>onOpen?.(e.source_path,e.line,e.line)}>Evidence &middot; {e.source_path} #{e.line}</button>
      <button onClick={()=>onOpen?.(b.path,b.start_line!,b.end_line!)}>Target &middot; {b.path} #{b.start_line}</button>
    </section>;
  }
  return <div className="g-body a-view" data-mode="architecture" onKeyDown={e=>{
    if(e.key==="Escape"&&(selected||picked.length||query)){e.preventDefault();clear();}
  }}>
    <div className="g-surface" ref={surface}>
      {!result&&level==="overview"?<SystemArchitectureDiagram projection={overviewProjection} onSelect={id=>{setModuleLayer(overviewProjection.groups.find(g=>g.id===id)?.role);setLevel("modules");setExpanded(new Set());select(null);}}/>:<ReactFlow nodes={painted} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        onNodesChange={onNodesChange} minZoom={.015} maxZoom={2.5} fitView fitViewOptions={fitOptions}
        nodesConnectable={false} nodesDraggable deleteKeyCode={null}
        onNodeClick={(_,node)=>{if(!result&&(level==="overview"||level==="modules")){if(level==="overview"){setModuleLayer(node.data.item.fact?.metadata.role);setLevel("modules");setExpanded(new Set());select(null);}else{setFocusedModule(node.id);setLevel("detailed");setModuleLayer(node.data.item.fact?.metadata.role);select(null);}return;}if(result&&node.id!==selectedId)choose(node.id);else{clear();select(node.id===selectedId?null:node.id);}}}
        onEdgeClick={(_,edge)=>{if(!result)clear();pick(edge.data!.items);}} onPaneClick={clear}>
        <Background gap={24} color="#30405a" size={1.2}/>
        <MiniMap<Card> pannable zoomable ariaLabel="Architecture minimap" style={{width:155,height:92}}
          nodeColor={node=>node.data.color} maskColor="rgba(4,8,20,.67)" maskStrokeColor="#899cff" maskStrokeWidth={2}/>
      </ReactFlow>}
      <div className="g-search a-search">
        <div className="a-levels" aria-label="Architecture detail level">
          {([["overview","System overview"],["modules","Module architecture"],["detailed","Detailed architecture"]] as const).map(([id,label])=><button key={id} aria-pressed={level===id} onClick={()=>{clear();setLevel(id);if(id!=="detailed")setFocusedModule(undefined);if(id==="overview")setModuleLayer(undefined);setExpanded(new Set());}}>{label}</button>)}
          {level!=="overview"&&<button onClick={()=>{setLevel("overview");setModuleLayer(undefined);setExpanded(new Set());select(null);}}>Overview</button>}
          {level==="modules"&&moduleLayer&&<span>{moduleLayer}</span>}
          {level==="detailed"&&focusedModule&&<button onClick={()=>{setLevel("modules");setFocusedModule(undefined);select(null);}}>‹ {moduleProjection.groups.find(g=>g.id===focusedModule)?.label ?? "Module"}</button>}
        </div>
        <div className="a-stats" aria-label="Architecture statistics"><span>{data.nodes.length} facts</span><span>{summary.modules.length} modules</span><span>{summary.links.length} relationships</span><button aria-expanded={showSummary} onClick={()=>setShowSummary(v=>!v)}>Project summary <span aria-hidden="true">{showSummary?"⌃":"⌄"}</span></button></div>
        {showSummary&&<section className="a-summary"><strong>How this project works</strong><p>{summary.text}</p><div>{summary.layers.map(k=><span key={k}>{k} · {summary.counts.get(k)}</span>)}</div></section>}
        <label><Search size={15}/><input aria-label="Search architecture" placeholder="Find entity, endpoint or path" maxLength={256}
          value={query} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&matches.length)choose(matches[0].id);}}/>
          {query&&<button aria-label="Clear search" onClick={()=>setQuery("")}><X size={14}/></button>}</label>
        <div className="g-filters">
          <select aria-label="Architecture category" disabled={!!result} value={result?"all":filter} onChange={e=>{clear();setFilter(e.target.value);}}>
            <option value="all">All categories</option>{kinds.map(k=><option key={k} value={k}>{readable(k)}</option>)}
          </select>
          <select aria-label="Architecture grouping" disabled={!!result||level!=="overview"} value={result||level==="detailed"?"symbols":level==="modules"?"file":grouping} onChange={e=>{clear();setExpanded(new Set());setGrouping(e.target.value as GroupingMode);}}>
            <option value="auto">Automatic grouping</option><option value="directory">Directories</option>
            <option value="file">Modules / files</option><option value="symbols">Individual cards</option>
          </select>
        </div>
        {meta.entity_id&&<button className="a-back" onClick={onResetOverview}>Project overview</button>}
        {!!expanded.size&&<div className="g-expanded-groups">{Array.from(expanded).map(id=>
          <button key={id} onClick={()=>toggle(id)}>Collapse {groupLabelForId(id,model.cards)}</button>)}
          <button onClick={()=>{clear();setExpanded(new Set());}}>Collapse all</button></div>}
        {term&&<div className="g-results">{!matches.length&&<p>No matching architecture facts</p>}
          {matches.slice(0,50).map(n=><button key={n.id} onClick={()=>choose(n.id)}>{n.label}<small>{readable(n.type)} &middot; {n.path}</small></button>)}</div>}
      </div>
      <Controls reset={()=>{clear();setNodes(initial);requestAnimationFrame(()=>void fitView(fitOptions));}}/>
    </div>
    {(chosen||picked.length>0)&&<aside key={chosen?.id ?? "edge"} className={"g-inspector a-inspector"+(analysis.mode?" a-analyzing":"")} aria-label="Architecture inspector">
      <header><strong>{chosen?"Entity inspector":"Relationship evidence"}</strong><button aria-label="Close inspector" onClick={clear}><X size={16}/></button></header>
      <small>{meta.freshness} &middot; Generation {meta.generation} &middot; {meta.coverage?.successfully_indexed_files}/{meta.coverage?.eligible_files} files indexed</small>
      {picked.map(evidence)}
      {chosen&&<>
        <h3>{chosen.label}</h3>
        {groupInfo&&<section className="a-proof"><strong>{groupInfo.role} layer · {groupInfo.count} unique entities</strong>
          <small>Verified source files · {groupInfo.files.length}</small>{groupInfo.files.slice(0,12).map(path=><code key={path}>{path}</code>)}
          <small>Contained entities · {groupInfo.members.length}</small>{groupInfo.members.slice(0,30).map(n=><button key={n.id} onClick={()=>choose(n.id)}>{readable(n.type)} · {n.label}</button>)}
          <small>Verified relationships · {groupInfo.internal.length} internal · {groupInfo.incoming.length} incoming · {groupInfo.outgoing.length} outgoing</small>
          {groupInfo.convention>0&&<small>{groupInfo.convention} convention-based classifications</small>}
          {groupInfo.partial&&<div className="a-warning">Coverage is partial or truncated. Counts include loaded evidence only.</div>}
          {[...groupInfo.incoming,...groupInfo.outgoing,...groupInfo.internal].slice(0,20).map(evidence)}
        </section>}
        {chosen.group?<section>
          <button className="g-primary" onClick={()=>toggle(chosen.id)}>Expand {chosen.group.kind}</button>
          {chosen.group.memberIds.map(id=><button key={id} onClick={()=>choose(id)}>{lookup.get(id)?.label}</button>)}
        </section>:<>
          <AnalysisPanel analysis={analysis} onOpen={onOpen}/>
          <button className="g-primary" onClick={()=>onExplore?.(chosen.id)}>Focus graph</button>
          {model.facts.get(chosen.id)?.map(node=>{
            const f=node.fact!;
            return <section key={node.id} className="a-proof">
              <strong style={{color:palette[family(node.type)]}}>{readable(node.type)} &middot; {f.framework ?? "Declaration"}</strong>
              <small>{f.classification_basis} &middot; {f.evidence}</small>
              {node.label!==chosen.label&&<div>{node.label}</div>}
              {Object.entries(f.metadata).map(([key,value])=>value&&<div key={key}>{key} &middot; {value}</div>)}
              {node.unresolved?.map(i=><div className="a-warning" key={i.kind}>Unresolved &middot; {i.reason}</div>)}
              <button onClick={()=>onOpen?.(node.path,f.start_line,f.end_line)}>Open source &middot; {node.path} #{f.start_line}{f.end_line!==f.start_line?"-"+f.end_line:""}</button>
            </section>;
          })}
        </>}
        {([["Incoming",incoming],["Outgoing",outgoing],["Internal",internal]] as const).map(([label,list])=>
          <section key={label}><strong>{label} &middot; {list.length}</strong>{list.map(evidence)}</section>)}
      </>}
    </aside>}
    <footer><div className="g-legend" aria-label="Architecture legend">{Object.entries(palette).map(([key,color])=>
      <span key={key}><i style={{background:color}}/>{key}</span>)}</div>
      <span>{result?"Analysis view / ":""}{model.nodes.length} {model.nodes.length===1?"card":"cards"} &middot; {data.nodes.length} of {meta.total_nodes} facts loaded &middot; {data.links.length} of {meta.total_links} relationships loaded</span>
    </footer>
  </div>;
}
