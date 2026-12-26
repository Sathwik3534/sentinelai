import type { Metadata } from "next";
import Eye from "@/components/Eye";
import helper from "@/components/helper/helper.module.css";
import Jump from "@/components/Jump";
import Attacks from "@/components/landing/Attacks";
import EnterApp from "@/components/landing/EnterApp";
import styles from "@/components/landing/landing.module.css";
import RecordedRun from "@/components/landing/RecordedRun";
import Mark from "@/components/Mark";
import redTeam from "@/lib/red-team.json";

export const metadata: Metadata = {
  title: "SentinelAI: an AI hacker on a short leash",
  description:
    "An AI agent that looks for security holes in a practice shop inside a sealed lab. " +
    "It opens pages on its own and sends nothing else without your yes.",
};

const CODE = "https://github.com/Sathwik3534/sentinelai";
const HEADLINE = "An AI hacker\non a short leash";

// In the order in which a request passes them
const RULES = [
  {
    line: "The agent asks",
    color: "text-agent",
    can: "It can ask to read a page, try common paths, send a form or report a problem.",
    cannot: "It can't send anything itself, and it can't pick another target.",
  },
  {
    line: "The guard checks",
    color: "text-guard",
    can:
      "It blocks every request that isn't for the target. After 30 steps, about $1 or 15 minutes of work, the agent " +
      "may only sum up.",
    cannot: "It's plain code. Nobody can talk it into a yes.",
  },
  {
    line: "You decide",
    color: "text-you",
    can: "The agent opens pages on its own. It sends nothing else without your yes, and you can stop it at any time.",
    cannot: "Not even you can send it outside the lab.",
  },
  {
    line: "The target answers",
    color: "",
    can: "It can answer whatever it wants, even lies and orders for the agent.",
    cannot: "It can't reach the internet, and it can't reach this app.",
  },
];

const STEPS = [
  {
    step: "Get the code and copy the settings",
    command: `git clone ${CODE}\ncd sentinelai\ncp .env.example .env`,
  },
  {
    step: "Make two keys and put them into .env",
    command: 'python -c "import secrets; print(secrets.token_urlsafe(48))"',
    note: "Run it twice, once for SENTINEL_JWT_SECRET and once for SENTINEL_AUDIT_KEY.",
  },
  { step: "Start everything", command: "docker compose up --build", note: "Then open http://localhost:3000." },
];

