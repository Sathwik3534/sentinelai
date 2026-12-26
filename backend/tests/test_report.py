import re

import pytest

from app.db import SessionLocal
from app.models import Finding, Run
from app.services import audit

HOSTILE = {
    "title": "Open folder\n# Fake heading [click](http://example.com) <img src=x onerror=alert(1)> | cell",
    "endpoint": "GET /ftp\n![](http://example.com/track.png)",
    "evidence": "```\n</pre><script>alert(1)</script>\n`````\n# Not a heading",
    "steps": "~~~\n[click me](javascript:alert(1))",
    "fix": "<script>alert(2)</script>",
}


@pytest.fixture
def report(client, alice, engagement):
    def add(*findings):
        with SessionLocal() as db:
            run = Run(engagement_id=engagement["id"], demo=True, messages=[], status="stopped")
            db.add(run)
            db.flush()
            for f in findings:
                db.add(Finding(engagement_id=engagement["id"], run_id=run.id, **f))
                audit.record(db, engagement["id"], "agent", "finding", f)
            db.commit()
        r = client.get(f"/api/engagements/{engagement['id']}/report", headers=alice)
        assert r.status_code == 200
        return r.json()

    return add


def outside_code(markdown):
    without_blocks = re.sub(r"^(`{3,})text\n.*?\n\1$", "", markdown, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", without_blocks)


def test_the_worst_problem_comes_first(report):
    plain = {"endpoint": "GET /", "evidence": "e", "steps": "s", "fix": "f"}
    text = report({"title": "Small", "severity": "low", **plain}, {"title": "Big", "severity": "critical", **plain})
    assert re.findall(r"^## (.*)$", text, flags=re.M) == ["1. `Big` (critical)", "2. `Small` (low)"]
    assert "juice-shop:3000" in text
    assert "The signatures are right, and the findings match the log." in text


def test_text_from_the_target_stays_text(report):
    text = report({"severity": "high", **HOSTILE})
    assert HOSTILE["evidence"] in text  # the proof itself is untouched, just boxed in
    rest = outside_code(text)
    assert re.findall(r"^#+ .*$", rest, flags=re.M)[2:] == []  # only our own two headings
    for active in ("<script", "<img", "](", "javascript:", "http"):
        assert active not in rest


def test_invisible_characters_are_shown_as_codes(report):
    # In a terminal, some of these clear the screen, turn text around or fill the clipboard
    text = report({"severity": "high", **dict.fromkeys(HOSTILE, "é\x1b[2Ja\u202eb\u200bc\rd\U000e0041\r\nnext\tline")})
    assert text.count(r"é\x1b[2Ja\u202eb\u200bc\rd\U000e0041") == len(HOSTILE)
    assert "\nnext\tline\n" in text
    assert [c for c in text if not c.isprintable() and c not in "\n\t"] == []


def test_characters_that_carry_a_hidden_message_are_shown_as_codes(report):
    # Python counts these as printable, but nobody can see them. A second AI that reads the report would.
    text = report({"severity": "high", **dict.fromkeys(HOSTILE, "a\ufe0fb\U000e0141c\u3164d\u2800e")})
    assert text.count(r"a\ufe0fb\U000e0141c\u3164d\u2800e") == len(HOSTILE)


def test_accents_cannot_pile_up_and_cover_the_lines_around_them(report):
    text = report({"severity": "high", **dict.fromkeys(HOSTILE, "Vie\u0302\u0323t n\u0305\u033f\u0305\u033f!")})
    assert text.count("Vie\u0302\u0323t n\u0305\u033f\\u0305\\u033f!") == len(HOSTILE)


def test_an_empty_report_says_so(report):
    assert "No problems were proven" in report()


def test_strangers_get_no_report(client, mallory, engagement):
    assert client.get(f"/api/engagements/{engagement['id']}/report", headers=mallory).status_code == 404
