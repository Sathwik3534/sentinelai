import type { Mood } from "@/components/Eye";
import type { ListedEngagement } from "@/lib/types";

/** The most urgent thing in all engagements: what the eye shows, and the same in words. */
export function overall(list: ListedEngagement[]): { mood: Mood; say: string } {
  const open = list.filter((e) => !e.closed_at);
  const count = (status: ListedEngagement["status"]) => open.filter((e) => e.status === status).length;
  const engagements = (n: number) => (n === 1 ? "One engagement is" : `${n} engagements are`);

  if (count("waiting")) return { mood: "asking", say: `${engagements(count("waiting"))} waiting for you` };
  if (count("running")) return { mood: "busy", say: `${engagements(count("running"))} running` };
  if (count("failed") === 1) return { mood: "alarm", say: "One run failed" };
  if (count("failed")) return { mood: "alarm", say: `${count("failed")} runs failed` };
  return { mood: count("done") ? "calm" : "asleep", say: "Nothing is running" };
}
