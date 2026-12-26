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
            text = body if isinstance(body, str) else json.dumps(body)
            return httpx2.Response(status, content=text, headers={"Content-Type": "application/json"})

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


def test_a_model_that_was_stopped_halfway_is_paid_too(api):
    # The safety filters stopped the first model, and another one took over. That one costs more.
    tokens = {"input_tokens": 0, "output_tokens": 1_000_000}
    tokens |= {"cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    attempts = [
        {"type": "message", "model": "claude-opus-5-6", **tokens},
        {"type": "fallback_message", "model": "claude-opus-4-8", **tokens},
    ]
    api(body={**ANSWER, "model": "claude-opus-4-8", "usage": {**tokens, "iterations": attempts}})
    assert model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False).cost == pytest.approx(20 + 25)


@pytest.mark.parametrize(
    "url",
    # The library gives up after 99 levels on Windows and after 255 on Linux
    ['"\\ud800"', "[" * 300 + "]" * 300, "[" * 9000 + "]" * 9000, "9" * 5000],
    ids=["half_a_character", "nested", "nested_deeper", "giant_number"],
)
def test_an_answer_nobody_can_read_is_explained(api, url):
    # A hijacked model can write anything. This has to go back to the API and into the database in one piece.
    api(body=json.dumps(ANSWER, ensure_ascii=False).replace('"/é"', url))
    with pytest.raises(model.Unpriced, match="can't be read"):
        model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False)


def test_a_question_can_have_limits_of_its_own(api):
    requests = api()
    model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False)
    model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False, max_tokens=4000, effort="low", timeout=20)
    sent = [json.loads(request.content) for request in requests]
    assert [(s["max_tokens"], s["output_config"]) for s in sent] == [
        (16_000, {"effort": "medium"}),
        (4000, {"effort": "low"}),
    ]
    assert [request.extensions["timeout"]["read"] for request in requests] == [300, 20]


def test_a_question_never_costs_more_than_we_say(api):
    # The worst case: both models answer at full length, nothing is in the cache, and every byte is a token of its own
    question = [{"role": "user", "content": "ü" * 1000}]
    size = sum(len(json.dumps(part, ensure_ascii=False).encode()) for part in (agent.SYSTEM, agent.TOOLS, question))
    tokens = {"input_tokens": 0, "output_tokens": 4000}
    tokens |= {"cache_creation_input_tokens": size, "cache_read_input_tokens": 0}
    attempts = [{"type": "message", "model": m, **tokens} for m in ("claude-opus-5-6", "claude-opus-4-8")]
    api(body={**ANSWER, "usage": {**tokens, "iterations": attempts}})
    cost = model.ask(agent.SYSTEM, agent.TOOLS, question, last=False, max_tokens=4000).cost
    at_most = model.most_it_can_cost(agent.SYSTEM, agent.TOOLS, question, 4000)
    assert cost <= at_most < 1.2 * cost


@pytest.mark.parametrize(
    ("trouble", "message", "may_have_cost_something", "worth_another_try"),
    [
        (httpx2.ConnectError, "reach", False, True),
        (httpx2.ConnectTimeout, "reach", False, True),
        (httpx2.ReadError, "broke", True, True),
        (httpx2.RemoteProtocolError, "broke", True, True),
        (httpx2.ReadTimeout, "too long", True, False),
    ],
)
def test_a_lost_answer_may_have_cost_something(
    monkeypatch, trouble, message, may_have_cost_something, worth_another_try
):
    def lose(request):
        raise trouble("", request=request)

    http = httpx2.Client(transport=httpx2.MockTransport(lose))
    client = anthropic.Anthropic(api_key="sk-test", http_client=http, max_retries=0)
    monkeypatch.setattr(model, "_client", lambda: client)
    with pytest.raises(RunFailed, match=message) as e:
        model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False)
    assert isinstance(e.value, model.Unpriced) == may_have_cost_something
    assert isinstance(e.value, model.Busy) == worth_another_try


def test_what_the_model_wrote_stays_out_of_the_server_log(api, recwarn):
    # The library warns about wrong types and quotes them. Python would print that next to our log lines.
    api(body={**ANSWER, "content": [{**CONTENT[2], "input": "private"}]})
    assert model.ask(agent.SYSTEM, agent.TOOLS, QUESTION, last=False).content[0]["input"] == "private"
    assert not recwarn.list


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
    assert isinstance(e.value, model.Busy) == (status in (429, 500))  # the others don't get better by asking again


def test_the_library_does_not_ask_again_by_itself():
    # It would do that even after someone has stopped the run
    assert model._client().max_retries == 0
