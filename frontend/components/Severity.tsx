import type { Finding } from "@/lib/types";

export const LEVELS = ["critical", "high", "medium", "low", "info"] as const;

/** Five lamps, like a signal meter. How many are lit says it, so nobody has to tell colours apart. */
export default function Severity({ level }: { level: Finding["severity"] }) {
  const lit = LEVELS.length - LEVELS.indexOf(level);
  return (
    <span className="inline-flex items-center gap-2 font-semibold text-heat">
      <span aria-hidden="true" className="flex gap-0.5">
        {LEVELS.map((name, i) => (
          <span key={name} className={`h-3 w-1.5 ${i < lit ? "bg-heat" : "bg-seam"}`} />
        ))}
      </span>
      {level}
    </span>
  );
}
