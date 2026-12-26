"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import NewEngagement from "@/components/dashboard/NewEngagement";
import { overall } from "@/components/dashboard/overall";
import Eye from "@/components/Eye";
import Severity, { LEVELS } from "@/components/Severity";
import { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import type { ListedEngagement } from "@/lib/types";
import rack from "./rack.module.css";

const STATES = {
  waiting: "Waiting for you",
  running: "Running",
  done: "Done",
  failed: "Failed",
  stopped: "Stopped",
  new: "Not started yet",
  closed: "Closed",
};

export default function Engagements() {
  const { api } = useAuth();
  const [list, setList] = useState<ListedEngagement[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let next: ReturnType<typeof setTimeout>;
    let left = false;
    async function load() {
      let again = true;
      try {
        const fresh = await api<ListedEngagement[]>("/api/engagements");
        again = fresh.some((e) => e.status === "running" || e.status === "waiting");
        setList(fresh);
        setFailed(false);
      } catch {
        setFailed(true);
      }
      if (left) return;
      clearTimeout(next);
      if (again) next = setTimeout(load, 4000);
    }
    load();
    addEventListener("focus", load); // another tab may have started the agent
    return () => {
      left = true;
      clearTimeout(next);
      removeEventListener("focus", load);
    };
  }, [api]);

  const { mood, say } = list
    ? overall(list)
    : ({ mood: "asleep", say: failed ? "Your engagements can't be loaded" : "Loading your engagements" } as const);
  const isNew = list?.length === 0;
  const total = (level: (typeof LEVELS)[number]) => list?.reduce((sum, e) => sum + (e.findings[level] ?? 0), 0);

  return (
    <>
      <title>{`${mood === "asking" ? "Your turn" : "Engagements"} | SentinelAI`}</title>
      <div className="flex flex-col-reverse gap-x-10 gap-y-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div role="status">
            <h1 className={`max-w-2xl text-4xl sm:text-5xl xl:text-6xl ${list || failed ? "" : rack.late}`}>
              {isNew ? "Create your first engagement" : say}
            </h1>
          </div>
          {isNew && (
            <p className="mt-4 max-w-xl text-lg text-pretty">
              Then you start the agent. It looks for security holes in its target and opens pages on its own. It asks
              you before it sends anything else, and it can&apos;t reach anything outside the lab.
            </p>
          )}
          {!!list?.length && (
            <div className="mt-6 text-dim">
              Found so far
              <p className="mt-1 flex flex-wrap gap-x-5 gap-y-0.5 text-chrome">
                <Found findings={Object.fromEntries(LEVELS.map((level) => [level, total(level)]))} />
              </p>
            </div>
          )}
        </div>
        <Eye mood={mood} className="h-40 w-full shrink-0 sm:h-56 lg:h-64 lg:w-104 xl:w-128" />
      </div>
      <ErrorBox
        message={
          failed
            ? `The server isn't answering${list ? ", so this page may be out of date" : ""}. ` +
              "Check that it's running. The page tries again every few seconds."
            : null
        }
      />

      {isNew && (
        <div className={`mt-10 ${rack.rack}`}>
          <div className={rack.slot}>
            <NewEngagement />
          </div>
        </div>
      )}
      {!!list?.length && (
        <section className="mt-10">
          <h2 className="text-2xl">Engagements</h2>
          <div className={`mt-4 ${rack.rack}`}>
            <div className={rack.slot}>
              <button aria-expanded={adding} onClick={() => setAdding(!adding)} className={rack.open}>
                New engagement
              </button>
              {adding && <NewEngagement autoFocus quiet={mood === "asking"} />}
            </div>
            <ul>
              {list.map((e) => {
                const state = e.closed_at ? "closed" : (e.status ?? "new");
                return (
                  <li key={e.id} data-state={state} className={rack.cartridge}>
                    <p className={rack.state}>{STATES[state]}</p>
                    <div>
                      <Link
                        href={`/engagements/${e.id}`}
                        className={`font-semibold wrap-anywhere after:absolute after:inset-0 ${state === "waiting" ? "text-2xl" : "text-lg"}`}
                      >
                        {e.name}
                      </Link>
                      <p className="text-sm text-balance text-dim wrap-anywhere">
                        {e.target}, {e.closed_at ? "closed on" : "open since"}{" "}
                        {new Date(e.closed_at ?? e.created_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
                      </p>
                    </div>
                    <p className={rack.found}>{e.status && <Found findings={e.findings} />}</p>
                  </li>
                );
              })}
            </ul>
          </div>
        </section>
      )}
    </>
  );
}

// Written out, because Tailwind only finds complete class names
const COLUMNS = ["xl:col-start-1", "xl:col-start-2", "xl:col-start-3", "xl:col-start-4", "xl:col-start-5"];

function Found({ findings }: { findings: ListedEngagement["findings"] }) {
  if (!LEVELS.some((level) => findings[level])) return <span className="col-span-full text-dim">No findings</span>;
  return LEVELS.map((level, i) =>
    findings[level] ? (
      <span key={level} className={`inline-flex gap-2 ${COLUMNS[i]}`}>
        <b>{findings[level]}</b> <Severity level={level} />
      </span>
    ) : null,
  );
}
