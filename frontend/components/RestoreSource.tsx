"use client";

import { useState } from "react";
import { FolderX } from "lucide-react";
import { restoreProjectSource, type ProjectApiItem } from "@/lib/api";

export function RestoreSource({ project, inaccessible, reload }: {
  project: ProjectApiItem; inaccessible: boolean; reload: () => void;
}) {
  const [name, setName] = useState("");
  const [file, setFile] = useState<File>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function restore() {
    if (!file || name !== project.name) return;
    const body = new FormData();
    body.append("file", file);
    body.append("confirm_name", name);
    setBusy(true);
    try {
      const result = await restoreProjectSource(project.id, body);
      if (result.ok) reload();
      else setError(result.message || "Restore failed");
    } catch { setError("Restore failed. Check the workspace before retrying."); }
    finally { setBusy(false); }
  }

  return <div className="w-full overflow-auto p-8">
    <section className="mx-auto max-w-xl space-y-4 rounded-2xl border border-slate-700 bg-slate-900 p-6 text-sm text-slate-300">
      <FolderX className="text-amber-300"/>
      <h2 className="text-lg text-white font-semibold">{inaccessible
        ? "Project source folder is inaccessible."
        : "Project source folder is unavailable. Restore or reconnect the project source to continue."}</h2>
      <p>Check the configured workspace and folder permissions. The project record and saved conversations are still available.</p>
      <code className="block break-all text-xs text-indigo-300">{project.root_path}</code>
      <button disabled={busy} className="text-cyan-300" onClick={reload}>Check folder again</button>
      {!inaccessible && <>
        <h3 className="border-t border-slate-700 pt-4 font-semibold text-white">Restore project source</h3>
        <p>Choose the original ZIP for <strong>{project.name}</strong>. StackPilot verifies known indexed file hashes. If none exist, your confirmation identifies the archive. A managed copy will be indexed automatically.</p>
        <input aria-label="Original ZIP" type="file" accept=".zip" disabled={busy} onChange={e=>setFile(e.target.files?.[0])}/>
        <label className="block">Type {project.name} to confirm
          <input className="block mt-2 w-full rounded bg-slate-800 p-2" disabled={busy} value={name} onChange={e=>setName(e.target.value)}/>
        </label>
        <button className="rounded-lg bg-indigo-600 px-4 py-2 text-white disabled:opacity-40" disabled={busy || !file || name!==project.name}
          onClick={()=>void restore()}>{busy ? "Validating source…" : "Restore and index"}</button>
        {error && <p className="text-rose-300" role="alert">{error}</p>}
      </>}
    </section>
  </div>;
}
