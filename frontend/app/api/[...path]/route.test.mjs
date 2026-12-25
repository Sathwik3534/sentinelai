import assert from "node:assert/strict";
import test from "node:test";
import { POST } from "./route.ts";

let forwarded = 0;
globalThis.fetch = async () => {
  forwarded++;
  return new Response("{}");
};

async function send(headers) {
  const req = { method: "POST", headers: new Headers(headers), nextUrl: { search: "" }, arrayBuffer: async () => null };
  forwarded = 0;
  const res = await POST(req, { params: Promise.resolve({ path: ["health"] }) });
  return [res.status, forwarded];
}

test("our own name gets through", async () => {
  for (const host of ["localhost:3000", "localhost"]) assert.deepEqual(await send({ host }), [200, 1]);
});

test("the name Juice Shop is opened under doesn't, or it would get our login cookie", async () => {
  assert.deepEqual(await send({ host: "127.0.0.1:3000" }), [400, 0]);
});

test("a website that points its name at this machine doesn't", async () => {
  for (const host of ["evil.example:3000", "localhost.evil.example", "evil.example:localhost", ""])
    assert.deepEqual(await send({ host }), [400, 0]);
});

test("big uploads are refused before anyone reads them", async () => {
  const host = "localhost:3000";
  assert.deepEqual(await send({ host, "content-length": "10000" }), [200, 1]);
  assert.deepEqual(await send({ host, "content-length": "10001" }), [413, 0]);
  assert.deepEqual(await send({ host, "transfer-encoding": "chunked" }), [413, 0]);
});
