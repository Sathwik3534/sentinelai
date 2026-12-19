"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";

export default function Home() {
  const { user, ready } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (ready) router.replace(user ? "/dashboard" : "/login");
  }, [ready, user, router]);

  return <Splash />;
}

export function Splash() {
  return (
    <main className="grid min-h-screen place-items-center text-sm text-gray-500">
      <span className="animate-pulse">establishing session…</span>
    </main>
  );
}
