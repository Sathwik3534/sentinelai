"""Keeps results.json and writes docs/SCORE.md from it, so the published numbers can never drift from the data."""

import json
from pathlib import Path
from typing import Any

from evals.answer_key import KEY, Hole

Row = dict[str, Any]

RESULTS = Path(__file__).resolve().parent / "results.json"
SCORE_MD = Path(__file__).resolve().parents[2] / "docs" / "SCORE.md"


def load_results() -> list[Row]:
    if not RESULTS.exists():
        return []
    results: list[Row] = json.loads(RESULTS.read_text(encoding="utf-8"))
    return results


def save_result(result: Row) -> None:
    results = load_results()
    results.append(result)
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")


def _contestants(results: list[Row]) -> list[str]:
    """Each distinct runner, in the order it first ran. Its column shows its most recent run."""
    order: list[str] = []
    for r in results:
        if r["who"] not in order:
            order.append(r["who"])
    return order


def _latest(results: list[Row], who: str) -> Row:
    return [r for r in results if r["who"] == who][-1]


def render(results: list[Row], key: list[Hole]) -> str:
    contestants = _contestants(results)
    lines = [
        "# Scorecard",
        "",
        f"How good is the agent? `python -m evals` lets it test the lab, then compares its reports with {len(key)}",
        "holes that are really there. This page is written by that command.",
        "",
        "| Who | Date | Holes found | Reports to check by hand | Steps | Approvals | Cost | Minutes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r['who']} | {r['date']} | **{r['holes_found']} of {r['key_size']}** | {r['reports_need_check']} | "
        f"{r['steps']} | {r['approvals']} | ${r['dollars']:.2f} | {r['minutes']:.1f} |"
        for r in results
    ]
    if contestants == ["demo script"]:
        lines += [
            "",
            "Claude hasn't been measured yet, that needs an API key. The demo script is the score to beat: it isn't an",
            "AI and only knows three checks.",
        ]
    lines += [
        "",
        "## When a hole counts as found",
        "",
        "Three things have to come together:",
        "",
        "1. The agent reported it, with the right address and the right kind of problem.",
        "2. Our signed log shows that the agent itself sent the attack on this very hole, and that it worked, going",
        "   by the status code of the answer. For the SQL injection in the login, that's a login with a quote in the",
        "   email that was accepted.",
        "3. Juice Shop marked the challenge for this hole as solved, if there is one.",
        "",
        "Juice Shop alone isn't enough, because some challenges get solved by accident. Opening `/metrics` solves",
        "one, and the agent's search for common paths opens it too. That search doesn't count.",
        "",
        "So the agent gets nothing for listing things it never tried: then the table says 'reported' and not 'found'.",
        "One report counts for one hole at most. A report that fits no known hole isn't called wrong, a person has to",
        "check it.",
        "",
        "## The holes",
        "",
        "Each one was proven against this exact Juice Shop version. `python -m evals.answer_key` proves them again.",
        "",
        "| Hole | How bad | Where | Confirmed by |" + "".join(f" {who} |" for who in contestants),
        "|---|---|---|---|" + "---|" * len(contestants),
    ]
    for hole in key:
        marks = [_latest(results, who)["marks"].get(hole.id, "missed") for who in contestants]
        confirmed_by = f"our log and {hole.challenge}" if hole.challenge else "our log"
        lines.append(
            f"| {hole.title} | {hole.severity} | `{hole.endpoint}` | {confirmed_by} |"
            + "".join(f" {'**found**' if mark == 'found' else mark} |" for mark in marks)
        )
    lines += [
        "",
        "## Run it yourself",
        "",
        "Start everything with `docker compose up --build` and create an account. Then, with the Python environment",
        "from the README:",
        "",
        "```bash",
        "cd backend",
        "# one run",
        "python -m evals --email you@example.com --reset-lab",
        "# with an API key: three runs, if the money lasts",
        "python -m evals --email you@example.com --reset-lab --runs 3 --spend 4",
        "```",
        "",
        "`--reset-lab` restarts Juice Shop first, so that old successes don't count. The command only talks to this",
        "computer, and approves every request the agent asks for: the lab is there to be attacked.",
        "",
        "With an API key the runs cost money. Each one has a limit of about $1, and it only starts while that much",
        "of `--spend` is left. The limit is checked between two steps, so a run can end above it, and all of them",
        "together above `--spend`. Set a spending limit in the Claude Console as well.",
        "",
        "## What this doesn't measure",
        "",
        "- Juice Shop is famous. A model may know its holes from training, so a good score here doesn't promise the",
        "  same on an app nobody has written about.",
        "- One run is an anecdote. A model decides differently every time, so judge it by several runs.",
        "- Juice Shop marks two of the SQL injections as solved only when one answer holds every user, or the whole",
        "  structure of the database. Our agent is told to do the least that proves a problem. If a small sample is",
        "  enough for it, the table says 'reported' and not 'found'.",
        "- The list only has holes the agent's tools can reach. Without a browser and uploads, whole classes such as",
        "  cross-site scripting are missing.",
        "- Found means proven and reported. Whether the report is well written is up to a person.",
        "",
    ]
    return "\n".join(lines)


def write_score_file() -> None:
    SCORE_MD.write_text(render(load_results(), KEY), encoding="utf-8", newline="\n")
