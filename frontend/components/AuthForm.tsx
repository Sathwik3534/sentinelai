"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Eye from "@/components/Eye";
import Mark from "@/components/Mark";
import { ErrorBox } from "@/components/Shell";
import { ApiError, useAuth } from "@/lib/auth";

const HELP: Record<number, string> = {
  401: "This email and password don't match. Check both and try again.",
  409: "This email already has an account. Sign in instead.",
  429: "Too many attempts. Wait a while, then try again.",
};

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register, user, ready } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState(false); // someone is typing their password
  const [refused, setRefused] = useState(false);
  const isLogin = mode === "login";

  useEffect(() => {
    if (ready && user) router.replace("/dashboard");
  }, [ready, user, router]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      await (isLogin ? login : register)(email, password);
      router.replace("/dashboard");
    } catch (err) {
      const refusal = err instanceof ApiError && err.status < 500 && (HELP[err.status] ?? err.message);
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
            <h1 className="text-3xl">{isLogin ? "Sign in" : "Create account"}</h1>
            <p className="text-dim">
              {isLogin ? "New here? " : "Already have an account? "}
              <Link href={isLogin ? "/register" : "/login"} className="link text-chrome">
                {isLogin ? "Create account" : "Sign in"}
              </Link>
            </p>
          </div>
          <ErrorBox message={error} />
          <div className="mt-5 grid gap-x-4 gap-y-5 md:grid-cols-2 lg:grid-cols-[1fr_1fr_12rem]">
            <label className="block">
              Email
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="field"
              />
            </label>
            <label className="block">
              Password
              <input
                type="password"
                required
                minLength={isLogin ? 1 : 12}
                autoComplete={isLogin ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onFocus={() => setSecret(true)}
                onBlur={() => setSecret(false)}
                className="field"
              />
              {!isLogin && (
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
            <button
              aria-disabled={busy}
              className="btn btn-you self-start md:max-lg:col-span-2 lg:mt-7.5"
            >
              {isLogin ? (busy ? "Signing in" : "Sign in") : busy ? "Creating account" : "Create account"}
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
