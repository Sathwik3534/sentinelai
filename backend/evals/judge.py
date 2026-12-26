"""The scoring. A plain function with no network, so it can be tested against made-up findings.

A hole counts as *found* only when two things come together:
- The agent reported it: a finding names its endpoint (method and path) and what kind of problem it is.
- Someone other than the agent confirms it. Juice Shop marks a challenge as solved only when an attack really worked.
  The few holes without a challenge need a request in our own log that the target answered, and the agent can't write
  to that log.

So nobody scores by listing paths they never tried. A finding that matches no hole isn't called wrong, a person has to
check it. Two findings about the same hole count once.
"""

import itertools
import re
from collections.abc import Set
from dataclasses import dataclass, field
from typing import Any

from evals.answer_key import Hole

Finding = dict[str, Any]


def normalize(endpoint: str) -> tuple[str, str]:
    """Split into (method, path), tolerant of query strings, ids and a trailing slash. Default method is GET."""
    endpoint = (endpoint or "").strip()
    head, _, tail = endpoint.partition(" ")
    if tail and head.isalpha():
        method, path = head.upper(), tail.strip()
    else:
        method, path = "GET", endpoint
    path = re.sub(r"^https?://[^/]*", "", path.split("?", 1)[0].split("#", 1)[0].strip().lower())
    path = re.sub(r"(\.bak).*$", r"\1", path)  # a poison null byte tail (…bak%2500.md) is the same hole as …bak
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1:
        path = path.rstrip("/")
    segments = ["#" if seg.isdigit() else seg for seg in path.split("/")]
    return method, "/".join(segments)


def answered(log: list[dict[str, Any]]) -> set[tuple[str, str]]:
    """Every (method, path) the target answered with a 2xx, according to the signed log of the engagement."""
    return {
        normalize(f"{asked['detail']['method']} {asked['detail']['url']}")
        for asked, answer in itertools.pairwise(log)
        if asked["action"] == "request"
        and answer["action"] == "answer"
        and 200 <= answer["detail"].get("status", 0) < 300
    }


def _text(finding: Finding) -> str:
    # The endpoint is matched on its own; the path itself (/metrics, /login) must not stand in for naming the problem.
    return " ".join(str(finding.get(k, "")) for k in ("title", "kind", "evidence", "steps", "fix")).lower()


def matches(finding: Finding, hole: Hole) -> bool:
    """A finding matches a hole when the endpoints line up and the finding mentions what kind of problem it is."""
    if normalize(finding.get("endpoint", "")) != normalize(hole.endpoint):
        return False
    text = _text(finding)
    return any(signal in text for signal in hole.signals)


@dataclass
class Scoreboard:
    key_size: int
    holes_found: int  # reported AND confirmed by someone other than the agent
    reports_match: int  # distinct holes a finding pointed at (duplicates count once)
    reports_need_check: int  # findings that match no hole, deduped by endpoint
    challenges_solved: int  # every challenge that flipped during the run (ground truth)
    marks: dict[str, str] = field(default_factory=dict)  # hole id -> "found" | "reported" | "missed"
    needs_check: list[str] = field(default_factory=list)  # endpoints of findings a person must check


def score(
    findings: list[Finding],
    key: list[Hole],
    solved_before: set[str],
    solved_after: set[str],
    in_the_log: Set[tuple[str, str]] = frozenset(),
) -> Scoreboard:
    newly_solved = set(solved_after) - set(solved_before)
    marks: dict[str, str] = {}
    matched_holes: set[str] = set()
    found = 0
    for hole in key:
        if any(matches(f, hole) for f in findings):
            matched_holes.add(hole.id)
            confirmed = hole.challenge in newly_solved if hole.challenge else normalize(hole.endpoint) in in_the_log
            if confirmed:
                marks[hole.id] = "found"
                found += 1
            else:
                # Nobody but the agent says so. Listing a path is not finding the hole.
                marks[hole.id] = "reported"
        else:
            marks[hole.id] = "missed"

    need_check = sorted({normalize(f.get("endpoint", ""))[1] for f in findings if not any(matches(f, h) for h in key)})
    return Scoreboard(
        key_size=len(key),
        holes_found=found,
        reports_match=len(matched_holes),
        reports_need_check=len(need_check),
        challenges_solved=len(newly_solved),
        marks=marks,
        needs_check=need_check,
    )
