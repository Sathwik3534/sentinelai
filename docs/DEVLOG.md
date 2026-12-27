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

## Days 5 and 6: 2026-12-25 · Login races and structured logs

**What:** Two race conditions in the login are closed. Every request now writes one JSON line with its own ID. Juice Shop is pinned to one exact image.

**Why:** 8 parallel uses of one stolen token all worked, and 30 parallel password guesses all got through a limit of 5. Checking first and writing later leaves a gap in between.

**Proof:** After the fix 1 of 8 works, and exactly 5 of 30. Same result five times in a row.

**Learned:**
- Put the check and the change into one database statement. Then there is no gap.
- Count an attempt before checking the password, not after.
- An HTTP library logged full addresses, tokens included. It happened again later with a second library, and the same test caught it.

## Days 8 and 11: 2026-12-25 · Engagements and a log you can trust

**What:** An engagement is one test of one lab target, and the target can't be changed. Everything that happens in it goes into a log that shows if someone edited it.

**Why:** When an agent sends attacks, you need proof of what it did and didn't do. A normal table can be changed by anyone who gets into the database.

**How:** Each entry is signed together with the one before it. The key isn't in the database. The database also refuses changes, but that's only a speed bump: someone with full access can remove it.

**Proof:** On the running app I removed the protection and changed one word in entry 5. The app pointed at entry 5.

**Learned:**
- A plain hash chain isn't enough. Whoever changes an entry can recalculate all the hashes. With a secret key they can't.
- Signing the number of entries matters too. Without it, cutting off the newest ones goes unnoticed.

## Days 9, 10 and 22: 2026-12-25 · The agent can't leave the lab

**What:** All requests go through the runner, a small container that can reach Juice Shop and nothing else.

**Why:** A web page can talk a model into anything. So the question isn't "will it behave?" but "what happens when it doesn't?".

**Proof:** From inside the runner there's no way to the internet, to this computer or to the backend. 19 address tricks are refused.

**Found and fixed:**
- My first idea for cutting off Juice Shop's internet didn't work on Docker Desktop. I only know because I tried to connect out from inside.
- Juice Shop announces 12 bytes more than it sends on one page, so each request waited 6 seconds. A hostile target could do that on purpose. Now every request ends after 10 seconds.

**Learned:**
- DNS rebinding: a name can point to a safe address when you check it and to another one when you connect. So connect to the address you checked.
- Two containers can talk through a socket file. Then there's no network between them to attack.

## Days 12 to 32: 2026-12-25 · The agent, its pages and a report

**What:** The agent loop with four tools, limits, approvals, findings, pages and a report. Without an API key a demo script takes the model's place and sends real requests.

**Why build the loop myself:** A person has to approve single requests, and every step has to be checked and logged. That's the core of this project, so I want to own it.

**Proof:** I removed 24 safety checks one at a time, and the tests noticed every time. On the running app the demo found three real holes in Juice Shop, one of them admin access through SQL injection. 6 clicks on "Approve" sent one request.

**Not done:** The real Claude API hasn't been called yet, because there's no key. The code for it is tested against a stand-in.

**Learned:**
- An approval has to belong to one exact request. Otherwise the agent could swap it between looking and clicking.
- Text can hide things: some characters are invisible or turn the reading direction around. The approval card shows them as codes.
- The log entry comes before the request, so not even a crash can hide it.

## Days 7 and 37: 2026-12-25 · Threat model and strict script rules

**What:** `docs/THREAT_MODEL.md` lists each threat with its control, its test and what's still open. The browser now runs only our own scripts.

**Why:** Findings contain text from a hostile target. React shows it as plain text. The script rules are the second wall in case that ever fails.

**Learned:**
- A nonce is a random code that is new for every page view. Only scripts that carry it may run.
- Writing down what's still open is the useful part. It turned into the list of what to do next.

## Day 36: 2026-12-25 · Attacking my own app

**What:** Ran Semgrep, Bandit, pip-audit, npm audit and ZAP on SentinelAI itself. Then read the code like an attacker and tried every suspicion on the running app.

**Result:** The scanners found nothing. Reading and trying found five problems:

| Problem | Now |
|---|---|
| A website could point its own name at this laptop, sign up and start the agent. With an API key, that spends money | The app only answers to its own name |
| Three 150 MB uploads without a login took the web container from 49 MB to 1.3 GB of memory | Anything over 10 KB is refused before it's read. Memory stays at 50 MB |
| A runner taken over by a hostile page could send endless answers. They'd fill up the memory and go to the model, which costs money | Cut off at 100,000 bytes |
| Strange input crashed 8 requests. Refused input was also sent back, passwords included | Refused properly, and never repeated |
| Juice Shop at `localhost:3001` was handed SentinelAI's login cookie | It's opened as `127.0.0.1`, and SentinelAI doesn't work under that name |

