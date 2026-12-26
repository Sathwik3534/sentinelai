"""Takes the model's place when there is no API key, so everything can be tried for free.

It follows a fixed script, not an AI. The requests are real, and it reports only what the answers prove.
"""

import json
import re
from collections.abc import Generator
from typing import Any

from app.services.model import Reply

# What to ask for, what in the answer proves the problem, and what to report then
CHECKS: list[tuple[str, dict[str, str], str, dict[str, str]]] = [
    (
        "fetch",
        {"url": "/ftp", "why": "See if the folder can be opened without a login"},
        r"listing directory[^<]{0,200}",
        {
            "title": "Internal files can be browsed by anyone",
            "severity": "medium",
            "endpoint": "GET /ftp",
            "steps": "Open /ftp without logging in.",
            "fix": "Turn off the directory listing and put these files behind a login.",
        },
    ),
    (
        "fetch",
        {"url": "/rest/admin/application-configuration", "why": "Admin pages should need a login"},
        r'"config":.{0,200}',
        {
            "title": "Admin configuration is readable without a login",
            "severity": "low",
            "endpoint": "GET /rest/admin/application-configuration",
            "steps": "Open the address without logging in.",
            "fix": "Check for an admin login on the server before answering.",
        },
    ),
    (
        "send",
        {
            "method": "POST",
            "url": "/rest/user/login",
            "body": json.dumps({"email": "' OR 1=1--", "password": "x"}),
            "why": "See if the login form can be tricked with SQL injection. It logs in, but changes nothing",
        },
        r'"umail": ?"[^"]+"',
        {
            "title": "SQL injection in the login gives access to the admin account",
            "severity": "critical",
            "endpoint": "POST /rest/user/login",
            "steps": "Log in with the email ' OR 1=1-- and any password.",
            "fix": "Use parameterized queries instead of putting the email into the SQL text.",
        },
    ),
]


def _script() -> Generator[tuple[str, dict[str, str]], dict[str, Any], str]:
    found = 0
    yield "find_paths", {}
    for tool, request, proof, finding in CHECKS:
        answer = yield tool, request
        match = re.search(proof, answer.get("body", "")) if answer.get("status") == 200 else None
        if match:
            found += 1
            yield "report", {**finding, "evidence": match[0]}
    return f"This was the demo script, not an AI. {found} of its {len(CHECKS)} checks found a problem."


def _answer(message: dict[str, Any]) -> dict[str, Any]:
    fenced = message["content"][0]["content"].split("\n", 1)[-1].rsplit("\n", 1)[0]
    return json.loads(fenced) if fenced.startswith("{") else {}  # "declined" or "saved"


def ask(_system: str, _tools: list[Any], messages: list[Any], _last: bool) -> Reply:
    """Plays the script again up to this point, so the conversation is all it needs to remember."""
    script = _script()
    try:
        tool, given = next(script)
        for message in messages[2::2]:  # the answers so far
            tool, given = script.send(_answer(message))
    except StopIteration as end:
        return Reply([{"type": "text", "text": end.value}], "end_turn")
    return Reply([{"type": "tool_use", "id": f"demo_{len(messages)}", "name": tool, "input": given}], "tool_use")
