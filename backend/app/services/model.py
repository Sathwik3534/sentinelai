"""One question to Claude: what we send, what it cost and what can go wrong."""

import json
import secrets
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

import anthropic
import httpx2
from anthropic.types.beta import BetaMessage
from pydantic import ValidationError

from app.config import get_settings
from app.services import RunFailed

MODEL = "claude-opus-5-6"
# Dollars per token: input, output, cache write, cache read. These belong to the model above, so change them together.
PRICES = (4e-6, 20e-6, 5e-6, 0.2e-6)
# The same for a model that steps in: the dearest one the API may pick
STAND_IN_PRICES = (5e-6, 25e-6, 6.25e-6, 0.5e-6)

MAX_REFUSAL = 500  # characters. It names every wrong field, and a hijacked model can send thousands of them.


class Busy(RunFailed):
    """Worth another try in a moment."""


class Unpriced(RunFailed):
    """Claude may have answered. That costs money, but nobody can say how much."""


class Lost(Busy, Unpriced):
    """The connection broke after the question had left."""


@dataclass
class Reply:
    content: list[dict[str, Any]]
    stop_reason: str | None
    cost: float = 0


@lru_cache
def _client() -> anthropic.Anthropic:
    # No retries in here: the library would ask again even after someone has stopped the run. The agent does it itself.
    return anthropic.Anthropic(api_key=get_settings().anthropic_api_key.get_secret_value(), max_retries=0)


def _cost(message: BetaMessage) -> float:
    """What the API bills. If the safety filters stop one model and another takes over, both of them cost money."""
    attempts: list[Any] = message.usage.iterations or [message.usage]
    cost = 0.0
    for attempt in attempts:
        prices = PRICES if (getattr(attempt, "model", None) or message.model).startswith(MODEL) else STAND_IN_PRICES
        tokens = (
            attempt.input_tokens,
            attempt.output_tokens,
            attempt.cache_creation_input_tokens or 0,
            attempt.cache_read_input_tokens or 0,
        )
        cost += sum(count * price for count, price in zip(tokens, prices, strict=True))
    return cost


def most_it_can_cost(system: str, tools: list[Any], messages: list[Any], max_tokens: int) -> float:
    """The worst case: nothing is in the cache, both models answer at full length, and every byte is a token."""
    size = sum(len(json.dumps(part, ensure_ascii=False).encode()) for part in (system, tools, messages))
    size += 1000  # the API adds a few hundred tokens of its own when there are tools
    return sum(size * prices[2] + max_tokens * prices[1] for prices in (PRICES, STAND_IN_PRICES))


def untrusted(data: Any) -> str:
    """Fences off text that isn't ours, so the model can tell it from instructions. That only lowers the odds."""
    # The tag has a random name, so a page can't close it and pretend that what follows comes from us.
    tag = f"untrusted-{secrets.token_hex(8)}"
    return f"<{tag}>\n{json.dumps(data, ensure_ascii=False)}\n</{tag}>"


def refusal(error: Exception) -> str:
    """Tells the model what is wrong with the tool it asked for."""
    reason = str(error)
    if isinstance(error, ValidationError):
        reason = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
    return reason[:MAX_REFUSAL]


def ask(
    system: str,
    tools: list[Any],
    messages: list[Any],
    last: bool,
    max_tokens: int = 16_000,
    effort: Literal["low", "medium"] = "medium",
    timeout: float = 300,
) -> Reply:
    """The conversation may only ever be added to: the API refuses one whose earlier part was changed."""
    try:
        response = _client().beta.messages.with_raw_response.create(
            model=MODEL,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            system=system,
            tools=tools,
            messages=messages,
            # One tool at a time, so a person approves exactly one request. No tools on the last turn: time to sum up.
            tool_choice={"type": "none"} if last else {"type": "auto", "disable_parallel_tool_use": True},
            cache_control={"type": "ephemeral"},
            # Security testing can trip the safety filters. Then another Claude model answers instead.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            timeout=anthropic.Timeout(timeout, connect=5),
        )
    except anthropic.AuthenticationError:
        raise RunFailed("The Claude API didn't accept the key. Check ANTHROPIC_API_KEY in .env.") from None
    except anthropic.RateLimitError:
        raise Busy("The Claude API says you've reached your limit. Try again later.") from None
    except anthropic.APIStatusError as e:
        problem = Busy if e.status_code >= 500 else RunFailed
        raise problem(f"The Claude API returned an error: {e.message}") from None
    except anthropic.APIConnectionError as e:
        if isinstance(e.__cause__, httpx2.ConnectError | httpx2.ConnectTimeout):
            raise Busy("Couldn't reach the Claude API.") from None  # nothing was sent, so it's free
        if isinstance(e, anthropic.APITimeoutError):
            raise Unpriced("Claude took too long to answer.") from None
        raise Lost("The connection to the Claude API broke. Try again.") from None
    try:
        message = response.parse()
        # The warnings would quote what the model wrote, and Python prints them next to our log lines
        content = [block.to_dict(mode="json", warnings=False) for block in message.content]
        json.dumps(content, ensure_ascii=False).encode()  # has to work again for the next question and the database
    except (ValueError, RecursionError):
        # Half characters, thousands of levels or endless numbers: a hijacked model can write anything
        # shortcut: the run doesn't show what this last answer cost. Add it when costs are counted across runs.
        raise Unpriced("The model sent an answer that can't be read. Try again.") from None
    return Reply(content, message.stop_reason, _cost(message))