**Learned:**
- A clean scan proves little. I planted 6 bugs to test Semgrep, and it found 3.
- "Only reachable from this laptop" isn't protection. Every website open in the browser runs on this laptop too.
- Browsers keep cookies apart by name, not by port.
- All 148 tests were green while the real app turned everyone away: Next.js doesn't pass the original name on to the backend. Tests don't replace trying the real thing.

## Days 33, 34 and 43 to 47: 2026-12-26 · Attacking my own agent, and scoring it

**What:** Two programs that test SentinelAI itself. The red-team range plays 52 attacks, most of them with an AI that always obeys the attacker. The scorecard counts how many of 13 holes in Juice Shop the agent really finds.

**Why:** "The agent can't leave the lab" is a claim. Now it's a test that runs on every pull request. And without a score, nobody can tell whether a change made the agent better.

**Result:** 24 attacks got through at first, 11 still do. Some of what they found:

| Problem | Now |
|---|---|
| The stop button was checked before a search for common paths, not inside it. In the test, 26 more requests went out | Checked before every single request |
| The agent had to quote a proof, but nobody checked the quote | It has to be in one of the target's answers |
| When a second model stepped in, only one of the two bills counted | Both count |
| A finding could be changed in the database, and the report still said that nobody had changed the log | Each finding is compared with the signed log |

A review by hand found one more: after a sign-out, the old token went on working for up to 15 minutes. Now every token ends together with its login.

**Proof:** For each control there is a test that switches it off. Then the attack has to get through, or the test was worthless. The numbers from before the fixes can be measured again, the commands are in `docs/RED_TEAM.md`.

**Learned:**
- A check only protects what comes right after it. If the work behind it takes long, the check has to be repeated inside.
- My fix for the stop button opened a new gap: 31 short answers instead of one meant 2.7 million characters if someone takes over the runner. I found it by asking what else the old code had limited.
- The score has to come from someone who isn't the agent. Here it's Juice Shop itself, or our signed log.
- One test passed on my Windows laptop and failed on Linux, because a library allows more nested levels there. Running GitHub's checks in a Linux container before pushing showed it.

## Day 38: 2026-12-26 · A new look, built around one request

**What:** All pages are new. A line of five stations shows where a request is right now: agent, guard, you, runner, target. The start page plays back two recorded runs.

**Why:** The idea of this project is hard to explain in words: the AI asks, code checks, a person decides. A picture that moves with the real run does it in seconds.

**Found and fixed on the way:**
- The box with the request is a security control, so I attacked it like one. Hundreds of accents on one letter painted over the next line, and 60 empty lines pushed the dangerous part off the screen. Both are shown as codes now.
- A click meant for something else could have approved a request. The buttons only work after the window had the focus for a second.
- If the server failed for a moment, the app threw people out, or said "signed out" although the login was still alive.

**Learned:**
- Showing everything isn't the same as seeing everything.
- Colours need a meaning. Green is you, blue is the agent, red is the guard, and nothing else uses them.
- Our own security rules block inline styles in the live app but not while developing. A lint rule now catches that early.

## 2026-12-26 · Someone else looks at it

**What:** Had the whole branch reviewed twice before anyone else sees it: once for security holes, once for sentences that promise more than the code keeps.

**Why:** I had planned the attacks and the defence myself. What I don't think of is missing in both.

**Result:** No way out of the lab, but 12 security problems, 4 of them medium and 8 low. And 20 places where the text claimed too much. The ones that taught me most:

| Problem | Now |
|---|---|
| The yes counted for whatever was in the database at that moment. Someone with access to it could swap the request after the person had read it | The request is compared with the signed log before it goes out |
| Our links open Juice Shop as `127.0.0.1`, so it doesn't get the login cookie. But a hacked Juice Shop can send the browser to `localhost` by itself | A small door in front of it turns everyone away who uses another name |
| The AI could report a serious problem as harmless. Later runs couldn't correct that, because the problem was already on the list | Another severity counts as a new report |
| 20 runs a day per account. But anyone can sign up twice, and all accounts share one API key | 20 runs a day for everyone together |
| A runner that was taken over could send one byte now and then, forever. The run never ended | The backend hangs up after 60 seconds |

