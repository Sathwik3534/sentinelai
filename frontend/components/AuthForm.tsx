"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, useAuth } from "@/lib/auth";

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register, user, ready } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  useEffect(() => {
    if (ready && user) router.replace("/dashboard");
  }, [ready, user, router]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await (isLogin ? login : register)(email, password);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center px-4">
      <form onSubmit={onSubmit} className="w-full max-w-sm space-y-5 rounded-lg border border-edge bg-panel p-8">
        <div>
          <p className="text-xs tracking-[0.3em] text-signal">SENTINEL//AI</p>
          <h1 className="mt-2 text-xl font-semibold">{isLogin ? "Sign in" : "Create account"}</h1>
        </div>

        <label className="block text-sm">
          <span className="text-gray-400">Email</span>
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded border border-edge bg-ink px-3 py-2 outline-none focus:border-signal"
          />
        </label>

        <label className="block text-sm">
          <span className="text-gray-400">Password</span>
          <input
            type="password"
            required
            minLength={isLogin ? 1 : 12}
            autoComplete={isLogin ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded border border-edge bg-ink px-3 py-2 outline-none focus:border-signal"
          />
          {!isLogin && <span className="mt-1 block text-xs text-gray-500">At least 12 characters</span>}
        </label>

        {error && (
          <p role="alert" className="rounded border border-alert/40 bg-alert/10 px-3 py-2 text-sm text-alert">
            {error}
          </p>
        )}

        <button
          disabled={busy}
          className="w-full rounded bg-signal py-2 font-semibold text-ink transition hover:brightness-110 disabled:opacity-50"
        >
          {busy ? "…" : isLogin ? "Sign in" : "Create account"}
        </button>

        <p className="text-center text-xs text-gray-500">
          {isLogin ? "No account? " : "Have an account? "}
          <Link href={isLogin ? "/register" : "/login"} className="text-signal hover:underline">
            {isLogin ? "Register" : "Sign in"}
          </Link>
        </p>
      </form>
    </main>
  );
}
