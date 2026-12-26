"use client";

import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { chain } from "@/components/engagement/chain";
import styles from "@/components/engagement/chain.module.css";
import Quote from "@/components/Quote";
import { ErrorBox } from "@/components/Shell";
import { tell } from "@/lib/story";
import type { Log, LogEntry } from "@/lib/types";

const NAMES = {
  you: ["You", "text-you"],
  agent: ["Agent", "text-agent"],
  guard: ["Guard", "text-guard"],
  target: ["Target", ""],
};
const SHOWN = 20;

/** One entry as a sentence: who did it, what they did in our words, and what the agent or the target said in theirs. */
export function Told({ entry }: { entry: LogEntry }) {
  const { who, say, quote } = tell(entry);
  return (
    <>
      <b className={NAMES[who][1]}>{NAMES[who][0]}</b> {say}{" "}
      {quote && (
        <span className="inline-block max-w-full">
          <Quote>{quote}</Quote>
        </span>
      )}
    </>
  );
}

/** `recorded` for the start page, where nothing is checked */
export default function AuditLog({ log, recorded }: { log: Log; recorded?: boolean }) {
  const [all, setAll] = useState(false);
  const [seen] = useState(log.events.at(-1)?.seq ?? 0); // what comes later gets to show that it's new
  const list = useRef<HTMLOListElement>(null);
  const links = chain(log);

  function showAll() {
    flushSync(() => setAll(true));
    // The button is gone, so the keyboard goes on with the first entry that came in its place
    list.current!.children[SHOWN].querySelector("summary")?.focus();
  }

  return (
    <section className="@container">
      <h2 className="text-2xl">Log</h2>
      {log.broken_at === null ? (
        <p className="mt-2 max-w-prose text-dim">
          {recorded
            ? "In the app, every entry is signed together with the one before it, so a change would break the chain. This is only a recording, so nothing is checked here."
            : "The signatures are right, and the findings match the log. Each entry is signed together with the one before it, so a change would break the chain."}
        </p>
      ) : (
        <ErrorBox
          message={`Someone changed this log or what it describes. Entry ${log.broken_at} is the first one that doesn't match, so don't trust it or anything after it.`}
        />
      )}
      <ol ref={list} className="mt-4">
        {links.slice(0, all ? undefined : SHOWN).map(({ seq, torn, entry }) => (
          <li
            key={seq}
            data-who={entry && tell(entry).who}
            data-torn={torn || undefined}
            data-new={(entry && seq > seen) || undefined}
            className={styles.link}
          >
            {entry ? (
              <details>
                <summary className="flex gap-x-3 px-2 py-2.5 hover:bg-hull @max-md:flex-wrap">
                  <span className="w-6 shrink-0 text-right text-dim tabular-nums @max-md:hidden">{seq}</span>
                  <span className="min-w-0 flex-1 @max-md:basis-full">
                    <Told entry={entry} />
                  </span>
                  {torn ? (
                    <span className="shrink-0 text-guard">Not trustworthy</span>
                  ) : (
                    <time dateTime={entry.at} className="shrink-0 text-dim tabular-nums @max-md:hidden">
                      {new Date(entry.at).toLocaleTimeString(undefined, { hourCycle: "h23" })}
                    </time>
                  )}
                </summary>
                <div className="px-2 pt-1 pb-4 @md:pl-11">
                  <p className="mb-2 text-dim">
                    Entry {seq}, {new Date(entry.at).toLocaleString()}
                  </p>
                  <Quote block>{JSON.stringify(entry.detail, null, 2)}</Quote>
                </div>
              </details>
            ) : (
              <p className="px-2 py-2.5 text-guard">Entry {seq} is missing</p>
            )}
          </li>
        ))}
      </ol>
      {!all && links.length > SHOWN && (
        <button onClick={showAll} className="btn mt-4">
          Show all {links.length} entries
        </button>
      )}
    </section>
  );
}