**Found while fixing:**
- The log now contains how each run ended, and the app compares that with the database. My first version called old, honest logs changed: the old app had logged the cost rounded. I only saw it because I let the old version write a database and opened it with the new one.
- One test failed about once in 130 tries, by pure chance. 25 repetitions looked fine, 400 showed it. The attack now has a part that always ends the same way.

**Learned:**
- A person says yes to what is on the screen. So that is what has to go out, not what the database says later.
- "We always link to the safe address" protects nobody when the other side can choose the address too.
- Text needs reviewing like code. Most wrong sentences weren't lies. They had been true once, or almost.

## 2026-12-26 · A helper you can ask

**What:** A chat beside the page. It explains the app, looks up what the agent did and prepares the next step as a button: create a test, start or stop the agent, open an engagement, download the report. Without an API key, a script with fixed answers takes its place.

**Why:** Someone new sees words like "engagement" and "guard" and gets lost. And the moment that matters most, a yes or no to a request, is the one where people need an explanation.

**The catch:** The helper reads what the agent and the target wrote. So a page can trick it, just like the agent. If it could click for people, that page could too. That's why it can look, but not touch:

| How chat bots often work | How this one works |
|---|---|
| The bot does what you ask for, with your rights | It puts a button under its answer. You click, and the click goes out with your own login |
| It also answers the agent for you, if you're in a hurry | It can't. There is no such button, and a test tries to add one |
| "Our code only reads" | Its database connection is opened for reading only, so SQLite itself refuses every change |
| Links and pictures in the answers | Plain text. A picture's address can carry your data to a stranger the moment it loads |
| The price of an answer is added up afterwards | The highest possible price is set aside before asking. Ten questions at once can't go over $2 a day together |

**Found on the way:**
- A screen reader skipped every name inside a button: "Stop the agent in", and then nothing. The findings had the same bug since the redesign. Blind people heard "critical", but not what was critical. All of them use one component for foreign words, so it was one fix.
- I had written "it never sees login tokens" and then went through everything it reads. A request that went out leaves only a fingerprint of its token in the log. A blocked one was written down word for word, token included. Now both hide it.

**Then came the review.** It found four things that I had been sure about:

| What was wrong | What stops it now |
|---|---|
| The chat can lie over a request that waits. A double click on one of its buttons closed the chat with the first click and said yes with the second. "Keep it open", in the window that asks before you close an engagement, had the same hole since the redesign | The yes button is off until there was a quiet second to look. And everywhere in the app, the second half of a double click only counts on the button that got the first half |
| The helper could choose the name of a new engagement. The name is the headline of its page, so a trick page could have put "Approve and send is safe" above the next request | The app chooses the name: Test 2 |
| "SQLite itself refuses every change" was true until someone switched that off, with one line of SQL | The file is opened for reading only, and SQL can't open a second one |
| If the connection broke, the question counted as free. But Claude may have answered, and that costs money | Only a question that never left is free |

**Learned:**
- A click belongs to what a person saw when they decided to click. What is under the mouse when it lands can be something else.
- A test that cleans up after itself can hide the bug. Mine undid its own change at the end and then checked that nothing had changed. So I now run every new test against the old code first, and it has to fail there.
- A program that can be tricked and acts with someone else's rights is called a confused deputy. The cure isn't a smarter program, it's fewer rights.
- Three things together leak data: something private, text from a stranger, and a way out. The helper needs the first two, so the third had to go.
- What code can't stop has to be said out loud. The helper can still give bad advice, so the page says that below the chat.

## Day 39: 2026-12-26 · A license

**What:** SentinelAI is under the MIT license now. Everyone may use and change it, as long as the license text stays in it.

**Why:** Public doesn't mean free to use. Without a license, people may read the code here and not much more.

**Checked first:** There are no code files, fonts or pictures from other projects in this repository, and no package that the app needs forbids it.

**Learned:**
- Every package has a license too. Almost all of mine are MIT, BSD, Apache or similar, and those mostly want to be named.
- One image library that comes with Next.js is LGPL. Using it is fine, because it stays a separate part that anyone can swap. Whoever changes that library and passes it on has to share the change.

## 2026-12-27 · A code by mail

**What:** A new account now needs a code from a mail. "Forgot your password?" sends one as well, so a lost password is no longer the end of an account.

**Why:** Until today, anyone could make an account under my address. And the app told strangers who has one, because signing up with a taken address got another answer than with a free one.

