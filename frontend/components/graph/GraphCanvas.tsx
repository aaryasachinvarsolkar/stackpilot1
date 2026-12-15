"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Background, MarkerType, MiniMap, ReactFlow, ReactFlowProvider, useNodesState, useReactFlow, useViewport, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Maximize, Minus, Plus, RotateCcw, Search, X } from "lucide-react";
import type { FunctionImpact, ProjectGraphData, GraphNode, GraphLink } from "@/lib/api";
import { HEIGHT, WIDTH, graphEntityName, layout, relation, visibleLinks, searchFiles, type GraphMode } from "@/lib/graph/layout";
import { GraphInspector } from "./GraphInspector";
import { fileCategory, symbolCategory, GraphLegend, GraphNodeCard, RelationshipEdge, type CardNode } from "./GraphElements";

const nodeTypes = {card: GraphNodeCard};
const edgeTypes = {relationship: RelationshipEdge};
const fitOptions = {padding:{top:"80px",bottom:"132px",x:"6%"}, maxZoom:1.2} as const;
const SYMBOL_WIDTH=286, SYMBOL_HEIGHT=126;
interface Props {
  mode: GraphMode;
  data: ProjectGraphData;
  onOpen?: (path: string, line?: number, endLine?: number) => void;
  onExplore?: (id:string, depth?:1|2) => void;
  onAnalyzeImpact?: (id:string) => void;
  impact?: FunctionImpact | null;
  impactBusy?: boolean;
  impactError?: string;
}

function GraphControls({reset}: {reset:()=>void}) {
  const {zoomIn,zoomOut,fitView} = useReactFlow();
  const {zoom} = useViewport();
  return <div className="g-controls">
    <button title="Zoom out" aria-label="Zoom out" onClick={()=>void zoomOut()}><Minus size={16}/></button>
    <output>{Math.round(zoom*100)}%</output>
    <button title="Zoom in" aria-label="Zoom in" onClick={()=>void zoomIn()}><Plus size={16}/></button>
    <button title="Fit to view" aria-label="Fit to view" onClick={()=>void fitView(fitOptions)}><Maximize size={16}/></button>
    <button title="Reset layout" aria-label="Reset layout" onClick={reset}><RotateCcw size={16}/></button>
  </div>;
}

function GraphSearch({mode,query,setQuery,matches,choose,nodeKinds,kindFilter,setKindFilter,relationFilter,setRelationFilter,relationshipKinds}: {
  mode:GraphMode; query:string; setQuery:(value:string)=>void; matches:GraphNode[]; choose:(id:string)=>void;
  nodeKinds:string[]; kindFilter:string; setKindFilter:(value:string)=>void; relationFilter:string;
  setRelationFilter:(value:string)=>void; relationshipKinds:string[];
}) {
  const functions=mode==="functions";
  return <div className="g-search g-search-wide">
    <label><Search size={16}/><input placeholder={functions?"Find a function or file path":"Find a file or path"}
      aria-label={functions?"Search functions or file paths":"Search visible files"} value={query}
      onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{
        if(e.key==="Enter" && matches.length) choose(matches[0].id);
        if(e.key==="Escape"){e.preventDefault();setQuery("");}
      }}/>
      {query && <button aria-label="Clear search" onClick={()=>setQuery("")}><X size={14}/></button>}
    </label>
    {functions && <div className="g-filters">
      <select aria-label="Filter by symbol type" value={kindFilter} onChange={e=>setKindFilter(e.target.value)}>
        <option value="all">All symbol types</option>{nodeKinds.map(kind=><option key={kind} value={kind}>{kind}</option>)}
      </select>
      <select aria-label="Filter by relationship type" value={relationFilter} onChange={e=>setRelationFilter(e.target.value)}>
        <option value="all">All relationships</option>{relationshipKinds.map(kind=><option key={kind} value={kind}>{kind}</option>)}
      </select>
    </div>}
    {query.trim() && <div className="g-results">
      <p role="status">{matches.length === 0 ? "No matching symbols in view" : matches.length === 1 ? "1 matching symbol" : matches.length+" matching symbols"}</p>
      {matches.map(n=><button key={n.id} title={`${n.qualified_name ?? n.label} · ${n.path}`} onClick={()=>choose(n.id)}>
        {n.qualified_name ?? n.label}<small>{n.path}</small></button>)}
    </div>}
  </div>;
}

