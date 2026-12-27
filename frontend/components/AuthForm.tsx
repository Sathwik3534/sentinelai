"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Eye from "@/components/Eye";
import Mark from "@/components/Mark";
import { ErrorBox } from "@/components/Shell";
import { ApiError, useAuth } from "@/lib/auth";

type Screen = "login" | "register" | "forgot" | "confirm" | "reset"; // the last two ask for the code from the mail
type Texts = { title: string; button: string; busy: string; question: string; other: string; to: Screen };

const SCREENS: Record<Screen, Texts> = {
  login: {
    title: "Sign in",
    button: "Sign in",
    busy: "Signing in",
    question: "New here?",
    other: "Create account",
    to: "register",
  },
  register: {
    title: "Create account",
    button: "Send me a code",
    busy: "Sending a mail",
    question: "Already have an account?",
    other: "Sign in",
    to: "login",
  },
  confirm: {
    title: "Check your mail",
    button: "Create account",
    busy: "Creating account",
    question: "Wrong address, or no mail?",
    other: "Go back",
    to: "register",
  },
  forgot: {
    title: "Forgot your password?",
    button: "Send me a code",
    busy: "Sending a mail",
    question: "Remembered it?",
    other: "Sign in",
    to: "login",
  },
  reset: {
    title: "Check your mail",
    button: "Set new password",
    busy: "Setting it",
    question: "Wrong address, or no mail?",
    other: "Go back",
    to: "forgot",
  },
};

