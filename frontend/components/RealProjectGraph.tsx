"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import { Boxes, Expand, FileStack, Loader2, RefreshCw, Shrink } from "lucide-react";
import { analyzeFunctionImpact, fetchIndexStatus, getArchitectureGraph, getProjectGraph, getSymbolNeighborhood, reindexGraph,
  type FunctionImpact, type ProjectGraphData } from "@/lib/api";
import type { GraphMode } from "@/lib/graph/layout";
import "./graph/graph.css";

const GraphCanvas = dynamic(() => import("./graph/GraphCanvas"), { ssr: false,
  loading: () => <div className="g-message">Loading canvas…</div> });

interface Props {
  projectId: string;
  fileCount?: number;
  onRefresh?: () => void;
  onSelectFile?: (path: string, line?:number, endLine?:number) => void;
}

export function RealProjectGraph(props: Props) {
  return <FileGraph key={props.projectId} {...props} />;
}

function GraphToolbar({busy,expanded,mode,setMode,expand,refresh}: {
  busy: boolean; expanded: boolean; mode:GraphMode; setMode:(mode:GraphMode)=>void;
  expand: () => void; refresh: (index: boolean) => void;
}) {
  return <header className="g-toolbar">
    <FileStack size={18} className="text-indigo-400" />
    <strong>Dependency Graph</strong>
    <nav className="g-mode-selector" aria-label="Graph mode">
      <button aria-pressed={mode==="files"} className={mode==="files"?"selected":""} onClick={()=>setMode("files")}>Files</button>
      <button aria-pressed={mode==="functions"} className={mode==="functions"?"selected":""} onClick={()=>setMode("functions")}>Functions</button>
      <button aria-pressed={mode==="architecture"} className={mode==="architecture"?"selected":""} onClick={()=>setMode("architecture")}>Architecture</button>
    </nav>
    <div className="flex-1" />
    <button title="Refresh graph" aria-label="Refresh graph" disabled={busy} onClick={() => refresh(false)}><RefreshCw size={15} /></button>
    <button className="g-primary" disabled={busy} onClick={() => refresh(true)}><Boxes size={15}/> Reindex project</button>
    <button aria-label={expanded ? "Exit expanded view" : "Expand graph"} title={expanded ? "Exit expanded view" : "Expand graph"} onClick={expand}>
      {expanded ? <Shrink size={16}/> : <Expand size={16}/>}
    </button>
  </header>;
}

function GraphStatus({meta}: {meta: NonNullable<ProjectGraphData["meta"]>}) {
  const inventoryOnly=meta.inventory_only;
  const partial=meta.freshness==="partial";
  const diagnosticCount=meta.file_diagnostics?.length??0;
  return <div className="g-status" role="status">
    <span style={{color:inventoryOnly||partial?"#fbbf24":"#5eead4"}}>● {meta.freshness.replace(/_/g," ")}</span>
    <span>{inventoryOnly?"Inventory only":partial?"Verified partial coverage":meta.total_links===0?"Indexed without connections":"Indexed relationships"}</span>
    <span>Generation {meta.generation}</span>
    {!inventoryOnly&&<span>{meta.unresolved_count} unresolved</span>}
    {partial&&meta.coverage&&<span>{meta.coverage.successfully_indexed_files} indexed · {meta.coverage.failed_files} failed</span>}
    {(meta.truncated||meta.inventory_truncated)&&<strong className="text-amber-300">partial view · graph is bounded</strong>}
    {inventoryOnly&&<span>{meta.freshness==="failed"?"Indexing failed. Check the workspace diagnostics.":"Reindex to publish current relationships."}</span>}
    {partial&&<span>Relationships shown are verified only for successfully indexed files.</span>}
    {partial&&diagnosticCount>0&&<span>{diagnosticCount} file diagnostic(s) available in Index Status.</span>}
    {meta.level==="architecture"&&meta.scoped_links===0&&<span>No verified connections in this architecture view.</span>}
    {!inventoryOnly&&meta.level==="symbol"&&meta.total_links===0&&<span>No resolved symbol relationships in this graph.</span>}
  </div>;
}

