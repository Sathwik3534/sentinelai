# Devlog

## Day 0: 2026-12-19 · Scaffold + auth

**What:** Repo structure, Docker Compose with isolated Juice Shop lab, FastAPI auth, Next.js login/register/dashboard.

**Why:** Auth is the base everything else trusts. Getting it right first means every later endpoint just depends on `get_current_user`.

**Learned:**
- Access token in memory + refresh token in httpOnly cookie means XSS can't steal a long-lived credential from storage.
- Refresh rotation + reuse detection: a replayed old token proves theft, so revoke the whole family.
- Pin JWT algorithms, or attackers can send `alg=none`.
- Running a dummy password check for unknown emails keeps the timing identical, so it doesn't reveal which emails exist.

## Day 0 check: 2026-12-19 · Verified locally, roadmap extended

**What:** Ran Day 0 for real: 19 backend tests, frontend typecheck and build, and the Docker stack with 11 live checks. Stretched the roadmap from 6 to 10 weeks.

**Why:** Passing tests only prove what they test, so I also attacked the auth code with parallel requests before building on it.

**Found (not fixed yet):**
- One refresh token sent 8 times at once was accepted up to 5 times. Fix planned for Day 6.
- 30 parallel wrong passwords all got checked, although the limit is 5. Fix planned for Day 6.
- Behind the proxy all users share one IP, so about 20 failed logins lock everyone out for 15 minutes.
- Juice Shop and the backend both have a route to the internet, so the README isolation claim is wrong. README fix on Day 1, network fix on Day 22.

**Learned:**
- Race condition: "check, then update" in two steps lets parallel requests all pass the check. Make it one atomic step.
- An `internal` Docker network only isolates a container if that container isn't also on a normal network.

## Day 1: 2026-12-19 · Public repo + protected main

**What:** First commit, public GitHub repo, branch protection on `main`. Corrected the README network-isolation claim.

**Why:** A leaked secret stays in git history even after the file is deleted, so the secret check had to come before the first commit. Protection forces every change through a pull request, which CI can check from Day 2.

**Proof:** Pushed a throwaway commit straight to `main` and GitHub refused it (`GH006: Protected branch update failed`).

**Learned:**
- `.gitignore` only stops untracked files from being added. It does nothing for a file that is already committed.
- Branch protection skips admins unless `enforce_admins` is on, so a repo owner can bypass their own rules by default.
- If a secret does leak, rotate it first. Cleaning the history comes second, because someone may already have copied it.

## Day 2: 2026-12-19 · CI on every pull request

**What:** GitHub Actions workflow with two jobs: `backend` (pytest) and `frontend` (typecheck and production build). Both are required before anything merges into `main`.

**Why:** Branch protection forced pull requests but not working code. CI is also an attack target, so the token is read-only, actions are pinned to commits, and checkout leaves no credentials on disk.

**Proof:** Broke `test_me_requires_token` on purpose. `backend` failed and GitHub marked the pull request BLOCKED. Reverted it afterwards.

**Learned:**
- A failing check only warns you. It blocks a merge only when branch protection lists it as required.
- A version tag like `v7` can be moved to other code. A full commit hash can't.
- `pull_request_target` runs with access to secrets even for strangers' pull requests. `pull_request` doesn't.

## Day 3: 2026-12-20 · Linting, types and secret scanning

**What:** ruff and mypy (strict) for the backend, ESLint for the frontend, and pre-commit hooks with gitleaks. CI runs the same checks, plus a `secrets` job that scans the whole git history.

**Why:** A secret caught before the commit never enters history. Hooks can be skipped with `--no-verify`, so CI has to repeat the checks.

**Proof:** Tried to commit a random fake token, a `shell=True` command and a conditional React hook. All three were refused. In a throwaway clone, the history scan found a secret that had been added and then deleted.

**Learned:**
- Hooks are for fast feedback. CI is the real gate.
- First lint runs are mostly noise. I turned off `assert` and fake-password rules for tests only, so they still work on app code.
- gitleaks' pre-commit hook only looks at staged changes. Finding old secrets needs a separate history scan.
- mypy runs only in CI, because a hook doesn't have the project's Python packages.

## Day 4: 2026-12-25 · Database migrations

**What:** Alembic replaces `create_all()`. In Docker, a separate `migrate` job updates the database before the backend starts. The app refuses to start on a database that doesn't match the code.

**Why:** `create_all()` can only add missing tables, never change existing ones. The job gets no network and no secrets, because it only needs the database file.

**Proof:** Signed up on the Day 3 version, then upgraded: same data, still logged in. Shipped a migration that drops a table and crashes: it was undone and the backend didn't start. Removed the safety lines one at a time and the tests noticed all but one (turning foreign keys off, which is already SQLite's default).

**Found and fixed:** A database error wrote the user's email and password hash into the server log.

**Learned:**
- SQLite changes a column by copying the table and dropping the original. With foreign keys on, that drop also deletes every linked row, so "allow longer emails" would have logged everyone out.
- Python's sqlite3 doesn't cover `CREATE TABLE` with a transaction by default, so a crash can leave a half-changed database.
- Alembic sees a renamed column as drop + add. Generated migrations need reading before they're committed.
- A test that passes with and without the fix proves nothing. My first "several migrations at once" test did exactly that.
