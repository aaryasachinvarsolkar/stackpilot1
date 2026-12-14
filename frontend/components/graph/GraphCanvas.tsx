"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Background, MarkerType, MiniMap, ReactFlow, ReactFlowProvider, useNodesState, useReactFlow, useViewport, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Maximize, Minus, Plus, RotateCcw, Search, X } from "lucide-react";
import type { ProjectGraphData, GraphNode } from "@/lib/api";
import { HEIGHT, WIDTH, layout, relation, visibleLinks, searchFiles, type GraphMode } from "@/lib/graph/layout";
import { GraphInspector } from "./GraphInspector";
import { fileCategory, GraphLegend, GraphNodeCard, RelationshipEdge, type CardNode } from "./GraphElements";

const nodeTypes = {card: GraphNodeCard};
const edgeTypes = {relationship: RelationshipEdge};
const fitOptions = {padding:{top:"66px",bottom:"125px",x:"6%"}, maxZoom:1.2} as const;
interface Props {
  mode: GraphMode;
  data: ProjectGraphData;
  onOpen?: (path: string) => void;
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

function GraphSearch({query,setQuery,matches,choose}:{
  query:string; setQuery:(value:string)=>void; matches:GraphNode[]; choose:(id:string)=>void;
}) {
  return <div className="g-search">
    <label><Search size={16}/><input placeholder="Find a file or path" aria-label="Search visible files" value={query}
      onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{
        if(e.key==="Enter" && matches.length) choose(matches[0].id);
        if(e.key==="Escape"){e.preventDefault();setQuery("");}
      }}/>
      {query && <button aria-label="Clear search" onClick={()=>setQuery("")}><X size={14}/></button>}
    </label>
    {query.trim() && <div className="g-results">
      <p role="status">{matches.length === 0 ? "No matching files in view" :
        matches.length === 1 ? "1 matching file" : matches.length+" matching files"}</p>
      {matches.map(n=><button key={n.id} title={n.path} onClick={()=>choose(n.id)}>{n.path}</button>)}
    </div>}
  </div>;
}

function GraphStatistics({data,count}:{data:ProjectGraphData;count:number}) {
  const {meta,nodes} = data;
  const tally = (name:string,n:number,total=n) =>
    (total>n ? n+" of "+total : n)+" "+name+(Math.max(n,total)===1 ? "" : "s");
  return <span>{tally("file",nodes.length,meta?.total_nodes)} · {tally("relationship",count,meta?.total_links)}</span>;
}

function View({data,mode,onOpen}:Props) {
  const {fitView,setCenter,getNode} = useReactFlow<CardNode>();
  const surface = useRef<HTMLDivElement>(null);
  const [query,setQuery] = useState("");
  const [selected,setSelected] = useState<string|null>(null);
  const links = useMemo(()=>visibleLinks(data),[data]);
  const initial = useMemo(()=>{
    const points = layout(data.nodes.map(n=>n.id),links);
    return data.nodes.map<CardNode>(item=>({
      id:item.id, type:"card", data:{item,category:fileCategory(item.path)},
      width:WIDTH,height:HEIGHT,position:points.get(item.id)!,ariaLabel:item.path,
    }));
  },[data,links]);
  const [nodes,setNodes,onNodesChange] = useNodesState(initial);
  const categories = useMemo(()=>Array.from(new Set(initial.map(n=>n.data.category))),[initial]);
  const matches = useMemo(()=>searchFiles(data.nodes,query),[data,query]);
  const chosen = data.nodes.find(n=>n.id===selected);
  const related = useMemo(()=>{
    const ids = new Set([selected]);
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
    return {id:"rel-"+i,source:l.source,target:l.target,type:"relationship",label:muted ? undefined:relation(l),
      markerEnd:{type:MarkerType.ArrowClosed,color,width:17,height:17},
      style:{stroke:color,strokeWidth:incoming||outgoing ? 2.6:1.7,opacity:muted ? 0.16:1}};
  }),[links,selected]);

  const fit = useCallback(()=>void fitView(fitOptions),[fitView]);
  useEffect(()=>{
    const observer = new ResizeObserver(fit);
    observer.observe(surface.current!);
    return ()=>observer.disconnect();
  },[fit]);
  function focus(id:string|null) {
    setSelected(id);
    setQuery("");
    if(id) {
      const n=getNode(id);
      if(n) requestAnimationFrame(()=>void setCenter(n.position.x+WIDTH/2,n.position.y+HEIGHT/2,{zoom:1,duration:240}));
    }
  }
  return <div className="g-body" data-mode={mode} onKeyDown={e=>{
    if (e.key==="Enter" || e.key===" ") {
      const id = (e.target as HTMLElement).closest<HTMLElement>(".react-flow__node")?.dataset.id;
      if (id) {
        e.preventDefault();
        setSelected(selected===id ? null:id);
        setQuery("");
      }
    }
    if(e.key==="Escape" && !e.defaultPrevented && (selected||query)) {e.preventDefault();focus(null);}
  }}>
    <div ref={surface} className="g-surface">
      <ReactFlow nodes={painted} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        fitView fitViewOptions={fitOptions} minZoom={0.015} maxZoom={2.5}
        onNodesChange={onNodesChange} nodesConnectable={false} deleteKeyCode={null}
        elementsSelectable={false} edgesFocusable={false} nodesFocusable
        onNodeClick={(_,node)=>{setSelected(selected===node.id ? null:node.id);setQuery("");}}
        onPaneClick={()=>focus(null)}>
        <Background gap={22} color="#2b3852" size={1.2}/>
        <MiniMap<CardNode> pannable zoomable position="bottom-right" ariaLabel="Dependency minimap"
          style={{width:150,height:94}}
          nodeColor={n=>n.id===selected ? "#818cf8":n.data.category.color}
          nodeBorderRadius={6} maskColor="rgba(4,8,20,.69)" maskStrokeColor="#899cff" maskStrokeWidth={2}/>
      </ReactFlow>
      <GraphSearch query={query} setQuery={setQuery} matches={matches} choose={focus}/>
      <GraphControls reset={()=>{setNodes(initial);requestAnimationFrame(fit);}}/>
    </div>
    {chosen && <GraphInspector item={chosen} links={links} select={focus} onOpen={onOpen}/>}
    <footer><GraphLegend categories={categories}/><GraphStatistics data={data} count={links.length}/></footer>
  </div>;
}

export default function GraphCanvas(props:Props) {
  return <ReactFlowProvider><View {...props}/></ReactFlowProvider>;
}
