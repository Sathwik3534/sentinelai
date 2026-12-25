"""Decides what may be sent to a lab target. Everything the agent asks for goes through here."""

from typing import Annotated, Literal
from urllib.parse import quote, urljoin, urlsplit

from pydantic import Field

# Both end up in a header, so neither may contain a line break: that would start a new header.
Token = Annotated[str, Field(max_length=4000, pattern=r"^[A-Za-z0-9._~+/=-]*$")]
ContentType = Literal["application/json", "application/x-www-form-urlencoded", "application/xml", "text/plain"]


class OutOfScope(ValueError):
    pass


def path_in_scope(url: str, target: str) -> str:
    """Returns just the path and query. The host to connect to always comes from the engagement, never from the URL."""
    try:
        parts = urlsplit(urljoin(f"http://{target}/", url))
    except ValueError:
        raise OutOfScope("not a valid URL") from None
    # The whole host part must match exactly: no other port, no "user@", no lookalikes.
    if parts.scheme != "http" or parts.netloc.lower() != target.lower():
        raise OutOfScope(f"only http://{target}/ is in scope")
    return quote(parts.path or "/", safe="/%:@!$&'()*+,;=~") + (
        "?" + quote(parts.query, safe="/%:@!$&'()*+,;=~?[]") if parts.query else ""
    )
