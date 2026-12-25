# SentinelAI

Agentic pentest assistant. Claude drives scoped recon and testing against a deliberately vulnerable lab target (OWASP Juice Shop), with security controls designed around the agent itself.

**Status:** Phase 1 done (scaffold + auth). Next: engagements, scope locks, agent loop.

## Stack

| Layer | Tech |
|---|---|
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind 4 |
| Backend | FastAPI, SQLAlchemy 2, Alembic, SQLite |
| Auth | argon2id, JWT access token (15 min, in memory), rotating opaque refresh token (httpOnly cookie) |
| AI | Anthropic Claude with tool use (Phase 3) |
| Lab | OWASP Juice Shop on an internal Docker network |

## Run it

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # run twice: SENTINEL_JWT_SECRET and SENTINEL_AUDIT_KEY
docker compose up --build
```

- App: http://localhost:3000
- Juice Shop: http://localhost:3001
- API docs (dev only): http://localhost:3000/api/docs

### Without Docker

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export SENTINEL_JWT_SECRET=<generated> SENTINEL_AUDIT_KEY=<generated> SENTINEL_COOKIE_SECURE=false
alembic upgrade head   # creates or updates the tables
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev            # proxies /api/* to http://localhost:8000
```

### Tests

```bash
cd backend && pytest -q
```

## Architecture

```
Browser ──► Next.js :3000 ──(/api/* proxy)──► FastAPI :8000 ──► SQLite
                                                   │
                                                   └── lab network (internal, no egress) ──► Juice Shop
```

- The browser only talks to the Next origin, so the refresh cookie is first-party and the backend has no host port.
- `lab` is `internal: true`: a container attached **only** to it has no route to the internet. Future scanner containers will join only this network, so even a prompt-injected agent can't hit a real target.
- **Known gap:** the backend (also on `app`) and Juice Shop (also on `juice_ui`, for the localhost:3001 port) are each on a second, non-internal network, so both can reach the internet today. Fix planned for Day 22 of the [roadmap](docs/ROADMAP.md).

## Auth design (Phase 1)

| Threat | Control |
|---|---|
| Password DB leak | argon2id hashes, auto-rehash on login when params change |
| Refresh token DB leak | Only SHA-256 of refresh tokens stored |
| XSS stealing session | Access token lives in memory only; refresh token is `httpOnly` |
| Stolen refresh token | Single-use rotation + **reuse detection**: replaying a rotated token revokes the whole token family, also when the copies arrive in parallel |
| CSRF on cookie endpoints | `SameSite=Strict` + required `X-Requested-With` header (forces CORS preflight) + cookie scoped to `/api/auth` |
| JWT forgery | Algorithm pinned (blocks `alg=none` / confusion), `iss`/`aud`/`typ`/`exp` required |
| Brute force | Sliding-window limits per email and per IP, counted before the password check so parallel guesses can't slip past; `Retry-After` |
| User enumeration on login | Identical error + dummy argon2 verify so timing matches |
| Weak/placeholder secret | App refuses to boot with a short or placeholder `JWT_SECRET` |
| Secrets in logs, forged log lines | JSON lines with our own request IDs; no query strings, bodies, tokens or typed emails; database errors are logged without their values |
| Attack goes unnoticed | Failed and blocked logins and stolen refresh tokens are logged as warnings |
| Faulty or hijacked database migration | Runs in its own container with no network and no secrets; all-or-nothing; the app refuses to boot on a database that doesn't match |
| Container breakout blast radius | Non-root users, `cap_drop: ALL`, `no-new-privileges`, read-only backend FS, loopback-only ports |

### Known trade-offs

- `/register` returns 409 for taken emails, so enumeration is possible there. Rate-limited; real fix is email verification with an identical response either way.
- Rate limiter is in-memory, so it resets on restart and isn't shared across workers. Redis is the next step.
- Behind a proxy the limiter sees the proxy IP; per-email limit still holds. Fix by trusting `X-Forwarded-For` only from the known proxy.
- CSP still allows `'unsafe-inline'` scripts. Next step is nonce-based CSP.
- No automatic backup before a migration. One that fails is undone, but one that succeeds and is wrong is not.

## Roadmap

1. ~~Scaffold + auth~~
2. Engagements: create a scoped engagement (target allowlist = lab hosts only), audit log
3. Agent loop: Claude tool use with a tool registry (HTTP probe, directory enum, header analysis), human approval for risky tools, step and token budgets
4. Findings: structured findings with evidence, severity, report export
5. Hardening: prompt-injection defenses (target content treated as untrusted data), sandboxed tool containers on `lab` only
