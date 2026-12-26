import type { LogEntry } from "@/lib/types";

// A request that the guard blocks has no entry of its own. The block is all there is of it.
const STEPS = ["run started", "path search", "request", "approval needed", "blocked"];

/** The agent's latest step, and the newest entry if something came after it */
export function latestStep(events: LogEntry[]) {
  const step = events.findLast((e) => STEPS.includes(e.action));
  const last = events.at(-1);
  return { step, after: last === step ? undefined : last };
}
