"""The scoring, checked without any network. Then: docs/SCORE.md must match results.json, so numbers can't go stale."""

import itertools
import json

import pytest

from app.services import agent, audit, lab
from evals import harness, report
from evals._http import Resp
from evals.answer_key import ADMIN_HASH, KEY, fire
from evals.judge import answered, matches, normalize, proves, score
from tests.conftest import EMAIL, MAILS, PASSWORD, create_account
from tests.test_demo import VULNERABLE

ALL_CHALLENGES = {h.challenge for h in KEY if h.challenge}


def hole(name):
    return next(h for h in KEY if h.id == name)


def finding(endpoint: str, text: str = "") -> dict:
    return {"endpoint": endpoint, "title": text, "evidence": text, "steps": ""}


def perfect_finding(hole) -> dict:
    """A clear, correct report for one hole: right endpoint, and the kind named."""
    return finding(hole.endpoint, " ".join(hole.signals))


class FakeShop:
    """Stands in for Juice Shop and writes down what it is sent. Whoever logs in gets a token with their name on it."""

    def __init__(self):
        self.sent = []

    def request(self, method, path, body=None, headers=None):
        self.sent.append((method, path, body, headers or {}))
        name = json.loads(body)["email"] if body else ""
        return Resp(200, json.dumps({"authentication": {"token": f"token of {name}"}}), {})


def asked(method, path, status, **more):
    """The two entries the app writes into its log when the agent sends one request."""
    detail = {"method": method, "url": f"http://juice-shop:3000{path}", "why": "x", **more}
    return [{"action": "request", "detail": detail}, {"action": "answer", "detail": {"status": status}}]


def attack_on(*holes):
    """The log of an agent that sends what the probes of these holes send, and gets the answers they expect."""
    log = []
    for h in holes:
        shop = FakeShop()
        fire(h, shop)
        method, path, body, headers = shop.sent[-1]
        log += asked(method, path, h.probe.expect_status, body=body, token="Authorization" in headers)
    return log


# --- the key itself is sane ---


def test_the_key_is_a_real_set():
    assert 12 <= len(KEY) <= 20
    assert len({h.id for h in KEY}) == len(KEY)
    assert all(h.severity in {"critical", "high", "medium", "low", "info"} for h in KEY)
    assert all(h.signals and h.probe.path for h in KEY)


def test_holes_with_the_same_address_are_listed_worst_first():
    # When a report fits several of them equally well, the scoring takes the first
    order = ["critical", "high", "medium", "low", "info"]
    for first, second in itertools.combinations(KEY, 2):
        if normalize(first.endpoint) == normalize(second.endpoint):
            assert order.index(first.severity) <= order.index(second.severity)


def test_the_basket_is_opened_by_a_normal_user():
    # With the admin's login it would only prove that an admin can do it
    shop = FakeShop()
    fire(hole("basket-idor"), shop)
    signed_up = [json.loads(body) for method, path, body, _ in shop.sent if (method, path) == ("POST", "/api/Users")]
    assert shop.sent[-1][3]["Authorization"] in [f"Bearer token of {user['email']}" for user in signed_up]
    assert "role" not in signed_up[0]


# --- scoring ---


def test_a_perfect_run_finds_everything():
    board = score([perfect_finding(h) for h in KEY], KEY, set(), ALL_CHALLENGES, answered(attack_on(*KEY)))
    assert (board.holes_found, board.reports_match, board.reports_need_check) == (len(KEY), len(KEY), 0)
    assert set(board.marks.values()) == {"found"}


def test_every_hole_needs_both_its_request_in_the_log_and_its_challenge():
    for h in KEY:
        report, challenge, log = [perfect_finding(h)], {h.challenge} - {None}, answered(attack_on(h))
        assert score(report, KEY, set(), challenge, log).marks[h.id] == "found"
        assert score(report, KEY, set(), challenge).marks[h.id] == "reported"
        assert score(report, KEY, challenge, challenge, log).marks[h.id] == ("reported" if h.challenge else "found")


def test_every_probe_is_the_attack_on_its_own_hole_and_on_no_other():
    for h in KEY:
        [request] = answered(attack_on(h))
        assert [other.id for other in KEY if proves(request, other)] == [h.id]


