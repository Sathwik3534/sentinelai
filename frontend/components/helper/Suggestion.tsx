import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import Quote from "@/components/Quote";
import { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import { saveReport } from "@/lib/save";
import type { Engagement, HelperButton, Limits, Run } from "@/lib/types";

// The helper only picks one of these. The words are ours, so a button can't pretend to do something else.
const WORDS = {
  open: "Open",
  start: "Start the agent in",
  stop: "Stop the agent in",
  report: "Download the report of",
  create: "Create",
};

/** Something the helper suggests. It happens here, after a click and with your own login. */
export default function Suggestion({ button, limits }: { button: HelperButton; limits: Limits | null }) {
  const { api } = useAuth();
  const router = useRouter();
  const [state, setState] = useState<"busy" | "done" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const self = useRef<HTMLButtonElement>(null);
  const { action, name } = button;
  const starts = action === "start" || button.start;

  async function press() {
    if (state) return;
    setState("busy");
    setProblem(null);
    let failed = WORDS[action].toLowerCase();
    let id = button.engagement_id;
    try {
      if (action === "report") {
        saveReport(await api<string>(`/api/engagements/${id}/report`));
        return setState(null);
      }
      if (action === "stop") {
        const [run] = await api<Run[]>(`/api/engagements/${id}/runs`);
        await api(`/api/runs/${run.id}/stop`, {});
      }
      if (action === "create") {
        const [target] = await api<string[]>("/api/targets"); // shortcut: the first one. The lab has only one so far.
        id = (await api<Engagement>("/api/engagements", { name, target })).id;
        setState("done"); // a second click would create a second one, even if the agent can't start now
      }
      router.push(`/engagements/${id}`);
      if (starts) {
        failed = "start the agent";
        await api(`/api/engagements/${id}/runs`, {});
      }
      setState(action === "open" ? null : "done");
      dispatchEvent(new Event("focus")); // the page behind loads again, as if you had come back to it
      const panel = self.current?.closest("dialog");
      if (panel?.matches(":modal")) panel.close(); // it covers the page that you want to see now
    } catch (e) {
      setProblem(`Couldn't ${failed.replace(/ (in|of)$/, "")}: ${(e as Error).message}.`);
      setState((now) => (now === "done" ? now : null));
    }
  }

  return (
    <div className="mt-2.5">
      <button
        ref={self}
        aria-disabled={!!state}
        onClick={press}
        className="btn w-full justify-between border-you px-3.5 py-2 text-left leading-snug"
      >
        <span>
          {WORDS[action]} <Quote>{name}</Quote>
          {button.start && " and start the agent"}
        </span>
        {state === "done" && !problem && <span>Done</span>}
      </button>
      {starts && !state && limits && (
        <p className="mt-1.5 text-sm text-dim">
          {limits.demo
            ? "Free, because a demo script takes the agent's place."
            : `A run stops at about $${limits.max_usd.toFixed(2)}. One expensive step can go over that.`}
        </p>
      )}
      <ErrorBox message={problem} />
    </div>
  );
}
