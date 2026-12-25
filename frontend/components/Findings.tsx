import type { Finding } from "@/lib/types";

const COLORS = {
  critical: "border-alert text-alert",
  high: "border-orange-400 text-orange-400",
  medium: "border-warn text-warn",
  low: "border-sky-400 text-sky-400",
  info: "border-gray-400 text-gray-400",
};
const ORDER = Object.keys(COLORS);

/** The text comes from the agent and from the target. React shows it as plain text, so it can't run as code here. */
export default function Findings({ findings }: { findings: Finding[] }) {
  const worstFirst = findings.toSorted((a, b) => ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity));
  return (
    <section>
      <h2 className="font-semibold">Findings ({findings.length})</h2>
      {!findings.length && (
        <p className="mt-3 text-sm text-gray-400">None yet. The agent only reports what an answer from the target proves.</p>
      )}
      <ul className="mt-3 space-y-3">
        {worstFirst.map((f) => (
          <li key={f.id} className={`border-l-4 bg-panel ${COLORS[f.severity]}`}>
            <details>
              <summary className="cursor-pointer px-4 py-3 text-sm">
                {f.severity} <span className="ml-2 font-semibold text-gray-200">{f.title}</span>
              </summary>
              <dl className="space-y-3 px-4 pb-4 text-sm text-gray-200 [&_dd]:wrap-anywhere [&_dd]:whitespace-pre-wrap [&_dt]:text-gray-400">
                <div>
                  <dt>Where</dt>
                  <dd>{f.endpoint}</dd>
                </div>
                <div>
                  <dt>Proof</dt>
                  <dd className="mt-1 max-h-60 overflow-auto rounded border border-edge bg-ink p-3">{f.evidence}</dd>
                </div>
                <div>
                  <dt>See it yourself</dt>
                  <dd>{f.steps}</dd>
                </div>
                <div>
                  <dt>Fix</dt>
                  <dd>{f.fix}</dd>
                </div>
              </dl>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
