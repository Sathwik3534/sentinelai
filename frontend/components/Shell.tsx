"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Eye from "@/components/Eye";
import { AskHelper } from "@/components/helper/Helper";
import Mark from "@/components/Mark";
import { useAuth } from "@/lib/auth";
import { ignoreStrayClicks } from "@/lib/clicks";

/** The frame around every page that needs a login. */
export default function Shell({ children }: { children: React.ReactNode }) {
  const { user, ready, unreachable, logout } = useAuth();
  const router = useRouter();
  const [stillIn, setStillIn] = useState(false);

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);
  useEffect(ignoreStrayClicks, []);

  if (!ready || !user) return <Splash trouble={!ready && unreachable} />;

  return (
    <>
      <header className="flex items-center justify-between gap-6 border-b border-seam px-5 py-3.5 sm:px-8">
        <Link href="/dashboard" className="flex min-h-10 items-center gap-3 font-loud text-lg font-bold">
          <Mark /> <span className="max-[26rem]:sr-only">SentinelAI</span>
        </Link>
        <div className="flex min-w-0 items-center gap-3 sm:gap-5">
          <span className="truncate text-dim max-md:hidden">{user.email}</span>
          <AskHelper />
          <button
            onClick={async () => {
              try {
                await logout();
                router.replace("/login");
              } catch {
                setStillIn(true);
              }
            }}
            className="btn btn-guard shrink-0 px-3.5 py-1.5"
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
        <ErrorBox
          message={stillIn ? "You're still signed in, because the server didn't answer. Try again in a moment." : null}
        />
        {children}
      </main>
    </>
  );
}

function Splash({ trouble }: { trouble: boolean }) {
  return (
    <main className="grid min-h-dvh place-content-center justify-items-center gap-4 px-5 text-dim">
      <Eye mood="asleep" className="h-40 w-96 max-w-full" />
      {trouble ? (
        <ErrorBox message="The server doesn't answer. Check that it's running. This page tries again every 2 seconds." />
      ) : (
        "Opening your session"
      )}
    </main>
  );
}

export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="my-5 border-l-4 border-guard bg-guard/10 px-4 py-3">
      {message}
    </p>
  );
}