const HELP: Record<number, string> = {
  401: "This email and password don't match. Check both and try again.",
  409: "This email already has an account. Sign in instead.",
  410: "This code doesn't work any more. Go back and ask for a new one.",
  429: "Too many attempts. Wait a while, then try again.",
  503: "The mail couldn't be sent. The backend's log says why.",
};

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, api, user, ready } = useAuth();
  const router = useRouter();
  const [{ screen, moved, note }, setPlace] = useState<{ screen: Screen; moved?: boolean; note?: string }>({
    screen: mode,
  });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState<{ ticket: string; in_log: boolean }>();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState(false); // someone is typing their password
  const [refused, setRefused] = useState(false);
  const { title, button, busy: working, question, other, to } = SCREENS[screen];
  const needsCode = screen === "confirm" || screen === "reset";
  const needsPassword = screen !== "confirm" && screen !== "forgot";

  useEffect(() => {
    if (ready && user) router.replace("/dashboard");
  }, [ready, user, router]);

  /** Not a page of its own: a code only works together with the ticket, and that never leaves this window. */
  function go(screen: Screen, note?: string) {
    setPlace({ screen, moved: true, note });
    if (screen === "login" || screen === "forgot") setPassword("");
    setCode("");
    setError(null);
    setSecret(false);
    setRefused(false);
    setBusy(false);
  }

  async function enter() {
    await login(email, password);
    router.replace("/dashboard");
  }

  async function submit() {
    if (screen === "login") return enter();
    if (screen === "register" || screen === "forgot") {
      setSent(await api(`/api/auth/${screen}`, screen === "register" ? { email, password } : { email }));
      return go(screen === "register" ? "confirm" : "reset");
    }
    const proof = { ticket: sent?.ticket, code };
    if (screen === "confirm") {
      await api("/api/auth/confirm", proof);
      return enter().catch(() => go("login", "Your account is ready. Sign in now."));
    }
    await api("/api/auth/reset", { ...proof, password });
    // Typing it again shows a typo right away
    go("login", "Your new password is set, and every device was signed out. Sign in with it now.");
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      await submit();
    } catch (err) {
      const refusal = err instanceof ApiError && (HELP[err.status] ?? (err.status < 500 && err.message));
      setError(refusal || "The server has a problem. Check that it's running, then try again.");
      setBusy(false);
      setRefused(true);
      setTimeout(() => setRefused(false), 1800);
    }
  }

  const mood = refused ? "alarm" : secret ? "asleep" : "calm";

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex px-5 py-3.5 sm:px-8">
        <Link href="/" className="flex items-center gap-3 font-loud text-lg font-bold">
          <Mark /> SentinelAI
        </Link>
      </header>

      <div className="relative min-h-48 flex-1">
        {/* A little low, because more of the eye is above its middle than below */}
        <div className="absolute inset-x-0 top-[7%] -bottom-[7%]">
          <Eye mood={mood} className="size-full" />
          {/* Waits until the lids are shut */}
          <p
            data-shown={mood === "asleep" || undefined}
            className="invisible absolute inset-x-0 top-[58%] text-center text-lg text-dim duration-0 data-shown:visible data-shown:transition-[visibility] data-shown:delay-300"
          >
            It isn&apos;t looking.
          </p>
        </div>
      </div>

      <main className="relative p-5 sm:p-8">
        <form onSubmit={onSubmit} className="plate mx-auto max-w-6xl p-5 sm:p-8">
          <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-1">
            <h1 className="text-3xl">{title}</h1>
            <p className="text-dim">
              {question}{" "}
              {screen === mode ? (
                <Link href={`/${to}`} className="link text-chrome">
                  {other}
                </Link>
              ) : (
                <button type="button" disabled={busy} onClick={() => go(to)} className="link cursor-pointer text-chrome">
                  {other}
                </button>
              )}
            </p>
          </div>
          {note && (
            <p id="about" className="my-5 border-l-4 border-you bg-you/10 px-4 py-3">
              {note}
            </p>
          )}
          {needsCode && sent && (
            <div id="about" className="mt-3 max-w-[72ch] space-y-3 text-pretty">
              {sent.in_log ? (
                <>
                  <p>
                    This app has no mail server yet, so the mail to <b className="wrap-anywhere">{email}</b> is only in
                    the backend&apos;s log. To see it, open a terminal in the project&apos;s folder and run:
                  </p>
                  <pre className="command">docker compose logs backend -n 20</pre>
                </>
              ) : (
                <p>
                  We&apos;ve sent a mail to <b className="wrap-anywhere">{email}</b>. If you can&apos;t find it, look in
                  the spam folder.
                </p>
              )}
              <p>The code in it works for 10 minutes and only in this window, so keep it open.</p>
            </div>
          )}
          <ErrorBox message={error} />
          {/* The key makes new fields for every screen, so that autoFocus works and no browser mixes them up */}
          <div
            key={screen}
            className={`mt-5 grid gap-x-4 gap-y-5 lg:grid-cols-[1fr_1fr_12rem] ${needsPassword ? "md:grid-cols-2" : ""}`}
          >
            {needsCode ? (
              <label className="block">
                Code from the mail
                <input
                  required
                  autoFocus
                  autoComplete="one-time-code"
                  autoCapitalize="characters"
                  spellCheck={false}
                  aria-describedby="about"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="field font-loud tracking-[.2em] uppercase"
                />
              </label>
            ) : (
              <label className="block">
                Email
                <input
                  type="email"
                  required
                  autoFocus={moved && !(screen === "login" && email)}
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="field"
                />
              </label>
            )}
            {/* Tells password managers whose new password this is */}
            {screen === "reset" && <input type="email" autoComplete="username" value={email} readOnly hidden />}
            {needsPassword && (
              <div>
                <label className="block">
                  {screen === "reset" ? "New password" : "Password"}
                  <input
                    type="password"
                    required
                    minLength={screen === "login" ? 1 : 12}
                    autoFocus={moved && screen === "login" && !!email}
                    autoComplete={screen === "login" ? "current-password" : "new-password"}
                    aria-describedby="about"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    onFocus={() => setSecret(true)}
                    onBlur={() => setSecret(false)}
                    className="field"
                  />
                  {screen !== "login" && (
                    <span className="mt-2 flex items-center gap-2.5 text-dim">
                      <span aria-hidden="true" className="flex gap-0.5">
                        {Array.from({ length: 12 }, (_, i) => (
                          <span key={i} className={`h-3 w-1.5 ${i < password.length ? "bg-you" : "bg-seam"}`} />
                        ))}
                      </span>
                      At least 12 characters
                    </span>
                  )}
                </label>
                {screen === "login" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => go("forgot")}
                    className="link mt-2 cursor-pointer text-dim"
                  >
                    Forgot your password?
                  </button>
                )}
              </div>
            )}
            <button aria-disabled={busy} className="btn btn-you self-start md:max-lg:col-span-full lg:mt-7.5 lg:w-48">
              {busy ? working : button}
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
