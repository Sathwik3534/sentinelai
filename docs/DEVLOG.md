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
