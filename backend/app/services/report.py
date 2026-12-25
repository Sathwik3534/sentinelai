"""Writes the findings as a Markdown file.

Findings hold text from the model and the target. In a report that text could become a link, an image that phones home
or a script, so all of it is marked as code. Viewers show code as it is.
"""

import re

from app.models import Engagement, Finding, utcnow

SEVERITIES = ["critical", "high", "medium", "low", "info"]


def _block(text: str) -> str:
    # The fence has to be longer than any row of backticks inside, or the text could end the block early.
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def _line(text: str) -> str:
    return "`" + " ".join(text.replace("`", "'").split()) + "`"


def write(engagement: Engagement, findings: list[Finding], broken_at: int | None) -> str:
    log = "Nobody has changed the log." if broken_at is None else f"Someone changed the log from entry {broken_at} on!"
    parts = [
        f"# Security test of {engagement.target}",
        f"Engagement: {_line(engagement.name)}  \nWritten: {utcnow():%Y-%m-%d %H:%M} UTC  \nAudit log: {log}",
        "Found by an automated agent. Check every finding yourself before you act on it.",
    ]
    if not findings:
        parts.append("No problems were proven. That doesn't mean there are none.")
    worst_first = sorted(findings, key=lambda f: SEVERITIES.index(f.severity))
    for number, finding in enumerate(worst_first, 1):
        parts += [f"## {number}. {_line(finding.title)} ({finding.severity})"]
        for label, text in (
            ("Where", finding.endpoint),
            ("Proof", finding.evidence),
            ("See it yourself", finding.steps),
            ("Fix", finding.fix),
        ):
            parts.append(f"{label}:\n\n{_block(text)}")
    return "\n\n".join(parts) + "\n"
