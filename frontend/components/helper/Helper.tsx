"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Suggestion from "@/components/helper/Suggestion";
import Quote from "@/components/Quote";
import { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import { type Message, newest } from "@/lib/chat";
import type { HelperAnswer, Limits } from "@/lib/types";
import styles from "./helper.module.css";

const panel = () => document.getElementById("helper") as HTMLDialogElement;
const ROOM_FOR_BOTH = "(width >= 80rem)";

/** Opens it beside the page if there is room for both, else over it. */
function openHelper() {
  if (!panel().open) {
    if (matchMedia(ROOM_FOR_BOTH).matches) panel().show();
    else panel().showModal();
  }
  toTheQuestion();
}

function toTheQuestion() {
  // Not on a phone, where the keyboard would cover half of the panel
  if (matchMedia("(hover: hover)").matches) panel().querySelector("textarea")!.focus();
}

export function AskHelper() {
  return (
    <button onClick={openHelper} aria-haspopup="dialog" className="btn shrink-0 px-3.5 py-1.5">
      <span className={styles.speaker} />
      <span className="max-sm:hidden">Ask the helper</span>
      <span className="sm:hidden">Helper</span>
    </button>
  );
}

/** Lives above the pages, so the chat stays when you go from one to the next. It's gone once you sign out. */
export default function Helper() {
  const { user } = useAuth();
  const inside = /^\/(dashboard|engagements)/.test(usePathname());
  if (!user || !inside) return null;
  return (
    <dialog
      id="helper"
      key={user.id}
      aria-labelledby="helper-title"
      onKeyDown={(e) => e.key === "Escape" && panel().close()} // the browser only does that when it lies over the page
      className={styles.panel}
    >
      <Chat />
    </dialog>
  );
}

type Said = Message & Partial<HelperAnswer>;

function Chat() {
  const { api } = useAuth();
  const engagement = usePathname().match(/^\/engagements\/([^/]+)/)?.[1];
  const [chat, setChat] = useState<Said[]>([]);
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [limits, setLimits] = useState<Limits | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const tape = useRef<HTMLDivElement>(null);
  const demo = chat.findLast((said) => said.who === "helper")?.demo ?? limits?.demo;

  useEffect(() => {
    api<Limits>("/api/limits").then(setLimits, () => {}); // without them, the panel only says less
  }, [api]);
  useEffect(() => {
    // When the window gets narrower, a panel beside the page would come to lie over the request that waits for a yes
    const room = matchMedia(ROOM_FOR_BOTH);
    const fit = () => {
      if (!panel().open) return;
      panel().close();
      openHelper();
    };
    room.addEventListener("change", fit);
    return () => room.removeEventListener("change", fit);
  }, []);
  useEffect(() => {
    // The newest question goes to the top, so a long answer can be read from its start
    const question = [...tape.current!.querySelectorAll<HTMLElement>("[data-who=you]")].at(-1);
    if (question) tape.current!.scrollTop = question.offsetTop - tape.current!.offsetTop - 16;
  }, [chat]);

  async function ask(text: string) {
    if (asking || !text.trim()) return;
    const asked: Said[] = [...chat, { who: "you", text }];
    setChat(asked);
    setAsking(true);
    setProblem(null);
    input.current!.value = "";
    toTheQuestion(); // the button that was clicked may be gone now
    try {
      const body = { messages: newest(asked), engagement_id: engagement ?? null };
      const answer = await api<HelperAnswer>("/api/helper", body);
      setChat([...asked, { who: "helper", ...answer }]);
    } catch (e) {
      setChat(chat);
      setProblem((e as Error).message);
      input.current!.value ||= text; // so nobody has to type it again
    }
    setAsking(false);
  }

  return (
    <>
      <div className="flex items-center justify-between gap-4 px-5 pt-4 pb-3">
        <h2 id="helper-title" className="text-2xl">
          Helper
        </h2>
        <button onClick={() => panel().close()} className="btn px-3.5 py-1.5">
          Close
        </button>
      </div>
      <div className={styles.grille} data-busy={asking || undefined} />

      <div ref={tape} role="log" aria-label="Chat with the helper" tabIndex={0} className={styles.tape}>
        {demo !== undefined && (
          <p className="text-dim">
            {demo
              ? "A script answers here, because there is no API key. It knows this app, but it isn't an AI."
              : "Claude answers here. Your questions, and what it looks up for them, go to the Claude API."}
          </p>
        )}
        {!chat.length && (
          <>
            <p>
              Ask how something works, what the agent is doing or what it found. The helper can also prepare the next
              step, and nothing happens before you click on it.
            </p>
            <div className="flex flex-col items-start gap-2.5">
              {(engagement ? QUESTIONS_HERE : QUESTIONS).map((question) => (
                <button key={question} onClick={() => ask(question)} className="btn px-3.5 py-2 text-left">
                  {question}
                </button>
              ))}
            </div>
          </>
        )}
        {chat.map((said, i) =>
          said.who === "you" ? (
            <p key={i} data-who="you" className={styles.you}>
              <span className="sr-only">You: </span>
              {said.text}
            </p>
          ) : (
            <div key={i} data-who="helper" className="[&_pre]:max-h-none">
              <span className="sr-only">Helper: </span>
              <Quote block>{said.text}</Quote>
              {said.buttons?.map((button, n) => (
                <Suggestion key={n} button={button} limits={limits} />
              ))}
              {!!said.cost && <p className="mt-1.5 text-sm text-dim">This answer cost ${said.cost.toFixed(3)}.</p>}
            </div>
          ),
        )}
        {asking && <p className="text-dim">The helper is working on it.</p>}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(input.current!.value);
        }}
        className="border-t border-seam px-5 pt-3 pb-4"
      >
        <ErrorBox message={problem} />
        <label htmlFor="question">Your question</label>
        <div className="mt-1.5 flex gap-2.5">
          <textarea
            id="question"
            ref={input}
            rows={2}
            maxLength={2000}
            onKeyDown={(e) => {
              if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
              e.preventDefault();
              e.currentTarget.form!.requestSubmit();
            }}
            className="field mt-0 min-w-0 resize-none"
          />
          <button aria-disabled={asking} className="btn px-4">
            Ask
          </button>
        </div>
        <p className="mt-3 text-sm text-dim">
          It can&apos;t say yes to the agent for you. And a trick page can mislead it, so read each request yourself.
        </p>
      </form>
    </>
  );
}

const QUESTIONS = ["How does this work?", "What should I do next?", "Start a test"];
const QUESTIONS_HERE = ["What is happening here?", "What did the agent find?", "What should I check before I say yes?"];
