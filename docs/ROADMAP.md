# SentinelAI: 10-week roadmap

Dec 20, 2026 → Feb 28, 2027. One small task per day (~1–2 h). Day 7 of each week is review + buffer + a 5-question quiz on that week.
Each task ends with passing checks, a DEVLOG entry, and a PR.

## Week 1 (Dec 20–26): Foundation that looks professional
- [x] Day 0: Scaffold + auth (JWT, rotating refresh, reuse detection, 19 tests)
- [x] Day 1: Git + GitHub repo, first push, branch protection on `main`; correct the README network-isolation claim before going public
- [x] Day 2: CI with GitHub Actions: pytest, tsc, next build on every PR
- [x] Day 3: Linting: ruff + mypy (backend), ESLint (frontend), pre-commit hooks
- [x] Day 4: Alembic migrations (replace create_all)
- [x] Day 5: Structured JSON logging + request IDs
- [x] Day 6: Fix two auth race conditions (refresh token reuse, login rate-limit bypass) with concurrent tests; pin the Juice Shop image (Makefile skipped: `make` isn't on this laptop, and the commands are in CLAUDE.md)
- [x] Day 7: Review: threat model v1 (`docs/THREAT_MODEL.md`), DEVLOG catch-up

## Week 2 (Dec 27–Jan 2): Engagements + scope engine
- [x] Day 8: Engagement model + CRUD API (owner-only access, IDOR tests)
- [x] Day 9: Scope engine: allowlist of hosts/ports, DNS resolution checks, only private addresses, so no internet, localhost or cloud metadata (SSRF-safe)
- [x] Day 10: Scope engine tests: DNS rebinding, IP encodings (`0x7f.1`, `2130706433`), redirects out of scope
- [x] Day 11: Audit log: append-only, hash-chained entries (tamper-evident)
- [x] Day 12: Frontend: engagements list + create form + detail page
- [x] Day 13: Frontend: audit log viewer
- [ ] Day 14: Review + buffer

## Week 3 (Jan 3–9): Agent core
- [x] Day 15: Claude API client wrapper: retries, timeouts, token accounting
- [x] Day 16: Tool registry: typed tool schemas, every call passes through the scope engine
- [x] Day 17: Agent loop: plan → tool call → observe, with limits for steps, dollars and time
- [x] Day 18: Runs persisted to DB (resume, inspect every step)
- [x] Day 19: Live agent steps in the UI (refreshes every 2 seconds instead of SSE, which is simpler)
- [x] Day 20: Run view UI: timeline of reasons, tool calls, results
- [ ] Day 21: Review + buffer

## Week 4 (Jan 10–16): Tools, sandbox, human-in-the-loop
- [x] Day 22: Sandbox first: tools run in a locked-down container on the `lab` network only, resource limits; remove Juice Shop's internet route
- [x] Day 23: Tool: HTTP probe that returns all headers for the agent to judge
- [x] Day 24: Tool: directory/endpoint discovery (rate-limited wordlist)
- [x] Day 25: Approval gate: risky tools pause the run until the user approves in UI
- [ ] Day 26: Prompt-injection defenses: untrusted-content wrapping, tool-output size caps, injection test cases from Juice Shop pages (wrapping and size caps done; trying it on the real model needs an API key)
- [x] Day 27: Tool: auth/injection checks on Juice Shop login (lab only), through the `send` tool with approval
- [ ] Day 28: Review + buffer

## Week 5 (Jan 17–23): Findings, reports, evaluation
- [x] Day 29: Findings model: title, severity, evidence, affected endpoint, reproduction steps
- [x] Day 30: Agent records findings via a tool; dedupe logic
- [x] Day 31: Findings UI, worst first (no filters yet)
- [x] Day 32: Report export (Markdown; PDF through any Markdown viewer)
- [x] Day 33: Eval harness: score the agent against 13 holes that Juice Shop really has (`python -m evals`)
- [x] Day 34: Eval results in the README and `docs/SCORE.md` (demo script: 3 of 13; Claude needs an API key)
- [ ] Day 35: Review + buffer

## Week 6 (Jan 24–30): Ship it
- [x] Day 36: Self-audit: Semgrep, Bandit, npm audit, ZAP baseline scan against SentinelAI itself; fix findings
- [ ] Day 37: Nonce-based CSP, persistent rate limiter, close remaining trade-offs from README (CSP done, packages and images pinned by hash, `/register` no longer tells who has an account)
- [x] Day 38: README glow-up: demo GIF, architecture diagram, badges, quickstart; the whole interface rebuilt in a cybercore look
- [x] Extra: chat helper that explains the app, looks things up and prepares the next step, but can't act by itself
- [x] Extra: a code by mail confirms the address of a new account, and replaces a forgotten password
- [x] Day 39: Docs: SECURITY.md, CONTRIBUTING.md, issue templates, MIT license
- [ ] Day 40: Release v1.0.0: tag, changelog, GitHub release
- [ ] Day 41: Launch: LinkedIn post + write-up of the security design
- [ ] Day 42: Resume v1 + first 3–5 tailored job applications (then 3–5 every week until the end)

## Week 7 (Jan 31–Feb 6): Red-team your own agent
- [x] Day 43: Map SentinelAI to the OWASP Top 10 for LLM Applications 2026: risk, control, test, gap (`docs/RED_TEAM.md`)
- [ ] Day 44: Prompt-injection attack suite with a measured success rate
- [x] Day 45: Assume the model is hijacked: scope escape and approval-bypass attacks
- [x] Day 46: Unsafe output (XSS through findings) and runaway-cost attacks
- [x] Day 47: Fix the gaps; publish before/after numbers (24 of 52 attacks got through, now 11)
- [ ] Day 48: Write-up 1: "Red-teaming my own pentest agent"
- [ ] Day 49: Review + quiz

## Week 8 (Feb 7–13): Second target, OWASP crAPI
- [ ] Day 50: crAPI on its own isolated network, pinned images
- [ ] Day 51: Remove Juice Shop assumptions from the agent
- [ ] Day 52: Authenticated API testing with two test users
- [ ] Day 53: BOLA checks (can user A read user B's data by changing an ID?)
- [ ] Day 54: Compare eval scores on both targets; release v1.1.0
- [ ] Day 55: Write-up 2: "Does a pentest agent generalize?"
- [ ] Day 56: Review + quiz

## Week 9 (Feb 14–20): Interview practice
- [ ] Day 57: Resume bullets with real numbers; LinkedIn and GitHub profile
- [ ] Day 58: Mock 1: project deep-dive
- [ ] Day 59: Mock 2: web security fundamentals
- [ ] Day 60: Mock 3: threat-model a system live
- [ ] Day 61: Mock 4: timed secure code review
- [ ] Day 62: Write-up 3: "Scope enforcement that doesn't trust the model"
- [ ] Day 63: Review + quiz

## Week 10 (Feb 21–28): Close the gaps
- [ ] Day 64: Re-study the weakest mock topics
- [ ] Day 65: Mock 5: AI security
- [ ] Day 66: Mock 6: behavioural stories
- [ ] Day 67: Full back-to-back mock loop
- [ ] Day 68: 3-minute demo video
- [ ] Day 69: Fresh-clone test and final release
- [ ] Day 70: Review + final quiz
- [ ] Day 71: Retro and the next 30 days of applications
