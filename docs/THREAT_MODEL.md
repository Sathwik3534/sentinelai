# Threat model

Version 1, 2026-12-25. What could go wrong, what stops it, how that is tested, and what is still open.

## What we protect, most important first

1. **Everyone outside the lab.** An agent that attacks a stranger's system is the worst thing that could happen here.
2. **User accounts** and their engagements, findings and reports.
3. **The API key** and the money behind it.
4. **The audit log**, the proof of what was done.
5. **The computer** this runs on.

## Who we protect it from

- **The target.** It's hostile on purpose. Pages, headers, redirects, addresses and even response times are under its control.
- **The model.** A page can trick it, so we treat it like an unknown user: it may ask for things, nothing more.
- **Another signed-in user** who wants someone else's data.
- **Someone without an account.**
- **A website open in the same browser.** It can send requests to this computer, so "only reachable from here" isn't enough.
- **Someone who can write to the database** and wants to hide what happened.

## Where trust changes

| From | To | What is checked there |
|---|---|---|
| Browser | FastAPI, through Next.js | Name in the address bar, size, login, owner of the data, input, rate limits |
| Model | Backend | Tool name, input, scope, approval, limits |
| Backend | Runner, over a socket file | Everything about the request once more, against the runner's own target list |
| Runner | Target | The address it's about to connect to |
| Runner | Backend | Size and time of its answers, in case it was taken over |
| Target | Runner, backend, model, browser | Size and time limits. After that it stays marked as untrusted |

## Threats

Tests are in `backend/tests/`, and `route.test.mjs` is next to the proxy in the frontend. "By hand" means tried on the running app in Docker on the date above.

### The agent

| # | Threat | Control | Tested by | Still open |
|---|---|---|---|---|
| A1 | A page talks the agent into attacking another system | Host taken from the engagement, exact match in backend and runner, no route out of the lab network | `test_agent.py` (hijacked model), `test_scope.py`; by hand from inside the container | None known |
| A2 | The lab name suddenly points somewhere else (DNS rebinding) | One lookup, address must be private, connects to that same address | `test_runner.py` | None known |
| A3 | The agent sends something harmful to the target | A person approves each `POST`, `PUT`, `PATCH` and `DELETE` | `test_agent.py` | A `GET` can change something in a badly built app |
| A4 | A person approves something other than what they saw | The approval names the step; the stored request is what gets sent; one statement decides, so two clicks count once; odd characters shown as codes | `test_agent.py`; by hand with 6 clicks at once | The person can still be careless, or tricked by the agent's reason |
| A5 | Text from the target gives the agent orders | Random fence, system prompt, nothing important depends on it | `test_agent.py` | How often it works on the real model isn't measured yet |
| A6 | The agent runs up costs or never ends | Limits for steps, dollars, time and runs per day; stop button checked before every request | `test_agent.py` | The dollar limit is checked between steps. Pages built to be as expensive as possible could push one run to almost $3 |
| A7 | The target stalls or floods the runner | 10 seconds and 20,000 bytes per request, headers cut off as well, 40 seconds per path search, CPU and memory limits | `test_runner.py` | None known |
| A8 | An answer from the target takes over the runner | No secrets, no internet, read-only, no way to the backend. Its answers are cut off at 100,000 bytes | `test_lab.py`; by hand from inside the container | A hacked runner could lie about what the target said |
| A9 | The agent makes up findings | It has to quote proof; the report tells the reader to check | None | A model can still be wrong. People need to check |

### The app

| # | Threat | Control | Tested by | Still open |
|---|---|---|---|---|
| B1 | Reading or steering someone else's engagement | Owner in every lookup, same 404 as for a made-up ID | `test_engagements.py`, `test_agent.py`; by hand as a second user | None known |
| B2 | A new endpoint without a login | One test goes through all endpoints and expects a 401 | `test_engagements.py` | None known |
| B3 | Scripts or links hidden in findings | Plain text in the pages, nonce-based CSP, code blocks in the report | `test_report.py`; by hand in the browser | None known |
| B4 | The log is changed to hide something | Signed chain, key outside the database, triggers refuse changes | `test_audit.py`; by hand, also with the triggers removed | Swapping the whole database for an older copy goes unnoticed |
| B5 | Stolen or guessed logins | See the README | `test_auth.py`, `test_auth_races.py` | All users share one address for the per-IP limit. No second factor |
| B6 | Secrets or personal data in the server log | No query strings, bodies or database values | `test_logs.py` | None known |
| B7 | A website points its own name at this computer (DNS rebinding), signs up and starts the agent | Frontend and backend refuse every name but their own | `test_main.py`, `route.test.mjs`; by hand | None known |
| B8 | Juice Shop is handed the login cookie, because browsers share cookies between ports | The app only works as `localhost`, and Juice Shop is opened as `127.0.0.1` | `route.test.mjs`; by hand in the browser | Nothing stops you from typing `localhost:3001` |
| B9 | Big uploads or strange input take the app down | Uploads over 10 KB are refused before they're read; numbers have limits | `route.test.mjs`, `test_main.py`; by hand with 150 MB | An account can create any number of engagements |
| B10 | Hacked packages or images | Exact versions; lab images and CI steps pinned by hash | CI | Python packages and the Python and Node base images aren't pinned by hash |

## What to fix next

1. Measure A5 with the real model: an attack set with a success rate, before and after each change.
2. B5: use the visitor's real address behind our own proxy.
3. B4: keep the newest signature somewhere else as well.
4. B10: pin Python packages and base images by hash.
