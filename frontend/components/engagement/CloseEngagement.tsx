import { useRef } from "react";

/** Closing can't be undone, so it takes a second click. */
export default function CloseEngagement({ busy, close }: { busy: boolean; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button disabled={busy} onClick={() => dialog.current!.showModal()} className="btn btn-guard px-3.5 py-1.5">
        Close engagement
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="close-title"
        className="plate m-auto w-[calc(100%-2.5rem)] max-w-md p-6 text-chrome backdrop:bg-void/85 sm:p-8"
      >
        <h2 id="close-title" className="text-2xl">
          Close this engagement?
        </h2>
        <p className="mt-3">
          If the agent is working, it stops, and it can&apos;t be started here again. You can&apos;t undo this.
        </p>
        <p className="mt-3 text-dim">Findings and log stay, and you can still download the report.</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <button onClick={() => dialog.current!.close()} className="btn">
            Keep it open
          </button>
          <button
            onClick={() => {
              dialog.current!.close();
              close();
            }}
            className="btn btn-guard"
          >
            Close engagement
          </button>
        </div>
      </dialog>
    </>
  );
}
