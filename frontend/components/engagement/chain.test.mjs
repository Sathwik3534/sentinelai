import assert from "node:assert/strict";
import test from "node:test";
import { chain } from "./chain.ts";

const entries = (...numbers) => numbers.map((seq) => ({ seq, at: "", actor: "agent", action: "request", detail: {} }));
const links = (broken_at, ...numbers) =>
  chain({ broken_at, events: entries(...numbers) }).map((l) => [l.seq, l.torn, l.entry ? "there" : "missing"]);

test("a log that nobody changed is one whole chain, newest entry first", () => {
  assert.deepEqual(links(null, 1, 2, 3), [
    [3, false, "there"],
    [2, false, "there"],
    [1, false, "there"],
  ]);
});

test("from the first changed entry on, no link holds", () => {
  assert.deepEqual(links(2, 1, 2, 3), [
    [3, true, "there"],
    [2, true, "there"],
    [1, false, "there"],
  ]);
});

test("a removed entry leaves a hole that can be seen", () => {
  assert.deepEqual(links(2, 1, 3), [
    [3, true, "there"],
    [2, true, "missing"],
    [1, false, "there"],
  ]);
  // The newest ones were cut off, or all of them
  assert.deepEqual(links(3, 1, 2)[0], [3, true, "missing"]);
  assert.deepEqual(links(1), [[1, true, "missing"]]);
});
