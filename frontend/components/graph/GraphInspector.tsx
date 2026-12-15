import { ArrowDownLeft, ArrowUpRight, FileCode, Focus, X } from "lucide-react";
import type { FunctionImpact, GraphNode, GraphLink } from "@/lib/api";
import { connections, relation } from "@/lib/graph/layout";
import type { GraphGroup } from "@/lib/graph/structure";

interface Props {
  item: GraphNode;
  nodes: GraphNode[];
  links: GraphLink[];
  select: (id: string | null) => void;
  explore: (id: string, depth?: 1 | 2) => void;
  onOpen?: (path: string, line?: number, endLine?: number) => void;
  onAnalyze?: (id: string) => void;
  impact?: FunctionImpact | null;
  impactBusy?: boolean;
  impactError?: string;
  generation?: number;
  group?: GraphGroup;
  groupMembers?: GraphNode[];
  onExpandGroup?: (id: string) => void;
  onSelectMember?: (node: GraphNode) => void;
}

export function GraphInspector({item,nodes,links,select,explore,onOpen,onAnalyze,impact,impactBusy,impactError,generation,group,groupMembers=[],onExpandGroup,onSelectMember}:Props) {
  const {incoming,outgoing} = connections(item.id, links);
  const isSymbol = !!item.kind;
  const isGroup = !!group;
  return <aside className="g-inspector" aria-label={isSymbol ? "Function inspector" : "File inspector"}>
    <header><strong>{isGroup ? `${group.kind} group` : isSymbol ? "Symbol inspector" : "File inspector"}</strong>
      <button title="Clear selection" aria-label="Clear selection" onClick={()=>select(null)}><X size={16}/></button></header>
    <h3>{item.qualified_name ?? item.label}</h3>
    {isSymbol && <p className="g-inspector-kind">{item.kind} {item.qualified_name && item.label !== item.qualified_name ? `· ${item.label}` : ""}</p>}
    {item.signature && <pre className="g-inspector-signature">{item.signature}</pre>}
    <code>{item.path}{item.start_line != null ? `:${item.start_line}${item.end_line && item.end_line !== item.start_line ? `-${item.end_line}` : ""}` : ""}</code>
    {isGroup && <>
      <p className="g-group-summary">{group.memberIds.length} loaded symbols · {group.internalRelationships.length} verified internal relationships. Counts refer to the graph response currently loaded.</p>
      <button className="g-primary" onClick={()=>onExpandGroup?.(group.id)}>Expand this group</button>
      <button className="g-explore-action" onClick={()=>onOpen?.(group.path)}>Open source file</button>
      <section aria-label="Group symbols"><strong>Contained symbols · {groupMembers.length}</strong>
        {groupMembers.map(member=><div className="g-inspector-link" key={member.id}>
          <button onClick={()=>onSelectMember?.(member)} title={`${member.qualified_name ?? member.label} · ${member.path}`}>
            <span>{member.qualified_name ?? member.label}</span><small>{member.kind} · {member.path}{member.start_line ? `:${member.start_line}` : ""}</small>
          </button>
        </div>)}
      </section>
      <section aria-label="Internal group relationships"><strong>Internal relationships · {group.internalRelationships.length}</strong>
        {group.internalRelationships.map((link,index)=><div className="g-inspector-link" key={`${link.source}-${link.target}-${index}`}>
          <span>{nodes.find(node=>node.id===link.source)?.qualified_name ?? link.source} → {nodes.find(node=>node.id===link.target)?.qualified_name ?? link.target}</span>
          <small>{relation(link)} · {link.relationship_count ?? 1} grouped relationship{(link.relationship_count ?? 1) === 1 ? "" : "s"} · {link.site_count ?? 0} sites</small>
          {link.sites?.map((site,i)=><button className="g-evidence" key={`${site.path}-${site.line}-${i}`} onClick={()=>onOpen?.(site.path,site.line,site.line)}>Evidence · {site.path}:{site.line} ({site.kind})</button>)}
        </div>)}
        {!group.internalRelationships.length && <small className="g-no-relations">No verified internal relationships in the loaded graph.</small>}
      </section>
    </>}
    {onOpen && !isGroup && <button className="g-primary" onClick={()=>onOpen(item.path,item.start_line ?? undefined,item.end_line ?? undefined)}>
      <FileCode size={15}/>Open in Code Editor</button>}
    {isSymbol && onAnalyze && <button className="g-impact-action" disabled={impactBusy || !generation}
      onClick={()=>onAnalyze(item.id)}>{impactBusy ? "Analyzing indexed impact…" : "Analyze Impact"}</button>}
    {isSymbol && <button className="g-explore-action" onClick={()=>explore(item.id,1)}><Focus size={14}/>Focus local graph</button>}
    {isSymbol && <button className="g-explore-action" onClick={()=>explore(item.id,2)}><Focus size={14}/>Expand neighborhood · depth 2</button>}
    <p>Indexed relationships · {incoming.length+outgoing.length}</p>
    {([ ["Incoming",incoming,ArrowDownLeft], ["Outgoing",outgoing,ArrowUpRight] ] as const).map(([title,list,Icon]) =>
      <section key={title}>
        <strong style={{color:title==="Incoming" ? "#5eead4":"#c4b5fd"}}><Icon size={15}/>{title} · {list.length}</strong>
        {list.length === 0 && <small className="g-no-relations">No visible {title.toLowerCase()} relationships.</small>}
        {list.map((link,index)=>{
          const other = title==="Incoming" ? link.source : link.target;
          const otherNode=nodes.find(node=>node.id===other);
          return <div key={`${other}-${link.type}-${index}`} className="g-inspector-link">
            <button title={`${other} · ${link.type}`} onClick={()=>isSymbol?explore(other,1):select(other)}>
              <span>{otherNode?.qualified_name ?? otherNode?.label ?? other}</span>
            <small>{otherNode?.path}{otherNode?.start_line ? `:${otherNode.start_line}` : ""} · {relation(link)} · {link.relationship_count ?? 1} relationship{link.relationship_count===1?"":"s"} · {link.site_count ?? 0} site{link.site_count===1?"":"s"}</small>
            </button>
            {link.sites?.map((site,i)=><button className="g-evidence" key={`${site.path}-${site.line}-${i}`}
              title={`Open evidence at ${site.path}:${site.line}`} onClick={()=>onOpen?.(site.path,site.line,site.line)}>
              Evidence · {site.path}:{site.line} ({site.kind})
            </button>)}
            {link.sites_truncated && <small className="g-muted-note">More evidence sites omitted.</small>}
          </div>;
        })}
      </section>)}
    {impactError && <p role="alert" className="g-impact-error">{impactError}</p>}
    {impact && impact.target.symbol_id===item.id && <section className="g-impact-result" aria-label="Static impact result">
      <strong>Static impact · generation {impact.generation}</strong>
      <p>Potential dependencies from indexed evidence. Runtime behavior can differ.</p>
      {impact.truncated && <p className="g-muted-note">Partial result: {impact.limit_reasons.join(", ") || "traversal limit"}</p>}
      {([ ["Direct",impact.direct], ["Indirect",impact.indirect], ["Outgoing",impact.outgoing] ] as const).map(([label,items])=><div key={label}>
        <b>{label} · {items.length}</b>
        {items.length===0 && <small className="g-no-relations">No {label.toLowerCase()} dependencies found.</small>}
        {items.map(dependency=><div className="g-impact-node" key={dependency.symbol_id}>
          <button onClick={()=>explore(dependency.symbol_id,1)} title={`${dependency.path}:${dependency.start_line}`}>
            <span>{dependency.qualified_name}</span><small>{dependency.path}:{dependency.start_line} · depth {dependency.distance} · {dependency.kinds.join(", ")}</small>
          </button>
          {dependency.evidence.map((site,i)=><button className="g-evidence" key={`${site.path}-${site.line}-${i}`}
            onClick={()=>onOpen?.(site.path,site.line,site.line)}>Evidence · {site.path}:{site.line} ({site.kind})</button>)}
        </div>)}
      </div>)}
    </section>}
  </aside>;
}