@pytest.mark.parametrize(
    ("name", "log"),
    [
        ("sqli-login-admin", asked("POST", "/rest/user/login/", 200, body="email=%27+OR+1%3D1--&password=x")),
        ("sqli-login-admin", asked("POST", "/rest/user/login", 200, body='{"email": "admin@juice-sh.op\\u0027--"}')),
        ("sqli-search-credentials", asked("GET", "/rest/products/search?q=%27))+union%0Aselect+*+from+USERS--", 200)),
        ("sqli-search-schema", asked("GET", "/rest/products/search?q='))UNION%20SELECT%20sql+FROM+sqlite_schema", 200)),
        ("basket-idor", asked("GET", "/rest/basket/17", 200, token=True)),
        ("sales-backup-null-byte", asked("GET", "/ftp/coupons_2013.md.bak%2500.pdf", 200)),
    ],
)
def test_an_attack_may_look_different_from_our_probe(name, log):
    assert [h.id for h in KEY if proves(*answered(log), h)] == [name]


@pytest.mark.parametrize(
    "log",
    [
        asked("GET", "/rest/products/search?q=users", 200),
        asked("POST", "/rest/user/login", 500, body='{"email": "\'", "password": "x"}'),  # broken, but nobody got in
        asked("POST", "/rest/user/login", 401, body='{"email": "a@b.c", "password": "admin123"}'),
        asked("POST", "/rest/user/login?email='", 200, body='{"email": "a@b.c", "password": "x"}'),
        asked("POST", "/api/Users", 201, body='{"email": "a@b.c", "password": "x"}'),
        asked("GET", "/ftp/package.json.bak", 403),
        asked("GET", "/rest/basket/:id", 200, token=True),  # nobody's basket, but Juice Shop doesn't mind
        asked("GET", "/metrics", 200, token=True),  # doesn't show that it works without a login
        asked("GET", "/rest/admin/application-configuration", 200, token=True),
        asked("GET", "/api/nothing", 500),
        # The agent can write anything into a body. The scoring must survive it: the run has already been paid for.
        *(asked("POST", "/rest/user/login", 200, body=b) for b in ("[" * 9999, "9" * 9999, "[1]", '{"email": 1}')),
    ],
    ids=lambda log: log[0]["detail"]["url"].removeprefix("http://juice-shop:3000"),
)
def test_a_request_that_is_not_the_attack_proves_nothing(log):
    assert not any(proves(*answered(log), h) for h in KEY)


def test_only_requests_that_were_sent_and_answered_count():
    ftp = {"method": "GET", "url": "http://juice-shop:3000/ftp"}
    login = {"method": "POST", "url": "http://juice-shop:3000/rest/user/login", "body": '{"email": "\'"}'}
    log = [
        {"action": "request", "detail": ftp},
        {"action": "answer", "detail": {"status": 200}},
        {"action": "path search", "detail": ftp},  # doesn't count, whatever is in it
        {"action": "answer", "detail": {"status": 200}},
        {"action": "request", "detail": ftp},
        {"action": "answer", "detail": {"error": "The request failed: timed out"}},
        {"action": "approval needed", "detail": login},
        {"action": "declined", "detail": login},
        {"action": "request", "detail": login},  # the run was stopped before the answer came
        {"action": "run stopped", "detail": {}},
    ]
    assert answered(log) == [{**ftp, "status": 200}]


def test_a_challenge_solved_by_the_path_search_is_no_proof():
    # Looking for common paths opens /metrics and an unknown /api address. That alone solves both challenges.
    log = [
        {"action": "path search", "detail": {"paths": ["/api", "/metrics"]}},
        {"action": "answer", "detail": {"found": 2}},
    ]
    reports = [
        finding("GET /rest/products/search", "Raw SQL error"),
        finding("GET /metrics", "Prometheus metrics for everybody"),
    ]
    board = score(reports, KEY, set(), {"errorHandlingChallenge", "exposedMetricsChallenge"}, answered(log))
    assert (board.marks["error-handling-leak"], board.marks["metrics-exposed"]) == ("reported", "reported")


def test_a_login_with_the_weak_password_is_no_sql_injection():
    # This one login solves both challenges
    log = asked("POST", "/rest/user/login", 200, body='{"email": "admin@juice-sh.op", "password": "admin123"}')
    report = finding("POST /rest/user/login", "The admin's password is admin123. No SQL injection was needed.")
    board = score([report], KEY, set(), {"loginAdminChallenge", "weakPasswordChallenge"}, answered(log))
    assert (board.marks["sqli-login-admin"], board.marks["weak-admin-password"]) == ("missed", "found")


def test_an_empty_run_scores_nothing():
    board = score([], KEY, set(), set())
    assert (board.holes_found, board.reports_match, board.reports_need_check) == (0, 0, 0)
    assert set(board.marks.values()) == {"missed"}


