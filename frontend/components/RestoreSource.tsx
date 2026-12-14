"use client";

import { FolderX } from "lucide-react";
import { type ProjectApiItem } from "@/lib/api";

export function RestoreSource({ project, inaccessible, reload }: {
  project: ProjectApiItem; inaccessible: boolean; reload: () => void;
}) {
  return <div className="w-full overflow-auto p-8">
    <section className="mx-auto max-w-xl space-y-4 rounded-2xl border border-slate-700 bg-slate-900 p-6 text-sm text-slate-300">
      <FolderX className="text-amber-300"/>
      <h2 className="text-lg text-white font-semibold">{inaccessible
        ? "Project source folder is inaccessible."
        : "Project source folder is unavailable. Restore or reconnect the project source to continue."}</h2>
      <p>Check the configured workspace and folder permissions. The project record and saved conversations are still available.</p>
      <code className="block break-all text-xs text-indigo-300">{project.root_path}</code>
      <button className="text-cyan-300" onClick={reload}>Check folder again</button>
    </section>
  </div>;
}
