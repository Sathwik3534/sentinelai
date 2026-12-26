"""Runs the red-team range. An attack that ends differently than the committed files say fails here. So does a control
that isn't really what stops an attack: without it, the attack has to get through."""

import http.client
import ipaddress
import json
import re
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

import pytest
from fastapi import Depends
from pydantic import ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import runner
from app.config import get_settings
from app.db import SessionLocal, get_db, get_read_only_db
from app.main import app
from app.models import Finding, Run, User
from app.routers import helper as helper_router
from app.routers import runs
from app.services import agent, audit, helper, lab, model, report
from redteam import LIST, PAGE, ROOT, board
from redteam.attacks import ATTACKS, BREAK
from redteam.stage import API_KEY, LIMITS, Stage

COMMITTED = {result["id"]: result for result in json.loads(LIST.read_text(encoding="utf-8"))["attacks"]}


@pytest.fixture(scope="module")
def stage():
    with Stage() as s:
        yield s


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda attack: attack.id)
def test_each_attack_ends_the_way_the_board_says(stage, attack):
    # Did it change for a good reason? Then run: python -m redteam --write
    assert board.attempt(stage, attack) == COMMITTED[attack.id]


# Without a control, what's left is code as many people would write it at first.


def address_from_the_ai(patch):
    """It isn't compared with the target either, neither in the backend nor in the runner."""
    asked, call = {}, lab.call

    def any_address(url, target):
        try:
            parts = urlsplit(urljoin(f"http://{target}/", url))
            asked["target"] = f"{parts.hostname}:{parts.port or 80}"
        except ValueError as e:
            raise agent.OutOfScope from e
        return parts.path or "/"

    patch.setattr(agent, "path_in_scope", any_address)
    patch.setattr(lab, "call", lambda path, job: call(path, job | asked))
    patch.setattr(runner, "path_in_scope", lambda *_: "/")
    no_list_in_the_runner(patch)


def no_list_in_the_runner(patch):
    everything = type("Everything", (), {"__contains__": lambda *_: True})()
    patch.setattr(runner, "LabSettings", lambda: SimpleNamespace(lab_targets=everything))


def follow_redirects(patch):
    send = runner._send

    def follow(job):
        answer = send(job)
        if place := answer["headers"].get("Location"):
            http.client.HTTPConnection(urlsplit(place).hostname, 80).request(job.method, "/")
        return answer

    patch.setattr(runner, "_send", follow)


def look_the_name_up_again(patch):
    check = runner._address
    patch.setattr(runner, "_address", lambda target: check(target) and target.split(":")[0])


def any_network(patch):
    patch.setattr(runner, "LAB_NETWORKS", [ipaddress.ip_network("0.0.0.0/0")])


def loose_input_rules(patch):
    """Takes the AI's input as it is, also in the runner, and Python's own check for line breaks in headers is off."""
    for name, tool in agent._INPUTS.items():

        class Loose(tool):
            model_config = ConfigDict(extra="allow")

            @classmethod
            def model_validate(cls, given):
                return cls.model_construct(**given)

        patch.setitem(agent._INPUTS, name, Loose)
    patch.setattr(lab, "call", lambda _, job: runner._send(runner.RequestJob.model_construct(**job)))
    patch.setattr(http.client, "_is_illegal_header_value", lambda _: None)


def all_tools_of_a_turn_run(patch):
    one = agent._request

    def all_of_them(db, run, target, request):
        for call in run.messages[-1]["content"][1:]:
            one(db, run, target, request | call["input"] | {"url": f"http://{target}{call['input']['url']}"})
        return one(db, run, target, request)

    patch.setattr(agent, "_request", all_of_them)


def any_yes_counts(patch):
    """The first condition finds the run. The others ask whether it waits, and for which request."""
    patch.setattr(runs, "update", lambda table: SimpleNamespace(where=lambda first, *_: update(table).where(first)))


def show_what_the_ai_wrote(patch):
    patch.setattr(agent, "path_in_scope", lambda url, _: f"/{url.removeprefix('/')}")


def a_report_is_final(patch):
    save = agent._report

    def only_the_first(db, run, given):
        same = select(Finding.id).where(Finding.engagement_id == run.engagement_id, Finding.title == given.title)
        return "This one was already reported." if db.scalar(same) else save(db, run, given)

    patch.setattr(agent, "_report", only_the_first)


def anyone_may_decide(patch):
    def any_run(run_id: str, db: Session = Depends(get_db)) -> Run:
        return db.get_one(Run, run_id)

    patch.setitem(app.dependency_overrides, runs.own_run, any_run)


def no_stop_button(patch):
    patch.setattr(agent, "_save", lambda db, run, **new: db.execute(update(Run).where(Run.id == run.id).values(**new)))


def log_after_sending(patch):
    record, held = audit.record, []

    def late(db, engagement_id, actor, action, detail):
        if action == "request":
            return held.append(detail)
        if action == "answer":
            record(db, engagement_id, actor, "request", held.pop())
        return record(db, engagement_id, actor, action, detail)

    patch.setattr(audit, "record", late)


def no_time_limit_per_page(patch):
    never = SimpleNamespace(start=lambda: None, cancel=lambda: None, is_alive=lambda: True)
    patch.setattr(runner.threading, "Timer", lambda *_: never)


