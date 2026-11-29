"use client";

import { useEffect, useRef } from "react";
import { Terminal } from "lucide-react";

interface TerminalStreamProps {
  logs: string[];
  isRunning: boolean;
}

function getLineColor(line: string): string {
  if (line.startsWith("[error]")) return "text-rose-400";
  if (line.startsWith("[planner]")) return "text-sky-400";
  if (line.startsWith("[reproducer]")) return "text-amber-300";
  if (line.startsWith("[coder]")) return "text-violet-300";
  if (line.startsWith("[verifier]")) return "text-emerald-400";
  if (line.startsWith("[system]")) return "text-zinc-300";
  return "text-zinc-400";
}

export default function TerminalStream({ logs, isRunning }: TerminalStreamProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  return (
    <div className="flex h-full flex-col rounded-xl border border-zinc-800 bg-zinc-950 shadow-inner">
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-2.5">
        <div className="flex items-center gap-2 text-xs font-medium text-zinc-300">
          <Terminal className="h-4 w-4 text-emerald-400" />
          <span>Live Agent Sandbox Logs</span>
        </div>
        {isRunning && (
          <span className="flex items-center gap-1.5 text-xs text-emerald-400">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
            Streaming
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 font-mono text-xs leading-relaxed">
        {logs.length === 0 ? (
          <p className="text-zinc-500">Waiting for job execution...</p>
        ) : (
          logs.map((line, idx) => (
            <div key={idx} className={`whitespace-pre-wrap break-words py-0.5 ${getLineColor(line)}`}>
              <span className="mr-2 select-none text-zinc-600">{String(idx + 1).padStart(3, "0")}</span>
              {line}
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
