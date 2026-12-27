import type { LogEntry, Run } from "./types";

export type Who = "you" | "agent" | "guard" | "target";

/** One log entry as a sentence. `say` is ours, `quote` holds words from the agent or the target (see Quote.tsx). */
export type Line = { who: Who; say: string; quote?: string };

export function tell({ action, detail: d }: LogEntry): Line {
  const request = `${d.method} ${d.url}`;
  switch (action) {
    case "engagement created":
      return { who: "you", say: "created this engagement" };
    case "engagement closed":
      return { who: "you", say: "closed this engagement" };
    case "run started":
      return { who: "you", say: d.demo ? "started the demo script" : "started the agent" };
    case "run stopped":
      return { who: "you", say: "stopped the agent" };
    case "approved":
      return { who: "you", say: "approved", quote: request };
    case "declined":
      return { who: "you", say: "declined", quote: request };
    case "path search":
      return { who: "agent", say: "tried a list of common paths" };
    case "request":
      return { who: "agent", say: "sent", quote: request };
    case "approval needed":
      return { who: "agent", say: "asked you to approve", quote: request };
    case "finding":
      return { who: "agent", say: `reported a ${d.severity} problem:`, quote: String(d.title) };
    case "run done":
      return { who: "agent", say: `finished after ${d.steps} steps` };
    case "run failed":
      return { who: "guard", say: `ended the run: ${d.summary ?? d.reason}` };
    case "blocked":
      return { who: "guard", say: "blocked", quote: `${d.tool}: ${d.reason}` };
    case "answer":
      if (d.status) return { who: "target", say: "answered", quote: String(d.status) };
      if ("found" in d) return { who: "target", say: `has ${d.found} of these paths` };
      if (d.blocked) return { who: "guard", say: "blocked", quote: String(d.blocked) };
      return { who: "target", say: "didn't answer:", quote: String(d.error) };
    default:
      return { who: "agent", say: action };
  }
}

/** The way every request takes. The agent asks, the guard checks, you decide, the runner sends, the target answers. */
export const STOPS = ["agent", "guard", "you", "runner", "target"] as const;

/** Where the latest request is right now. */
export function whereIs(events: LogEntry[], status?: Run["status"]): { stop: (typeof STOPS)[number]; held: boolean } {
  const last = events.at(-1);
  if (status === "waiting" || last?.action === "approval needed") return { stop: "you", held: true };
  if (last && tell(last).who === "guard") return { stop: "guard", held: true };
  if (last?.action === "approved") return { stop: "runner", held: false };
  if (last?.action === "request" || last?.action === "path search") return { stop: "target", held: false };
  return { stop: "agent", held: false };
}

/**
 * The door to the target (see Gate.tsx). It follows the log, not the click on "Approve", so the page never claims more
 * than what really happened.
 */
export function doorIsOpen(events: LogEntry[], status?: Run["status"]) {
  const { stop } = whereIs(events, status);
  return status === "running" && (stop === "runner" || stop === "target");
}

/** Whether the latest request got no answer. When a run ends before it comes, nobody knows if the request arrived. */
export function unanswered(events: LogEntry[]) {
  const last = events.findLast(({ action }) => ["request", "path search", "answer"].includes(action));
  return last !== undefined && last.action !== "answer";
}

/** What the Sentinel looks like (see Eye.tsx). */
export function moodOf(run: Pick<Run, "status"> | undefined, events: LogEntry[]) {
  if (!run || run.status === "stopped") return "asleep";
  if (run.status === "waiting") return "asking";
  if (run.status === "failed") return "alarm";
  if (run.status === "done") return "calm";
  return whereIs(events).stop === "guard" ? "alarm" : "busy";
}
