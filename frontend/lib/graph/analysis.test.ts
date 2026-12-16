import { describe, expect, it } from "vitest";
import type { ArchitectureAnalysis, ProjectGraphData } from "../api";
import { branchPaths, markedPath, withAnalysis } from "./analysis";

const result = {
  generation: 7,
  entities: {
    a: { symbol_id: "one", category: "function" },
    b: { symbol_id: "two", category: "schema" },
  },
  unresolved: [],
  traversed_ids: ["request", "response"],
  relationships: ["request", "response"].map(relationship_id => ({
    source: "a", target: "b", source_id: "a", target_id: "b", relationship_id,
  })),
} as unknown as ArchitectureAnalysis;

describe("architecture analysis", () => {
  it("extends bounded slices once, only on the same fresh generation", () => {
    const data = { meta: { freshness: "fresh", generation: 7 }, nodes: [], links: [] } as unknown as ProjectGraphData;
    const overlay = withAnalysis(withAnalysis(data, result), result);
    expect(overlay.nodes.map(n => n.id)).toEqual(["a", "b"]);
    expect(overlay.links).toHaveLength(2);
    expect(withAnalysis(data, {...result, generation: 6})).toBe(data);
    data.meta!.freshness = "partial";
    expect(withAnalysis(data, result)).toBe(data);
  });

  it("marks parallel sites only in the stored direction", () => {
    expect(Array.from(markedPath(result, ["a", "b"]))).toEqual(result.traversed_ids);
    expect(markedPath(result, ["b", "a"]).size).toBe(0);
  });

  it("retains each branch while removing redundant path prefixes", () => {
    const paths = [["a", "b"], ["a", "b", "c"], ["a", "b", "d"]];
    expect(branchPaths(paths, "flow")).toEqual(paths.slice(1));
    const incoming = paths.map(p => [...p].reverse());
    expect(branchPaths(incoming, "impact")).toEqual(incoming.slice(1));
  });
});
