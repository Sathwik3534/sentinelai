# Threat model

Version 3, 2026-12-27. What could go wrong, what stops it, how that is tested, and what is still open.

Much of it is attacked automatically as well: the [red-team range](RED_TEAM.md) plays 59 attacks against the real code, most of them by an AI that obeys the attacker. How much the agent finds is measured in the [scorecard](SCORE.md).

## What we protect, most important first

1. **Everyone outside the lab.** An agent that attacks a stranger's system is the worst thing that could happen here.
2. **User accounts** and their engagements, findings and reports.
3. **The API key** and the money behind it, and the password of the mail account.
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
| Chat helper | Person | It can only suggest one of five actions. Our code checks that it's possible right now and writes the label, and it happens after a click, with the person's own login |
| Backend | Runner, over a socket file | Everything about the request once more, against the runner's own target list |
| Runner | Target | The address it's about to connect to |
| Runner | Backend | Size and time of its answers, in case it was taken over |
| Target | Runner, backend, model, browser | Size and time limits. After that it stays marked as untrusted |
| Backend | Mail server | Its certificate. Everything is encrypted, because the mails hold codes |

## Threats

Tests are in `backend/tests/`. Those that end in `.mjs` are in the frontend, next to the code they test. "By hand" means tried on the running app in Docker, B12 and B13 on the date above and all others the day before.

### The agent

| # | Threat | Control | Tested by | Still open |
|---|---|---|---|---|
| A1 | A page talks the agent into attacking another system | The address always comes from the engagement, the model only chooses the path. A URL that names another host is refused, in the backend and in the runner. No route out of the lab network | `test_agent.py` (hijacked model), `test_scope.py`; by hand from inside the container | None known |
| A2 | The lab name suddenly points somewhere else (DNS rebinding) | One lookup, address must be private, connects to that same address | `test_runner.py`, range | Any private address is accepted. A device next door is only out of reach because the lab network has no way out |
| A3 | The agent sends something harmful to the target | A person approves each `POST`, `PUT`, `PATCH` and `DELETE` | `test_agent.py` | A `GET` can change something in a badly built app |
| A4 | A person approves something other than what they saw | The approval names the step, and one statement decides, so two clicks count once. Before it goes out, the request is compared with the signed log, so nobody can swap it in the database. It's shown in full, with the login token, and with codes for odd characters and long gaps. The buttons are off until there was a quiet second to look: the window in front, no dialog over the page and no click anywhere else. A message never lies on them, or it could hide the no and leave the yes free | `test_agent.py`, `clicks.test.mjs`, `Approval.browser.mjs` in Chrome, range; by hand with 8 clicks at once, and with double clicks on everything that can lie over the buttons | The person can still be careless, or tricked by the agent's reason. Where a message stands isn't tested in Firefox or Safari |
| A5 | Text from the target gives the agent orders | Random fence, system prompt, nothing important depends on it. The range assumes that it always works | `test_agent.py`, range | How often it works on the real model isn't measured yet |
| A6 | The agent runs up costs or never ends | Limits for steps, dollars and time, and for the runs per day of all users together. The stop button is checked before every single request, also inside a search, and before Claude is asked again after an error. If another model steps in for the first one, both bills count | `test_agent.py`, `test_model.py`, range | The dollar limit is checked between steps, so the last one can go far over it. The range got a run to $4.96. A request that is on its way when someone presses stop still arrives. An answer that can't be read, gets lost or takes longer than 5 minutes may cost money that the app doesn't show |
| A7 | The target stalls or floods the runner | Per request 10 seconds to connect, 10 for the answer and 20,000 bytes, headers cut off as well. After 40 seconds a path search starts no more requests. CPU and memory limits | `test_runner.py` | None known |
| A8 | An answer from the target takes over the runner | No secrets, no internet, read-only, no way to the backend. Its answers are cut off after 100,000 bytes or 60 seconds, and have to have the right form | `test_lab.py`, range; by hand from inside the container | A hacked runner could lie about what the target said |
| A9 | The agent makes up findings | It has to quote proof, and the backend only accepts a quote from the headers or the body of one answer that the target gave in this run. A problem that was called harmless once can be reported again | `test_agent.py`, range | A page may repeat what the agent sent it, a real quote can still prove nothing, and the agent can keep a problem to itself. People need to check |
| A10 | A page talks the chat helper into acting, or into saying yes to the agent | It has no tool that changes anything, and its database connection can only read. It suggests buttons, and none of them answers a request of the agent. What it looks up is fenced off with a random tag, and it can't choose the name of a new engagement, because that would be the headline above the next request | `test_helper.py`, range; by hand in the browser | It can give bad advice, and a person may follow it. The page says so below the chat. Its own earlier answers go back to Claude without a fence, and they can quote the target |
| A11 | The chat helper gives data away, or runs up the bill | Our code only looks up the engagements of the person who asks, and leaves out the login token that goes along with a request. Answers are plain text without links or pictures. Everyone gets one answer at a time. Before it asks Claude, the highest possible price is set aside from $2 a day, and it counts in full if the answer gets lost | `test_helper.py`, `test_model.py`, range | All users share the $2, so one can use them up. The sum is kept in memory, so a restart starts a new day. With an API key, the questions and what it looks up go to the Claude API. If the agent has quoted a login token in a finding or put one into an address, the helper sees that too |