function FileGraph({projectId,onSelectFile,fileCount,onRefresh}: Props) {
  const [data,setData]=useState<ProjectGraphData>();
  const [busy,setBusy]=useState("Loading graph…");
  const [error,setError]=useState("");
  const [expanded,setExpanded]=useState(false);
  const [mode,setMode]=useState<GraphMode>("files");
  const [localTarget,setLocalTarget]=useState<{id:string;depth:1|2}|null>(null);
  const [indexStatus,setIndexStatus]=useState<{freshness:string;generation:number;errors:string[]}>();
  const [impact,setImpact]=useState<FunctionImpact|null>(null);
  const [impactBusy,setImpactBusy]=useState(false);
  const [impactError,setImpactError]=useState("");
  const pending=useRef<AbortController>();
  const impactRequest=useRef<AbortController>();

  const loadGraph=useCallback(async(nextMode:GraphMode,center?:string,depth:1|2=1)=>{
    pending.current?.abort();
    const controller=new AbortController(); pending.current=controller;
    setData(undefined); setError(""); setBusy(center?"Exploring local relationships…":"Loading graph…");
    try {
      const result=nextMode==="architecture"?await getArchitectureGraph(projectId,controller.signal,center):nextMode==="files"?await getProjectGraph(projectId,controller.signal,"file"):
        center?await getSymbolNeighborhood(projectId,center,depth,controller.signal):await getProjectGraph(projectId,controller.signal,"symbol");
      if(controller.signal.aborted) return;
      if(!result.ok||!result.data?.meta||!Array.isArray(result.data.nodes)||!Array.isArray(result.data.links)) {
        setError(result.message||"A fresh index is required to display symbol relationships.");
        const status=await fetchIndexStatus(projectId,controller.signal);
        if(!controller.signal.aborted&&status.data) setIndexStatus({freshness:status.data.freshness,generation:status.data.generation??0,errors:status.data.errors??[]});
      } else {
        setData(result.data); setIndexStatus({freshness:result.data.meta.freshness,generation:result.data.meta.generation,errors:[]});
        setImpact(null); setImpactError(""); onRefresh?.();
      }
    } catch { if(!controller.signal.aborted)setError("Could not load the dependency graph."); }
    finally { if(!controller.signal.aborted)setBusy(""); }
  },[projectId,onRefresh]);

  const refresh=useCallback(async(index:boolean)=>{
    pending.current?.abort();
    const controller=new AbortController(); pending.current=controller;
    setData(undefined);setError("");setBusy(index?"Indexing project…":"Loading graph…");setImpact(null);
    try {
      if(index) {
        const result=await reindexGraph(projectId,controller.signal);
        if(controller.signal.aborted)return;
        onRefresh?.();
        if(!result.ok||!result.data?.meta){setError(result.message||"The project index could not be refreshed.");return;}
        let nextData:ProjectGraphData|undefined=result.data;
        if(mode!=="files") {
          const symbols=mode==="architecture"?await getArchitectureGraph(projectId,controller.signal,localTarget?.id):await getProjectGraph(projectId,controller.signal,"symbol");
          if(!symbols.ok||!symbols.data?.meta) {
            const current=await fetchIndexStatus(projectId,controller.signal);
            if(current.data)setIndexStatus({freshness:current.data.freshness,generation:current.data.generation??0,errors:current.data.errors??[]});
            setError(symbols.message||"The index is not fresh enough to publish function relationships.");
            return;
          }
          nextData=symbols.data;
        }
        if(!nextData){setError("The index completed, but the function graph could not be loaded.");return;}
        setData(nextData);
      } else {
        const result=mode==="architecture"?await getArchitectureGraph(projectId,controller.signal,localTarget?.id):mode==="files"?await getProjectGraph(projectId,controller.signal,"file"):await getProjectGraph(projectId,controller.signal,"symbol");
        if(controller.signal.aborted)return;
        if(!result.ok||!result.data?.meta)setError(result.message||"Could not load the dependency graph.");
        else setData(result.data);
      }
      if(!controller.signal.aborted) {
        const current=await fetchIndexStatus(projectId,controller.signal);
        if(current.data)setIndexStatus({freshness:current.data.freshness,generation:current.data.generation??0,errors:current.data.errors??[]});
      }
    } catch {if(!controller.signal.aborted)setError("Could not load the dependency graph.");}
    finally {if(!controller.signal.aborted)setBusy("");}
  },[projectId,mode,localTarget,onRefresh]);

  useEffect(()=>{void loadGraph(mode,localTarget?.id,localTarget?.depth??1);
    return()=>pending.current?.abort();},[loadGraph,mode,localTarget]);
  useEffect(()=>{
    let disposed=false;
    const poll=async()=>{
      const controller=new AbortController();
      const result=await fetchIndexStatus(projectId,controller.signal);
      if(disposed||!result.data)return;
      const next={freshness:result.data.freshness,generation:result.data.generation??0,errors:result.data.errors??[]};
      setIndexStatus(next);
      if(["fresh","partial"].includes(next.freshness)&&(!data||next.generation>(data.meta?.generation??0)))void loadGraph(mode,localTarget?.id);
      else if(!["fresh","partial"].includes(next.freshness)&&["fresh","partial"].includes(data?.meta?.freshness||""))void loadGraph(mode,localTarget?.id);
    };
    const timer=window.setInterval(()=>void poll(),5000);
    return()=>{disposed=true;window.clearInterval(timer);};
  },[projectId,mode,data,localTarget,loadGraph]);
  useEffect(()=>()=>impactRequest.current?.abort(),[projectId]);

  const explore=useCallback((id:string,depth:1|2=1)=>{setLocalTarget({id,depth});},[]);
  const analyze=useCallback(async(symbolId:string)=>{
    const generation=data?.meta?.generation;
    if(!generation)return;
    impactRequest.current?.abort();const controller=new AbortController();impactRequest.current=controller;
    setImpactBusy(true);setImpactError("");setImpact(null);
    const result=await analyzeFunctionImpact(projectId,symbolId,generation,controller.signal);
    if(controller.signal.aborted)return;
    if(result.ok&&result.data)setImpact(result.data);else setImpactError(result.message||"Static impact could not be loaded. The index may have changed.");
    setImpactBusy(false);
  },[projectId,data]);

  return <section className={"sp-graph "+(expanded?"g-expanded":"")} aria-label="Dependency graph"
    onKeyDown={event=>{if(event.key==="Escape"&&!event.defaultPrevented)setExpanded(false);}}>
    <GraphToolbar busy={!!busy} expanded={expanded} mode={mode} setMode={m=>{if(m===mode)return;setData(undefined);setBusy('Loading graph...');setImpact(null);setLocalTarget(null);setMode(m);}}
      expand={()=>setExpanded(!expanded)} refresh={refresh}/>
    {data?.meta&&<GraphStatus meta={data.meta}/>}
    {busy?<div role="status" className="g-message"><Loader2 className="animate-spin"/>{busy}</div>
      :!data&&mode!=="files"&&indexStatus?<div className="g-index-error" role="alert">
        <strong>{mode==="architecture"?"Architecture":"Function"} graph unavailable · {indexStatus.freshness.replace(/_/g," ")}</strong>
        <span>{indexStatus.errors?.[0]||error||"A fresh project index is required before symbol relationships can be shown."}</span>
        {indexStatus.freshness==="missing"?<span>Restore or reconnect the project source before indexing.</span>:
          <button className="g-primary" onClick={()=>void refresh(true)}>Retry Indexing</button>}
      </div>
      :error&&!data?<div role="alert" className="g-message"><strong>Graph unavailable</strong>{error}
        {mode==="files"&&<button onClick={()=>void refresh(false)}>Try again</button>}</div>
      :data?.nodes.length?<>
        {mode==="functions"&&data.meta?.truncated&&<div className="g-status g-truncated-banner">This bounded function graph is partial. Use local exploration to inspect connections around a symbol.</div>}
        <GraphCanvas projectId={projectId} key={`${mode}-${data.meta?.generation}-${data.meta?.entity_id??data.meta?.symbol_id??"all"}`} mode={mode} data={data}
          onOpen={onSelectFile} onExplore={explore} onAnalyzeImpact={mode==="functions"?analyze:undefined}
          onResetOverview={()=>setLocalTarget(null)}
          impact={impact} impactBusy={impactBusy} impactError={impactError}/>
      </>:<div className="g-message"><FileStack/><strong>{mode==="architecture"?"No supported architecture facts in this index":mode==="functions"?"No indexed functions are available":fileCount===0?"The workspace is empty":"No supported source files"}</strong>
        {mode==="architecture"?"Only verified declarations and supported framework patterns are included.":mode==="functions"?"Index supported files to build the function graph.":"Add supported Python, JavaScript, TypeScript or Go files and reindex."}</div>}
  </section>;
}
