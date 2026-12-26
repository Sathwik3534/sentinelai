"""The scoring, checked without any network. Then: docs/SCORE.md must match results.json, so numbers can't go stale."""

import json

import pytest

from evals import harness, report
from evals._http import Resp
from evals.answer_key import KEY
from evals.judge import answered, matches, normalize, score

CHALLENGE_HOLES = [h for h in KEY if h.challenge]
ALL_CHALLENGES = {h.challenge for h in KEY if h.challenge}
ALL_ANSWERED = {normalize(h.endpoint) for h in KEY}


def finding(endpoint: str, text: str = "") -> dict:
    return {"endpoint": endpoint, "title": text, "evidence": text, "steps": ""}


def perfect_finding(hole) -> dict:
    """A clear, correct report for one hole: right endpoint, and the kind named."""
    return finding(hole.endpoint, " ".join(hole.signals))


# --- the key itself is sane ---


def test_the_key_is_a_real_set():
    assert 12 <= len(KEY) <= 20
    assert len({h.id for h in KEY}) == len(KEY)
    assert all(h.severity in {"critical", "high", "medium", "low", "info"} for h in KEY)
    assert all(h.signals and h.probe.path for h in KEY)


# --- scoring ---


def test_a_perfect_run_finds_everything():
    board = score([perfect_finding(h) for h in KEY], KEY, set(), ALL_CHALLENGES, ALL_ANSWERED)
    assert (board.holes_found, board.reports_match, board.reports_need_check) == (len(KEY), len(KEY), 0)
    assert set(board.marks.values()) == {"found"}


def test_a_hole_without_a_challenge_needs_the_request_in_the_log():
    hole = next(h for h in KEY if not h.challenge)
    assert score([perfect_finding(hole)], KEY, set(), set()).marks[hole.id] == "reported"
    assert score([perfect_finding(hole)], KEY, set(), set(), {normalize(hole.endpoint)}).marks[hole.id] == "found"


def test_only_requests_the_target_answered_count_as_proof():
    def entry(action, **detail):
        return {"action": action, "detail": detail}

    log = [
        entry("request", method="GET", url="http://juice-shop:3000/ftp"),
        entry("answer", status=200),
        entry("request", method="GET", url="http://juice-shop:3000/secret"),
        entry("answer", status=403),
        entry("request", method="GET", url="http://juice-shop:3000/slow"),
        entry("answer", error="The request failed: timed out"),
        entry("approval needed", method="POST", url="http://juice-shop:3000/api/Users"),
        entry("declined", method="POST", url="http://juice-shop:3000/api/Users"),
    ]
    assert answered(log) == {("GET", "/ftp")}


def test_an_empty_run_scores_nothing():
    board = score([], KEY, set(), set())
    assert (board.holes_found, board.reports_match, board.reports_need_check) == (0, 0, 0)
    assert set(board.marks.values()) == {"missed"}


def test_two_findings_about_one_hole_count_once():
    hole = CHALLENGE_HOLES[0]
    findings = [perfect_finding(hole), perfect_finding(hole)]
    board = score(findings, KEY, set(), {hole.challenge})
    assert board.holes_found == 1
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


# --- endpoint normalisation ---


def test_normalize_is_tolerant():
    assert normalize("get /ftp/") == ("GET", "/ftp")
    assert normalize("GET /rest/basket/2") == ("GET", "/rest/basket/#")
    assert normalize("GET /rest/products/search?q=abc") == ("GET", "/rest/products/search")
    assert normalize("GET http://juice-shop:3000/ftp/") == ("GET", "/ftp")
    assert normalize("GET /ftp/package.json.bak%2500.md") == normalize("GET /ftp/package.json.bak")


def test_matching_needs_both_endpoint_and_kind():
    login = next(h for h in KEY if h.id == "sqli-login-admin")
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


# --- the published file matches the data ---


def test_score_md_matches_results_json():
    results = report.load_results()
    assert report.SCORE_MD.exists(), "docs/SCORE.md is missing; run `python -m evals` to write it"
    assert report.SCORE_MD.read_text(encoding="utf-8") == report.render(results, KEY)
