import Plus from "@/components/engagement/Plus";
import Quote from "@/components/Quote";
import Severity, { LEVELS } from "@/components/Severity";
import type { Finding } from "@/lib/types";

/** Everything in a finding was written by the agent or the target, so all of it is a quote. */
export default function Findings({ findings }: { findings: Finding[] }) {
  const worstFirst = findings.toSorted((a, b) => LEVELS.indexOf(a.severity) - LEVELS.indexOf(b.severity));
  return (
    <section className="@container">
      <h2 className="text-2xl">Findings</h2>
      {!findings.length && (
        <p className="mt-3 max-w-prose text-dim">
          None yet. The agent has to quote an answer from the target as proof.
        </p>
      )}
      {findings.length > 0 && (
        <ul className="plate mt-4 divide-y divide-seam overflow-clip">
          {worstFirst.map((f) => (
            <li key={f.id}>
              <details className="group">
                <summary className="flex items-baseline gap-4 px-5 py-4 hover:bg-seam/30 focus-visible:-outline-offset-2">
                  <span className="grid min-w-0 flex-1 items-baseline gap-x-4 gap-y-1 @md:grid-cols-[7.5rem_1fr]">
                    <Severity level={f.severity} />
                    <span className="min-w-0">
                      <Quote>{f.title}</Quote>
                    </span>
                  </span>
                  <Plus />
                </summary>
                <dl className="grid gap-x-4 gap-y-1 px-5 pb-6 @md:grid-cols-[7.5rem_1fr] @md:gap-y-5 [&_dd]:min-w-0 [&_dd]:whitespace-pre-wrap [&_dt]:text-dim">
                  <dt>Where</dt>
                  <dd>
                    <Quote>{f.endpoint}</Quote>
                  </dd>
                  <dt>Proof</dt>
                  <dd>
                    <Quote block>{f.evidence}</Quote>
                  </dd>
                  <dt>See it yourself</dt>
                  <dd>
                    <Quote>{f.steps}</Quote>
                  </dd>
                  <dt>Fix</dt>
                  <dd>
                    <Quote>{f.fix}</Quote>
                  </dd>
                </dl>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
