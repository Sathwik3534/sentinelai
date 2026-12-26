import Plus from "@/components/engagement/Plus";
import Quote from "@/components/Quote";
import type { Run } from "@/lib/types";

export default function Runs({ title, runs }: { title: string; runs: Run[] }) {
  return (
    <section className="@container">
      <h2 className="text-2xl">{title}</h2>
      <ul className="mt-4 divide-y divide-seam border-y border-seam">
        {runs.map((run) => {
          const row = (
            <span className="flex flex-1 flex-wrap gap-x-4 gap-y-0.5 [&>*]:min-w-28">
              <b>{run.status[0].toUpperCase() + run.status.slice(1)}</b>
              <span>
                {run.steps} of {run.max_steps} steps
              </span>
              <span>{run.demo ? "Free demo" : `About $${run.cost.toFixed(2)}`}</span>
              <time dateTime={run.started_at} className="text-dim">
                {new Date(run.started_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
              </time>
            </span>
          );
          if (!run.summary) return <li key={run.id} className="flex py-3.5">{row}</li>;
          return (
            <li key={run.id}>
              <details className="group">
                <summary className="flex items-center gap-4 py-3.5 hover:bg-hull">
                  {row}
                  <Plus />
                </summary>
                <div className="pb-5 wrap-anywhere">
                  {/* The agent sums up a run that's done. Why one failed is written by us. */}
                  {run.status === "done" ? <Quote block>{run.summary}</Quote> : run.summary}
                </div>
              </details>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
