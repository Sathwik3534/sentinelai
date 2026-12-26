import { reveal, revealAll } from "@/lib/reveal";

/**
 * Words that came from the agent or the target. They are always set in the machine typeface, and the app itself never
 * uses that one, so a hostile page can't pass its words off as ours. Screen readers announce them as a quote.
 * Invisible characters show up as codes. `exact` is for requests that wait for a yes: there even a lookalike letter
 * shows as its code.
 */
export default function Quote({ children, block, exact }: { children: string; block?: boolean; exact?: boolean }) {
  const text = (exact ? revealAll : reveal)(children);
  if (!block)
    return (
      <span role="blockquote" className="font-mono text-[.82em] font-stretch-semi-condensed wrap-anywhere">
        {text}
      </span>
    );
  return (
    <pre
      role="blockquote"
      className="max-h-80 overflow-auto border-l-2 border-seam bg-void px-4 py-3 font-mono text-[.8rem] leading-relaxed font-stretch-semi-condensed wrap-anywhere whitespace-pre-wrap"
    >
      {text}
    </pre>
  );
}
