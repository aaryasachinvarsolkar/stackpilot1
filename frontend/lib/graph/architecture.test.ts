import { describe, expect, it } from "vitest";
import type { GraphNode, ProjectGraphData } from "../api";
import { architectureView, family } from "./architecture";

function item(id:string,type:string,symbol=id):GraphNode {
  const path=["hook","http_request","frontend_module","component","context_provider"].includes(type)||["display","gauge"].includes(symbol)?"ui.tsx":"api.py";
  return {id,label:id,path,type,kind:type,start_line:1,end_line:2,
    fact:{entity_id:id,symbol_id:symbol,category:type,display_name:id,source_path:path,
      start_line:1,end_line:2,framework:null,evidence:"fixture",metadata:{},generation:1,
      classification_basis:type==="service"?"convention":"structural"}};
}
const data:ProjectGraphData={
  summary:"",meta:{generation:1,freshness:"fresh",inventory_only:false,truncated:false,unresolved_count:1},
  nodes:[item("module","frontend_module"),item("gauge","hook"),item("h","function","gauge"),
    item("post","http_request","module"),item("get","http_request","module"),
    item("display","component"),item("provider","context_provider","display"),item("d","function","display"),
    item("route","route","save"),item("request","request_schema","reading"),item("response","response_schema","reading"),
    item("rc","class","reading"),item("tc","class","tide"),item("sc","class","service"),
    item("service","service"),item("record","method"),item("save","function"),item("reading","schema"),
    item("tide","model"),item("table","table","tide"),item("field","field","tide")],
  links:[["gauge","post","makes_request"],["gauge","get","makes_request"],["post","route","requests"],
    ["route","save","handled_by"],["save","record","calls"],["save","reading","uses_request_schema"],
    ["save","reading","uses_response_schema"],["tide","table","maps_to"],["table","field","has_field"]]
    .map(([source,target,type])=>({source,target,type})),
};
describe("architecture projection",()=>{
  it("preserves classifications and distinct endpoints while bundling parallel links",()=>{
    const v=architectureView(data,"all","auto",new Set());
    expect(v.nodes).toHaveLength(13);
    expect(v.links).toHaveLength(8);
    expect(v.links.flatMap(l=>l.items)).toHaveLength(9);
    expect(v.facts.get("reading")).toHaveLength(4);
    expect(v.owner("save")).not.toEqual(v.owner("route"));
    expect(v.links.find(l=>l.source==="get"||l.source==="record")).toBeUndefined();
    expect(v.links.find(l=>l.target==="reading")?.items).toHaveLength(2);
    expect(v.positions.get("post")!.x).toBeLessThan(v.positions.get("route")!.x);
    expect(new Set(Array.from(v.positions.values(),p=>p.x+","+p.y)).size).toBe(13);
    expect(architectureView({...data,nodes:[...data.nodes].reverse()},"all","auto",new Set()).positions).toEqual(v.positions);
  });
  it("accounts for every relationship inside and across groups",()=>{
    const v=architectureView(data,"all","file",new Set());
    expect(v.nodes).toHaveLength(2);
    expect(v.links.flatMap(l=>l.items)).toHaveLength(1);
    expect(Array.from(v.internal.values()).flat()).toHaveLength(8);
    expect(architectureView(data,"all","file",new Set(v.nodes.map(n=>n.id))).nodes.length).toBeGreaterThan(2);
  });
  it("filters by secondary roles without suggesting extra edges",()=>{
    const v=architectureView(data,"class","symbols",new Set());
    expect(v.nodes).toHaveLength(3);
    expect(v.raw).toHaveLength(0);
    expect(family("route")).toBe("API");
    expect(family("field")).toBe("Database");
  });
  it("groups large disconnected inventories without synthesizing links",()=>{
    const v=architectureView({...data,nodes:Array.from({length:100},(_,i)=>item(String(i),"function")),links:[]},"all","auto",new Set());
    expect(v.nodes[0].group?.memberIds).toHaveLength(100);
    expect(v.links).toEqual([]);
  });
});
