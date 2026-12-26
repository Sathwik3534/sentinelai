import type { Log, LogEntry } from "@/lib/types";

export type Link = { seq: number; torn: boolean; entry?: LogEntry };

/** The log as links of a chain, newest first. Nothing holds from the first entry that doesn't match on. */
export function chain({ broken_at, events }: Log): Link[] {
  const links: Link[] = events.map((entry) => ({
    seq: entry.seq,
    torn: broken_at !== null && entry.seq >= broken_at,
    entry,
  }));
  if (broken_at !== null && !events.some((entry) => entry.seq === broken_at)) {
    links.push({ seq: broken_at, torn: true });
  }
  return links.sort((a, b) => b.seq - a.seq);
}
