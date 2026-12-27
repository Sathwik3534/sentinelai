"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useRef, useState } from "react";
import Approval from "@/components/Approval";
import AuditLog from "@/components/AuditLog";
import CloseEngagement from "@/components/engagement/CloseEngagement";
import Gate from "@/components/engagement/Gate";
import styles from "@/components/engagement/room.module.css";
import Runs from "@/components/engagement/Runs";
import Stage from "@/components/engagement/Stage";
import Eye from "@/components/Eye";
import Findings from "@/components/Findings";
import Jump from "@/components/Jump";
import Shell, { ErrorBox } from "@/components/Shell";
import { ApiError, useAuth } from "@/lib/auth";
import { saveReport } from "@/lib/save";
import { moodOf } from "@/lib/story";
import type { Engagement, Finding, Limits, Log, Run } from "@/lib/types";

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
  const [limits, setLimits] = useState<Limits | null>(null);
  const [offline, setOffline] = useState<Error | null>(null); // why the last load failed, until one works again
  const [problem, setProblem] = useState<{ what: string; why: Error } | null>(null); // the last click, if it failed
  const [busy, setBusy] = useState<string | null>(null); // what was clicked, until it's done
  const loading = useRef<object | null>(null);
  const stage = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    const mine = (loading.current = {}); // only the newest load counts, or a slow old one could bring back old news
    try {
      const log = await api<Log>(`${url}/audit`); // first, so the status is never older than what the log says
      const [engagement, runs, findings] = await Promise.all([
        api<Engagement>(url),
        api<Run[]>(`${url}/runs`),
        api<Finding[]>(`${url}/findings`),
      ]);
      if (loading.current !== mine) return;
      setData({ engagement, runs, findings, log });
      setOffline(null);
    } catch (e) {
      if (loading.current !== mine) return;
      setOffline(e as Error);
    }
    loading.current = null;
  }, [api, url]);

  const latest = data?.runs[0];
  const asking = latest?.status === "waiting";
  const active = asking || latest?.status === "running";
  const gone = offline instanceof ApiError && offline.status === 404;
  const repeat = active || (offline !== null && !gone);

  useEffect(() => {
    api<Limits>("/api/limits").then(setLimits, () => {}); // without them, the page only says less
  }, [api]);
  // At the start and whenever you come back to this tab: another one may have started the agent. And once more when a
  // run is over, because its log was asked for before its status and may lack the end.
  useEffect(() => {
    const now = setTimeout(load);
    addEventListener("focus", load);
    return () => {
      clearTimeout(now);
      removeEventListener("focus", load);
    };
  }, [load, active]);
  useEffect(() => {
    if (!repeat) return;
    const timer = setInterval(() => loading.current ?? load(), 2000);
    return () => clearInterval(timer);
  }, [repeat, load]);

  /** `what` names the click, so a failure can say what didn't happen */
  async function act(what: string, path: string, body: object = {}) {
    setBusy(path);
    setProblem(null);
    try {
      await api(path, body);
      stage.current?.focus({ preventScroll: true }); // the button will be gone, and the keyboard would start over
    } catch (e) {
      setProblem({ what, why: e as Error });
    }
    await load();
    setBusy(null);
  }

  async function download() {
    setBusy("report");
    setProblem(null);
    try {
      saveReport(await api<string>(`${url}/report`));
    } catch (e) {
      setProblem({ what: "Downloading the report", why: e as Error });
    }
    setBusy(null);
  }

  if (!data)
    return (
      <div className="grid min-h-[70dvh] place-content-center justify-items-center gap-4 text-dim">
        <Eye mood="asleep" className="h-40 w-96 max-w-full" />
        {!offline ? (
          "Opening the engagement"
        ) : gone ? (
          <ErrorBox message="There is no such engagement in your account." />
        ) : (
          <ErrorBox message={`Can't open the engagement: ${offline.message}. Trying again every 2 seconds.`} />
        )}
        <Link href="/dashboard" className="link">
          All engagements
        </Link>
      </div>
    );

  const { engagement, runs, findings, log } = data;
  const mood = engagement.closed_at ? "asleep" : moodOf(latest, log.events);
  const earlier = engagement.closed_at ? runs : runs.slice(1); // the top of the page is about the newest one
  const stop = `/api/runs/${latest?.id}/stop`;
  const refusal = problem?.why instanceof ApiError && problem.why.status < 500;
  const late = refusal && (problem.why as ApiError).status === 409; // no error, just too late
  return (
    <div className={styles.room}>
      <title>{`${asking ? "Your turn: " : ""}${engagement.name} | SentinelAI`}</title>
      <div className={styles.head}>
        <div className={styles.name}>
          <Link href="/dashboard" className="link text-dim">
            All engagements
          </Link>
          <h1 className="text-3xl wrap-anywhere">{engagement.name}</h1>
          <p className="text-dim">Target {engagement.target}</p>
        </div>
        <div className={styles.tools}>
          {asking && (
            <Jump to="request" className={`${styles.jump} text-you underline decoration-2 underline-offset-4`}>
              See the request
            </Jump>
          )}
          {latest && !engagement.closed_at && (
            <p>
              {latest.steps} of {latest.max_steps} steps.{" "}
              {latest.demo ? "The demo script is free." : `The AI cost about $${latest.cost.toFixed(2)}.`}
            </p>
          )}
          {log.broken_at !== null && (
            <Jump to="log" className="text-guard underline decoration-2 underline-offset-4">
              Someone changed the log or the findings
            </Jump>
          )}
          {active && (
            <button
              disabled={busy === stop} // works at any time, also while something else is on its way
              onClick={() => act("Stopping the agent", stop)}
              className="btn btn-guard px-3.5 py-1.5"
            >
              Stop the agent
            </button>
          )}
          {!engagement.closed_at && (
            <CloseEngagement busy={!!busy} close={() => act("Closing the engagement", `${url}/close`)} />
          )}
        </div>
      </div>

      <Gate events={log.events} status={latest?.status}>
        <Eye
          mood={mood}
          used={latest ? latest.steps / latest.max_steps : 0}
          className="-order-1 mb-5 aspect-[2.07] max-h-80 w-full xl:mx-auto xl:mb-0 xl:h-46 xl:w-95"
        />
        <p role="status" className={`py-4 text-center font-loud text-4xl font-bold xl:py-2.5 ${TINTS[mood]}`}>
          {engagement.closed_at ? "Closed" : wordFor(latest, mood)}
        </p>
        <div id="request" ref={stage} tabIndex={-1} data-active={active || undefined} className={styles.stage}>
          {asking && latest.pending ? (
            <Approval
              key={`${latest.id} ${latest.steps}`}
              request={latest.pending}
              decide={(approve) =>
                act("Sending your answer", `/api/runs/${latest.id}/decision`, { approve, step: latest.steps })
              }
            />
          ) : (
            <Stage engagement={engagement} run={latest} events={log.events}>
              {!active && !engagement.closed_at && (
                <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
                  <button
                    disabled={!!busy}
                    onClick={() => act("Starting the agent", `${url}/runs`)}
                    className="btn btn-you"
                  >
                    Start the agent
                  </button>
                  {limits && (
                    <p className="text-dim">
                      {limits.demo
                        ? "Free. There is no API key, so a demo script takes the agent's place."
                        : `A run stops at about $${limits.max_usd.toFixed(2)}. One expensive step can go over that.`}
                    </p>
                  )}
                </div>
              )}
            </Stage>
          )}

          {/* Lies over the page instead of pushing it down, so no button moves away under the mouse */}
          <div className={`${styles.notice} bg-void [&_p]:my-0`}>
            <div role="status">
              {late && !offline && !asking && (
                <p className="border-l-4 border-chrome bg-hull py-3 pr-16 pl-4">
                  {problem.why.message}. This page is up to date again.
                </p>
              )}
            </div>
            <div className="[&_p]:pr-16">
              <ErrorBox
                message={
                  problem && !late ? `${problem.what} failed: ${problem.why.message}.${refusal ? "" : " Try again."}` : null
                }
              />
            </div>
            {problem && !(late && (offline || asking)) && (
              <button onClick={() => setProblem(null)} className="link absolute top-3 right-4 cursor-pointer">
                OK
              </button>
            )}
            <ErrorBox
              message={
                gone
                  ? "This engagement doesn't exist any more. What you see here is old."
                  : offline
                    ? `This page may be out of date: ${offline.message}. It tries again every 2 seconds.`
                    : null
              }
            />
          </div>
        </div>
      </Gate>

      <div className={styles.under} data-quiet={asking || undefined}>
        <div className={styles.findings}>
          <Findings findings={findings} />
          {latest && (
            <button aria-disabled={!!busy} onClick={() => busy || download()} className="btn mt-4">
              Download report
            </button>
          )}
        </div>
        <div id="log" tabIndex={-1} className={styles.log}>
          <AuditLog log={log} />
        </div>
        {earlier.length > 0 && (
          <div className={styles.runs}>
            <Runs title={engagement.closed_at ? "Runs" : "Earlier runs"} runs={earlier} />
          </div>
        )}
      </div>
    </div>
  );
}

// The word has the colour of the eye
const TINTS = { asleep: "text-dim", calm: "", busy: "text-agent", asking: "text-you", alarm: "text-guard" };

function wordFor(run: Run | undefined, mood: string) {
  if (!run) return "Asleep";
  if (run.status === "running") return mood === "alarm" ? "Blocked" : "Working";
  return { waiting: "Your turn", done: "Done", failed: "Failed", stopped: "Stopped" }[run.status];
}
