"use client";

import { useEffect, useRef, useState } from "react";
import Approval from "@/components/Approval";
import AuditLog from "@/components/AuditLog";
import Eye from "@/components/Eye";
import Findings from "@/components/Findings";
import Route from "@/components/Route";
import recorded from "@/lib/recorded-runs.json";
import { moodOf } from "@/lib/story";
import { type Recording, scene } from "./playback";

const runs = recorded as unknown as Record<"approved" | "declined", Recording>;
const PACE = 800; // milliseconds between two log entries

/** Two recorded runs that are the same up to the question. Which one goes on is the visitor's decision. */
export default function RecordedRun() {
  const [shown, setShown] = useState(0);
  const [yes, setYes] = useState<boolean | null>(null);
  const [bigEye, setBigEye] = useState(true); // is the one at the top of the page on the screen?
  const [ownEye, setOwnEye] = useState(false);
  const word = useRef<HTMLParagraphElement>(null);
  const { question, status, events, findings } = scene(runs, shown, yes);

  // One timer for one entry. It's gone as soon as anything changes or the visitor leaves the page.
  useEffect(() => {
    if (status !== "running") return;
    const next = setTimeout(() => setShown(shown + 1), PACE);
    return () => clearTimeout(next);
  }, [status, shown]);

  // One eye per view: this one opens when the big one has left the screen. Later it's only hidden and never made again,
  // because after about 16 WebGL pictures a browser switches off the oldest one, and that's the big eye.
  useEffect(() => {
    const seen = new IntersectionObserver(([entry]) => {
      setBigEye(entry.isIntersecting);
      if (!entry.isIntersecting) setOwnEye(true);
    });
    seen.observe(document.getElementById("sentinel")!);
    return () => seen.disconnect();
  }, []);

  function play(from: number, answer: boolean | null) {
    setShown(from);
    setYes(answer);
    word.current?.focus(); // the button that was just used is about to disappear
  }
  // The first two entries are the visitor's own: create the engagement and start the run
  const start = () => play(2, null);
  const answer = (approve: boolean) => play(question + 1, approve);

  return (
    <div className="mt-12 grid gap-x-12 lg:grid-cols-2 lg:grid-rows-[auto_auto_auto_1fr]">
      <div className="mb-10 lg:row-span-2">
        <div className="h-40 sm:h-64 lg:h-72 2xl:h-96">
          {ownEye && (
            <Eye mood={moodOf(status && { status }, events)} className={`size-full ${bigEye ? "invisible" : ""}`} />
          )}
        </div>
        <p
          ref={word}
          role="status"
          tabIndex={-1}
          data-status={status}
          className="mx-auto -mt-3 mb-7 w-fit font-loud text-3xl font-bold data-[status=running]:text-agent data-[status=waiting]:text-you"
        >
          {!status && "Asleep"}
          {status === "running" && "Working"}
          {status === "waiting" && "Your turn"}
          {status === "done" && `Done, ${findings.length} findings`}
        </p>
        <Route events={events} status={status} />
      </div>

      {status !== "running" && (
        <div className={`mb-10 lg:col-start-2 lg:row-start-1 ${status ? "" : "max-lg:order-first"}`}>
          {status === "waiting" ? (
            <Approval request={runs.approved.request} decide={async (approve) => answer(approve)} />
          ) : (
            <div className="plate p-6 text-lg text-balance sm:p-8">
              {!status && (
                <>
                  <p>
                    The agent looks around on its own. Then it wants to send something that could change the shop, and
                    everything stops until you say yes or no.
                  </p>
                  <button onClick={start} className="btn btn-you mt-7">
                    Start the run
                  </button>
                </>
              )}
              {status === "done" && (
                <>
                  {yes ? (
                    <p>
                      You approved it, so the request went out and opened the admin account without the right password.
                      That is the third finding, and the only critical one.
                    </p>
                  ) : (
                    <p>
                      You declined it, so the request was never sent. The hole in the login is still there, but nobody
                      has proven it. The run ends with 2 findings instead of 3.
                    </p>
                  )}
                  <p className="mt-7 flex flex-wrap gap-3">
                    <button onClick={() => answer(!yes)} className="btn btn-you">
                      {yes ? "Decline it instead" : "Approve it instead"}
                    </button>
                    <button onClick={start} className="btn">
                      Start over
                    </button>
                  </p>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {status && (
        <>
          <div className="mb-10 lg:row-start-3">
            <Findings findings={findings} />
          </div>
          <div
            data-status={status}
            className="lg:col-start-2 lg:row-span-3 lg:row-start-2 lg:data-[status=running]:row-span-4 lg:data-[status=running]:row-start-1"
          >
            <AuditLog recorded log={{ ...runs.approved.log, events }} />
          </div>
        </>
      )}
    </div>
  );
}
