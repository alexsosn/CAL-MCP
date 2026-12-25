"""The user's optional CAL API key (#402, #403).

CAL issues personal keys for its JSON API (https://cal.huc.edu/cal-api-guide.html). CAL-MCP
reads one from the ``CAL_API_KEY`` environment variable of its own process and sends it only
in the ``X-API-Key`` header of requests to CAL's API endpoint. The key never appears in a
URL, result, error, log message, cache key or ``repr``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import NoReturn

CAL_API_KEY_ENV = "CAL_API_KEY"
CAL_API_GUIDE_URL = "https://cal.huc.edu/cal-api-guide.html"
_MAX_KEY_LENGTH = 512
_REDACTED = "<redacted>"


class ApiKeyStatus(StrEnum):
    MISSING = "missing"
    INVALID = "invalid"
    CONFIGURED = "configured"


class CalApiKey:
    """A CAL API key that renders as ``<redacted>`` and cannot be pickled."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if (
            type(value) is not str
            or not 1 <= len(value) <= _MAX_KEY_LENGTH
            or any(not 0x21 <= ord(char) <= 0x7E for char in value)
        ):
            # Never echo the value: it may be a real key with a typo.
            raise ValueError(
                "a CAL API key must be 1-512 printable ASCII characters without spaces"
            )
        self._value = value

    def header_value(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"CalApiKey({_REDACTED})"

    __str__ = __repr__

    def __reduce__(self) -> NoReturn:
        raise TypeError("a CAL API key cannot be pickled")


@dataclass(frozen=True, slots=True)
class ApiKeySetting:
    status: ApiKeyStatus
    key: CalApiKey | None = field(default=None, repr=False)

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> ApiKeySetting:
        value = environ.get(CAL_API_KEY_ENV, "").strip()
        if not value:
            return cls(ApiKeyStatus.MISSING)
        try:
            return cls(ApiKeyStatus.CONFIGURED, CalApiKey(value))
        except ValueError:
            return cls(ApiKeyStatus.INVALID)


class CalApiKeyError(RuntimeError):
    """Base class for a CAL API operation that cannot run with the configured key."""


class CalApiKeyRequiredError(CalApiKeyError):
    """No CAL API key is configured; no CAL request was made."""

    def __init__(self) -> None:
        super().__init__("no CAL API key is configured")


class CalApiKeyInvalidError(CalApiKeyError):
    """CAL_API_KEY is set to a value that cannot be sent; no CAL request was made."""

    def __init__(self) -> None:
        super().__init__("CAL_API_KEY is set to a value that cannot be sent as a key")


_EMAIL_BODY = """Dear Professor Kaufman,

I would like to request a personal API key for the Comprehensive Aramaic Lexicon to use with \
CAL-MCP for research and study. If possible, I would appreciate access to the getlex, \
getlex_line, kwic and colloc endpoints.

I will comply with CAL's automated-access policy and rate limits, keep my key private, and \
acknowledge CAL as the source of the data.

Name: [Your name]
Affiliation (if applicable): [Your affiliation]
Intended use: [Brief description]

Thank you for your time.

Best regards,
[Your name]"""

# Guidance for a user without a key. CAL's API guide names this contact for key requests
# (R-105); the email template is the project's own (#402). CAL-MCP never sends it.
KEY_REQUEST: Mapping[str, str] = MappingProxyType(
    {
        "guide_url": CAL_API_GUIDE_URL,
        "email_to": "skaufman@huc.edu",
        "email_subject": "CAL JSON API access request",
        "email_body": _EMAIL_BODY,
        "configure": (
            "When the CAL project sends a key, set it as the CAL_API_KEY environment variable "
            "of the cal-mcp server, using your MCP client's environment or secret settings, "
            "and restart the server. Keep the key private: never paste it into a chat, a URL, "
            "a shared file or a public repository."
        ),
    }
)


__all__ = [
    "CAL_API_GUIDE_URL",
    "CAL_API_KEY_ENV",
    "KEY_REQUEST",
    "ApiKeySetting",
    "ApiKeyStatus",
    "CalApiKey",
    "CalApiKeyError",
    "CalApiKeyInvalidError",
    "CalApiKeyRequiredError",
]
