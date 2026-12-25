import type { Log, LogEntry } from "@/lib/types";

function describe({ action, detail: d }: LogEntry): string {
  switch (action) {
    case "engagement created":
      return `Engagement created for ${d.target}`;
    case "run started":
      return d.demo ? "Demo run started" : "Run started";
    case "path search":
      return "Tried common paths";
    case "request":
      return `Sent ${d.method} ${d.url}`;
    case "answer":
      if (d.status) return `The target answered ${d.status}`;
      return "found" in d ? `Found ${d.found} paths` : `No answer: ${d.error ?? d.blocked}`;
    case "approval needed":
      return `Asked you to approve ${d.method} ${d.url}`;
    case "approved":
      return `You approved ${d.method} ${d.url}`;
    case "declined":
      return `You declined ${d.method} ${d.url}`;
    case "blocked":
      return `Blocked ${d.tool}: ${d.reason}`;
    case "finding":
      return `Reported: ${d.title}`;
    default:
      return action[0].toUpperCase() + action.slice(1);
  }
}

const COLORS: Record<string, string> = { blocked: "text-alert", "approval needed": "text-warn", finding: "text-signal" };

export default function AuditLog({ log }: { log: Log }) {
  return (
    <section>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Log</h2>
        {log.broken_at === null ? (
          <span className="text-sm text-signal">Unchanged since it was written</span>
        ) : (
          <span role="alert" className="text-sm text-alert">
            Someone changed this log. Entry {log.broken_at} is the first that doesn&apos;t match.
          </span>
        )}
      </div>
      <ol reversed className="mt-3 divide-y divide-edge border-y border-edge text-sm">
        {log.events.toReversed().map((e) => (
          <li key={e.seq} className="py-2">
            <details>
              <summary className="flex cursor-pointer gap-3">
                <time dateTime={e.at} className="shrink-0 text-gray-500">
                  {new Date(e.at).toLocaleTimeString()}
                </time>
                <span className={`min-w-0 wrap-anywhere ${COLORS[e.action] ?? ""}`}>{describe(e)}</span>
              </summary>
              <pre className="mt-2 max-h-60 overflow-auto rounded border border-edge bg-ink p-3 text-xs wrap-anywhere whitespace-pre-wrap text-gray-400">
                {`Entry ${e.seq}, ${new Date(e.at).toLocaleString()}\n${JSON.stringify(e.detail, null, 2)}`}
              </pre>
            </details>
          </li>
        ))}
      </ol>
    </section>
  );
}
