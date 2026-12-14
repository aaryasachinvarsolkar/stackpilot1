import { ArrowDownLeft, ArrowUpRight, FileCode, X } from "lucide-react";
import type {GraphNode,GraphLink} from "@/lib/api";
import {connections,relation} from "@/lib/graph/layout";

interface Props {
  item: GraphNode;
  links: GraphLink[];
  select: (id: string | null) => void;
  onOpen?: (path:string) => void;
}
export function GraphInspector({item,links,select,onOpen}:Props) {
  const {incoming,outgoing} = connections(item.id, links);
  return <aside className="g-inspector" aria-label="Module inspector">
    <header><strong>Module inspector</strong><button title="Clear selection" aria-label="Clear selection" onClick={()=>select(null)}><X size={16}/></button></header>
    <h3>{item.label}</h3>
    <code>{item.path}</code>
    {onOpen && <button className="g-primary" onClick={()=>onOpen(item.path)}><FileCode size={15}/>Open in Code Editor</button>}
    <p>Visible connections</p>
    {([["Incoming",incoming,ArrowDownLeft],["Outgoing",outgoing,ArrowUpRight]] as const).map(([title,list,Icon]) =>
      <section key={title}>
        <strong style={{color:title==="Incoming" ? "#5eead4":"#c4b5fd"}}><Icon size={15}/>{title} · {list.length}</strong>
        {list.map(link=>{
          const other = title==="Incoming" ? link.source : link.target;
          return <button key={other} title={other} onClick={()=>select(other)}>
            <span>{other}</span><small>{relation(link)}{link.site_count ? " · "+link.site_count+(link.site_count === 1 ? " site":" sites"):""}</small>
          </button>;
        })}
      </section>)}
  </aside>;
}
