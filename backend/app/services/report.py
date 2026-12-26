"""Writes the findings as a Markdown file.

Findings hold text from the model and the target. In a report that text could become a link, an image that phones home
or a script, so all of it is marked as code. Viewers show code as it is.
"""

import re
import unicodedata

from app.models import Engagement, Finding, utcnow

SEVERITIES = ["critical", "high", "medium", "low", "info"]
# Python counts these as printable, but nobody can see them, and some can carry a hidden message
UNSEEN = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180d\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]"
)


def _visible(text: str) -> str:
    """Shows invisible characters as codes. In a terminal, some of them hide text, reverse it or fill the clipboard.

    The third accent on a letter is shown as a code too: a pile of them would paint over the lines around it.
    """
    shown, accents = [], 0
    for c in text.replace("\r\n", "\n"):
        accents = accents + 1 if unicodedata.category(c).startswith("M") else 0
        fine = c in "\n\t" or (c.isprintable() and accents < 3 and not UNSEEN.match(c))
        shown.append(c if fine else ascii(c)[1:-1])
    return "".join(shown)


def _block(text: str) -> str:
    text = _visible(text)
    # The fence has to be longer than any row of backticks inside, or the text could end the block early.
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def _line(text: str) -> str:
    return "`" + " ".join(_visible(text).replace("`", "'").split()) + "`"


def write(engagement: Engagement, findings: list[Finding], broken_at: int | None) -> str:
    log = "The signatures are right, and the findings match the log."
    if broken_at is not None:
        log = f"Someone changed the log or what it describes! Entry {broken_at} is the first that doesn't match."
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
