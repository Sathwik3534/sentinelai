import { STOPS, whereIs } from "@/lib/story";
import type { LogEntry, Run } from "@/lib/types";

const LABELS = {
  agent: ["Agent", "asks"],
  guard: ["Guard", "checks"],
  you: ["You", "decide"],
  runner: ["Runner", "sends"],
  target: ["Target", "answers"],
};

/** The way of a request, and where the latest one is right now. Its look is in globals.css. */
export default function Route({ events, status }: { events: LogEntry[]; status?: Run["status"] }) {
  const active = status === "running" || status === "waiting";
  const { stop, held } = whereIs(events, status);
  return (
    <ol className="route" data-stop={active ? stop : undefined} data-held={active && held ? "" : undefined}>
      {STOPS.map((name) => (
        <li key={name} data-name={name} aria-current={active && name === stop ? "step" : undefined}>
          <span className="font-loud font-semibold">{LABELS[name][0]}</span>
          <span className="text-sm text-dim">{LABELS[name][1]}</span>
        </li>
      ))}
    </ol>
  );
}
