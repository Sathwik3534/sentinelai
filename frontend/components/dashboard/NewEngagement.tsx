import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ErrorBox } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import type { Engagement } from "@/lib/types";

/** `quiet` when something else on the page is more urgent. */
export default function NewEngagement({ autoFocus, quiet }: { autoFocus?: boolean; quiet?: boolean }) {
  const { api } = useAuth();
  const router = useRouter();
  const [targets, setTargets] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<string[]>("/api/targets").then(setTargets, () =>
      setError("The lab targets can't be loaded. Reload the page to try again."),
    );
  }, [api]);

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || !targets.length) return;
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const created = await api<Engagement>("/api/engagements", Object.fromEntries(form));
      router.push(`/engagements/${created.id}`);
    } catch {
      setError("The engagement couldn't be created. Check that the server is running, then try again.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={create} aria-label="New engagement">
      <div className="grid gap-x-4 gap-y-5 md:grid-cols-2 lg:grid-cols-[1fr_1fr_13rem]">
        <label className="block">
          Name
          <input name="name" required maxLength={120} pattern=".*\S.*" autoFocus={autoFocus} className="field" />
          <span className="mt-2 block text-dim">For example “Login form test” or “Retest after the fix”</span>
        </label>
        <label className="block">
          Target
          <select name="target" required className="field h-11.5 px-2.5">
            {targets.map((target) => (
              <option key={target}>{target}</option>
            ))}
          </select>
          <span className="mt-2 block text-dim">Only targets in your lab. You can&apos;t change it later.</span>
        </label>
        <button
          aria-disabled={busy || !targets.length}
          className={`btn self-start md:max-lg:col-span-2 lg:mt-7.5 ${quiet ? "" : "btn-you"}`}
        >
          {busy ? "Creating engagement" : "Create engagement"}
        </button>
      </div>
      <ErrorBox message={error} />
    </form>
  );
}
