"use client";

import Link from "next/link";
import { useAuth } from "@/lib/auth";

export default function EnterApp() {
  const { user } = useAuth();
  return (
    <nav className="flex items-center gap-5">
      {user ? (
        <Link href="/dashboard" className="btn bg-void px-3.5 py-1.5 whitespace-nowrap max-sm:px-2.5 max-sm:text-sm">
          Open the dashboard
        </Link>
      ) : (
        <>
          <Link href="/login" className="link">
            Sign in
          </Link>
          <Link href="/register" className="btn px-3.5 py-1.5 max-sm:hidden">
            Create an account
          </Link>
        </>
      )}
    </nav>
  );
}
