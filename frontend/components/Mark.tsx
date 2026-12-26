/** The logo: the Sentinel's eye in a few strokes. */
export default function Mark({ className = "h-5" }: { className?: string }) {
  return (
    <svg viewBox="0 0 56 24" className={className} aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M1 6.500 12 12C18 4.500 23 2 28 2s10 2.500 16 10l11-5.500M1 16l11-4c6 6.500 11 9 16 9s10-2.500 16-9l11 4" />
      <circle cx="28" cy="11.500" r="5" stroke="var(--color-you)" strokeWidth="3.500" />
    </svg>
  );
}