function GraphStatistics({data,count,mode}:{data:ProjectGraphData;count:number;mode:GraphMode}) {
  const {meta,nodes} = data;
  const tally = (name:string,n:number,total=n) => (total>n ? n+" of "+total : n)+" "+name+(Math.max(n,total)===1 ? "" : "s");
  return <span>{tally(mode==="functions"?"symbol":"file",nodes.length,meta?.total_nodes)} · {tally("relationship",count,meta?.total_links)}</span>;
}

function View({data,mode,onOpen,onExplore,onAnalyzeImpact,impact,impactBusy,impactError}:Props) {
  const {fitView,setCenter,getNode} = useReactFlow<CardNode>();
  const surface = useRef<HTMLDivElement>(null);
  const [query,setQuery] = useState("");
  const [selected,setSelected] = useState<string|null>(data.meta?.symbol_id ?? null);
  const [kindFilter,setKindFilter] = useState("all");
  const [relationFilter,setRelationFilter] = useState("all");
  const functions=mode==="functions";
  const baseLinks = useMemo(()=>visibleLinks(data),[data]);
  const nodeKinds=useMemo(()=>Array.from(new Set(data.nodes.map(n=>n.kind).filter((x):x is string=>!!x))).sort(),[data]);
  const relationshipKinds=useMemo(()=>Array.from(new Set(baseLinks.flatMap(l=>l.kinds?.length?l.kinds:[l.type]))).sort(),[baseLinks]);
  const allowedNodes=useMemo(()=>functions&&kindFilter!=="all"?data.nodes.filter(n=>n.kind===kindFilter):data.nodes,[data,functions,kindFilter]);
  const allowedIds=useMemo(()=>new Set(allowedNodes.map(n=>n.id)),[allowedNodes]);
  const links=useMemo(()=>baseLinks.filter(l=>allowedIds.has(l.source)&&allowedIds.has(l.target)
    &&(relationFilter==="all"||(l.kinds??[l.type]).includes(relationFilter))),[baseLinks,allowedIds,relationFilter]);
  const width=functions?SYMBOL_WIDTH:WIDTH, height=functions?SYMBOL_HEIGHT:HEIGHT;
  const initial = useMemo(()=>{
    const points = layout(allowedNodes.map(n=>n.id),links,4,width,height);
    return allowedNodes.map<CardNode>(item=>({
      id:item.id, type:"card", data:{item,category:functions?symbolCategory(item.kind):fileCategory(item.path)},
      width,height,position:points.get(item.id)!,ariaLabel:functions?`${item.qualified_name}, ${item.path}`:item.path,
    }));
  },[allowedNodes,links,width,height,functions]);
  const [nodes,setNodes,onNodesChange] = useNodesState(initial);
  useEffect(()=>setNodes(initial),[initial,setNodes]);
  const categories = useMemo(()=>Array.from(new Map(initial.map(n=>[n.data.category.label,n.data.category])).values()),[initial]);
  const matches = useMemo(()=>searchFiles(allowedNodes,query),[allowedNodes,query]);
  const chosen = data.nodes.find(n=>n.id===selected);
  const related = useMemo(()=>{
    const ids = new Set<string>(); if(selected) ids.add(selected);
    for(const l of links) if(l.target===selected || l.source===selected){ids.add(l.source);ids.add(l.target);}
    return ids;
  },[links,selected]);
  const painted = useMemo(()=>{
    if(!selected && !query.trim()) return nodes;
    const found = new Set(matches.map(n=>n.id));
    return nodes.map(n=>({...n,data:{...n.data, active:selected===n.id,
      match:!!query.trim() && found.has(n.id), muted:query.trim() ? !found.has(n.id) : !related.has(n.id)}}));
  },[nodes,selected,related,matches,query]);
  const edges = useMemo(()=>links.map<Edge>((l,i)=>{
    const incoming = selected===l.target, outgoing = selected===l.source;
    const muted = !!selected && !incoming && !outgoing;
    const color = incoming ? "#5eead4" : outgoing ? "#c4b5fd" : "#90a6d2";
    return {id:`${l.source}-${l.target}-${l.type}-${i}`,source:l.source,target:l.target,type:"relationship",label:relation(l),
      markerEnd:{type:MarkerType.ArrowClosed,color,width:17,height:17},
      style:{stroke:color,strokeWidth:incoming||outgoing ? 2.6:1.7,opacity:muted ? 0.16:1}};
  }),[links,selected]);
  const fit = useCallback(()=>void fitView(fitOptions),[fitView]);
  useEffect(()=>{
    const element=surface.current; if(!element) return;
    const observer = new ResizeObserver(fit); observer.observe(element); return ()=>observer.disconnect();
  },[fit]);
  function focus(id:string|null) {
    setSelected(id); setQuery("");
    if(id) { const n=getNode(id); if(n) requestAnimationFrame(()=>void setCenter(n.position.x+width/2,n.position.y+height/2,{zoom:1,duration:240})); }
  }
  return <div className="g-body" data-mode={mode} onKeyDown={e=>{
    if (e.key === "Enter" || e.key === " ") {
      const id = (e.target as HTMLElement).closest<HTMLElement>(".react-flow__node")?.dataset.id;
      if (id) {e.preventDefault();setSelected(selected===id?null:id);setQuery("");}
    }
    if(e.key==="Escape" && !e.defaultPrevented && (selected||query)){e.preventDefault();focus(null);}
  }}>
    <div ref={surface} className="g-surface">
      <ReactFlow nodes={painted} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        fitView fitViewOptions={fitOptions} minZoom={0.015} maxZoom={2.5}
        onNodesChange={onNodesChange} nodesDraggable nodesConnectable={false} deleteKeyCode={null}
        elementsSelectable={false} edgesFocusable={false} nodesFocusable
        onNodeDragStop={(_,dragged)=>setNodes(current=>current.map(node=>node.id===dragged.id
          ? {...node,position:dragged.position,dragging:false} : node))}
        onNodeClick={(_,node)=>{setSelected(selected===node.id?null:node.id);setQuery("");}}
        onPaneClick={()=>focus(null)}>
        <Background gap={22} color="#2b3852" size={1.2}/>
        <MiniMap<CardNode> pannable zoomable position="bottom-right" ariaLabel="Dependency minimap"
          style={{width:160,height:100}}
          nodeColor={n=>n.id===selected?"#818cf8":n.data.category.color}
          nodeBorderRadius={6} maskColor="rgba(4,8,20,.69)" maskStrokeColor="#899cff" maskStrokeWidth={2}/>
      </ReactFlow>
      <GraphSearch mode={mode} query={query} setQuery={setQuery} matches={matches} choose={focus}
        nodeKinds={nodeKinds} kindFilter={kindFilter} setKindFilter={setKindFilter}
        relationFilter={relationFilter} setRelationFilter={setRelationFilter} relationshipKinds={relationshipKinds}/>
      <GraphControls reset={()=>{setNodes(initial);requestAnimationFrame(fit);}}/>
      {data.meta?.truncated && <div className="g-truncated" role="status">Showing {data.meta.returned_nodes ?? data.nodes.length} of {data.meta.total_nodes ?? data.nodes.length} {graphEntityName(mode)} and {data.meta.returned_links ?? data.links.length} of {data.meta.total_links ?? data.links.length} relationships. This is a partial graph.</div>}
    </div>
    {chosen && <GraphInspector item={chosen} nodes={data.nodes} links={links} select={focus}
      explore={(id,depth)=>onExplore?.(id,depth)} onOpen={onOpen} onAnalyze={onAnalyzeImpact}
      impact={impact} impactBusy={impactBusy} impactError={impactError} generation={data.meta?.generation}/>}
    <footer><GraphLegend categories={categories}/><GraphStatistics data={data} count={links.length} mode={mode}/></footer>
  </div>;
}

export default function GraphCanvas(props:Props) {
  return <ReactFlowProvider><View {...props}/></ReactFlowProvider>;
}
