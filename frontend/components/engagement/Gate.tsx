import Route from "@/components/Route";
import { doorIsOpen, unanswered, whereIs } from "@/lib/story";
import type { LogEntry, Run } from "@/lib/types";
import styles from "./room.module.css";

type Request = { events: LogEntry[]; status?: Run["status"] };

/** The way of a request as the page itself. You stand in the middle (`children`), and behind you is a door. */
export default function Gate({ events, status, children }: Request & { children: React.ReactNode }) {
  const open = doorIsOpen(events, status);
  return (
    <div className={styles.gate}>
      <Route events={events} status={status} />
      <div className={styles.you}>{children}</div>
      <div className={styles.side}>
        <p className="text-dim">It can&apos;t send anything itself, and it can&apos;t pick another target.</p>
      </div>
      <div className={styles.side}>
        <Guard events={events} status={status} />
      </div>
      <div className={styles.door} data-open={open || undefined}>
        {!open && (
          <p>
            {status === "waiting"
              ? "This isn't sent before your yes."
              : unanswered(events)
                ? "A request may have been on its way when the last run ended."
                : "Nothing is on its way."}
          </p>
        )}
      </div>
      {open && (
        <>
          <p className={styles.behind}>
            {events.at(-1)?.action === "path search" ? "It's trying one path after the other." : "It's sending the request."}
          </p>
          <p className={`${styles.behind} text-dim`}>No answer yet.</p>
        </>
      )}
    </div>
  );
}

function Guard({ events, status }: Request) {
  const { stop } = whereIs(events, status);
  if (status === "waiting")
    return (
      <>
        <p>The address is the target, so the guard let the request through to you.</p>
        <p className="text-dim">Requests to any other address are blocked.</p>
      </>
    );
  if (doorIsOpen(events, status))
    return (
      <>
        <p>The address is the target, so the guard let the request through.</p>
        <p className="text-dim">
          {events.slice(-2).some((e) => e.action === "approved") ? "You approved it." : "Opening a page doesn't need your yes."}
        </p>
      </>
    );
  if (status === "running" && stop === "guard") return <p>It blocked the request.</p>;
  return <p className="text-dim">It&apos;s plain code. Nobody can talk it into a yes.</p>;
}
