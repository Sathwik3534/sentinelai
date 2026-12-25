# SentinelAI

An AI agent that tests a web application for security holes, and the controls that keep the agent itself in check.

The target is [OWASP Juice Shop](https://owasp.org/www-project-juice-shop/), an app made vulnerable on purpose, in a lab without internet. The design assumes the agent has already been tricked. A web page can talk a model into anything, so the scope, the approvals and the limits are all enforced outside the model.

![The agent has found two problems and asks before it sends a login request](docs/screenshot.jpg)

**Status:** works end to end with the free demo script. The Claude mode is built and tested against a stand-in for the API, not yet against the real one. Next: measuring how well the real agent does.

## How a run works

1. You create an engagement for one lab target. The target can't be changed later.
2. The agent asks for one tool at a time: read a page, try common paths, send a request that can change something, or report a problem.
3. The backend checks every request. Anything outside the target is blocked. A request that can change something waits until you approve it.
4. The runner sends it. That's a separate container that can reach Juice Shop and nothing else.
5. You get findings with proof, a report to download, and a log of every step that shows if someone changed it.

## Stack

| Layer | Tech |
|---|---|
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind 4 |
| Backend | FastAPI, SQLAlchemy 2, Alembic, SQLite |
| Auth | argon2id, JWT access token (15 min, in memory), rotating opaque refresh token (httpOnly cookie) |
| AI | Claude Opus 5.6 with tool use, or a demo script when there is no key |
| Lab | OWASP Juice Shop on a Docker network without internet |

## Run it

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # run twice: SENTINEL_JWT_SECRET and SENTINEL_AUDIT_KEY
docker compose up --build
```

- App: http://localhost:3000
- Juice Shop: http://127.0.0.1:3001

Don't open Juice Shop as `localhost`. Browsers share cookies between ports, so it would be handed SentinelAI's login cookie.

To let Claude do the testing, put an `ANTHROPIC_API_KEY` into `.env`. A run stops at about $1. Set a spending limit in the Claude Console as well. What the target answers is then sent to the Claude API, which keeps it for 30 days with this model.

### Without Docker

Good for working on the app. The agent itself needs Docker, because the lab only exists there.

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export SENTINEL_JWT_SECRET=<generated> SENTINEL_AUDIT_KEY=<generated> SENTINEL_COOKIE_SECURE=false
alembic upgrade head   # creates or updates the tables
uvicorn app.main:app --reload --port 8000   # API docs: http://localhost:8000/api/docs

# frontend (second terminal)
cd frontend
npm install
npm run dev            # proxies /api/* to http://localhost:8000
```

### Tests

```bash
cd backend && pytest -q
cd frontend && npm test
```

## Architecture

```
             app network
Browser ──► Next.js :3000 ──(/api/* proxy)──► FastAPI ──► SQLite
                                                 │  └───► Claude API (only with a key)
                                                 │
                                                 │ socket file, no network in between
                                                 ▼
             lab network, no internet         runner ──► Juice Shop ◄── forwarder ◄── 127.0.0.1:3001
```

- The browser only talks to the Next origin, so the refresh cookie is first-party and the backend has no host port.
- The backend isn't on the lab network, and the runner isn't on the app network. A hacked runner has no way to reach the backend, the internet or a secret.
- Juice Shop has no internet either. A small forwarder makes it available to your own browser.

## Security design

The [threat model](docs/THREAT_MODEL.md) lists every threat with the test that covers it and what is still open.

### The agent

| Threat | Control |
|---|---|
| A page tells the agent to attack someone else | The host always comes from the engagement, never from the model. Checked in the backend, checked again in the runner, and the runner's network has no way out |
| Address tricks (`user@host`, odd IP formats, DNS rebinding, redirects) | Host and port must match exactly; it connects to the very IP address it checked, which must be private; redirects are reported, not followed |
| The agent changes or breaks something | Requests that can change something wait for a person. You see exactly what will be sent, invisible characters included. An approval works once, and only for the request you saw |
| The agent never stops | Ends after 30 steps, about $1 or 15 minutes; 20 runs a day; a stop button that holds |
| Text from the target poses as instructions | Fenced off with a random tag. This only lowers the odds, so everything above works without it |
| Findings carry scripts or links | Shown as plain text, only our own scripts may run (nonce-based CSP), marked as code in the report |
| Someone edits the log | Entries are signed in a chain with a key that isn't in the database, and the database refuses changes. Requests are logged before they go out |
| An answer from the target hacks the runner | No secrets, no internet, read-only, limited CPU and memory. The backend cuts its answers off at 100,000 bytes |

### Accounts and sessions

| Threat | Control |
|---|---|
| Password DB leak | argon2id hashes, auto-rehash on login when params change |
| Refresh token DB leak | Only SHA-256 of refresh tokens stored |
| XSS stealing session | Access token lives in memory only; refresh token is `httpOnly` |
| Stolen refresh token | Single-use rotation + **reuse detection**: replaying a rotated token revokes the whole token family, also when the copies arrive in parallel |
| CSRF on cookie endpoints | `SameSite=Strict` + required `X-Requested-With` header (forces CORS preflight) + cookie scoped to `/api/auth` |
| A website you visit uses the app behind your back (DNS rebinding) | The app only answers to its own name |
| Juice Shop gets the login cookie | It's opened under another name, `127.0.0.1` instead of `localhost` |
| Floods and strange input | Uploads over 10 KB are refused before they're read; refused input isn't repeated in the answer |
| JWT forgery | Algorithm pinned (blocks `alg=none` / confusion), `iss`/`aud`/`typ`/`exp` required |
| Brute force | Sliding-window limits per email and per IP, counted before the password check so parallel guesses can't slip past; `Retry-After` |
| User enumeration on login | Identical error + dummy argon2 verify so timing matches |
| Reading other people's engagements (IDOR) | Every lookup includes the owner; the same 404 for "not yours" and "doesn't exist" |
| Weak/placeholder secret | App refuses to boot with a short or placeholder secret |
| Secrets in logs, forged log lines | JSON lines with our own request IDs; no query strings, bodies, tokens or typed emails; database errors are logged without their values |
| Attack goes unnoticed | Failed and blocked logins and stolen refresh tokens are logged as warnings |
| Faulty or hijacked database migration | Runs in its own container with no network and no secrets; all-or-nothing; the app refuses to boot on a database that doesn't match |
| Container breakout blast radius | Non-root users, `cap_drop: ALL`, `no-new-privileges`, read-only backend FS, loopback-only ports |

### Known trade-offs

- `/register` returns 409 for taken emails, so enumeration is possible there. Rate-limited; real fix is email verification with an identical response either way.
- Rate limiter is in-memory, so it resets on restart and isn't shared across workers. Redis is the next step.
- Behind a proxy the limiter sees the proxy IP; per-email limit still holds. Fix by trusting `X-Forwarded-For` only from the known proxy.
- No automatic backup before a migration. One that fails is undone, but one that succeeds and is wrong is not.
- The agent runs in a thread of the backend. A restart ends a run that is working. One that waits for you carries on.
- A `GET` runs without asking, although a badly built target could change something on one.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).
