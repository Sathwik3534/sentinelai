"""One question to Claude: what we send, what it cost and what can go wrong."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import anthropic

from app.config import get_settings
from app.services import RunFailed

MODEL = "claude-opus-5-6"
# Dollars per token. These belong to the model above, so change them together.
INPUT, OUTPUT, CACHE_WRITE, CACHE_READ = 4e-6, 20e-6, 5e-6, 0.2e-6


@dataclass
class Reply:
    content: list[dict[str, Any]]
    stop_reason: str | None
    cost: float = 0


@lru_cache
def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=get_settings().anthropic_api_key.get_secret_value(), timeout=300)


def ask(system: str, tools: list[Any], messages: list[Any], last: bool) -> Reply:
    """The conversation may only ever be added to: the API refuses one whose earlier part was changed."""
    try:
        message = _client().beta.messages.create(
            model=MODEL,
            max_tokens=16_000,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            system=system,
            tools=tools,
            messages=messages,
            # One tool at a time, so a person approves exactly one request. No tools on the last turn: time to sum up.
            tool_choice={"type": "none"} if last else {"type": "auto", "disable_parallel_tool_use": True},
            cache_control={"type": "ephemeral"},
            # Security testing can trip the safety filters. Then another Claude model answers instead.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise RunFailed("The Claude API didn't accept the key. Check ANTHROPIC_API_KEY in .env.") from None
    except anthropic.RateLimitError:
        raise RunFailed("The Claude API says you've reached your limit. Try again later.") from None
    except anthropic.APIStatusError as e:
        raise RunFailed(f"The Claude API returned an error: {e.message}") from None
    except anthropic.APIConnectionError:
        raise RunFailed("Couldn't reach the Claude API.") from None
    usage = message.usage
    return Reply(
        content=[block.to_dict(mode="json") for block in message.content],
        stop_reason=message.stop_reason,
        cost=usage.input_tokens * INPUT
        + usage.output_tokens * OUTPUT
        + (usage.cache_creation_input_tokens or 0) * CACHE_WRITE
        + (usage.cache_read_input_tokens or 0) * CACHE_READ,
    )
