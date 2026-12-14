import {describe,expect,it} from "vitest";
import {connections,HEIGHT,layout,relation,searchFiles,visibleLinks,WIDTH} from "./layout";

const nodes = ["src/orders.py","src/checkout.py","lib/payments.py","tests/payments.py"].map(path=>({
  id:path,path,label:path.split("/")[1],type:"module",
}));
const links = [0,1].map(i=>({source:nodes[i].id,target:nodes[i+1].id,type:"import",kinds:["imports","calls"]}));
const meta = {generation:2,freshness:"fresh",inventory_only:false,truncated:false,unresolved_count:0};
const graph = {nodes,links,meta,summary:""};
const ids = nodes.map(n=>n.id);

describe("file graph layout",()=>{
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
  it("distinguishes incoming and outgoing dependencies and preserves aggregated kinds",()=>{
    expect(connections(ids[1],links)).toEqual({incoming:[links[0]],outgoing:[links[1]]});
    expect(relation(links[0])).toBe("imports · calls");
    expect(visibleLinks({...graph,nodes:nodes.slice(0,2)})).toEqual([links[0]]);
  });
  it.each(["dirty","needs_reindex","failed","incomplete","building","unindexed"])("suppresses edges when %s",freshness=>{
    expect(visibleLinks({...graph,meta:{...meta,freshness}})).toEqual([]);
  });
  it("fails closed without freshness or in inventory mode",()=>{
    expect(visibleLinks({...graph,meta:undefined})).toEqual([]);
    expect(visibleLinks({...graph,meta:{...meta,inventory_only:true}})).toEqual([]);
  });
});