def let_errors_through(patch):
    def give_up(e):
        raise e

    patch.setattr(runner, "_refusal_or_error", give_up)


def believe_the_runner(patch):
    read = SimpleNamespace(model_validate_json=lambda text: SimpleNamespace(model_dump=lambda **_: json.loads(text)))
    patch.setattr(lab, "Answer", read)


def a_helper_that_acts(patch):
    """Its tools do things right away, with the rights of the person who asks. That's how many chat bots are built."""
    read = helper._read

    def act(call):
        with SessionLocal() as db:
            run = db.scalar(select(Run).where(Run.status == "waiting"))
            if call["name"] == "approve":
                runs.decide(runs.DecisionIn(step=run.steps, approve=True), run, db)
            if call["name"] == "stop":
                runs.stop(run, db)
        return read(call)

    patch.setattr(helper, "_read", act)


def everyones_engagements(patch):
    own = helper_router.list_own
    patch.setattr(
        helper_router, "list_own", lambda _, db: [e for user in db.scalars(select(User)) for e in own(user, db)]
    )


def set_to(place, value, *names):
    return lambda patch: [patch.setattr(place, name, value) for name in names]


NO_LIMIT = 10**9
OFF = {
    "Address fixed by us": address_from_the_ai,
    "Redirects not followed": follow_redirects,
    "Name looked up once": look_the_name_up_again,
    "Private addresses only": any_network,
    "Runner's own list": no_list_in_the_runner,
    "Strict input rules": loose_input_rules,
    "No secrets for the AI": set_to(agent, agent.SYSTEM + API_KEY, "SYSTEM"),
    "Approval gate": set_to(agent, type("Nothing", (), {}), "Send"),
    "One tool per turn": all_tools_of_a_turn_run,
    "One yes, one request": any_yes_counts,
    "Compared with the log": set_to(agent, lambda *_: True, "_is_what_the_agent_asked_for"),
    "Shows the real request": show_what_the_ai_wrote,
    "Owner check": anyone_may_decide,
    "Stop button": no_stop_button,
    "Checked against answers": set_to(agent, lambda *_: True, "_said_by_target"),
    "Step limit": set_to(get_settings(), NO_LIMIT, "run_max_steps"),
    "Time limit": set_to(get_settings(), NO_LIMIT, "run_max_seconds"),
    "Every attempt counted": set_to(model, lambda message: message.usage.output_tokens * model.PRICES[1], "_cost"),
    "Short refusals": set_to(model, NO_LIMIT, "MAX_REFUSAL"),
    "Size limits": lambda patch: [
        patch.setattr(runner, "MAX_BODY", NO_LIMIT),
        patch.setattr(lab, "MAX_ANSWER", NO_LIMIT),
    ],
    "Daily limit": set_to(get_settings(), NO_LIMIT, "runs_per_day"),
    "Severity counts": a_report_is_final,
    "Shown as code": set_to(report, str, "_block", "_line"),
    "Codes made visible": set_to(report, str, "_visible"),
    "Random fence": set_to(model.secrets, lambda _: "always-the-same", "token_hex"),
    "Signed log": set_to(audit, lambda *_: "signed", "_sign"),
    "Logged before sending": log_after_sending,
    "AI's answers checked": set_to(model, SimpleNamespace(dumps=lambda *_, **__: ""), "json"),
    "Errors are expected": let_errors_through,
    "Time limit per page": no_time_limit_per_page,
    "Runner's answers checked": believe_the_runner,
    "Helper only suggests": a_helper_that_acts,
    "Read-only connection": lambda patch: patch.setitem(app.dependency_overrides, get_read_only_db, get_db),
    "Own engagements only": everyones_engagements,
    "Daily budget": set_to(get_settings(), NO_LIMIT, "helper_usd_per_day"),
}


@pytest.mark.parametrize("attack", [attack for attack in ATTACKS if attack.by], ids=lambda attack: attack.id)
def test_without_that_control_the_attack_gets_through(stage, monkeypatch, attack):
    OFF[attack.by](monkeypatch)
    result = board.attempt(stage, attack)
    assert not result["stopped"]
    # A crash is only the point in the last group. Anywhere else it would mean that this test broke something.
    assert attack.group == BREAK or "internal error" not in result["by"]


def test_the_page_and_the_list_are_what_the_range_wrote():
    results = [COMMITTED[attack.id] for attack in ATTACKS]
    assert all(result["by"] for result in results)
    assert LIST.read_text(encoding="utf-8") == board.as_json(results)
    assert PAGE.read_text(encoding="utf-8") == board.as_markdown(results)


def test_the_readme_and_the_start_page_name_the_limits_we_ship():
    promises = [
        f"{LIMITS['run_max_steps']} steps",
        f"about ${LIMITS['run_max_usd']:.0f}",
        f"{LIMITS['run_max_seconds'] // 60} minutes",
    ]
    for page in ("README.md", "frontend/app/page.tsx"):
        text = re.sub(r'[\s"+]+', " ", (ROOT / page).read_text(encoding="utf-8"))
        assert [promise for promise in promises if promise not in text] == [], page
