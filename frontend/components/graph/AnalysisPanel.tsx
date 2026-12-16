import { useEffect, useState } from "react";
import { ArrowRight, GitBranch, Radar } from "lucide-react";
import { analyzeArchitecture, type ArchitectureAnalysis, type ArchitectureMode } from "@/lib/api";
import { branchPaths } from "@/lib/graph/analysis";
import { readable } from "@/lib/graph/architecture";

export function useAnalysis(projectId:string, generation:number, freshness:string, selected:string|null) {
  const [mode,setMode]=useState<ArchitectureMode>();
  const [depth,setDepth]=useState(3);
  const [response,setResponse]=useState<ArchitectureAnalysis>();
  const [error,setError]=useState("");
  const [path,setPath]=useState<string[]>();
  const result=mode && response?.mode===mode && response.entity_id===selected &&
    response.generation===generation && response.max_depth===depth && freshness==="fresh"?response:undefined;
  useEffect(()=>{
    setError(""); setResponse(undefined); setPath(undefined);
    if(!mode || !selected || freshness!=="fresh") return;
    const controller=new AbortController();
    void analyzeArchitecture(projectId,selected,generation,mode,depth,controller.signal).then(reply=>{
      if(controller.signal.aborted)return;
      if(reply.ok && reply.data?.generation===generation && reply.data.entity_id===selected) setResponse(reply.data);
      else setError(reply.message||"The selection changed. Refresh the graph and try again.");
    }).catch(()=>{if(!controller.signal.aborted)setError("Analysis unavailable. Refresh the graph.");});
    return ()=>controller.abort();
  },[projectId,selected,generation,freshness,mode,depth]);
  return {mode,setMode,depth,setDepth,result,error,path,setPath,freshness};
}

type Props={analysis:ReturnType<typeof useAnalysis>; onOpen?:(file:string,start?:number,end?:number)=>void};

export function AnalysisPanel({analysis:a,onOpen}:Props) {
  const r=a.result;
  const disabled=a.freshness!=="fresh";
  const paths=r?branchPaths(r.paths,r.mode):[];
  const edges=r?.relationships.filter(e=>!a.path||a.path.some((id,i)=>e.source===id&&e.target===a.path![i+1]))??[];
  return <div className="a-analysis">
    <div className="a-actions">
      <button disabled={disabled} aria-pressed={a.mode==="impact"} onClick={()=>a.setMode("impact")}><Radar size={14}/>Analyze Impact</button>
      <button disabled={disabled} aria-pressed={a.mode==="flow"} onClick={()=>a.setMode("flow")}><GitBranch size={14}/>Explore Flow</button>
    </div>
    {disabled&&<div className="a-warning">Analysis requires a fresh, complete index. Resolve file errors and reindex.</div>}
    {a.mode&&<>
      <div className="a-depth"><label>Depth <select value={a.depth} onChange={e=>a.setDepth(Number(e.target.value))}>
        {Array.from({length:8},(_,i)=><option key={i} value={i+1}>{i+1} {i?"hops":"hop"}</option>)}
      </select></label><button onClick={()=>a.setMode(undefined)}>Reset analysis</button></div>
      {a.error?<div role="alert" className="a-warning">{a.error}</div>:!r?<div role="status">Checking published evidence...</div>:<>
        <strong>{r.mode==="impact"?"Potential static impact":"Static dependency flow"}</strong>
        <small>Source relationships only. Runtime execution can differ.</small>
        {r.mode==="impact"?<div className="a-counts">
          <div><b>{r.direct.length}</b> Direct</div><div><b>{r.indirect.length}</b> Indirect</div>
          <div><b>{r.outgoing.length}</b> Outgoing</div>
        </div>:<div className="a-counts"><div><b>{r.paths.length}</b> Reached</div>
          <div><b>{r.traversed_ids.length}</b> Relationships</div></div>}
        {r.truncated&&<div role="status" className="a-warning">Limited results &middot; {r.limit_reasons.map(readable).join(", ")}</div>}
        {!!r.cycle_edges.length&&<div className="a-warning">Cycle detected. Repeated entities counted once.</div>}
        {r.unresolved.map(issue=><div key={issue.source_id+issue.kind} className="a-warning">
          {r.entities[issue.source_id]?.display_name} &middot; unresolved ({readable(issue.reason)})</div>)}
        {!paths.length&&<div className="a-empty">{r.mode==="impact"?"No verified dependents in this traversal.":"No verified outgoing path."}</div>}
        {paths.length>0&&<div className="a-paths">
          <div className="a-depth"><strong>Ordered paths</strong>
            {a.path&&<button onClick={()=>a.setPath(undefined)}>All paths</button>}</div>
          {paths.map(path=><button key={path.join("/")} aria-pressed={path===a.path}
            onClick={()=>a.setPath(a.path===path?undefined:path)}>
            {path.map((id,i)=><span key={id}>
              {i>0&&<ArrowRight size={12}/>}<em>{readable(r.entities[id].category)}</em> {r.entities[id].display_name}
            </span>)}
          </button>)}
        </div>}
        {!!edges.length&&<div className="a-rules">
          <strong>Relationship evidence</strong>
          {edges.map(e=><div key={e.relationship_id}>
            <small>{e.semantics} {r.cycle_edges.includes(e.relationship_id)?" / cycle":""}</small>
            <div>{r.entities[e.source].display_name} &rarr; {r.entities[e.target].display_name}</div>
            <code>{e.kind} &middot; {e.evidence}</code>
            <button onClick={()=>onOpen?.(e.source_path,e.line,e.line)}>Open source &middot; {e.source_path} #{e.line}</button>
          </div>)}
        </div>}
      </>}
    </>}
  </div>;
}
