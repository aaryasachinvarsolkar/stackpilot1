import { useCallback, useEffect, useState } from "react";
import { fetchIndexStatus, type IndexStatus } from "./api";

export const pendingIndex = (state?: string) => state === "queued" || state === "building";

const labels: Record<string, string> = {
  queued: "Waiting to index", building: "Indexing", fresh: "Ready", partial: "Ready · partial coverage",
  unindexed: "Index not started", incomplete: "Incomplete", failed: "Index failed",
  dirty: "Source changed", needs_reindex: "Reindex required", missing: "Source missing",
  inaccessible: "Source inaccessible",
};

export function indexLabel(status?: string) {
  return status && labels[status] || "Checking index";
}

export function indexAdvice(job?: IndexStatus) {
  if (job?.freshness === "needs_reindex") {
    const {parser_version:p,resolver_version:r,required_parser_version:nextP,required_resolver_version:nextR} = job;
    if (p && r && nextP && nextR && (p !== nextP || r !== nextR)) {
      return `Index uses parser ${p} and resolver ${r}. Reindex with parser ${nextP} and resolver ${nextR} to restore verified graphs.`;
    }
    return "Reindex this workspace to restore verified graphs.";
  }
  if (job?.freshness === "failed") {
    const worker = job.errors.find(error => error.includes("ParserWorkerInfrastructureError"));
    if (worker) return "Parser worker failed. Restart the backend with matching code before retrying indexing.";
    return job.errors[0] || "Index publication failed. Check the diagnostics before retrying.";
  }
  if (job?.freshness === "dirty") return "Source changed. Reindex to update graph relationships.";
  return job?.errors[0] || (job?.freshness === "incomplete" ? "Indexing completed with errors." : "The project index needs attention.");
}

// A completed import may already be indexed when the workspace mounts.
// Poll only while work is pending and revalidate on navigation or edits.
export function useIndexStatus(id: string | undefined, revision: number, tab: string) {
  const [job, setJob] = useState<IndexStatus>();
  const [attempt, setAttempt] = useState(0);
  const refresh = useCallback(() => setAttempt(n => n + 1), []);
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function update(pid: string) {
      const result = await fetchIndexStatus(pid, controller.signal);
      if (controller.signal.aborted) return;
      if (!result.ok || !result.data) {
        setJob({ project_id: pid, freshness: "unknown", errors: [result.message || "Index status unavailable"] });
        timer = setTimeout(() => void update(pid), 4000);
        return;
      }
      setJob(result.data);
      if (pendingIndex(result.data.freshness)) timer = setTimeout(() => void update(pid), 600);
    }
    void update(id);
    window.addEventListener("focus", refresh);
    return () => {
      controller.abort();
      clearTimeout(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [id, revision, tab, attempt, refresh]);
  return { job: job?.project_id === id ? job : undefined, refresh };
}
