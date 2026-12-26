import assert from "node:assert/strict";
import test from "node:test";
import { latestStep } from "./step.ts";

const log = (...actions) => actions.map((action, i) => ({ seq: i + 1, action }));

test("a blocked request is a step of its own, not the end of the one before it", () => {
  const events = log("run started", "request", "answer", "blocked");
  assert.deepEqual(latestStep(events), { step: events[3], after: undefined });
});

test("what comes back belongs to the latest request", () => {
  const events = log("run started", "request", "answer", "request", "answer");
  assert.deepEqual(latestStep(events), { step: events[3], after: events[4] });
});

test("a new run doesn't show the steps of the last one", () => {
  const events = log("run started", "request", "answer", "run done", "run started");
  assert.deepEqual(latestStep(events), { step: events[4], after: undefined });
});
