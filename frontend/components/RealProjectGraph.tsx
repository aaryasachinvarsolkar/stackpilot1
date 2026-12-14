"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import { Boxes, Expand, FileStack, Loader2, RefreshCw, Shrink } from "lucide-react";
import { getProjectGraph, reindexGraph, type ProjectGraphData } from "@/lib/api";
import type { GraphMode } from "@/lib/graph/layout";
import "./graph/graph.css";

const GraphCanvas = dynamic(() => import("./graph/GraphCanvas"), { ssr: false,
  loading: () => <div className="g-message">Loading canvas…</div> });

interface Props {
  projectId: string;
  onSelectFile?: (path: string) => void;
}

export function RealProjectGraph(props: Props) {
  return <FileGraph key={props.projectId} {...props} />;
}

function GraphToolbar({ busy, expanded, expand, refresh }: {
  busy: boolean; expanded: boolean; expand: () => void; refresh: (index: boolean) => void;
}) {
  return <header className="g-toolbar">
    <FileStack size={18} className="text-indigo-400" />
    <strong>File dependencies</strong>
    <div className="flex-1" />
    <button title="Refresh graph" aria-label="Refresh graph" disabled={busy} onClick={() => refresh(false)}><RefreshCw size={15} /></button>
    <button className="g-primary" disabled={busy} onClick={() => refresh(true)}><Boxes size={15}/> Reindex project</button>
    <button aria-label={expanded ? "Exit expanded view" : "Expand graph"} title={expanded ? "Exit expanded view" : "Expand graph"} onClick={expand}>
      {expanded ? <Shrink size={16}/> : <Expand size={16}/>}
    </button>
  </header>;
}

function GraphStatus({ meta }: { meta: NonNullable<ProjectGraphData["meta"]> }) {
  const inventory_only = meta.inventory_only || meta.freshness !== "fresh";
  return <div className="g-status" role="status">
    <span style={{color:inventory_only ? "#fbbf24" : "#5eead4"}}>● {meta.freshness.replace(/_/g," ")}</span>
    <span>{inventory_only ? "Inventory only" : "Static dependencies"}</span>
    <span>Generation {meta.generation}</span>
    {!inventory_only && <span>{meta.unresolved_count} unresolved</span>}
    {(meta.truncated || meta.inventory_truncated) && <strong className="text-amber-300">partial view · search covers visible files</strong>}
    {inventory_only && <span>Reindex to see current relationships.</span>}
  </div>;
}

function FileGraph({projectId,onSelectFile}: Props) {
  const [data,setData] = useState<ProjectGraphData>();
  const [busy,setBusy] = useState("Loading graph…");
  const [error,setError] = useState("");
  const [expanded,setExpanded] = useState(false);
  const pending = useRef<AbortController>();
  const refresh = useCallback(async (index: boolean) => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setData(undefined);
    setError("");
    setBusy(index ? "Indexing project…" : "Loading graph…");
    try {
      const result = await (index ? reindexGraph : getProjectGraph)(projectId, controller.signal);
      if (controller.signal.aborted) return;
      if (!result.ok || !result.data?.meta || !Array.isArray(result.data.nodes) || !Array.isArray(result.data.links)) {
        setError(result.message || "Missing graph or freshness information.");
      } else setData(result.data);
    } catch {
      if (!controller.signal.aborted) setError("Could not load the dependency graph.");
    } finally {
      if (!controller.signal.aborted) setBusy("");
    }
  },[projectId]);
  useEffect(() => {
    void refresh(false);
    return () => pending.current?.abort();
  },[refresh]);
  const mode: GraphMode = "files";
  return <section className={"sp-graph " + (expanded ? "g-expanded" : "")} aria-label="File dependencies"
    onKeyDown={event => { if (event.key === "Escape" && !event.defaultPrevented) setExpanded(false); }}>
    <GraphToolbar busy={!!busy} expanded={expanded} expand={() => setExpanded(!expanded)} refresh={refresh}/>
    {data?.meta && <GraphStatus meta={data.meta}/>}
    {busy ? <div role="status" className="g-message"><Loader2 className="animate-spin"/>{busy}</div>
      : error ? <div role="alert" className="g-message"><strong>Graph unavailable</strong>{error}
          <button onClick={() => refresh(false)}>Try again</button></div>
      : data?.nodes.length ? <GraphCanvas mode={mode} data={data} onOpen={onSelectFile}/>
      : <div className="g-message"><FileStack/><strong>No supported files to display</strong>
          This project may be empty or contain only unsupported file types.</div>}
  </section>;
}
