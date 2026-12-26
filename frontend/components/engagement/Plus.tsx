/** A plus on a row that can be opened, a minus while it's open. The <details> around it needs the class "group". */
export default function Plus() {
  return (
    <span
      aria-hidden="true"
      className="relative size-3 shrink-0 text-dim before:absolute before:inset-x-0 before:top-[5px] before:h-0.5 before:bg-current after:absolute after:inset-y-0 after:left-[5px] after:w-0.5 after:bg-current group-open:after:hidden"
    />
  );
}
