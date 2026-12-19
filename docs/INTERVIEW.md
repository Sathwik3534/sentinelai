# Interview Q&A

Questions this project prepares me for, with short model answers. Added as they come up.

## Auth

**Q: Your refresh tokens were "single-use" and the tests passed. How were they still reusable?** (Day 0)

The code checked that the token was unused, then marked it used, in two separate steps. Parallel requests could all pass the check before any of them marked it. That's a race condition, and my tests missed it because they sent one request at a time. The fix is a single atomic `UPDATE ... WHERE revoked_at IS NULL`: only one request can change the row, and the others are rejected.

## Secure development

**Q: You accidentally pushed an API key to a public repo. What do you do?** (Day 1)

Revoke and replace the key first, because bots can find it within minutes and deleting the file doesn't remove it from history. Then check the provider's logs for misuse while it was exposed. Only after that clean the git history, and add prevention: a secret scanner in pre-commit and CI, plus GitHub push protection.
