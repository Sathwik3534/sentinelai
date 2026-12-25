import { useState } from "react";
import type { PendingRequest } from "@/lib/types";

/** Shows anything unusual as its code, so no invisible or backwards text can hide what is really sent. */
const showHidden = (text: string) =>
  text.replace(/[^\x20-\x7e\n]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);

export default function Approval({
  request,
  decide,
}: {
  request: PendingRequest;
  decide: (approve: boolean) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const answer = async (approve: boolean) => {
    setBusy(true);
    await decide(approve);
    setBusy(false);
  };

  return (
    <section role="alert" className="rounded-lg border-2 border-warn bg-panel p-5">
      <h2 className="font-semibold text-warn">The agent needs your decision</h2>
      <p className="mt-1 text-sm text-gray-400">This request can change something on the target. Exactly this will be sent:</p>
      <pre className="mt-4 max-h-96 overflow-auto rounded border border-edge bg-ink p-4 text-sm wrap-anywhere whitespace-pre-wrap">
        <b className="text-warn">{request.method}</b> {showHidden(request.url)}
        {request.token && "\nwith a login token it got from the target"}
        {request.body && `\n${request.content_type}\n\n${showHidden(request.body)}`}
      </pre>
      <p className="mt-4 text-sm">
        <span className="text-gray-400">The agent&apos;s reason: </span>
        {showHidden(request.why)}
      </p>
      <div className="mt-5 flex flex-wrap gap-3">
        <button disabled={busy} onClick={() => answer(true)} className="btn btn-main">
          Approve and send
        </button>
        <button disabled={busy} onClick={() => answer(false)} className="btn">
          Decline
        </button>
      </div>
    </section>
  );
}
