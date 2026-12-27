"""`python -m evals --runs N`: plays N runs against your lab, scores each, and updates results.json and docs/SCORE.md.

It signs in with your account and asks for the password, or takes it from EVAL_PASSWORD. The runs show up in the app.
"""

import argparse
import getpass
import os
import subprocess
import sys
import time
from pathlib import Path

from evals._http import Http, loopback_only
from evals.answer_key import KEY
from evals.harness import LabBusy, SpendNeeded, juice_solved, run_once
from evals.report import save_result, write_score_file


def reset_lab(juice_url: str) -> None:
    """Restarts Juice Shop and waits until it has forgotten its solved challenges."""
    repo = Path(__file__).resolve().parents[2]
    subprocess.run(["docker", "compose", "restart", "juice-shop"], cwd=repo, check=True, capture_output=True)  # noqa: S607
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        time.sleep(2)
        try:
            if not juice_solved(Http(juice_url)) & {hole.challenge for hole in KEY}:
                return
        except (OSError, ValueError):
            continue  # still starting
    raise LabBusy("Juice Shop didn't come back")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evals", description="Scores the agent against known holes.")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument(
        "--spend", type=float, help="about how many dollars all runs together may cost, needed with an API key"
    )
    parser.add_argument(
        "--reset-lab", action="store_true", help="restart Juice Shop before every run. Your own progress in it is lost"
    )
    parser.add_argument("--app-url", default="http://localhost:3000", type=loopback_only)
    parser.add_argument("--juice-url", default="http://127.0.0.1:3001", type=loopback_only)
    parser.add_argument("--email", required=True, help="of your account in the app")
    args = parser.parse_args()
    password = os.environ.get("EVAL_PASSWORD") or getpass.getpass(f"Password for {args.email}: ")
    left = args.spend

    for _ in range(args.runs):
        try:
            if args.reset_lab:
                reset_lab(args.juice_url)
            result, _board = run_once(args.app_url, args.juice_url, args.email, password, left)
        except LabBusy as e:
            print(f"Juice Shop has to be fresh, or old successes would count: {e.args[0]}. Try --reset-lab.")
            return 1
        except SpendNeeded as e:
            print(f"{e}, and only ${left or 0:.2f} is allowed. Allow more with --spend.")
            return 1
        left = None if left is None else left - result["dollars"]
        save_result(result)
        write_score_file()
        print(
            f"{result['who']}: {result['holes_found']} of {result['key_size']} holes found, "
            f"{result['reports_need_check']} reports to check by hand, {result['steps']} steps, "
            f"{result['approvals']} approvals, ${result['dollars']:.2f}, {result['minutes']:.1f} minutes"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
