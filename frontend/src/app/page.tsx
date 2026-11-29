"use client";

import { useEffect, useRef, useState } from "react";
import { Bug, CheckCircle2, ExternalLink, GitPullRequest, Loader2, Play, XCircle } from "lucide-react";
import TerminalStream from "@/components/TerminalStream";
import DiffViewer from "@/components/DiffViewer";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const STAGES = ["queued", "cloning", "planned", "reproduced", "patched", "verified"];

export default function DashboardPage() {
  const [repoUrl, setRepoUrl] = useState("");
  const [issueTitle, setIssueTitle] = useState("");
  const [issueBody, setIssueBody] = useState("");
  const [autoPr, setAutoPr] = useState(false);

  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState("idle");
  const [logs, setLogs] = useState<string[]>([]);
  const [diff, setDiff] = useState("");
  const [retryCount, setRetryCount] = useState(0);
  const [prUrl, setPrUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    return () => {
      esRef.current?.close();
    };
  }, []);

  const startStream = (id: string) => {
    esRef.current?.close();
    const es = new EventSource(`${API_URL}/jobs/${id}/stream`);
    esRef.current = es;

    es.addEventListener("log", (ev) => {
      setLogs((prev) => [...prev, ev.data]);
    });

    es.addEventListener("state", (ev) => {
      const data = JSON.parse(ev.data);
      setStatus(data.status);
      setRetryCount(data.retry_count || 0);
      if (data.patch_diff) setDiff(data.patch_diff);
      if (data.pr_url) setPrUrl(data.pr_url);

      if (["verified", "completed", "failed"].includes(data.status)) {
        es.close();
      }
    });

    es.onerror = () => {
      es.close();
    };
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repoUrl.trim() || !issueTitle.trim()) return;

    setSubmitting(true);
    setLogs([]);
    setDiff("");
    setPrUrl("");
    setRetryCount(0);
    setStatus("queued");

    try {
      const res = await fetch(`${API_URL}/jobs/trigger`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_url: repoUrl.trim(),
          issue_title: issueTitle.trim(),
          issue_body: issueBody.trim(),
          auto_pr: autoPr,
        }),
      });
      const data = await res.json();
      setJobId(data.job_id);
      startStream(data.job_id);
    } catch (err) {
      setStatus("failed");
      setLogs([`[error] Failed to trigger job: ${String(err)}`]);
    } finally {
      setSubmitting(false);
    }
  };

  const isRunning = !["idle", "verified", "completed", "failed"].includes(status);

  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-5 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
            <Bug className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">AutoMend</h1>
            <p className="text-xs text-zinc-400">Autonomous Multi-Agent Bug Hunter &amp; Auto-PR Engine</p>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {jobId && <span className="rounded-md bg-zinc-900 px-2.5 py-1 font-mono text-zinc-400">Job: {jobId.slice(0, 8)}</span>}
          <span className="rounded-md bg-zinc-900 px-2.5 py-1 text-zinc-300">Retries: {retryCount}/5</span>
          {prUrl && (
            <a
              href={prUrl}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1 font-medium text-emerald-300 hover:bg-emerald-500/25"
            >
              <GitPullRequest className="h-3.5 w-3.5" />
              View PR
              <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>
      </header>

      <form onSubmit={handleSubmit} className="grid gap-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 md:grid-cols-12">
        <input
          type="url"
          required
          placeholder="https://github.com/owner/repo.git"
          value={repoUrl}
          onChange={(e) => setRepoUrl(e.target.value)}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-emerald-500 focus:outline-none md:col-span-4"
        />
        <input
          type="text"
          required
          placeholder="Issue title (e.g. ZeroDivisionError in calculate_avg)"
          value={issueTitle}
          onChange={(e) => setIssueTitle(e.target.value)}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-emerald-500 focus:outline-none md:col-span-5"
        />
        <label className="flex items-center gap-2 text-xs text-zinc-300 md:col-span-1">
          <input
            type="checkbox"
            checked={autoPr}
            onChange={(e) => setAutoPr(e.target.checked)}
            className="h-4 w-4 rounded border-zinc-700 bg-zinc-950 accent-emerald-500"
          />
          Auto-PR
        </label>
        <button
          type="submit"
          disabled={submitting || isRunning}
          className="flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50 md:col-span-2"
        >
          {submitting || isRunning ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          {isRunning ? "Running" : "Hunt Bug"}
        </button>
        <textarea
          rows={2}
          placeholder="Optional issue description or stack trace..."
          value={issueBody}
          onChange={(e) => setIssueBody(e.target.value)}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-emerald-500 focus:outline-none md:col-span-12"
        />
      </form>

      <section className="flex flex-wrap items-center gap-2">
        {STAGES.map((stage) => {
          const active = status === stage || (status === "completed" && stage === "verified");
          const passed = STAGES.indexOf(status) > STAGES.indexOf(stage) || status === "completed";
          return (
            <div
              key={stage}
              className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium capitalize ${
                active
                  ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-300"
                  : passed
                    ? "border-zinc-700 bg-zinc-900 text-zinc-300"
                    : "border-zinc-800 bg-zinc-950 text-zinc-500"
              }`}
            >
              {passed || (stage === "verified" && active) ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              ) : active ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : null}
              {stage}
            </div>
          );
        })}
        {status === "failed" && (
          <div className="flex items-center gap-1.5 rounded-full border border-rose-500/50 bg-rose-500/15 px-3 py-1 text-xs font-medium text-rose-300">
            <XCircle className="h-3.5 w-3.5" />
            Failed
          </div>
        )}
      </section>

      <section className="grid h-[540px] gap-4 lg:grid-cols-2">
        <TerminalStream logs={logs} isRunning={isRunning} />
        <DiffViewer diff={diff} />
      </section>
    </main>
  );
}
