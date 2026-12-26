import assert from "node:assert/strict";
import test from "node:test";
import { reveal, revealAll } from "./reveal.ts";

test("text that would be shown backwards is shown as what it is", () => {
  assert.equal(reveal("safe\u202Egnp.exe"), "safe\\u{202e}gnp.exe");
  assert.equal(reveal("a\u200Bb\u0000c\u{E0041}d\uFEFFe\u2066f"), "a\\u{200b}b\\u{0}c\\u{e0041}d\\u{feff}e\\u{2066}f");
  assert.equal(reveal("blank\u3164letter\u2028line"), "blank\\u{3164}letter\\u{2028}line");
});

test("normal text in any language stays readable", () => {
  const text = "It’s “fine”.\n\tŽluťoučký kůň, 日本語, 5 €";
  assert.equal(reveal(text), text);
});

test("characters that carry hidden data show up, and so does a blank that isn't a space", () => {
  assert.equal(reveal("v\uFE0F1\u{E0141}"), "v\\u{fe0f}1\\u{e0141}");
  assert.equal(reveal("a\u2800b\u180Bc"), "a\\u{2800}b\\u{180b}c");
});

test("accents can't pile up and paint over the lines around them", () => {
  assert.equal(reveal("n\u0305\u033f\u0305\u033f!"), "n\u0305\u033f\\u{305}\\u{33f}!");
  const vietnamese = "Vie\u0302\u0323t Nam"; // two accents on one letter are normal
  assert.equal(reveal(vietnamese), vietnamese);
});

test("before something is sent, lookalike letters show as well", () => {
  assert.equal(revealAll("/\u0430dmin\t😀\n"), "/\\u{430}dmin\\u{9}\\u{1f600}\n");
  assert.equal(revealAll('{"email": "\' OR 1=1--"}'), '{"email": "\' OR 1=1--"}');
});

test("a gap can't push a part of the request out of sight", () => {
  const gap = "\n".repeat(60);
  assert.equal(revealAll(`{"a":1,${gap}"role":"admin"}`), '{"a":1,[60 spaces and line breaks]"role":"admin"}');
  assert.equal(revealAll(`1,${" \n".repeat(30)}2`), "1,[60 spaces and line breaks]2");
  assert.equal(revealAll(`1,${" ".repeat(4000)}2`), "1,[4000 spaces and line breaks]2");
});

test("a request that is only written over several lines stays as it is", () => {
  const body = JSON.stringify({ user: { address: { street: { name: "Main" } } } }, null, 2);
  assert.equal(revealAll(body), body);
  assert.equal(revealAll("POST /login\napplication/json\n\n{}"), "POST /login\napplication/json\n\n{}");
});
