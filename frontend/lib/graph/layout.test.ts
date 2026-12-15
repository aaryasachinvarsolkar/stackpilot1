import {describe,expect,it} from "vitest";
import {connections,graphEntityName,HEIGHT,layout,relation,searchFiles,visibleLinks,WIDTH} from "./layout";
import {symbolCategory} from "@/components/graph/GraphElements";

const nodes = ["src/orders.py","src/checkout.py","lib/payments.py","tests/payments.py"].map(path=>({
  id:path,path,label:path.split("/")[1],type:"module",
}));
const links = [0,1].map(i=>({source:nodes[i].id,target:nodes[i+1].id,type:"import",kinds:["imports","calls"]}));
const meta = {generation:2,freshness:"fresh",inventory_only:false,truncated:false,unresolved_count:0};
const graph = {nodes,links,meta,summary:""};
const ids = nodes.map(n=>n.id);

describe("file graph layout",()=>{
  it("labels truncation counts according to graph mode",()=>{
    expect(graphEntityName("files")).toBe("files");
    expect(graphEntityName("functions")).toBe("symbols");
  });
  it("keeps real caller direction and is independent of response ordering",()=>{
    const positions = layout(ids,links);
    expect(positions).toEqual(layout([...ids].reverse(),[...links].reverse()));
    for(const {source,target} of links) expect(positions.get(source)!.x+WIDTH).toBeLessThan(positions.get(target)!.x);
  });
  it("fits cycles, disconnected subgraphs and isolated files without collisions",()=>{
    const all = Array.from({length:60},(_,i)=>String(i));
    const edges = all.slice(0,40).map((source,i)=>({source,target:String((i+1)%10+10*Math.floor(i/10))}));
    const positions = Array.from(layout(all,edges).values());
    expect(positions).toHaveLength(60);
    positions.forEach((a,i)=>positions.slice(i+1).forEach(b=>{
      expect(Math.abs(a.x-b.x)>=WIDTH || Math.abs(a.y-b.y)>=HEIGHT).toBe(true);
    }));
  });
  it("keeps larger function cards separated across cycles and disconnected symbols",()=>{
    const all=Array.from({length:35},(_,i)=>`symbol-${String(i).padStart(2,"0")}`);
    const edges=all.slice(0,24).map((source,i)=>({source,target:all[i<20?i+1:(i+1)%24]}));
    const positions=Array.from(layout(all,edges,4,286,126).values());
    positions.forEach((a,i)=>positions.slice(i+1).forEach(b=>{
      expect(Math.abs(a.x-b.x)>=286||Math.abs(a.y-b.y)>=126).toBe(true);
    }));
  });
  it("places a second caller beside the shared dependency",()=>{
    const points = layout(ids,[...links,{source:ids[3],target:ids[2]}]);
    expect(points.get(ids[3])!.x).toEqual(points.get(ids[1])!.x);
    expect(points.get(ids[3])!.y).not.toEqual(points.get(ids[1])!.y);
  });
  it("searches paths and duplicate file names without changing identities",()=>{
    expect(searchFiles(nodes," PAYMENTS ")).toEqual(nodes.slice(2));
    expect(searchFiles(nodes,"lib/pay")).toEqual([nodes[2]]);
    expect(searchFiles(nodes,"missing")).toEqual([]);
  });
  it("searches qualified symbol identities across duplicate simple names",()=>{
    const duplicateNames=[
      {id:"a".repeat(64),path:"services/payments.py",label:"process",qualified_name:"payments.process",signature:"def process(amount)",type:"function",kind:"function"},
      {id:"b".repeat(64),path:"services/refunds.py",label:"process",qualified_name:"refunds.process",signature:"def process(refund)",type:"function",kind:"function"},
    ];
    expect(duplicateNames[0].id).not.toBe(duplicateNames[1].id);
    expect(searchFiles(duplicateNames,"refunds.process")).toEqual([duplicateNames[1]]);
    expect(searchFiles(duplicateNames,"services/payments")).toEqual([duplicateNames[0]]);
  });
  it("uses the symbol category palette for supported entity types",()=>{
    expect(symbolCategory("function")).toMatchObject({label:"Function",color:"#fb923c"});
    expect(symbolCategory("method")).toMatchObject({label:"Method",color:"#fbbf24"});
    expect(symbolCategory("class")).toMatchObject({label:"Class",color:"#c084fc"});
    expect(symbolCategory("module")).toMatchObject({label:"Module",color:"#60a5fa"});
  });
  it("distinguishes incoming and outgoing dependencies and preserves aggregated kinds",()=>{
    expect(connections(ids[1],links)).toEqual({incoming:[links[0]],outgoing:[links[1]]});
    expect(relation(links[0])).toBe("imports · calls");
    expect(visibleLinks({...graph,nodes:nodes.slice(0,2)})).toEqual([links[0]]);
  });
  it.each(["dirty","needs_reindex","failed","incomplete","building","unindexed"])("suppresses edges when %s",freshness=>{
    expect(visibleLinks({...graph,meta:{...meta,freshness}})).toEqual([]);
  });
  it("shows only API-published relationships from verified partial generations",()=>{
    expect(visibleLinks({...graph,meta:{...meta,freshness:"partial"}})).toEqual(links);
  });
  it("fails closed without freshness or in inventory mode",()=>{
    expect(visibleLinks({...graph,meta:undefined})).toEqual([]);
    expect(visibleLinks({...graph,meta:{...meta,inventory_only:true}})).toEqual([]);
  });
});
