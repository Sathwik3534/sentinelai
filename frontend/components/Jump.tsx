"use client";

import Link from "next/link";

/**
 * Jumps to a part of the page. A plain <a href="#run"> would break the back button: Next.js ignores history entries that
 * it didn't make itself. Its own Link leaves the keyboard focus behind, so we move that along.
 */
export default function Jump({ to, className, children }: { to: string; className: string; children: React.ReactNode }) {
  return (
    <Link href={`#${to}`} onClick={() => document.getElementById(to)?.focus()} className={className}>
      {children}
    </Link>
  );
}