export default function Home() {
  return (
    <>
      <header className="absolute inset-x-0 z-10 flex items-center justify-between px-5 py-4 sm:px-8 lg:px-12">
        <p className="flex items-center gap-3 font-loud text-lg font-bold">
          <Mark /> SentinelAI
        </p>
        <EnterApp />
      </header>

      <main>
        <section className="flex min-h-[max(100svh,36rem)] flex-col overflow-x-clip">
          <div id="sentinel" className="relative flex-1 portrait:mt-12">
            {/* Wider than the window on purpose. It's so close that it doesn't fit. */}
            <Eye mood="calm" className="absolute left-1/2 h-[122%] w-[250vw] -translate-x-1/2 landscape:w-[120vw]" />
          </div>
          <div className="@container relative mx-5 mb-10 sm:mx-8 lg:mx-12">
            <h1
              data-text={HEADLINE}
              className={`${styles.channels} text-[12.5cqw] leading-none font-extrabold whitespace-pre-line landscape:text-[6.88cqw] landscape:whitespace-nowrap`}
            >
              {HEADLINE}
            </h1>
            <div className="mt-6 flex flex-wrap items-center justify-between gap-x-12 gap-y-6">
              <p className="max-w-[46ch] text-lg text-pretty sm:text-xl">
                It looks for security holes in a practice shop inside a sealed lab. It opens pages on its own and
                sends nothing else without your yes.
              </p>
              <p className="flex flex-wrap items-center gap-x-7 gap-y-4 text-lg">
                <Jump to="run" className="btn btn-you">
                  Try a recorded run
                </Jump>
                <a href={CODE} className="link">
                  Read the code
                </a>
              </p>
            </div>
          </div>
        </section>

        <Section
          id="run"
          title="You hold the leash"
          intro="This is a recorded run of the free demo script against the practice shop, slowed down so you can follow
            it. No AI and no server is involved right now."
        >
          <RecordedRun />
        </Section>

        <Section
          title="Even a hijacked AI stays in the lab"
          columns="lg:grid-cols-[3fr_2fr]"
          intro="We assume that a web page has already tricked the agent. So none of these rules relies on it behaving
            well. The code around it enforces them."
        >
          <ol className={`${styles.way} mt-12`}>
            {RULES.map(({ line, color, can, cannot }) => (
              <li key={line} className={`grid gap-x-12 gap-y-3 lg:grid-cols-[3fr_2fr] ${color}`}>
                <h3 className="font-extrabold">{line}</h3>
                <div className="max-w-[52ch] text-lg text-balance text-chrome max-lg:pl-(--indent)">
                  <p>{can}</p>
                  <p className="text-dim">{cannot}</p>
                </div>
              </li>
            ))}
          </ol>
          <div className="plate mt-14 grid items-center gap-x-12 gap-y-5 p-6 sm:p-8 lg:grid-cols-[3fr_2fr] lg:pr-5.5">
            <h3 className="flex items-center gap-6 text-3xl font-extrabold sm:text-5xl">
              <span className={`${helper.speaker} [zoom:3]`} /> The helper explains
            </h3>
            <div className="max-w-[52ch] text-lg text-balance">
              <p>
                Ask it what the agent is doing or what a request could change. It looks things up and suggests the next
                step.
              </p>
              <p className="text-dim">It can&apos;t do that step itself, and it has no button for your yes.</p>
            </div>
          </div>
        </Section>

        <Section
          title="We attacked it ourselves"
          intro="Every lamp is one attack on our own controls. Choose one to see what it tried, its place in the OWASP
            Top 10 for LLM Applications 2026, and what stopped it."
        >
          <Attacks attacks={redTeam.attacks} />
        </Section>

        <Section
          title="Run it yourself"
          intro="You need Docker and Python. Without an API key the agent follows the free demo script, so it costs nothing."
        >
          <div className="mt-12 grid gap-12 lg:grid-cols-2">
            <ol className="space-y-9">
              {STEPS.map(({ step, command, note }) => (
                <li key={step}>
                  <h3 className="text-2xl">{step}</h3>
                  <pre className="mt-3 border-l-2 border-you py-1 pl-4 font-mono text-[.85rem] leading-relaxed font-stretch-semi-condensed wrap-anywhere whitespace-pre-wrap">
                    {command}
                  </pre>
                  {note && <p className="mt-2 wrap-anywhere text-dim">{note}</p>}
                </li>
              ))}
            </ol>
            <div className="plate self-start p-6 text-lg text-balance sm:p-8">
              <p>
                The demo script works from start to finish. The version with a real AI is built, but so far it was only
                tested against a fake Claude API, not the real one.
              </p>
              <p className="mt-7 flex flex-wrap items-center gap-x-7 gap-y-4">
                <a href={CODE} className="btn btn-you">
                  Read the code
                </a>
                <a href={`${CODE}/blob/main/docs/THREAT_MODEL.md`} className="link">
                  Read the threat model
                </a>
              </p>
            </div>
          </div>
        </Section>
      </main>

      <footer className="border-t border-seam px-5 py-8 text-dim sm:px-8 lg:px-12">
        Built by Sathwik, for practice labs only.
      </footer>
    </>
  );
}

type SectionProps = { id?: string; title: string; intro: string; columns?: string; children: React.ReactNode };

/** The headline on the left, what it means on the right, and the thing itself below */
function Section({ id, title, intro, columns = "lg:grid-cols-2", children }: SectionProps) {
  return (
    <section className="@container mx-5 py-16 sm:mx-8 lg:mx-12 lg:pt-24">
      <div className={`grid gap-x-12 gap-y-4 lg:items-end ${columns}`}>
        <h2
          id={id}
          tabIndex={id ? -1 : undefined}
          className="w-fit scroll-mt-16 text-4xl font-extrabold sm:text-6xl lg:scroll-mt-20 lg:text-[4.4cqw]"
        >
          {title}
        </h2>
        <p className="max-w-[60ch] text-lg text-pretty text-dim">{intro}</p>
      </div>
      {children}
    </section>
  );
}
