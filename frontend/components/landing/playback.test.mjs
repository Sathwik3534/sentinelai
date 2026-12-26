import assert from "node:assert/strict";
import test from "node:test";
import runs from "../../lib/recorded-runs.json" with { type: "json" };
import { scene } from "./playback.ts";

const { question } = scene(runs, 0, null);
const story = (yes) => scene(runs, Infinity, yes).events;

test("nothing plays before the visitor starts it", () => {
  assert.deepEqual(scene(runs, 0, null), { question, status: undefined, events: [], findings: [] });
});

test("it stops at the question and stays there without an answer", () => {
  for (let shown = 1; shown < question; shown++) assert.equal(scene(runs, shown, null).status, "running");
  for (const shown of [question, question + 1, 99]) {
    const { status, events } = scene(runs, shown, null);
    assert.equal(status, "waiting");
    assert.equal(events.at(-1).action, "approval needed");
  }
});

test("each answer leads to the end of its own recording", () => {
  for (const [yes, name, count] of [[true, "approved", 3], [false, "declined", 2]]) {
    assert.equal(scene(runs, question + 1, yes).events.at(-1).action, name);
    const end = scene(runs, runs[name].log.events.length, yes);
    assert.equal(end.status, "done");
    assert.deepEqual(end.findings.map((f) => f.title), runs[name].findings.map((f) => f.title));
    assert.equal(end.findings.length, count);
  }
});

test("a finding shows up together with its log entry", () => {
  for (let shown = 0; shown <= story(true).length; shown++) {
    const { events, findings } = scene(runs, shown, true);
    assert.equal(findings.length, events.filter((e) => e.action === "finding").length);
  }
});

test("after a no, the request is never sent", () => {
  assert.ok(story(true).slice(question).some((e) => e.action === "request"));
  assert.ok(!story(false).slice(question).some((e) => e.action === "request"));
});

// The page shows one beginning for both endings. That's only honest as long as this holds.
test("both recordings are the same up to the question, and the times never run backwards", () => {
  const beginning = (name) =>
    runs[name].log.events.slice(0, question).map(({ seq, action, detail }) => ({ seq, action, detail }));
  assert.deepEqual(beginning("approved"), beginning("declined"));
  for (const yes of [true, false]) {
    const times = story(yes).map((e) => e.at);
    assert.deepEqual(times, times.toSorted());
  }
});
