"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Shell, { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import type { Engagement } from "@/lib/types";

export default function Dashboard() {
  return (
    <Shell>
      <Engagements />
    </Shell>
  );
}

function Engagements() {
  const { api } = useAuth();
  const router = useRouter();
  const [engagements, setEngagements] = useState<Engagement[] | null>(null);
  const [targets, setTargets] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api<Engagement[]>("/api/engagements"), api<string[]>("/api/targets")])
      .then(([own, lab]) => {
        setEngagements(own);
        setTargets(lab);
      })
      .catch((e: Error) => setError(e.message));
  }, [api]);

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const created = await api<Engagement>("/api/engagements", Object.fromEntries(form));
      router.push(`/engagements/${created.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_20rem]">
      <section>
        <h1 className="text-2xl font-semibold">Engagements</h1>
        <p className="mt-2 text-sm text-gray-400">
          One engagement is one test of one target. The agent can&apos;t reach anything else.
        </p>
        <ErrorBox message={error} />
        {engagements?.length === 0 && (
          <p className="mt-8 text-sm text-gray-400">
            Nothing here yet. Create an engagement to let the agent test the lab.
          </p>
        )}
        <ul className="mt-6 divide-y divide-edge">
          {engagements?.map((e) => (
            <li key={e.id}>
              <Link href={`/engagements/${e.id}`} className="flex flex-wrap justify-between gap-2 py-4 hover:text-signal">
                <span className="wrap-anywhere">{e.name}</span>
                <span className="text-sm text-gray-400">
                  {e.target}, {e.closed_at ? "closed" : "open"} since{" "}
                  {new Date(e.closed_at ?? e.created_at).toLocaleDateString()}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <form onSubmit={create} className="space-y-4 self-start rounded-lg border border-edge bg-panel p-6">
        <h2 className="font-semibold">New engagement</h2>
        <label className="block text-sm text-gray-400">
          Name
          <input name="name" required maxLength={120} placeholder="Login form test" className="field text-gray-200" />
        </label>
        <label className="block text-sm text-gray-400">
          Target
          <select name="target" required className="field text-gray-200">
            {targets.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
          <span className="mt-1 block text-xs text-gray-500">Only lab targets. This can&apos;t be changed later.</span>
        </label>
        <button disabled={busy || !targets.length} className="btn btn-main w-full">
          Create engagement
        </button>
      </form>
    </div>
  );
}
