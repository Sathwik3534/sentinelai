# SentinelAI

[![CI](https://github.com/Sathwik3534/sentinelai/actions/workflows/ci.yml/badge.svg)](https://github.com/Sathwik3534/sentinelai/actions/workflows/ci.yml)

An AI agent that looks for security holes in a web app, on a short leash. Code checks every request. The agent opens pages on its own, and sends nothing else without a person's yes.

![A run from start to finish: the helper prepares a test, the agent looks around and asks before it sends a login request. A door to the target stays shut until the yes. Then the agent proves a critical hole](docs/demo.gif)

The target is [OWASP Juice Shop](https://owasp.org/www-project-juice-shop/), an app made vulnerable on purpose, in a lab without internet. A web page can talk an AI into anything, so the design assumes that this has already happened. Where the agent may go, what needs a yes and when it has to stop is enforced outside the model.

## What has been measured

| | Result |
|---|---|
| [59 attacks on our own controls](docs/RED_TEAM.md), most of them by an AI that obeys the attacker from the first step | **47 stopped.** 12 get through, each with its reason |
| [13 holes that Juice Shop really has](docs/SCORE.md) | The free demo script finds **3**. Claude hasn't been measured yet, that needs an API key |

**Status:** works from start to finish with the demo script. The Claude mode is built, but so far it was only tested against a fake Claude API, not the real one.

## Run it

You need Docker and Python.

```bash
git clone https://github.com/Sathwik3534/sentinelai
cd sentinelai
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # or python3
```

Run the last line twice, and put the results into `.env` as `SENTINEL_JWT_SECRET` and `SENTINEL_AUDIT_KEY`. Then start everything:

```bash
docker compose up --build
```

- **The app:** http://localhost:3000. Create an account first, with a password of at least 12 characters. It stays on your computer. The app then wants a code from a mail. As long as it has no mail server, that mail is in the backend's log: `docker compose logs backend -n 20`.
- **Juice Shop:** http://127.0.0.1:3001. It doesn't open as `localhost`, because browsers share cookies between ports, and then it would be handed SentinelAI's login cookie.

To let Claude do the testing, put an `ANTHROPIC_API_KEY` into `.env`. After about $1 it may only sum up, but that last step can be expensive: the worst run we could build comes to $4.96. The chat helper stops at $2 a day, but a restart of the app starts a new day. So set a spending limit in the Claude Console as well. What the target answers and what you ask the helper is then sent to the Claude API, which keeps it for 30 days with this model.

To get real mails, put an account that can send them into `.env`. [`.env.example`](.env.example) says how.

## How a run works

1. You create an engagement for one lab target. The target can't be changed later.
2. The agent asks for one tool at a time: read a page, try common paths, send a request that can change something, or report a problem.
3. The backend checks every request. Anything outside the target is blocked. Pages are opened without asking, any other request waits until you approve it.
4. The runner sends it. That's a separate container that can reach Juice Shop and nothing else.
5. You get findings with proof, a report to download, and a log of everything the agent sent, which shows if someone changed it.

Lost on the way? **Ask the helper**, a chat beside the page. It explains the app, looks up what the agent did and prepares the next step as a button. Nothing happens before you click it, and it has no button that says yes to the agent.

```mermaid
flowchart LR
    you(["You"]) --> next
    subgraph app["App network"]
        next["Next.js"] --> api["FastAPI"]
        api --> db[("SQLite")]
    end
    subgraph lab["Lab network, no internet"]
        runner["Runner"] --> shop["Juice Shop"]
        door["Door"] --> shop
    end
    claude["Claude API"] <-. "only with a key" .-> api
    mail["Mail server"] <-. "only if you set one up" .-> api
    api == "socket file, no network" ==> runner
    you -. "127.0.0.1:3001" .-> door
```

- Your browser only talks to Next.js, so the login cookie stays on one site, and the backend can't be reached from outside.
- The backend isn't on the lab network, and the runner isn't on the app network. A hacked runner has no way to reach the backend, the internet or a secret.
- Juice Shop has no internet either. The door is only there so that you can look at it, and it only opens for `127.0.0.1`.

| Layer | Tech |
|---|---|
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind 4 |
| Backend | FastAPI, SQLAlchemy 2, Alembic, SQLite |
| Accounts | argon2id, access token (15 minutes, in memory, ends when you sign out), refresh token that works once (httpOnly cookie), codes by mail for new accounts and forgotten passwords |
| AI | Claude Opus 5.6 with tool use, or a demo script when there is no key |

## Security design

The [threat model](docs/THREAT_MODEL.md) lists the threats we know, how each one is tested and what is still open.

| Threat | Control |
|---|---|
| A page tells the agent to attack someone else | The address always comes from the engagement, never from the model. The runner has its own list of targets, and its network has no way out |
| Address tricks (`user@host`, odd IP formats, DNS rebinding, redirects) | Host and port must match exactly; it connects to the very IP address it checked, which must be private; redirects are reported, not followed |
| The agent changes or breaks something | Every request except opening a page waits for a person. You see exactly what will be sent, invisible characters and login token included. An approval works once, and if someone swaps the request in the database in the meantime, it isn't sent |
| The agent never stops | After 30 steps, about $1 or 15 minutes of work in one go it may only sum up; 20 runs a day for all users together; a stop button that is checked before every single request |
| Text from the target poses as instructions | Fenced off with a random tag. This only lowers the odds, so everything above works without it |
| Findings carry scripts or links | Shown as plain text, only our own scripts may run (nonce-based CSP), marked as code in the report |
| Someone edits the log or a finding | Entries are signed in a chain with a key that isn't in the database, and the database refuses to update or delete them. The target, the findings and how each run ended are compared with the log. Requests are logged before they go out |
| The agent makes up a finding | It has to quote its proof, and the quote has to be in one of the target's answers. What it means is up to you to check |
| A page uses the chat helper to get around all this | The helper can look, but not touch. Its database connection can only read, and our code only looks up your own engagements for it. It suggests buttons, but our code writes their labels, nothing happens without your click, and none of them answers a request of the agent. Its answers are plain text: no links, no pictures, nothing that could carry data out |
| An answer from the target hacks the runner | No secrets, no internet, read-only, limited CPU and memory. The backend cuts its answers off after 100,000 bytes or 60 seconds |

<details>
<summary><b>Accounts, sessions and the server</b></summary>

| Threat | Control |
|---|---|
| Password DB leak | argon2id hashes, auto-rehash on login when params change |
| Refresh token DB leak | Only SHA-256 of refresh tokens stored |
| XSS stealing session | Access token lives in memory only; refresh token is `httpOnly` |
| Stolen refresh token | Single-use rotation + **reuse detection**: replaying a rotated token revokes the whole token family, also when the copies arrive in parallel |
| Someone goes on after you signed out | Every access token names the login it belongs to, and ends with it. The same goes for "sign out everywhere" and for a stolen refresh token. Signing in again ends the login it replaces |
| CSRF on cookie endpoints | `SameSite=Strict` + required `X-Requested-With` header (forces CORS preflight) + cookie scoped to `/api/auth` |
| A website you visit uses the app behind your back (DNS rebinding) | The API only answers under its own name, and pages opened under another one send you to `localhost` |
| Juice Shop gets the login cookie | Its door turns everyone away who doesn't call it `127.0.0.1`. The app only works as `localhost`, so the browser keeps their cookies apart |
| Floods and strange input | Uploads over 10 KB are refused before they're read; refused input isn't repeated in the answer |
| JWT forgery | Algorithm pinned (blocks `alg=none` / confusion), `iss`/`aud`/`typ`/`exp` required |
| Brute force | Sliding-window limits per email and per IP, counted before the password check so parallel guesses can't slip past; `Retry-After` |
| User enumeration | Signing in, signing up and "Forgot your password?" answer the same with and without an account, and do the same slow work, so the time doesn't tell either. Only the mail says more, and that goes to the owner of the address |
| An account under a stranger's address | There is no account until the code from the mail comes back, from the window that asked for it |
| Someone gets in through "Forgot your password?" | A code is 8 random characters, with 5 tries and 10 minutes. It works once, and only together with a ticket that nobody but the asking window has. Parallel guesses don't get more tries, and the database only has hashes of both |
| Someone knows your password, and you set a new one | That ends every login and every other code, even a login that is on its way at that moment. You get a mail about it |
| The app is used to flood a mailbox | 3 mails per address in 15 minutes, and 10 an hour per IP |
| Codes are read on their way to the mail server | Encrypted from the first byte, and only to a server that proves its name |
| Reading other people's engagements (IDOR) | Every lookup includes the owner; the same 404 for "not yours" and "doesn't exist" |
| Weak/placeholder secret | App refuses to boot with a short or placeholder secret |
| Secrets in logs, forged log lines | JSON lines with our own request IDs; no query strings, bodies, tokens or typed emails; database errors are logged without their values. The exception: without a mail server, the mails go into the log |
| Attack goes unnoticed | Failed and blocked logins, wrong codes, new passwords and stolen refresh tokens are logged as warnings |
| Faulty or hijacked database migration | Runs in its own container with no network and no secrets; all-or-nothing; the app refuses to boot on a database that doesn't match |
| Container breakout blast radius | Non-root users, `cap_drop: ALL`, `no-new-privileges`, read-only backend FS, loopback-only ports |

</details>

### Known trade-offs

- Whoever can read your mails can take over your account with "Forgot your password?". Without a mail server, that is everyone who can read the backend's log.
- A stranger can use up the 3 mails for your address. Then you wait up to 15 minutes for a code.
- A code dies with its window. Reload the page, and you have to ask for a new one.
- Rate limiter is in-memory, so it resets on restart and isn't shared across workers. Redis is the next step.
- Behind a proxy the limiter sees the proxy IP, and our own Next.js is one. So all users share the limits per IP, also the 10 mails an hour; per-email limits still hold. Fix by trusting `X-Forwarded-For` only from the known proxy.
- No automatic backup before a migration. One that fails is undone, but one that succeeds and is wrong is not.
- The agent runs in a thread of the backend. A restart ends a run that is working. One that waits for you carries on.
- A `GET` runs without asking, although a badly built target could change something on one.
- A request that is already on its way when you press stop still arrives.
- The chat helper reads text from the target, so a page can talk it into bad advice. The page says so below the chat. Its daily budget is kept in memory, so a restart starts a new day.
- If the answer to a token refresh gets lost, for example in a crash, you're signed out: using the old token again looks like theft. A short grace period would prevent that, but it would help a thief as well.

## Work on it

You need Python 3.13, Node 22.18 or newer, and Chrome for the browser test. Set up once:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cd ../frontend
npm ci
```

Then, with that `.venv` active:

```bash
cd backend
pytest -q
python -m redteam             # attack our own controls: no Docker, no API key, no network
python -m evals --email you@example.com --reset-lab   # score the agent, needs the running app and your account in it
cd ../frontend
npm test
npm run test:browser          # builds the app and opens it in Chrome: does anything lie on the two answers?
```

<details>
<summary><b>Start it without Docker</b></summary>

Good for working on the app. The agent itself needs Docker, because the lab only exists there.

```bash
# backend
cd backend
export SENTINEL_JWT_SECRET=<generated> SENTINEL_AUDIT_KEY=<generated> SENTINEL_COOKIE_SECURE=false
alembic upgrade head   # creates or updates the tables
uvicorn app.main:app --reload --port 8000   # API docs: http://localhost:8000/api/docs

# frontend (second terminal)
cd frontend
npm run dev            # http://localhost:3000, passes /api/* on to http://localhost:8000
```

The mails with the codes show up in the backend's terminal.

</details>

Read on: [how to contribute](CONTRIBUTING.md), [how to report a security problem](SECURITY.md), the [roadmap](docs/ROADMAP.md) and the [devlog](docs/DEVLOG.md).

SentinelAI is free to use and change under the [MIT license](LICENSE).
