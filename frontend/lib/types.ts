export type Engagement = { id: string; name: string; target: string; created_at: string; closed_at: string | null };

/** A request that waits for a yes or no. This is exactly what will be sent. */
export type PendingRequest = {
  method: string;
  url: string;
  body: string;
  content_type: string;
  token: string;
  why: string;
};

export type Limits = { demo: boolean; max_steps: number; max_usd: number };

export type Run = {
  id: string;
  status: "running" | "waiting" | "done" | "failed" | "stopped";
  demo: boolean;
  pending: PendingRequest | null;
  steps: number;
  max_steps: number;
  cost: number;
  summary: string | null;
  started_at: string;
};

export type Finding = {
  id: string;
  title: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  endpoint: string;
  evidence: string;
  steps: string;
  fix: string;
};

/** The list also says how each engagement is doing. */
export type ListedEngagement = Engagement & {
  status: Run["status"] | null; // of its newest run
  findings: Partial<Record<Finding["severity"], number>>;
};

export type LogEntry = {
  seq: number;
  at: string;
  actor: string;
  action: string;
  detail: Record<string, string | number | boolean>;
};

export type Log = { broken_at: number | null; events: LogEntry[] };

/** What the helper suggests. Nothing happens until someone clicks on it, see Suggestion.tsx. */
export type HelperButton = {
  action: "open" | "start" | "stop" | "report" | "create";
  engagement_id: string | null;
  name: string;
  start: boolean; // only for "create": start the agent right away
};

export type HelperAnswer = { text: string; buttons: HelperButton[]; demo: boolean; cost: number };