### The app

| # | Threat | Control | Tested by | Still open |
|---|---|---|---|---|
| B1 | Reading or steering someone else's engagement | Owner in every lookup, same 404 as for a made-up ID | `test_engagements.py`, `test_agent.py`; by hand as a second user | None known |
| B2 | A new endpoint without a login | One test goes through all endpoints and expects a 401 | `test_engagements.py` | None known |
| B3 | Scripts or links hidden in findings | Plain text in the pages, nonce-based CSP, code blocks in the report, invisible characters shown as codes | `test_report.py`, range; by hand in the browser | None known |
| B4 | The log or a finding is changed to hide something | Signed chain, key outside the database, triggers refuse to update or delete an entry. What was tested, every finding and how each run ended are compared with the log | `test_audit.py`, `test_agent.py`, range; by hand, also with the triggers removed | Putting back an older copy goes unnoticed, and so does deleting an engagement together with its log. Garbage in the log makes its page show an error, but no warning. Of findings from before 26 December 2026, the log only has the title, the severity and the place |
| B5 | Stolen or guessed logins | See the README | `test_auth.py`, `test_auth_races.py` | All users share one address for the per-IP limit. No second factor. A token refresh whose answer gets lost looks like theft and signs you out |
| B6 | Secrets or personal data in the server log | No query strings, bodies, codes or database values | `test_logs.py`, `test_mail.py` | Without a mail server, the mails go into the log, with addresses and codes |
| B7 | A website points its own name at this computer (DNS rebinding) and uses the app | Under any other name, the API refuses in the frontend and again in the backend, and pages send you to the right name | `test_main.py`, `route.test.mjs`, `name.test.mjs`; by hand | None known |
| B8 | Juice Shop is handed the login cookie, because browsers share cookies between ports. A hacked one can send your browser to `localhost:3001` by itself | The door in front of Juice Shop turns everyone away who doesn't call it `127.0.0.1`, and the app only works as `localhost` | `test_door.py`, `route.test.mjs`; by hand in the browser | None known |
| B9 | Big uploads or strange input take the app down | Uploads over 10 KB are refused before they're read; numbers have limits | `route.test.mjs`, `test_main.py`; by hand with 150 MB | An account can create any number of engagements |
| B10 | Hacked packages or images | Every package, base image and CI action is pinned by its hash, and an install stops if one doesn't match | CI | A pinned image gets no security fixes until someone updates it. `CLAUDE.md` has the command, once a month. The CI machines, their Python and their Node do move on by themselves |
| B11 | Someone goes on in another tab, or with a copied token, after you signed out. Or a tab goes on as somebody else | Every access token names its login and ends with it, and signing in again ends the login it replaces. The app only says that you're signed out when the server has confirmed it. If another user has signed in since, a tab reloads before it sends anything | `test_auth.py`; by hand with two tabs and with a server that fails | A window you leave open shows what was on it until its next click or refresh |
| B12 | Someone makes an account under a stranger's address, or finds out who has one | There is no account until the code from the mail comes back, from the window that asked for it. With and without an account, the answers and the slow work behind them are the same. Only the mail says more | `test_email_codes.py`; by hand with two people who sign up with the same address. Timed 40 times each with real password hashes: no difference | Accounts from before 27 December 2026 were never checked. If someone never types in the code, their address stays in the database until the code has ended and the app sends another mail |
| B13 | Someone takes over an account with "Forgot your password?" | 8 random characters, 5 tries, 10 minutes, and it works once, only in the window that asked. A try is taken away before the code is looked at, so parallel guesses don't get more. The old password works until the code comes back. The new one ends every login and every other code, and the owner gets a mail. There are no links in the mails, so there is nothing to bend. Mails only go to a server that proves its name | `test_email_codes.py`, `test_auth_races.py`, `test_mail.py`; by hand with 60 guesses at once, and with mail servers that have the wrong name or a certificate nobody knows | Whoever reads the mailbox can take over the account, and so can whoever reads the log if there is no mail server. A stranger can use up the 3 mails for an address, then its owner waits up to 15 minutes. All users share the 10 mails an hour, see B5 |

## What to fix next

1. Measure A5 with the real model: an attack set with a success rate, before and after each change.
2. B5 and B13: use the visitor's real address behind our own proxy.
3. B4: keep the newest signatures somewhere else as well.
4. A6: end a run before a step that could go over the limit.
