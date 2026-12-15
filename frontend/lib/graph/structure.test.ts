import { describe, expect, it } from "vitest";
import type { GraphLink, GraphNode } from "@/lib/api";
import { buildStructuralGraph, expandToSymbol, groupIds, GROUPED_OVERVIEW_THRESHOLD } from "./structure";

const node=(id:string,path:string,kind:string,qname:string,start:number,end:number):GraphNode=>({
  id,label:qname.split(".").at(-1)??qname,path,type:"symbol",kind,qualified_name:qname,start_line:start,end_line:end,project_id:"p",
});
const link=(source:string,target:string,kind:"calls"|"imports"|"inherits",line:number):GraphLink=>({
  source,target,type:kind,kinds:[kind],site_count:1,sites:[{path:"src/a.py",line,column:1,binding_slot:0,kind,rule:"fixture",language:"python",resolver_version:2}],
});

describe("structural graph projection",()=>{
  const symbols=[
    node("a","src/a.py","class","A",1,20),
    node("am","src/a.py","method","A.run",2,5),
    node("b","src/a.py","function","build",22,25),
    node("c","src/sub/c.py","function","A.run",1,3),
    node("d","tests/d.py","function","isolated",1,2),
  ];
  const links=[link("am","c","calls",4),link("b","am","calls",24),link("c","d","imports",2),link("a","am","calls",3)];

  it("aggregates only verified directed edges and retains internal evidence",()=>{
    const view=buildStructuralGraph(symbols,links,"directory",new Set());
    const src=view.nodes.find(n=>n.group?.path==="src")!;
    const sub=view.nodes.find(n=>n.group?.path==="src/sub")!;
    const tests=view.nodes.find(n=>n.group?.path==="tests")!;
    expect(view.nodes).toHaveLength(3);
    expect(src.group?.memberIds).toHaveLength(3);
    expect(src.group?.internalRelationships).toHaveLength(2);
    const edge=view.links.find(item=>item.source===sub.id&&item.target===tests.id)!;
    expect(edge.kinds).toEqual(["imports"]);
    expect(edge.relationship_count).toBe(1);
    expect(edge.sites?.[0]).toMatchObject({path:"src/a.py",line:2,rule:"fixture"});
    expect(view.links).toHaveLength(2);
  });

  it("expands directory to files, then verified class groups, then original symbol IDs",()=>{
    const dir=groupIds.directory("src");
    const directoryExpanded=buildStructuralGraph(symbols,links,"directory",new Set([dir]));
    expect(directoryExpanded.nodes.map(n=>n.group?.kind)).toEqual(["file","directory","directory"]);
    const file=groupIds.file("src/a.py");
    const fileExpanded=buildStructuralGraph(symbols,links,"directory",new Set([dir,file]));
    const classGroup=fileExpanded.nodes.find(n=>n.group?.kind==="class")!;
    expect(classGroup.group?.memberIds).toEqual(["a","am"]);
    expect(classGroup.group?.internalRelationships).toHaveLength(1);
    const classExpanded=buildStructuralGraph(symbols,links,"directory",new Set([dir,file,groupIds.class("a")]));
    expect(classExpanded.nodes.map(n=>n.id)).toContain("am");
    expect(classExpanded.nodes.map(n=>n.id)).toContain("a");
    expect(classExpanded.links.some(e=>e.source==="a"&&e.target==="am")).toBe(true);
  });

  it("search expansion opens the exact directory, file and verified class path for duplicate names",()=>{
    const target=symbols.find(item=>item.id==="am")!;
    const expanded=expandToSymbol(new Set(),target,symbols);
    expect(expanded).toEqual(new Set([groupIds.directory("src"),groupIds.file("src/a.py"),groupIds.class("a")]));
    const view=buildStructuralGraph(symbols,links,"directory",expanded);
    expect(view.nodes.some(item=>item.id==="am")).toBe(true);
    expect(view.nodes.some(item=>item.id==="c")).toBe(false);
  });

  it("keeps disconnected and duplicate-name symbols separate without fabricating links",()=>{
    const view=buildStructuralGraph(symbols,[],"symbols",new Set());
    expect(view.nodes.map(n=>n.id)).toEqual(symbols.map(n=>n.id));
    expect(view.links).toEqual([]);
    expect(view.nodes.filter(n=>n.label==="run")).toHaveLength(2);
  });

  it("uses deterministic identities and defaults large graphs to a grouped overview",()=>{
    const first=buildStructuralGraph(symbols,links,"directory",new Set());
    const second=buildStructuralGraph(symbols,links,"directory",new Set());
    expect(first.nodes.map(n=>n.id)).toEqual(second.nodes.map(n=>n.id));
    expect(buildStructuralGraph(symbols,links,"auto",new Set()).effectiveMode).toBe("symbols");
    const many=Array.from({length:GROUPED_OVERVIEW_THRESHOLD+1},(_,i)=>node(`${i}`,`pkg${i%4}/m${i}.py`,"function",`f${i}`,1,2));
    expect(buildStructuralGraph(many,[],"auto",new Set()).effectiveMode).toBe("directory");
    expect(buildStructuralGraph(symbols,links,"auto",new Set(),234).effectiveMode).toBe("directory");
  });

  it("does not represent containment as a dependency and aggregates same-direction links once each",()=>{
    const calls=[link("am","d","calls",4),link("b","d","calls",24)];
    const grouped=buildStructuralGraph(symbols,calls,"directory",new Set());
    expect(grouped.links).toHaveLength(1);
    expect(grouped.links[0]).toMatchObject({relationship_count:2,site_count:2,kinds:["calls"]});
    expect(grouped.links[0].underlying).toHaveLength(2);
  });

  it("does not assign methods to ambiguous duplicate class declarations",()=>{
    const duplicate=[node("c1","pkg/a.py","class","C",1,20),node("c2","pkg/a.py","class","C",10,30),
      node("m","pkg/a.py","method","C.run",12,14)];
    const view=buildStructuralGraph(duplicate,[],"file",new Set([groupIds.file("pkg/a.py")]));
    expect(view.nodes.map(item=>item.id)).toEqual(["c1","c2","m"]);
    expect(view.nodes.some(item=>item.group?.kind==="class")).toBe(false);
  });

  it("does not double-count duplicate API relationship records",()=>{
    const repeated=link("am","d","calls",4);
    const view=buildStructuralGraph(symbols,[repeated,repeated],"directory",new Set());
    const edge=view.links.find(item=>item.kinds?.includes("calls"))!;
    expect(edge.relationship_count).toBe(1);
    expect(edge.site_count).toBe(1);
  });
});
