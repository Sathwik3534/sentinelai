"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import Approval from "@/components/Approval";
import AuditLog from "@/components/AuditLog";
import Findings from "@/components/Findings";
import Shell, { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import type { Engagement, Finding, Log, Run } from "@/lib/types";

export default function EngagementPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <Shell>
      <View key={id} url={`/api/engagements/${encodeURIComponent(id)}`} />
    </Shell>
  );
}

type Data = { engagement: Engagement; runs: Run[]; findings: Finding[]; log: Log };

function View({ url }: { url: string }) {
  const { api } = useAuth();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [engagement, runs, findings, log] = await Promise.all([
        api<Engagement>(url),
        api<Run[]>(`${url}/runs`),
        api<Finding[]>(`${url}/findings`),
        api<Log>(`${url}/audit`),
      ]);
      setData({ engagement, runs, findings, log });
    } catch (e) {
      setError((e as Error).message);
    }
  }, [api, url]);

  const latest = data?.runs[0];
  const active = latest?.status === "running" || latest?.status === "waiting";

  useEffect(() => {
    const first = setTimeout(load);
    const repeat = active ? setInterval(load, 2000) : undefined;
    return () => {
      clearTimeout(first);
      clearInterval(repeat);
    };
  }, [active, load]);

  async function act(path: string, body: object = {}) {
    setBusy(true);
    setError(null);
    try {
      await api(path, body);
    } catch (e) {
      setError((e as Error).message);
    }
    await load();
    setBusy(false);
  }

  async function download() {
    try {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([await api<string>(`${url}/report`)], { type: "text/markdown" }));
      link.download = "sentinelai-report.md";
      link.click();
      URL.revokeObjectURL(link.href);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!data) return error ? <ErrorBox message={error} /> : <p className="text-sm text-gray-400">Loading…</p>;
  const { engagement, runs, findings, log } = data;

  return (
    <>
      <Link href="/dashboard" className="text-sm text-gray-400 hover:text-signal">
        All engagements
      </Link>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold wrap-anywhere">{engagement.name}</h1>
          <p className="mt-1 text-sm text-gray-400">
            Target {engagement.target}
            {engagement.closed_at && `, closed on ${new Date(engagement.closed_at).toLocaleDateString()}`}
          </p>
        </div>
        {!engagement.closed_at && (
          <div className="flex gap-3">
            {active ? (
              <button disabled={busy} onClick={() => act(`/api/runs/${latest.id}/stop`)} className="btn hover:border-alert">
                Stop the agent
              </button>
            ) : (
              <button disabled={busy} onClick={() => act(`${url}/runs`)} className="btn btn-main">
                Start the agent
              </button>
            )}
            <button
              disabled={busy}
              onClick={() => {
                const text = "Close this engagement? The agent can't be started here again. Findings and log stay.";
                if (window.confirm(text)) act(`${url}/close`);
              }}
              className="btn hover:border-alert"
            >
              Close engagement
            </button>
          </div>
        )}
      </div>
      <ErrorBox message={error} />

      <div className="mt-8 grid gap-10 lg:grid-cols-2">
        <div className="min-w-0 space-y-8">
          {latest?.status === "waiting" && latest.pending && (
            <Approval
              key={latest.steps}
              request={latest.pending}
              decide={(approve) => act(`/api/runs/${latest.id}/decision`, { approve, step: latest.steps })}
            />
          )}
          <Findings findings={findings} />
          <button disabled={busy} onClick={download} className="btn">
            Download report
          </button>
          <Runs runs={runs} />
        </div>
        <div className="min-w-0">
          <AuditLog log={log} />
        </div>
      </div>
    </>
  );
}

function Runs({ runs }: { runs: Run[] }) {
  if (!runs.length) return null;
  return (
    <section>
      <h2 className="font-semibold">Runs</h2>
      <ul className="mt-3 divide-y divide-edge border-y border-edge text-sm">
        {runs.map((run) => (
          <li key={run.id} className="space-y-2 py-3">
            <p role="status">
              <span className={run.status === "failed" ? "text-alert" : run.status === "waiting" ? "text-warn" : "text-signal"}>
                {run.status === "waiting" ? "waiting for you" : run.status}
              </span>{" "}
              <span className="text-gray-400">
                after {run.steps} {run.steps === 1 ? "step" : "steps"}
                {run.demo ? ", demo script without AI" : `, about $${run.cost.toFixed(2)}`}, started{" "}
                {new Date(run.started_at).toLocaleString()}
              </span>
            </p>
            {run.summary && <p className="break-words whitespace-pre-wrap">{run.summary}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}
