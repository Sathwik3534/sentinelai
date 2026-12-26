import { Told } from "@/components/AuditLog";
import { latestStep } from "@/components/engagement/step";
import Quote from "@/components/Quote";
import type { Engagement, LogEntry, Run } from "@/lib/types";

/** What stands beside the eye while no request waits for a decision */
export default function Stage({
  engagement,
  run,
  events,
  children,
}: {
  engagement: Engagement;
  run?: Run;
  events: LogEntry[];
  children?: React.ReactNode;
}) {
  return (
    <section className="plate flex flex-col items-start gap-3 p-5 sm:p-6">
      {engagement.closed_at ? (
        <>
          <h2 className="text-2xl">This engagement is closed</h2>
          <p>
            You closed it on {new Date(engagement.closed_at).toLocaleDateString(undefined, { dateStyle: "long" })}. The
            agent can&apos;t be started here again. Findings and log stay.
          </p>
        </>
      ) : !run ? (
        <>
          <h2 className="text-2xl">What the agent will do</h2>
          <p>
            It looks for security holes in {engagement.target}. It opens pages and reads the answers on its own, and it
            can&apos;t reach any other address.
          </p>
          <p>
            Every POST, PUT, PATCH and DELETE request waits for your yes. Opening a page (GET) doesn&apos;t, and on a
            badly built site even that can change something.
          </p>
          <p>It ends when it&apos;s done or out of steps, and you can stop it at any time.</p>
        </>
      ) : run.status === "done" ? (
        <>
          <h2 className="text-2xl">The agent&apos;s summary</h2>
          <div className="w-full">
            <Quote block>{run.summary ?? ""}</Quote>
          </div>
        </>
      ) : run.status === "failed" ? (
        <>
          <h2 className="text-2xl">Why the run failed</h2>
          <p className="wrap-anywhere">{run.summary}</p>
        </>
      ) : run.status === "stopped" ? (
        <>
          <h2 className="text-2xl">You stopped the agent</h2>
          <p>
            It sends nothing more. Only a request that was already on its way can still arrive. Findings and log stay.
          </p>
        </>
      ) : (
        <Now events={events} />
      )}
      {children}
    </section>
  );
}

/** The agent's latest request, and what came of it so far */
function Now({ events }: { events: LogEntry[] }) {
  const { step, after } = latestStep(events);
  const blocked = step?.action === "blocked";
  return (
    <>
      <h2 className="text-2xl">Right now</h2>
      {step && (
        <div className="text-lg">
          <Told entry={step} />
          {(blocked || step.detail.why) && (
            <p className="text-base text-dim">
              {blocked ? "The agent asked for" : "Its reason:"}{" "}
              <Quote>{String(blocked ? step.detail.asked : step.detail.why)}</Quote>
            </p>
          )}
        </div>
      )}
      {after ? (
        <p className="text-lg">
          <Told entry={after} />
        </p>
      ) : (
        step?.action !== "run started" && (
          <p className="text-lg text-dim">{blocked ? "Nothing was sent." : "The target hasn't answered yet."}</p>
        )
      )}
      <p className="mt-auto pt-3 text-dim">It opens pages on its own. It sends nothing else without your yes.</p>
    </>
  );
}
