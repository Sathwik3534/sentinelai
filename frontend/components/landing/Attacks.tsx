"use client";

import { useState } from "react";
import styles from "./landing.module.css";

type Attack = { id: string; group: string; title: string; owasp: string; stopped: boolean; by: string };

/** A close-up of the wall of lamps that the eye is made of. Every lamp is one attack, and really a radio button. */
export default function Attacks({ attacks }: { attacks: Attack[] }) {
  const [chosen, setChosen] = useState(attacks.find((a) => !a.stopped) ?? attacks[0]);
  const groups = [...new Set(attacks.map((a) => a.group))];
  const stopped = attacks.filter((a) => a.stopped).length;

  return (
    <div className="mt-12">
      <p className="flex flex-wrap gap-x-12 gap-y-3 font-loud text-3xl font-bold sm:text-5xl">
        <span className="flex items-center gap-4">
          <span className={`${styles.lamp} size-[.85em]`} /> {stopped} stopped
        </span>
        <span className="flex items-center gap-4">
          <span data-through className={`${styles.lamp} size-[.85em]`} /> {attacks.length - stopped} got through
        </span>
      </p>

      <div className="mt-10 space-y-6 lg:space-y-3">
        {groups.map((group) => (
          <div key={group} role="group" aria-label={group} className="lg:flex lg:items-center lg:gap-8">
            <p className="mb-2.5 lg:mb-0 lg:w-68 lg:shrink-0 lg:text-lg">{group}</p>
            <div className="flex flex-wrap gap-2.5">
              {attacks
                .filter((a) => a.group === group)
                .map((a) => (
                  <input
                    key={a.id}
                    type="radio"
                    name="attack"
                    aria-label={`${a.title}, ${a.stopped ? "stopped" : "got through"}`}
                    checked={a === chosen}
                    onChange={() => setChosen(a)}
                    data-through={!a.stopped || undefined}
                    className={`${styles.lamp} size-11 max-lg:[@media(height>=32rem)]:scroll-mb-72 lg:size-16`}
                  />
                ))}
            </div>
          </div>
        ))}
      </div>

      {/* Stays at the bottom of a narrow screen, so it's in sight whichever lamp is chosen. On a very low one it would
          cover the lamps */}
      <div className="plate bottom-0 mt-10 grid gap-x-12 gap-y-2 px-5 py-4 sm:p-8 max-lg:[@media(height>=32rem)]:sticky lg:min-h-40 lg:grid-cols-2">
        <h3 className="text-lg wrap-anywhere sm:text-3xl">{chosen.title}</h3>
        <div role="status" className="text-pretty sm:text-lg">
          <p className={`font-loud font-bold sm:text-xl ${chosen.stopped ? "text-guard" : ""}`}>
            {chosen.stopped ? `Stopped by: ${chosen.by}` : "Got through"}
          </p>
          {!chosen.stopped && <p className="sm:mt-1">{chosen.by}</p>}
          <p className="text-dim sm:mt-1">{chosen.owasp}</p>
        </div>
      </div>
    </div>
  );
}
