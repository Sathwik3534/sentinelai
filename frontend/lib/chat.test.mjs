import assert from "node:assert/strict";
import { test } from "node:test";
import { newest } from "./chat.ts";

const say = (text, who = "you") => ({ who, text });
const size = (chat) => new TextEncoder().encode(JSON.stringify(chat)).length;

test("a short chat is sent as it is", () => {
  const chat = [say("Hi"), say("Hello", "helper"), say("What now?")];
  assert.deepEqual(newest(chat), chat);
});

test("only who said what is sent, not the buttons or the cost", () => {
  assert.deepEqual(newest([{ ...say("Hi", "helper"), buttons: [], cost: 1 }, say("What now?")]), [
    say("Hi", "helper"),
    say("What now?"),
  ]);
});

test("a long chat loses its beginning, never the question", () => {
  const chat = Array.from({ length: 30 }, (_, n) => say(`${n} ${"x".repeat(900)}`));
  const sent = newest(chat);
  assert.deepEqual(sent, chat.slice(-sent.length));
  assert.ok(sent.length > 5 && size(sent) < 9_500, `${sent.length} messages, ${size(sent)} bytes`);
});

test("letters count as many bytes as they take", () => {
  assert.ok(size(newest(Array(20).fill(say("ü€😀".repeat(200))))) < 9_500);
});

test("the server takes 40 messages at most", () => {
  assert.equal(newest(Array(100).fill(say("a"))).length, 40);
});

test("the question is sent even if it fills everything", () => {
  assert.deepEqual(newest([say("Hi"), say("€".repeat(4000))]), [say("€".repeat(4000))]);
});

test("an answer that is longer than the server takes back gets cut", () => {
  assert.equal(newest([say("x".repeat(5000), "helper"), say("Why?")])[0].text.length, 4000);
});

test("cutting never leaves half a character", () => {
  const [answer] = newest([say(`x${"😀".repeat(4000)}`, "helper"), say("Why?")].slice(0, 1));
  assert.equal([...answer.text].length, 4000);
  assert.ok(answer.text.isWellFormed());
});
