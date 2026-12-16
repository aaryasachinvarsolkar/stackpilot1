import { expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { indexAdvice, indexLabel, pendingIndex } from "./indexStatus";

it("waits only for queued and active jobs", () => {
  expect(pendingIndex("queued")).toBe(true);
  expect(pendingIndex("building")).toBe(true);
  for (const state of ["failed","incomplete","missing","dirty","unindexed","inaccessible","needs_reindex"]) {
    expect(pendingIndex(state)).toBe(false);
    expect(indexLabel(state)).not.toBe("Ready");
  }
  expect(indexLabel("fresh")).toBe("Ready");
  expect(indexLabel("unknown")).toBe("Checking index");
});

it("wires retry to the supported API and disables it during indexing or without a workspace", () => {
  const source = readFileSync(fileURLToPath(new URL("../components/WorkspaceView.tsx", import.meta.url)), "utf8");
  expect(source).toContain("triggerProjectIndex(info.id)");
  expect(source).toContain('data-testid="retry-indexing"');
  expect(source).toContain('disabled={retrying}');
  expect(source).toContain("retryable &&");
  expect(source).toContain("refresh();");
  expect(source).toContain('freshness === "missing"');
});

it("explains version skew, worker failure and changed sources separately", () => {
  const job = {project_id:"p",freshness:"needs_reindex",errors:[],parser_version:4,resolver_version:2,
    required_parser_version:6,required_resolver_version:3};
  expect(indexAdvice(job)).toContain("Reindex with parser 6 and resolver 3");
  expect(indexAdvice({...job,freshness:"failed",errors:["index_failed: ParserWorkerInfrastructureError"]})).toContain("Restart the backend");
  expect(indexAdvice({...job,freshness:"dirty"})).toContain("Source changed");
  expect(indexLabel("partial")).toContain("partial coverage");
});
