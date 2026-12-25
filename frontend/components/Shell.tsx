"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Splash } from "@/app/page";
import { useAuth } from "@/lib/auth";

/** The frame around every page that needs a login. */
export default function Shell({ children }: { children: React.ReactNode }) {
  const { user, ready, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  if (!ready || !user) return <Splash />;

  return (
    <div className="min-h-screen">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-edge px-6 py-4">
        <Link href="/dashboard" className="text-xs tracking-[0.3em] text-signal">
          SENTINEL//AI
        </Link>
        <div className="flex items-center gap-4 text-sm">
          <span className="text-gray-400">{user.email}</span>
          <button
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            className="cursor-pointer rounded border border-edge px-3 py-1 hover:border-alert hover:text-alert"
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}

export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="my-4 rounded border border-alert/40 bg-alert/10 px-3 py-2 text-sm text-alert">
      {message}
    </p>
  );
}
