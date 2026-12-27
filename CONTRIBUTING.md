# Contributing

Ideas, bug reports and pull requests are welcome. For anything bigger than a small fix, open an issue first, so nobody works for nothing. Security problems go to the place named in [SECURITY.md](SECURITY.md).

## Set it up

The README shows how to [start everything](README.md#run-it) and how to [install what the checks need](README.md#work-on-it). Then, once per clone:

```bash
backend/.venv/bin/pre-commit install      # Windows: backend/.venv/Scripts/pre-commit install
```

It looks for secrets, bugs and style problems before every commit.

## Before you open a pull request

```bash
cd backend
ruff check .
ruff format --check .
mypy
pytest -q
cd ../frontend
npm run lint
npm run typecheck
npm test
npm run test:browser   # builds the app and opens it in your Chrome
```

- One topic per pull request, with a test that fails without your change.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org), for example `fix: count parallel logins`.
- New packages need a good reason. Every version is exact, and every Python package is locked with its hash.

## Rules that keep the agent in check

- Nothing important may depend on the model behaving. Assume a page has already tricked it.
- The lab is the only target, in code and in tests.
- A new tool needs a scope check, a log entry and an attack in `backend/redteam/`. If it can change something on the target, it also needs an approval.
- A new endpoint needs a login, and a test that shows what a stranger gets.
- Text from the model or the target is data. On screen it only appears through `<Quote>`, in the machine typeface.

## The look

- Colours say who acts: green is you, blue is the agent, red is the guard. They're never decoration.
- `components/Eye.tsx` shows what the agent is doing. One per screen, and its state is always written next to it.
- No `style` attributes. The content security policy blocks them in the live app, and ESLint tells you.
