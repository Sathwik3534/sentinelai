import assert from "node:assert/strict";
import test from "node:test";
import { overall } from "./overall.ts";

const list = (...states) => states.map((status) => ({ status }));

test("whatever needs a person comes before everything else", () => {
  assert.deepEqual(overall(list("done", "running", "waiting", "failed")), {
    mood: "asking",
    say: "One engagement is waiting for you",
  });
  assert.equal(overall(list("waiting", "waiting")).say, "2 engagements are waiting for you");
});

test("what goes on now comes before what is over", () => {
  assert.deepEqual(overall(list("failed", "running", "done")), { mood: "busy", say: "One engagement is running" });
  assert.equal(overall(list("running", "running", "running")).say, "3 engagements are running");
});

test("a failed run isn't fine, until someone has dealt with it", () => {
  assert.deepEqual(overall(list("done", "failed")), { mood: "alarm", say: "One run failed" });
  assert.equal(overall(list("failed", "failed")).say, "2 runs failed");
  assert.equal(overall([{ status: "failed", closed_at: "2026-12-25T12:00:00Z" }]).mood, "asleep");
});

test("with nothing going on it rests", () => {
  assert.deepEqual(overall(list("done", null)), { mood: "calm", say: "Nothing is running" });
  assert.deepEqual(overall(list("stopped", null)), { mood: "asleep", say: "Nothing is running" });
});