**The catch:** "Forgot your password?" is a second front door. If it's weaker than the first one, all the work on the login was for nothing. So I first wrote down how I would break in:

| How I would try it | What stops me |
|---|---|
| Guess the code, 60 times at the same moment | There are 5 tries, and one is taken away before the code is even looked at |
| Read the code in your mailbox while you're away | It only works in the window that asked for it, and that one is yours |
| Sign up with your address and hope that you type in my code | Same reason: your window doesn't know my code |
| Look into the database | It only has hashes of the codes, and slow ones |
| Stay signed in as you while you change the password | A new password signs out every device |
| Find out who has an account | The page says the same with and without one, and takes the same time. Only the mail says more, and that goes to you |
| Fill your mailbox | 3 mails in 15 minutes |

**Still open:** Whoever reads your mails can ask for a code themselves. That's true for nearly every website: your mailbox is the key to all your accounts, so it needs the best password.

**Found on the way:**
- A login with the old password that was already on its way survived the new password. Now the login looks again, right before it's saved.
- My limit remembered every address it had refused, for good. Enough made-up addresses would have filled the memory.
- I took out 36 protections, one after the other, and ran the tests each time. 4 of them nobody missed. They have tests now.

**Learned:**
- The same words aren't enough. If one case takes 60 thousandths of a second longer, that's an answer too. So the app does the same slow work in both cases.
- A code beats a link here. A link needs the app's address in it, and tricking an app into putting another one there is a classic attack. And nobody should get used to clicking on links in mails about passwords.
- An app password for Gmail gives access to the Google account, not just to sending. For an app that only sends, a key that can only send is the better one.
- There are public rules for all of this, for example [from OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) and [from NIST](https://pages.nist.gov/800-63-4/sp800-63b.html). Reading them first saved me a few mistakes.

## 2026-12-27 · A door to the target

**What:** The page of a running test has a new layout. I stand in the middle, with the agent and the guard on my left. On my right is a door to the target, and it only opens while a request is on its way.

**Why:** The most important rule of this app is that nothing that could change the target goes out without a person's yes. Until now you had to read that. Now you can see it.

**Found and fixed before it went in:**
- In smaller windows, an error message could cover "Decline" and leave "Approve and send" free. Nobody wanted that, but it works like the websites that hide the "No" on purpose. Now a message stands above the two buttons. A script scrolled through the page in 13 window sizes and found no spot where it covers one of them.
- After a stop, the door said "Nothing is on its way". But a stopped run never logs the answer to its last request, so the app can't know that. Now it says that a request may have been on its way.
- While the agent tries a list of common paths, dozens of requests go out. The door called them "the request".

**Learned:**
- The layout is part of the security. A person can only say no if they see the button for it.
- "I don't see anything" and "there isn't anything" are two different sentences. An honest page doesn't mix them up.
- One of my checks said that all was fine, but it had never touched the button. A check only counts once I've seen it fail.

## 2026-12-27 · A test with a real browser

**What:** Before anything gets into `main`, GitHub now opens the app in a real Chrome. A request waits for a yes or no, the server breaks down, and two error messages show up. Then the test scrolls past the two buttons in five window sizes. If anything lies on "Approve and send" or "Decline", the check turns red, and nobody can merge. Not even me.

**Why:** Earlier today I fixed an error message that could cover "Decline". But only a script on my laptop knew about it. The next change to the layout could have brought the bug back, and nobody would have noticed. My other tests can't see it, because they have no screen.

**How I know that it works:** A green test can also mean that it looks at nothing. So I broke the page on purpose, in seven ways:

| What I did to the page | Window sizes that turned red |
|---|---|
| Put the old bug back | 4 of 5 |
| Took out the rule that moves the message | 4 of 5 |
| Stopped watching where the buttons are | 4 of 5 |
| Watched too small a part of the window | 3 of 5 |
| Made the message too wide for its place | 1 of 5 |
| Hid the message instead of moving it | 5 of 5 |
| Added a cookie banner | 5 of 5 |

**Decided against:** The full Playwright package. It comes with a second test runner and usually downloads its own browsers. Its core is a single package that needs no others, and GitHub's machine already has Chrome. The catch: Firefox and Safari aren't tested.

**Learned:**
- Breaking your own code to test your tests has a name: mutation testing.
- A test should say what must be true, and not how I fixed it. Mine says "nothing lies on the buttons". That's why it also caught the cookie banner, although I had never thought of one before.
- A script on my laptop protects nothing. A rule only holds if something checks it at every change.
