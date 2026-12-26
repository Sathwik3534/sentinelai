// Clicks that hit something else than they were meant for

/**
 * Says when a person can have seen the request: after a second in which the window was in front, no dialog lay over the
 * page and nobody clicked on anything else. The request shows up on its own, and what covers it can vanish under the
 * mouse. Without this, a click that was meant for something else, or the second half of a double click, could be a yes.
 */
export function whenSeen(request: Pick<Node, "contains">, say: (seen: boolean) => void) {
  let timer: ReturnType<typeof setTimeout>;
  const hide = () => {
    clearTimeout(timer);
    say(false);
  };
  const look = () => {
    hide();
    timer = setTimeout(() => say(!document.querySelector("dialog:modal")), 1000);
  };

  const end = new AbortController();
  const { signal } = end;
  addEventListener("blur", hide, { signal });
  addEventListener("focus", look, { signal });
  // On the way down to the element, because "close" of a dialog doesn't come back up
  addEventListener("close", look, { signal, capture: true });
  addEventListener("click", (e) => request.contains(e.target as Node) || look(), { signal, capture: true });
  if (document.hasFocus()) look();

  return () => {
    clearTimeout(timer);
    end.abort();
  };
}

/**
 * The second half of a double click only counts on the button that got the first half. Otherwise a double click on the
 * "Close" of a panel would also press what lay under it, like "Sign out" or "Stop the agent".
 */
export function ignoreStrayClicks() {
  let first: Element | null = null;
  const check = (e: MouseEvent) => {
    const button = (e.target as Element).closest("a, button");
    if (e.detail < 2) first = button;
    else if (button !== first) {
      e.preventDefault();
      e.stopPropagation();
    }
  };
  addEventListener("click", check, { capture: true });
  return () => removeEventListener("click", check, { capture: true });
}
