import type { Metadata } from "next";
import Link from "next/link";
import Eye from "@/components/Eye";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-5 p-5 text-center">
      <Eye mood="calm" className="h-60 w-full max-w-136" />
      <h1 className="text-4xl sm:text-5xl">Nothing to see here</h1>
      <p className="text-lg text-dim">This address doesn&apos;t lead to a page. Check it for typing mistakes.</p>
      <Link href="/" className="btn btn-you mt-3">
        Go to the start page
      </Link>
    </main>
  );
}
