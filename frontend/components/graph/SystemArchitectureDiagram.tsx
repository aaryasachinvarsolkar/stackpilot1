import type { CSSProperties } from "react";
import type { systemOverview } from "@/lib/graph/systemArchitecture";

type Projection=ReturnType<typeof systemOverview>;
type Props={projection:Projection;onSelect:(id:string)=>void};
const color:Record<string,string>={Frontend:"#48d9ec",API:"#50dfa4",Backend:"#ffa761","Data access":"#ba99ff",Database:"#ff8dbc",Contracts:"#e78bce",Modules:"#aab8d0"};
const blocks:Record<string,string[]>={Frontend:["component","hook","context provider","HTTP request"],API:["route","handler"],Backend:["function","method","service"],"Data access":["ORM model"],Database:["table","field"],Contracts:["request schema","response schema"],Modules:["module","class"]};
export function SystemArchitectureDiagram({projection,onSelect}:Props){
 const cols=Math.max(1,Math.min(3,projection.groups.length));const width=280,height=120,gap=54,canvasWidth=cols*width+(cols-1)*gap;
 const positions=new Map(projection.groups.map((g,i)=>[g.id,{x:(i%cols)*(width+gap),y:Math.floor(i/cols)*190}]));
 return <section className="sys-architecture" aria-label="System architecture diagram">
  <div className="sys-architecture-scroll"><div className="sys-architecture-canvas" style={{width:canvasWidth,minHeight:Math.ceil(projection.groups.length/cols)*190}}>
   <svg className="sys-architecture-links" width={canvasWidth} height={Math.ceil(projection.groups.length/cols)*190} aria-label="Verified architecture connections">
    <defs><marker id="sys-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#91a9c8"/></marker></defs>
    {projection.connections.map((e,i)=>{const a=positions.get(e.source),b=positions.get(e.target);if(!a||!b)return null;const x1=a.x+width/2,y1=a.y+height,x2=b.x+width/2,y2=b.y;const mid=(y1+y2)/2;return <g key={`${e.source}-${e.target}`}><path d={`M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`} fill="none" stroke="#91a9c8" strokeWidth="2" markerEnd="url(#sys-arrow)"/><text x={(x1+x2)/2} y={mid-6} textAnchor="middle">{e.types.map(t=>t.replaceAll("_"," ")).join(" / ")} · {e.count}</text></g>})}
   </svg>
   {projection.groups.map(g=>{const p=positions.get(g.id)!;return <button key={g.id} className="sys-architecture-card" style={{left:p.x,top:p.y,"--layer":color[g.role] ?? color.Modules} as CSSProperties} onClick={()=>onSelect(g.id)} aria-label={`Open ${g.role} architecture`}>
    <small>ARCHITECTURAL LAYER</small><strong>{g.role}</strong><span>{g.technologies.join(" | ")||"Verified source entities"}</span><b>{g.count} entities</b><div>{(blocks[g.role] ?? [g.role]).join(" | ")}</div>
   </button>})}
  </div></div>
  {projection.partial&&<p className="sys-architecture-warning">This diagram uses partial or truncated indexed evidence.</p>}
  {!!projection.disconnected.length&&<p className="sys-architecture-note">Some layers have no verified connection to another displayed layer.</p>}
 </section>
}
