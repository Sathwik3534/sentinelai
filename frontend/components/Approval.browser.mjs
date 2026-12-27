// Opens the built app in the Chrome of this computer. The server's answers are made up. Run it with: npm run test:browser
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { after, test } from "node:test";
import { chromium } from "playwright-core";
import recorded from "../lib/recorded-runs.json" with { type: "json" };

const { request, findings, log } = recorded.approved;
const at = log.events[0].at;
const events = log.events.slice(0, log.events.findIndex((e) => e.action === "approved")); // it still waits for you
const run = { id: "1", status: "waiting", demo: true, pending: request, steps: 6, max_steps: 30, cost: 0, summary: null };
const api = {
  "/api/auth/refresh": { access_token: `.${btoa('{"sub":"me"}')}.` },
  "/api/auth/me": { id: "me", email: "you@example.com", created_at: at },
  "/api/engagements/1": { id: "1", name: "Login form", target: "juice-shop:3000", created_at: at, closed_at: null },
  "/api/engagements/1/runs": [{ ...run, started_at: at }],
  "/api/engagements/1/findings": findings,
  "/api/engagements/1/audit": { broken_at: null, events },
};

const app = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "localhost", "-p", "0"]);
after(() => app.kill());
const address = await new Promise((resolve, reject) => {
  let said = "";
  for (const out of [app.stdout, app.stderr])
    out.on("data", (text) => {
      said += text;
      const url = said.match(/http:\/\/localhost:\d+/); // port 0 means any free one, and the app says which
      if (url) resolve(url[0]);
    });
  app.on("exit", () => reject(new Error(said)));
});

test("nothing lies on the two answers of a request, wherever you scroll to", async (t) => {
  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  const page = await browser.newPage({ reducedMotion: "reduce" });
  let works = true;
  await page.route("**/api/**", (route) => {
    const json = works && api[new URL(route.request().url()).pathname];
    return route.fulfill(json ? { json } : { status: 503, json: { detail: "Backend unavailable" } });
  });
  await page.goto(`${address}/engagements/1`);
  const answers = page.getByRole("button", { name: /^(Approve and send|Decline)$/ });
  await answers.nth(1).waitFor();

  // Two messages at once take the most room: one about the click, and one about the page
  works = false;
  await page.getByRole("button", { name: "Stop the agent" }).click();
  await page.getByText("Stopping the agent failed").waitFor();
  await page.getByText("This page may be out of date").waitFor();

  // One for every layout in room.module.css, and the first one is the smallest window in which a message sticks
  for (const [width, height, helper] of [[320, 512], [390, 800], [820, 1180], [1280, 800], [1440, 900, "helper"]])
    await t.test([width, height, helper].filter(Boolean).join(" "), async () => {
      await page.setViewportSize({ width, height });
      if (helper) await page.locator("header").getByRole("button", { name: /helper/i }).click();
      assert.equal(await answers.evaluateAll(scroll), null);
    });
});

/** In the browser: moves the two answers through the whole window, and says what is wrong on the way */
async function scroll(answers) {
  const bar = document.querySelector("main [class*=head]"); // may lie on them: it sticks to the top, so you can scroll on
  const message = document.querySelector("[class*=notice]");
  const look = () => {
    const { top, bottom } = message.getBoundingClientRect();
    if (bottom <= 0 || top >= innerHeight) return "The message is out of sight";
    for (const answer of answers) {
      const box = answer.getBoundingClientRect();
      for (const x of [0.02, 0.25, 0.5, 0.75, 0.98])
        for (const y of [0.05, 0.5, 0.95]) {
          const hit = document.elementFromPoint(box.left + box.width * x, box.top + box.height * y);
          if (hit && !hit.contains(answer) && !answer.contains(hit) && !bar.contains(hit))
            return `"${hit.textContent}" lies on "${answer.textContent}"`;
        }
    }
    return null;
  };

  const { top, bottom } = answers[0].getBoundingClientRect();
  const [first, last] = [top + scrollY - innerHeight, bottom + scrollY];
  for (let y = first; y < last; y += 16) {
    scrollTo({ top: y, behavior: "instant" });
    let wrong;
    // The page moves the message a moment after it has scrolled. A slow computer gets half a second for that.
    for (let i = 0; i < 2 || (wrong && i < 30); i++) {
      await new Promise((done) => requestAnimationFrame(() => setTimeout(done)));
      wrong = look();
    }
    if (wrong) return `${wrong} (scrolled to ${Math.round(scrollY)})`;
  }
  return null;
}
