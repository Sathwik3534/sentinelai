"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Splash } from "@/app/page";
import { useAuth } from "@/lib/auth";

export default function Dashboard() {
  const { user, ready, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  if (!ready || !user) return <Splash />;

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-edge px-6 py-4">
        <span className="text-xs tracking-[0.3em] text-signal">SENTINEL//AI</span>
        <div className="flex items-center gap-4 text-sm">
          <span className="text-gray-400">{user.email}</span>
          <button
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            className="rounded border border-edge px-3 py-1 hover:border-alert hover:text-alert"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-6 py-10">
        <h1 className="text-2xl font-semibold">Engagements</h1>
        <p className="mt-2 text-sm text-gray-400">
          Scoped pentest sessions against the lab target. Coming in the next phase.
        </p>
        <div className="mt-8 rounded-lg border border-dashed border-edge p-10 text-center text-sm text-gray-500">
          No engagements yet
        </div>
      </main>
    </div>
  );
}
