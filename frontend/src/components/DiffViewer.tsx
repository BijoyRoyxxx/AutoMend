"use client";

import { FileDiff } from "lucide-react";

interface DiffViewerProps {
  diff: string;
}

function getDiffLineStyle(line: string): string {
  if (line.startsWith("+++") || line.startsWith("---")) {
    return "bg-zinc-900 font-semibold text-zinc-200";
  }
  if (line.startsWith("@@")) {
    return "bg-sky-950/60 text-sky-300";
  }
  if (line.startsWith("+")) {
    return "bg-emerald-950/50 text-emerald-300";
  }
  if (line.startsWith("-")) {
    return "bg-rose-950/50 text-rose-300";
  }
  if (line.startsWith("diff --git")) {
    return "mt-2 border-t border-zinc-800 pt-2 font-semibold text-amber-300";
  }
  return "text-zinc-300";
}

export default function DiffViewer({ diff }: DiffViewerProps) {
  const lines = diff ? diff.split("\n") : [];

  return (
    <div className="flex h-full flex-col rounded-xl border border-zinc-800 bg-zinc-950">
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2.5">
        <div className="flex items-center gap-2 text-xs font-medium text-zinc-300">
          <FileDiff className="h-4 w-4 text-sky-400" />
          <span>Generated Unified Patch Diff</span>
        </div>
        {diff && (
          <span className="text-xs text-zinc-500">{lines.length} lines</span>
        )}
      </div>

      <div className="flex-1 overflow-auto p-3 font-mono text-xs leading-relaxed">
        {!diff ? (
          <p className="p-2 text-zinc-500">No patch generated yet.</p>
        ) : (
          lines.map((line, idx) => (
            <div key={idx} className={`whitespace-pre px-2 py-0.5 ${getDiffLineStyle(line)}`}>
              {line || " "}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
