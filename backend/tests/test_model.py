import json

import anthropic
import httpx2
import pytest

from app.services import RunFailed, agent, model

CONTENT = [
    {"type": "fallback", "from": {"model": "claude-opus-5-6"}, "to": {"model": "claude-opus-4-8"}},
    {"type": "thinking", "thinking": "", "signature": "sig"},
    {"type": "tool_use", "id": "toolu_1", "name": "fetch", "input": {"url": "/é", "why": "x"}},
]
ANSWER = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-6",
    "content": CONTENT,
    "stop_reason": "tool_use",
    "stop_sequence": None,
    "usage": {
        "input_tokens": 1_000_000,
        "output_tokens": 1_000_000,
        "cache_creation_input_tokens": 1_000_000,
        "cache_read_input_tokens": 1_000_000,
    },
}
QUESTION = [{"role": "user", "content": "Test it"}]


@pytest.fixture
def api(monkeypatch):
    """The real Claude library, with a stand-in for the network."""
    requests = []

    def answer(status=200, body=ANSWER):
        def handler(request):
            requests.append(request)
            return httpx2.Response(status, json=body)

        http = httpx2.Client(transport=httpx2.MockTransport(handler))
        client = anthropic.Anthropic(api_key="sk-test", http_client=http, max_retries=0)
        monkeypatch.setattr(model, "_client", lambda: client)
        return requests

    return answer


def test_what_we_send_and_get_back(api):
    [requests, reply] = [api(), model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False)]
    sent = json.loads(requests[0].content)
    assert (sent["model"], sent["messages"]) == ("claude-opus-5-6", QUESTION)
    assert [t["name"] for t in sent["tools"]] == ["fetch", "send", "find_paths", "report"]
    assert sent["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert reply.stop_reason == "tool_use"
    assert reply.content == CONTENT  # must go back unchanged, or the API refuses the next turn
    assert reply.cost == pytest.approx(4 + 20 + 5 + 0.2)


def test_no_tools_on_the_last_turn(api):
    requests = api()
    model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=True)
    assert json.loads(requests[0].content)["tool_choice"] == {"type": "none"}


@pytest.mark.parametrize(
    ("status", "message"), [(401, "ANTHROPIC_API_KEY"), (429, "limit"), (400, "credit balance"), (500, "500")]
)
def test_errors_are_explained_without_the_key(api, status, message):
    api(status, {"type": "error", "error": {"type": "x", "message": "Your credit balance is too low"}})
    with pytest.raises(RunFailed, match=message) as e:
        model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False)
    assert "sk-test" not in str(e.value)
