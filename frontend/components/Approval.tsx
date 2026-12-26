"use client";

import { useEffect, useId, useState } from "react";
import Quote from "@/components/Quote";
import { revealAll } from "@/lib/reveal";
import type { PendingRequest } from "@/lib/types";

export default function Approval({
  request,
  decide,
}: {
  request: PendingRequest;
  decide: (approve: boolean) => Promise<void>;
}) {
  const title = useId();
  const [seen, setSeen] = useState(false);
  const [answered, setAnswered] = useState(false);
  const sent = `${request.method} ${request.url}${request.body && `\n${request.content_type}\n\n${request.body}`}`;

  // The request shows up on its own, so a click meant for something else could hit. The buttons only work once the
  // window has been in front for a second, and that starts again whenever you come back from another window.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const back = () => {
      clearTimeout(timer);
      timer = setTimeout(() => setSeen(true), 1000);
    };
    const away = () => {
      clearTimeout(timer);
      setSeen(false);
    };
    if (document.hasFocus()) back();
    addEventListener("focus", back);
    addEventListener("blur", away);
    return () => {
      clearTimeout(timer);
      removeEventListener("focus", back);
      removeEventListener("blur", away);
    };
  }, []);

  const answer = async (approve: boolean) => {
    setAnswered(true);
    await decide(approve);
    setAnswered(false);
  };
  const locked = !seen || answered;

  return (
    <section aria-labelledby={title} className="plate border-2 border-you p-5 sm:p-6">
      <h2 id={title} className="text-2xl">
        May the agent send this?
      </h2>
      <p role="alert" className="mt-2">
        It could change something on the target, so it waits for your yes or no.
      </p>
      <p className="mt-4 mb-1.5 text-dim">Exactly this will be sent:</p>
      {/* However long it is, all of it is shown, and the buttons come after the last line */}
      <div className="[&_pre]:max-h-none">
        <Quote block exact>
          {sent}
        </Quote>
      </div>
      {request.token && (
        <div className="mt-4 [&_pre]:max-h-none">
          <p className="mb-1.5 text-dim">This login token goes along with it. It was in an answer from the target:</p>
          <Quote block exact>
            {request.token}
          </Quote>
        </div>
      )}
      {revealAll(sent) !== sent && (
        <p className="mt-2">
          Codes like \u&#123;430&#125; stand for characters that are invisible or easy to mix up. A long gap only shows
          how long it is.
        </p>
      )}
      <p className="mt-4 text-dim">The agent&apos;s reason, in its own words:</p>
      <p className="my-1 overflow-clip leading-snug">
        <Quote>{request.why}</Quote>
      </p>
      <p className="text-dim">It may have been tricked, so judge the request and not the reason.</p>
      {/* Both weigh the same: the page must not push anybody to a yes */}
      <div className="mt-5 mb-3 grid max-w-2xl grid-cols-2 gap-3">
        <button aria-disabled={locked} onClick={() => locked || answer(true)} className="btn border-you py-3">
          Approve and send
        </button>
        <button aria-disabled={locked} onClick={() => locked || answer(false)} className="btn border-you py-3">
          Decline
        </button>
      </div>
      <p className="text-dim">
        {answered
          ? "Passing on your answer."
          : "If you decline, nothing is sent and the agent goes on without it."}
      </p>
    </section>
  );
}
