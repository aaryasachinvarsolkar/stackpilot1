"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Background, MarkerType, MiniMap, ReactFlow, ReactFlowProvider, useNodesState, useReactFlow, useViewport, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Maximize, Minus, Plus, RotateCcw, Search, X } from "lucide-react";
import type { FunctionImpact, ProjectGraphData, GraphNode, GraphLink } from "@/lib/api";
import { graphFocusTarget } from "@/lib/graph/focus";
import { HEIGHT, WIDTH, graphEntityName, layout, relation, visibleLinks, searchFiles, type GraphMode } from "@/lib/graph/layout";
import { buildStructuralGraph, expandToSymbol, groupLabelForId, type GroupingMode, type ViewLink, type ViewNode } from "@/lib/graph/structure";
import { ArchitectureView } from "./ArchitectureView";
import { GraphInspector } from "./GraphInspector";
import { fileCategory, groupCategory, symbolCategory, GraphLegend, GraphNodeCard, RelationshipEdge, type CardNode } from "./GraphElements";

const nodeTypes = {card: GraphNodeCard};
const edgeTypes = {relationship: RelationshipEdge};
const fitOptions = {padding:{top:"80px",bottom:"132px",x:"6%"}, maxZoom:1.2} as const;
const SYMBOL_WIDTH=286, SYMBOL_HEIGHT=150;
interface Props {
  projectId: string;
  mode: GraphMode;
  data: ProjectGraphData;
  onOpen?: (path: string, line?: number, endLine?: number) => void;
  onExplore?: (id:string, depth?:1|2) => void;
  onAnalyzeImpact?: (id:string) => void;
  impact?: FunctionImpact | null;
  impactBusy?: boolean;
  impactError?: string;
  onResetOverview?: () => void;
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

function GraphSearch({mode,query,setQuery,matches,choose,nodeKinds,kindFilter,setKindFilter,relationFilter,setRelationFilter,relationshipKinds,grouping,setGrouping,expandedGroups,collapseGroup,collapseAll,resetOverview}: {
  mode:GraphMode; query:string; setQuery:(value:string)=>void; matches:GraphNode[]; choose:(id:string)=>void;
  nodeKinds:string[]; kindFilter:string; setKindFilter:(value:string)=>void; relationFilter:string;
  setRelationFilter:(value:string)=>void; relationshipKinds:string[]; grouping:GroupingMode; setGrouping:(value:GroupingMode)=>void;
  expandedGroups:{id:string;label:string}[]; collapseGroup:(id:string)=>void; collapseAll:()=>void; resetOverview:()=>void;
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
      <select aria-label="Structural grouping" value={grouping} onChange={e=>setGrouping(e.target.value as GroupingMode)}>
        <option value="auto">Automatic grouping</option><option value="directory">Directories</option><option value="file">Files</option><option value="symbols">Individual symbols</option>
      </select>
    </div>}
    {functions && expandedGroups.length>0 && <div className="g-expanded-groups" aria-label="Expanded groups">
      {expandedGroups.map(group=><button key={group.id} title={`Collapse ${group.label}`} onClick={()=>collapseGroup(group.id)}>Collapse {group.label} ×</button>)}
      <button onClick={collapseAll}>Collapse all</button>
    </div>}
    {functions && <div className="g-expanded-groups"><button onClick={resetOverview}>Project overview</button></div>}
    {query.trim() && <div className="g-results">
      <p role="status">{matches.length === 0 ? "No matching symbols in view" : matches.length === 1 ? "1 matching symbol" : matches.length+" matching symbols"}</p>
      {matches.map(n=><button key={n.id} title={`${n.qualified_name ?? n.label} · ${n.path}`} onClick={()=>choose(n.id)}>
        {n.qualified_name ?? n.label}<small>{n.path}</small></button>)}
    </div>}
  </div>;
}

function GraphStatistics({data,count,mode,visibleCount,groupCount}:{data:ProjectGraphData;count:number;mode:GraphMode;visibleCount:number;groupCount:number}) {
  const {meta,nodes} = data;
  if (mode === "functions") return <span>{visibleCount} visible items · {groupCount} groups · {nodes.length} loaded symbols · {count} visible relationship groups{meta?.truncated ? " · loaded graph is truncated" : ""}</span>;
  const tally = (name:string,n:number,total=n) => (total>n ? n+" of "+total : n)+" "+name+(Math.max(n,total)===1 ? "" : "s");
  return <span>{tally("file",nodes.length,meta?.total_nodes)} · {tally("relationship",count,meta?.total_links)}</span>;
}

function RelationshipInspector({link,sourceNode,targetNode,underlyingNodes,onOpen,onExpand}: {
  link:ViewLink; sourceNode?:ViewNode; targetNode?:ViewNode; underlyingNodes:GraphNode[];
  onOpen?:(path:string,line?:number,endLine?:number)=>void; onExpand:(id:string)=>void;
}) {
  return <aside className="g-inspector" aria-label="Relationship inspector">
    <header><strong>Verified relationship</strong></header>
    <h3>{sourceNode?.qualified_name??sourceNode?.label??link.source} → {targetNode?.qualified_name??targetNode?.label??link.target}</h3>
    <p className="g-group-summary">{link.kinds?.join(" · ")??link.type} · {link.relationship_count} grouped relationship{link.relationship_count===1?"":"s"} · {link.site_count??0} source sites</p>
    {sourceNode?.group&&<button className="g-explore-action" onClick={()=>onExpand(sourceNode.id)}>Expand source group</button>}
    {targetNode?.group&&<button className="g-explore-action" onClick={()=>onExpand(targetNode.id)}>Expand target group</button>}
    <section><strong>Underlying indexed relationships · {link.underlying.length}</strong>
      {link.underlying.map((item,index)=>{
        const source=underlyingNodes.find(node=>node.id===item.source),target=underlyingNodes.find(node=>node.id===item.target);
        return <div className="g-inspector-link" key={`${item.source}-${item.target}-${index}`}>
          <span>{source?.qualified_name??source?.label??item.source} → {target?.qualified_name??target?.label??item.target}</span>
          <small>{item.kinds?.join(" · ")??item.type} · {source?.path??""}{source?.start_line?`:${source.start_line}`:""} → {target?.path??""}{target?.start_line?`:${target.start_line}`:""}</small>
          {item.sites?.map((site,i)=><button className="g-evidence" key={`${site.path}-${site.line}-${i}`} onClick={()=>onOpen?.(site.path,site.line,site.line)}>
            Evidence · {site.path}:{site.line}:{site.column} ({site.kind})
          </button>)}
          {item.sites_truncated&&<small className="g-muted-note">Additional evidence sites are omitted by the API limit.</small>}
        </div>;
      })}
    </section>
  </aside>;
}

function View({data,mode,onOpen,onExplore,onAnalyzeImpact,impact,impactBusy,impactError,onResetOverview}:Props) {
  const {fitView,setCenter,getNode} = useReactFlow<CardNode>();
  const surface = useRef<HTMLDivElement>(null);
  const lastFocused = useRef<string | null>(null);
  const [query,setQuery] = useState("");
  const [selected,setSelected] = useState<string|null>(data.meta?.symbol_id ?? null);
  const [selectedEdge,setSelectedEdge] = useState<ViewLink|null>(null);
  const [kindFilter,setKindFilter] = useState("all");
  const [relationFilter,setRelationFilter] = useState("all");
  const [grouping,setGrouping] = useState<GroupingMode>("auto");
  const [expanded,setExpanded] = useState<Set<string>>(()=>new Set());
  const functions=mode==="functions";
  const baseLinks = useMemo(()=>visibleLinks(data),[data]);
  const nodeKinds=useMemo(()=>Array.from(new Set(data.nodes.map(n=>n.kind).filter((x):x is string=>!!x))).sort(),[data]);
  const relationshipKinds=useMemo(()=>Array.from(new Set(baseLinks.flatMap(l=>l.kinds?.length?l.kinds:[l.type]))).sort(),[baseLinks]);
  const allowedNodes=useMemo(()=>functions&&kindFilter!=="all"?data.nodes.filter(n=>n.kind===kindFilter):data.nodes,[data,functions,kindFilter]);
  const allowedIds=useMemo(()=>new Set(allowedNodes.map(n=>n.id)),[allowedNodes]);
  const sourceLinks=useMemo(()=>baseLinks.filter(l=>allowedIds.has(l.source)&&allowedIds.has(l.target)
    &&(relationFilter==="all"||(l.kinds??[l.type]).includes(relationFilter))),[baseLinks,allowedIds,relationFilter]);
  const structure=useMemo(()=>functions?buildStructuralGraph(allowedNodes,sourceLinks,grouping,expanded,data.meta?.total_nodes??allowedNodes.length):{
    nodes:allowedNodes.map(item=>({...item,presentation:"symbol" as const})),
    links:sourceLinks.map(link=>({...link,relationship_count:1,underlying:[link]} as ViewLink)),
    groups:[],owner:new Map<string,string>(),effectiveMode:"symbols" as const,expansionLabels:[],
  },[functions,allowedNodes,sourceLinks,grouping,expanded,data.meta?.total_nodes]);
  const links=structure.links;
  const width=functions?SYMBOL_WIDTH:WIDTH, height=functions?SYMBOL_HEIGHT:HEIGHT;
  const toggleGroup=useCallback((id:string)=>{
    setExpanded(current=>{const next=new Set(Array.from(current));if(next.has(id))next.delete(id);else next.add(id);return next;});
    setSelected(null);setSelectedEdge(null);
  },[]);
  const initial = useMemo(()=>{
    const points=layout(structure.nodes.map(n=>n.id),links,4,width,height);
    return structure.nodes.map<CardNode>(item=>({
      id:item.id,type:"card",data:{item,group:item.presentation==="group"?item.group:undefined,
        toggleGroup:item.presentation==="group"?toggleGroup:undefined,
        category:item.presentation==="group"?groupCategory(item.group!.kind):functions?symbolCategory(item.kind):fileCategory(item.path)},
      width,height,position:points.get(item.id)!,ariaLabel:item.presentation==="group"?`${item.group!.label}, ${item.group!.memberIds.length} loaded symbols`:functions?`${item.qualified_name}, ${item.path}`:item.path,
    }));
  },[structure.nodes,links,width,height,functions,toggleGroup]);
  const [nodes,setNodes,onNodesChange] = useNodesState(initial);
  useEffect(()=>setNodes(current=>{
    const previous=new Map(current.map(node=>[node.id,node]));
    return initial.map(node=>{
      const existing=previous.get(node.id);
      return existing?{...node,position:existing.position,selected:existing.selected,dragging:false}:node;
    });
  }),[initial,setNodes]);
  useEffect(()=>{
    if(!selected){lastFocused.current=null;return;}
    const node=getNode(selected);
    const target=graphFocusTarget(selected,lastFocused.current,node?.position,width,height);
    if(!target)return;
    lastFocused.current=target.id;
    void setCenter(target.x,target.y,{zoom:1,duration:240});
  },[selected,nodes,getNode,setCenter,width,height]);
  const categories=useMemo(()=>Array.from(new Map(initial.map(n=>[n.data.category.label,n.data.category])).values()),[initial]);
  const matches=useMemo(()=>searchFiles(allowedNodes,query),[allowedNodes,query]);
  const chosen=structure.nodes.find(n=>n.id===selected);
  const chosenGroup=chosen?.presentation==="group"?chosen.group:undefined;
  const groupMembers=useMemo(()=>chosenGroup?data.nodes.filter(node=>chosenGroup.memberIds.includes(node.id)):[],[data.nodes,chosenGroup]);
  const selectedGroup=structure.groups.find(group=>group.id===selected);
  const related=useMemo(()=>{
    const ids=new Set<string>();if(selected)ids.add(selected);
    for(const l of links)if(l.target===selected||l.source===selected){ids.add(l.source);ids.add(l.target);}
    return ids;
  },[links,selected]);
  const painted=useMemo(()=>{
    if(!selected&&!query.trim())return nodes;
    const found=new Set(matches.map(n=>n.id));
    return nodes.map(n=>({...n,data:{...n.data,active:selected===n.id,match:!!query.trim()&&
      (found.has(n.id)||(n.data.group?.memberIds.some(id=>found.has(id))??false)),
      muted:query.trim()?!found.has(n.id)&&!(n.data.group?.memberIds.some(id=>found.has(id))??false):!related.has(n.id)}}));
  },[nodes,selected,related,matches,query]);
  const edges=useMemo(()=>links.map<Edge<{relationship:ViewLink}>>((l,i)=>{
    const incoming=selected===l.target,outgoing=selected===l.source,muted=!!selected&&!incoming&&!outgoing;
    const chosen=selectedEdge?.source===l.source&&selectedEdge?.target===l.target&&selectedEdge?.type===l.type;
    const color=chosen?"#fbbf24":incoming?"#5eead4":outgoing?"#c4b5fd":"#90a6d2";
    const label=(l.relationship_count>1||structure.nodes.some(n=>n.presentation==="group"))
      ?`${relation(l)} · ${l.relationship_count} rel · ${l.site_count??0} sites`:relation(l);
    return {id:`${l.source}-${l.target}-${l.type}-${i}`,source:l.source,target:l.target,type:"relationship",label,data:{relationship:l},
      markerEnd:{type:MarkerType.ArrowClosed,color,width:17,height:17},
      style:{stroke:color,strokeWidth:incoming||outgoing?2.6:1.7,opacity:muted?0.16:1}};
  }),[links,selected,selectedEdge,structure.nodes]);
  const fit=useCallback(()=>void fitView(fitOptions),[fitView]);
  useEffect(()=>{
    const element=surface.current;if(!element)return;
    const observer=new ResizeObserver(()=>{if(!selected)fit();});
    observer.observe(element);
    return()=>observer.disconnect();
  },[fit,selected]);
  function collapseGroup(id:string){setExpanded(current=>{const next=new Set(Array.from(current));next.delete(id);return next;});setSelected(null);setSelectedEdge(null);}
  function collapseAll(){setExpanded(new Set());setSelected(null);setSelectedEdge(null);}
  function resetOverview(){collapseAll();setGrouping("auto");onResetOverview?.();}
  function focus(id:string|null){
    if(id&&!structure.nodes.some(node=>node.id===id)){
      const match=data.nodes.find(node=>node.id===id);
      if(match&&functions)setExpanded(current=>expandToSymbol(current,match,data.nodes));
    }
    setSelected(id);setSelectedEdge(null);setQuery("");
  }
  const openGroup=(id:string)=>{toggleGroup(id);setSelected(null);};
  return <div className="g-body" data-mode={mode} onKeyDown={e=>{
    if(e.key==="Enter"||e.key===" "){const id=(e.target as HTMLElement).closest<HTMLElement>(".react-flow__node")?.dataset.id;if(id){e.preventDefault();focus(selected===id?null:id);}}
    if(e.key==="Escape"&&!e.defaultPrevented&&(selected||query)){e.preventDefault();focus(null);}
  }}>
    <div ref={surface} className="g-surface">
      <ReactFlow nodes={painted} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} fitView fitViewOptions={fitOptions}
        minZoom={0.015} maxZoom={2.5} onNodesChange={onNodesChange} nodesDraggable nodesConnectable={false}
        deleteKeyCode={null} elementsSelectable edgesFocusable nodesFocusable
        onNodeDragStop={(_,dragged)=>setNodes(current=>current.map(node=>node.id===dragged.id?{...node,position:dragged.position,dragging:false}:node))}
        onNodeClick={(_,node)=>focus(selected===node.id?null:node.id)}
        onEdgeClick={(_,edge)=>{setSelected(null);setSelectedEdge(edge.data?.relationship??null);setQuery("");}}
        onPaneClick={()=>focus(null)}>
        <Background gap={22} color="#2b3852" size={1.2}/>
        <MiniMap<CardNode> pannable zoomable position="bottom-right" ariaLabel="Dependency minimap" style={{width:160,height:100}}
          nodeColor={n=>n.id===selected?"#818cf8":n.data.category.color} nodeBorderRadius={6}
          maskColor="rgba(4,8,20,.69)" maskStrokeColor="#899cff" maskStrokeWidth={2}/>
      </ReactFlow>
      <GraphSearch mode={mode} query={query} setQuery={setQuery} matches={matches} choose={focus}
        nodeKinds={nodeKinds} kindFilter={kindFilter} setKindFilter={setKindFilter} relationFilter={relationFilter}
        setRelationFilter={setRelationFilter} relationshipKinds={relationshipKinds} grouping={grouping} setGrouping={setGrouping}
        expandedGroups={Array.from(expanded).map(id=>({id,label:groupLabelForId(id,data.nodes)}))}
        collapseGroup={collapseGroup} collapseAll={collapseAll} resetOverview={resetOverview}/>
      <GraphControls reset={()=>{setNodes(initial);requestAnimationFrame(fit);}}/>
      {data.meta?.truncated&&<div className="g-truncated" role="status">Showing {data.meta.returned_nodes??data.nodes.length} of {data.meta.total_nodes??data.nodes.length} {graphEntityName(mode)} and {data.meta.returned_links??data.links.length} of {data.meta.total_links??data.links.length} relationships. This is a partial graph.</div>}
    </div>
    {selectedEdge&&<RelationshipInspector link={selectedEdge} sourceNode={structure.nodes.find(node=>node.id===selectedEdge.source)}
      targetNode={structure.nodes.find(node=>node.id===selectedEdge.target)} underlyingNodes={data.nodes} onOpen={onOpen} onExpand={openGroup}/>
    }{chosen&&!selectedEdge&&<GraphInspector item={chosen} nodes={structure.nodes} links={links} select={focus}
      explore={(id,depth)=>onExplore?.(id,depth)} onOpen={onOpen} onAnalyze={onAnalyzeImpact}
      impact={impact} impactBusy={impactBusy} impactError={impactError} generation={data.meta?.generation}
      group={chosenGroup} groupMembers={groupMembers} onExpandGroup={openGroup} onSelectMember={member=>focus(member.id)}/>}
    <footer><GraphLegend categories={categories}/><GraphStatistics data={data} count={links.length} mode={mode}
      visibleCount={structure.nodes.length} groupCount={structure.groups.length}/></footer>
  </div>;
}

export default function GraphCanvas(props:Props) {
  return <ReactFlowProvider>{props.mode==="architecture"?<ArchitectureView {...props} controls={GraphControls}/>:<View {...props}/>}</ReactFlowProvider>;
}
