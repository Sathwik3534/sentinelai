import type { Finding, Log, PendingRequest, Run } from "@/lib/types";

export type Recording = { request: PendingRequest; findings: Finding[]; log: Log };
type Runs = Record<"approved" | "declined", Recording>;

/** What the stage shows once `shown` log entries are out. `yes` is the visitor's answer, null until there is one. */
export function scene({ approved, declined }: Runs, shown: number, yes: boolean | null) {
  const question = approved.log.events.findIndex((e) => e.action === "approval needed") + 1;
  // Both recordings begin the same. Always using one beginning keeps the times in the log from jumping at the answer.
  const script = approved.log.events.slice(0, question);
  if (yes !== null) script.push(...(yes ? approved : declined).log.events.slice(question));

  const events = script.slice(0, shown);
  const reported = events.filter((e) => e.action === "finding").map((e) => e.detail.title);
  const findings = approved.findings.filter((f) => reported.includes(f.title));
  let status: Run["status"] | undefined;
  if (shown) status = shown < script.length ? "running" : yes === null ? "waiting" : "done";
  return { question, status, events, findings };
}
