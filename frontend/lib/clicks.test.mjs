import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { ignoreStrayClicks, whenSeen } from "./clicks.ts";

mock.timers.enable({ apis: ["setTimeout"] });

let page, inFront, dialog, seen;
const happens = (name) => page.dispatchEvent(new Event(name));
/** The request on the page. A click hits it, or something else. */
const request = (hit = false) => ({ contains: () => hit });

beforeEach(() => {
  page = new EventTarget();
  for (const name of ["addEventListener", "removeEventListener"]) globalThis[name] = page[name].bind(page);
  globalThis.document = { hasFocus: () => inFront, querySelector: (what) => (what === "dialog:modal" ? dialog : null) };
  [inFront, dialog, seen] = [true, null, false];
});
const start = (hit) => whenSeen(request(hit), (now) => (seen = now));

test("a request counts as seen after one second", () => {
  start();
  mock.timers.tick(999);
  assert.equal(seen, false);
  mock.timers.tick(1);
  assert.equal(seen, true);
});

test("the second starts again when you come back to the window", () => {
  inFront = false;
  start();
  mock.timers.tick(5000);
  assert.equal(seen, false);
  happens("focus");
  mock.timers.tick(1000);
  assert.equal(seen, true);
  happens("blur");
  mock.timers.tick(5000);
  assert.equal(seen, false);
});

test("nothing counts while a dialog lies over the request, nor right after it", () => {
  start();
  mock.timers.tick(1000);
  dialog = {};
  happens("click"); // on the button that opens it
  mock.timers.tick(60_000); // someone reads what it says
  assert.equal(seen, false);
  dialog = null;
  happens("close");
  mock.timers.tick(999);
  assert.equal(seen, false); // the second half of a double click comes far sooner than that
  mock.timers.tick(1);
  assert.equal(seen, true);
});

test("a click anywhere else makes it wait again, because something may have moved away", () => {
  start();
  mock.timers.tick(1000);
  happens("click");
  assert.equal(seen, false);
  mock.timers.tick(1000);
  assert.equal(seen, true);
});

test("a click on the request itself changes nothing", () => {
  start(true);
  mock.timers.tick(1000);
  happens("click");
  assert.equal(seen, true);
});

test("the second half of a double click only counts on the button that got the first half", () => {
  const stop = ignoreStrayClicks();
  /** One click: on which button, and the how manieth in a row. Returns whether the page gets to hear of it. */
  const click = (button, detail) => {
    page.closest = () => button;
    return page.dispatchEvent(new CustomEvent("click", { detail, cancelable: true }));
  };
  const [close, signOut] = [{}, {}];
  assert.equal(click(close, 1), true);
  assert.equal(click(signOut, 2), false); // it lay under the panel that the first half has closed
  assert.equal(click(signOut, 1), true); // meant
  assert.equal(click(signOut, 2), true); // the same button twice: that's up to the button
  assert.equal(click(null, 1) && click(null, 2) && click(null, 3), true); // selecting words in a text
  assert.equal(click(close, 0), true); // with the keyboard
  stop();
  assert.equal(click(signOut, 2), true);
});

test("it stops watching with the page", () => {
  start()();
  mock.timers.tick(1000);
  happens("focus");
  mock.timers.tick(1000);
  assert.equal(seen, false);
});