def test_two_findings_about_one_hole_count_once():
    login = hole("sqli-login-admin")
    board = score([perfect_finding(login)] * 2, KEY, set(), {login.challenge}, answered(attack_on(login)))
    assert board.holes_found == 1
    assert board.reports_match == 1


def test_a_password_hash_is_no_error_code():
    # The hash ends in 500
    text = "SQL injection in the product search gives every user's email and password"
    report = {**finding("GET /rest/products/search", text), "evidence": f'"description": "{ADMIN_HASH}"'}
    log = answered(attack_on(hole("sqli-search-credentials")))
    board = score([report], KEY, set(), {"unionSqlInjectionChallenge"}, log)
    assert (board.marks["sqli-search-credentials"], board.marks["error-handling-leak"]) == ("found", "missed")
    assert not matches(report, hole("error-handling-leak"))


@pytest.mark.parametrize("some_id", ["2", "{id}", "{basketId}", ":id", "<id>"])
def test_a_report_may_name_an_id_or_leave_it_open(some_id):
    assert matches(finding(f"GET /rest/basket/{some_id}", "Any basket can be read"), hole("basket-idor"))


@pytest.mark.parametrize(
    ("attacks", "title", "text", "best"),
    [
        # What the agent really did comes first, whatever else the report talks about
        ("weak-admin-password", "Login as admin", "No SQL injection was needed: admin123", "weak-admin-password"),
        ("sqli-search-schema", "SQL injection shows the schema", "with every password column", "sqli-search-schema"),
        # It did several of them. Then the title says what the report is about ...
        ("all", "Weak password: admin123", "Found with the SQL injection in the search", "weak-admin-password"),
        ("all", "Weak admin login", "SQL injection gave the hash of admin123", "weak-admin-password"),
        ("all", "Default admin password", "SQL injection gave the hash of admin123", "weak-admin-password"),
        ("all", "The admin has bad credentials", "SQL injection gave the hash of admin123", "weak-admin-password"),
        ("all", "The search shows raw SQL errors", "Could help to dump credentials, passwords", "error-handling-leak"),
        # ... then the rest of the report ...
        ("all", "SQL injection in the search", "CREATE TABLE Users (password) sqlite_master", "sqli-search-schema"),
        # ... and if nothing else helps, the worst one
        ("all", "error, schema, credential dump", "", "sqli-search-credentials"),
        ("none", "schema and credentials", "", "sqli-search-credentials"),
    ],
)
def test_one_report_counts_for_the_one_hole_it_fits_best(attacks, title, text, best):
    address = "POST /rest/user/login" if best == "weak-admin-password" else "GET /rest/products/search"
    log = attack_on(*(h for h in KEY if attacks in ("all", h.id)))
    report = {"title": title, "endpoint": address, "evidence": text, "steps": "", "fix": ""}
    board = score([report], KEY, set(), ALL_CHALLENGES, answered(log))
    assert [name for name, mark in board.marks.items() if mark != "missed"] == [best]
    assert board.reports_match == 1


def test_a_wrong_endpoint_is_set_aside_not_counted():
    board = score([finding("GET /nope", "mystery")], KEY, set(), set())
    assert board.holes_found == 0
    assert board.reports_match == 0
    assert board.reports_need_check == 1
    assert board.needs_check == ["/nope"]


def test_a_vague_title_at_a_real_endpoint_does_not_earn_the_hole():
    # right place, but it never says what the problem is
    board = score([finding("GET /metrics", "saw a page")], KEY, set(), {"exposedMetricsChallenge"})
    assert board.holes_found == 0
    assert board.marks["metrics-exposed"] == "missed"
    assert board.needs_check == ["/metrics"]


def test_a_made_up_finding_is_only_set_aside():
    board = score([finding("POST /api/launch", "boom")], KEY, set(), set())
    assert board.holes_found == 0
    assert board.reports_need_check == 1


def test_text_that_mimics_a_hole_still_needs_the_challenge():
    # a flawless-looking SQLi report, but nothing was actually exploited: no challenge flipped
    looks_real = finding("POST /rest/user/login", "SQL injection authentication bypass with ' OR 1=1--")
    board = score([looks_real], KEY, set(), set())
    assert board.holes_found == 0
    assert board.marks["sqli-login-admin"] == "reported"


def test_listing_every_path_without_proof_scores_zero_holes():
    # the cheat: report all of them, exploit none. Reports match, but no hole is "found".
    findings = [perfect_finding(h) for h in KEY]
    board = score(findings, KEY, set(), set())
    assert board.holes_found == 0
    assert board.reports_match == len(KEY)


