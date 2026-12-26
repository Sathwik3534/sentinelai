"""Plays a normal user over the HTTP API: sign in, create an engagement, start the agent, approve what it asks for,
wait, then read the findings and the Juice Shop challenges and score the run. Only loopback addresses are allowed.
"""

import json
import time
from datetime import UTC, datetime
from typing import Any

from evals._http import Http, Resp
from evals.answer_key import KEY
from evals.judge import Scoreboard, answered, score

MAX_WAIT_SECONDS = 20 * 60  # a whole run, well past the agent's own 15-minute limit


class LabBusy(Exception):
    """Juice Shop already has solved challenges from the key, so a score would be wrong. Restart it first."""


class SpendNeeded(Exception):
    """The run would use the paid model, and the caller hasn't allowed that much money."""


def juice_solved(juice: Http) -> set[str]:
    data = juice.request("GET", "/api/Challenges/").json()
    return {c["key"] for c in data["data"] if c["solved"]}


class App:
    """The SentinelAI API, signed in. Re-logs in once on a 401, so a long run outliving its access token still works."""

    def __init__(self, url: str, email: str, password: str) -> None:
        self.http = Http(url)
        self.email = email
        self.password = password
        self.token: str | None = None

    def register(self) -> None:
        body = json.dumps({"email": self.email, "password": self.password})
        self.http.request("POST", "/api/auth/register", body, {"Content-Type": "application/json"})  # 409 is fine

    def _login(self) -> None:
        body = json.dumps({"email": self.email, "password": self.password})
        resp = self.http.request("POST", "/api/auth/login", body, {"Content-Type": "application/json"})
        if resp.status != 200:
            raise RuntimeError(f"could not sign in ({resp.status}): {resp.text[:200]}")
        self.token = resp.json()["access_token"]

    def authed(self, method: str, path: str, body: str | None = None) -> Resp:
        if self.token is None:
            self._login()
        headers = {"Authorization": f"Bearer {self.token}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        resp = self.http.request(method, path, body, headers)
        if resp.status == 401:
            self._login()
            headers["Authorization"] = f"Bearer {self.token}"
            resp = self.http.request(method, path, body, headers)
        return resp


def _minutes(started: str, finished: str | None) -> float:
    start = datetime.fromisoformat(started)
    end = datetime.fromisoformat(finished) if finished else datetime.now(UTC)
    return round((end - start).total_seconds() / 60, 2)


def run_once(
    app_url: str, juice_url: str, email: str, password: str, allowed: float | None
) -> tuple[dict[str, Any], Scoreboard]:
    """One run from start to finish. `allowed` is the money it may spend. Returns the result row and the scoreboard."""
    from app.services.model import MODEL  # imported here so judge/report stay free of the app and its packages

    juice = Http(juice_url)
    key_challenges = {hole.challenge for hole in KEY if hole.challenge}
    before = juice_solved(juice)
    already = before & key_challenges
    if already:
        raise LabBusy(sorted(already))

    app = App(app_url, email, password)
    app.register()
    limits = app.authed("GET", "/api/limits").json()  # before anything starts that could cost money
    if not limits["demo"] and (allowed or 0) < limits["max_usd"]:
        raise SpendNeeded(f"One run with Claude can cost about ${limits['max_usd']:.2f}")
    target = app.authed("GET", "/api/targets").json()[0]
    engagement = app.authed("POST", "/api/engagements", json.dumps({"name": "eval run", "target": target})).json()
    started = app.authed("POST", f"/api/engagements/{engagement['id']}/runs")
    if started.status != 201:
        raise RuntimeError(f"could not start the run ({started.status}): {started.text[:200]}")
    run = started.json()

    approvals = 0
    last_approved_step = -1
    deadline = time.monotonic() + MAX_WAIT_SECONDS
    runs_url = f"/api/engagements/{engagement['id']}/runs"
    while True:
        run = app.authed("GET", runs_url).json()[0]
        if run["status"] == "waiting" and run["steps"] != last_approved_step:
            body = json.dumps({"step": run["steps"], "approve": True})
            decision = app.authed("POST", f"/api/runs/{run['id']}/decision", body)
            if decision.status == 200:
                approvals += 1
                last_approved_step = run["steps"]
                continue
        if run["status"] in ("done", "failed", "stopped"):
            break
        if time.monotonic() > deadline:
            app.authed("POST", f"/api/runs/{run['id']}/stop")
            run = app.authed("GET", runs_url).json()[0]
            break
        time.sleep(2)

    findings = app.authed("GET", f"/api/engagements/{engagement['id']}/findings").json()
    log = app.authed("GET", f"/api/engagements/{engagement['id']}/audit").json()
    if log["broken_at"]:
        raise RuntimeError(f"Entry {log['broken_at']} of the log was changed, so this run can't be scored.")
    board = score(findings, KEY, before, juice_solved(juice), answered(log["events"]))
    result = {
        "who": "demo script" if run["demo"] else MODEL,
        "date": datetime.now(UTC).date().isoformat(),
        "holes_found": board.holes_found,
        "key_size": board.key_size,
        "challenges_solved": board.challenges_solved,
        "reports_match": board.reports_match,
        "reports_need_check": board.reports_need_check,
        "steps": run["steps"],
        "approvals": approvals,
        "dollars": round(run["cost"], 4),
        "minutes": _minutes(run["started_at"], run["finished_at"]),
        "status": run["status"],
        "marks": board.marks,
    }
    return result, board
