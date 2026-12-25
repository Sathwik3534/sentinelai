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

export type Run = {
  id: string;
  status: "running" | "waiting" | "done" | "failed" | "stopped";
  demo: boolean;
  pending: PendingRequest | null;
  steps: number;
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

export type LogEntry = {
  seq: number;
  at: string;
  actor: string;
  action: string;
  detail: Record<string, string | number | boolean>;
};

export type Log = { broken_at: number | null; events: LogEntry[] };
