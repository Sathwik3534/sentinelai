# Interview Q&A

Questions this project prepares me for, with short model answers. Added as they come up.

## Auth

**Q: Your refresh tokens were "single-use" and the tests passed. How were they still reusable?** (Day 0)

The code checked that the token was unused, then marked it used, in two separate steps. Parallel requests could all pass the check before any of them marked it. That's a race condition, and my tests missed it because they sent one request at a time. The fix is a single atomic `UPDATE ... WHERE revoked_at IS NULL`: only one request can change the row, and the others are rejected.

## Secure development

**Q: You accidentally pushed an API key to a public repo. What do you do?** (Day 1)

Revoke and replace the key first, because bots can find it within minutes and deleting the file doesn't remove it from history. Then check the provider's logs for misuse while it was exposed. Only after that clean the git history, and add prevention: a secret scanner in pre-commit and CI, plus GitHub push protection.

**Q: How can a CI pipeline be attacked, and how did you harden yours?** (Day 2)

CI runs code automatically and often holds secrets, so it's a supply-chain target. An attacker can hijack a third-party action by moving its version tag, or open a pull request that runs their code. I pinned actions to full commit hashes, made the workflow token read-only, used `pull_request` instead of `pull_request_target`, and avoided self-hosted runners on a public repo. Both checks are required, and only GitHub Actions can report them as passed.

**Q: You have secret scanning in a pre-commit hook. Why run it again in CI?** (Day 3)

The hook runs on the developer's machine, so it can be skipped with `--no-verify` or never installed. It's there for fast feedback, not enforcement. CI runs somewhere the developer can't skip, and it scans the full history, because a secret that was committed and later deleted is still in old commits.
