# Interview Q&A

Questions this project prepares me for, with short model answers. Added as they come up.

## Auth

**Q: Your refresh tokens were "single-use" and the tests passed. How were they still reusable?** (Day 0)

The code checked that the token was unused, then marked it used, in two separate steps. Parallel requests could all pass the check before any of them marked it. That's a race condition, and my tests missed it because they sent one request at a time. The fix is a single atomic `UPDATE ... WHERE revoked_at IS NULL`: only one request can change the row, and the others are rejected.
