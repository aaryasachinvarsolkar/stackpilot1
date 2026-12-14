import { memo, type CSSProperties } from "react";
import { BaseEdge, Handle, Position, getSmoothStepPath, type EdgeProps, type Node, type NodeProps } from "@xyflow/react";
import { Braces, FileCode2, FileJson, CodeXml, Hexagon, type LucideIcon } from "lucide-react";
import type { GraphNode } from "@/lib/api";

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

export type CardNode = Node<{ item: GraphNode; category: Category; active?: boolean; muted?: boolean; match?: boolean }, "card">;
export const GraphNodeCard = memo(function GraphNodeCard({data}: NodeProps<CardNode>) {
  const {item,category:{label,color,Icon},active,muted,match} = data;
  return <div title={item.path} style={{"--accent":color} as CSSProperties}
    className={["g-card",active && "active",muted && "muted",match && "match"].filter(Boolean).join(" ")}>
    <Handle type="target" position={Position.Left}/>
    <div className="g-kicker"><Icon size={15}/>{label}<span title="File role estimated from its path">{item.analyzed === false ? "Inventory" : item.type}</span></div>
    <strong>{item.label}</strong>
    <code>{item.path.includes("/") ? item.path : "./"+item.path}</code>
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
