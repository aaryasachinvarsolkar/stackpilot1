import { memo, type CSSProperties } from "react";
import { BaseEdge, Handle, Position, getSmoothStepPath, type EdgeProps, type Node, type NodeProps } from "@xyflow/react";
import { Braces, FileCode2, FileJson, CodeXml, Hexagon, Boxes, Component, type LucideIcon } from "lucide-react";
import type { GraphNode } from "@/lib/api";
import type { GraphGroup } from "@/lib/graph/structure";

export type Category = { label: string; color: string; Icon: LucideIcon };
const python = {label:"Python", color:"#fbbf65", Icon:FileCode2};
const typescript = {label:"TypeScript", color:"#60baff", Icon:Braces};
const javascript = {label:"JavaScript", color:"#e9d766", Icon:CodeXml};
const languages: Record<string, Category> = {
  py: python, ts: typescript, tsx: typescript, js: javascript, jsx: javascript,
  go: {label:"Go", color:"#34d7bd", Icon:Hexagon},
  json: {label:"JSON", color:"#fb8cb9", Icon:FileJson},
};
const fallback = {label:"File",color:"#b398ff",Icon:FileCode2};
export function fileCategory(path: string) {
  const ext = path.split(".").pop()?.toLowerCase() || "";
  return Object.hasOwn(languages, ext) ? languages[ext] : fallback;
}

export function symbolCategory(kind: string | null | undefined) {
  switch (kind) {
    case "function": return {label:"Function",color:"#fb923c",Icon:Braces};
    case "method": return {label:"Method",color:"#fbbf24",Icon:CodeXml};
    case "class": return {label:"Class",color:"#c084fc",Icon:Component};
    case "module": return {label:"Module",color:"#60a5fa",Icon:Boxes};
    default: return {label:kind ? kind.replaceAll("_"," ") : "Symbol",color:"#60a5fa",Icon:FileCode2};
  }
}

export function groupCategory(kind: "directory" | "file" | "class") {
  if (kind === "class") return {label:"Class group",color:"#c084fc",Icon:Component};
  return {label:kind === "directory" ? "Directory" : "File group",color:"#60a5fa",Icon:Boxes};
}

export type CardNode = Node<{ item: GraphNode; category: Category; group?: GraphGroup; toggleGroup?: (id: string) => void; active?: boolean; muted?: boolean; match?: boolean }, "card">;
export const GraphNodeCard = memo(function GraphNodeCard({data}: NodeProps<CardNode>) {
  const {item,category:{label,color,Icon},group,active,muted,match} = data;
  return <div title={item.path} style={{"--accent":color} as CSSProperties}
    className={["g-card",group && "g-group-card",active && "active",muted && "muted",match && "match"].filter(Boolean).join(" ")}>
    <Handle type="target" position={Position.Left}/>
    <div className="g-kicker"><Icon size={15}/>{group?.kind ?? label}<span>{item.kind ? item.distance != null ? `Depth ${item.distance}` : "Indexed" : item.analyzed === false ? "Inventory" : item.type}</span></div>
    <strong>{item.qualified_name ?? item.label}</strong>
    {group && <div className="g-group-count">{group.memberIds.length} loaded symbol{group.memberIds.length === 1 ? "" : "s"} · {group.internalRelationships.length} internal relationship{group.internalRelationships.length === 1 ? "" : "s"}</div>}
    {item.signature && <code className="g-signature" title={item.signature}>{item.signature}</code>}
    <code className="g-path" title={item.path}>{item.path.includes("/") ? item.path : "./"+item.path}
      {item.start_line != null && <span> :{item.start_line}{item.end_line != null && item.end_line !== item.start_line ? `–${item.end_line}` : ""}</span>}
    </code>
    {group && <button className="g-group-toggle" aria-label={`Expand ${group.kind} ${group.path}`} onClick={event => { event.stopPropagation(); data.toggleGroup?.(group.id); }}>Expand</button>}
    <Handle type="source" position={Position.Right}/>
  </div>;
});

export const RelationshipEdge = memo(function RelationshipEdge(props: EdgeProps) {
  const {id,sourceX,sourceY,targetX,targetY,sourcePosition,targetPosition,markerEnd,style,label} = props;
  const [path,x,y] = getSmoothStepPath({sourceX,sourceY,targetX,targetY,sourcePosition,targetPosition,
    borderRadius:12, offset:24});
  return <BaseEdge id={id} path={path} markerEnd={markerEnd} style={style}
    label={label} labelX={x} labelY={y} labelBgPadding={[7,4]} labelBgBorderRadius={6}
    labelStyle={{fill:style?.stroke,fontSize:11,fontWeight:600}}
    labelBgStyle={{fill:"#101a2b",stroke:"#2d3b54"}}/>;
});

export function GraphLegend({categories}:{categories:Category[]}) {
  return <div className="g-legend" aria-label="File legend">{categories.map(({label,color}) =>
    <span key={label}><i style={{background:color}}/>{label}</span>)}</div>;
}
