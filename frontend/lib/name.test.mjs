import assert from "node:assert/strict";
import test from "node:test";
import { isOurs, underOurName } from "./name.ts";

test("only our own name is ours", () => {
  for (const host of ["localhost:3000", "localhost"]) assert.equal(isOurs(host), true, host);
  for (const host of ["127.0.0.1:3000", "evil.example:3000", "localhost.evil.example", "evil.example:localhost", "", null])
    assert.equal(isOurs(host), false, String(host));
});

test("a page that was opened under another name is sent to the same page under ours", () => {
  const at = (page, host) => underOurName(new URL(page, "http://0.0.0.0:3000"), host).href;
  assert.equal(at("/engagements/7?a=b", "127.0.0.1:3900"), "http://localhost:3900/engagements/7?a=b");
  assert.equal(at("/", "[::1]:3000"), "http://localhost:3000/");
  assert.equal(at("/login", "evil.example"), "http://localhost/login");
});

test("nobody can use that to send people somewhere else", () => {
  const page = new URL("http://0.0.0.0:3000/");
  page.pathname = "//evil.example/x";
  for (const host of ["evil.example:3000", "evil.example:3000@evil.example", "a:b:c", null])
    assert.equal(underOurName(page, host).hostname, "localhost", String(host));
});
