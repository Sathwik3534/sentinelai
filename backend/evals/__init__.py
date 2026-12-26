"""The scorecard of SentinelAI.

Measures how well the testing agent does against the lab: of the holes that are really there, how many it finds,
how much of what it reports is true, and what that costs. Kept outside `app/` so it is never shipped.

- `evals.answer_key`: the known holes of this Juice Shop version, each with a probe that proves it is real.
- `evals.judge`: the scoring, a plain function with no network, so it can be tested.
- `evals.harness`: plays a normal user over the HTTP API and collects what happened.
- `python -m evals`: runs the agent and writes the result; `python -m evals.answer_key`: proves the key still holds.
"""