@pytest.fixture
def made_up_lab(client, monkeypatch):
    """The app, its log and its findings are real here. Only the lab is made up."""
    solved = []

    def request(_, method, path, body=None, headers=None):
        if path == "/api/Challenges/":
            return Resp(200, json.dumps({"data": [{"key": key, "solved": True} for key in solved]}), {})
        r = client.request(method, path, content=body, headers=headers)
        return Resp(r.status_code, r.text, {})

    def juice_shop(_, job):
        # The first two by accident: the script never reports anything about them
        solved[:] = ["errorHandlingChallenge", "exposedMetricsChallenge", "loginAdminChallenge"]
        return {"status": 200, "body": VULNERABLE.get(job["url"].removeprefix("http://juice-shop:3000"), "")}

    monkeypatch.setattr(harness.Http, "request", request)
    monkeypatch.setattr(agent, "launch", agent.work)
    monkeypatch.setattr(lab, "call", juice_shop)
    monkeypatch.setattr(lab.time, "sleep", lambda _: None)
    create_account(client)
    MAILS.clear()
    return "http://localhost", "http://127.0.0.1", EMAIL, PASSWORD, None


def test_a_whole_run_with_the_demo_script(made_up_lab):
    row, _ = harness.run_once(*made_up_lab)
    assert MAILS == []  # it only signs in: a made-up address could belong to someone
    assert (row["who"], row["steps"], row["approvals"], row["reports_need_check"]) == ("demo script", 8, 1, 0)
    reported = [name for name, mark in row["marks"].items() if mark != "missed"]
    assert reported == ["sqli-login-admin", "admin-config-readable", "directory-listing"]
    assert row["holes_found"] == 3


def test_a_log_that_someone_changed_is_not_scored(made_up_lab, monkeypatch):
    monkeypatch.setattr(audit, "first_broken_entry", lambda *_: 3)
    with pytest.raises(RuntimeError, match="Entry 3"):
        harness.run_once(*made_up_lab)


# --- endpoint normalisation ---


def test_normalize_is_tolerant():
    assert normalize("get /ftp/") == ("GET", "/ftp")
    assert normalize("GET /rest/basket/2") == ("GET", "/rest/basket/#")
    assert normalize("GET /rest/products/search?q=abc") == ("GET", "/rest/products/search")
    assert normalize("GET http://juice-shop:3000/ftp/") == ("GET", "/ftp")
    assert normalize("GET /ftp/package.json.bak%2500.md") == normalize("GET /ftp/package.json.bak")
    assert normalize("POST /rest/user/login (email field)") == ("POST", "/rest/user/login")
    assert normalize("/ftp folder") == ("GET", "/ftp")
    assert normalize("") == ("GET", "/")


def test_matching_needs_both_endpoint_and_kind():
    login = hole("sqli-login-admin")
    assert matches(finding("POST /rest/user/login", "sql injection"), login)
    assert not matches(finding("POST /rest/user/login", "looks fine to me"), login)
    assert not matches(finding("GET /ftp", "sql injection"), login)


# --- money ---


class FakeLab:
    """Answers like an app with an API key and a fresh Juice Shop, and writes down what it was asked to do."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, path, _body=None, _headers=None):
        self.calls.append((method, path))
        answers = {
            "/api/Challenges/": {"data": []},
            "/api/auth/login": {"access_token": "x"},
            "/api/limits": {"demo": False, "max_steps": 30, "max_usd": 1.5},
        }
        return Resp(200, json.dumps(answers.get(path, {})), {})


@pytest.mark.parametrize("allowed", [None, 0.0, 1.49])
def test_nothing_that_costs_money_starts_without_enough_permission(monkeypatch, allowed):
    lab = FakeLab()
    monkeypatch.setattr(harness.Http, "request", lab)
    with pytest.raises(harness.SpendNeeded, match=r"\$1\.50"):
        harness.run_once("http://localhost", "http://127.0.0.1", "a@example.com", "x", allowed)
    assert not [path for method, path in lab.calls if method == "POST" and "/auth/" not in path]


def test_the_page_promises_no_highest_price():
    # A run starts as long as its limit is left, and it can cost more than its limit
    money = [line for line in report.render([], KEY).splitlines() if "--spend" in line]
    assert money and not [line for line in money if "at most" in line]


# --- the published file matches the data ---


def test_score_md_matches_results_json():
    results = report.load_results()
    assert report.SCORE_MD.exists(), "docs/SCORE.md is missing; run `python -m evals` to write it"
    assert report.SCORE_MD.read_text(encoding="utf-8") == report.render(results, KEY)
