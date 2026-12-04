from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

from cal_mcp.client import (
    _RETRYABLE_TRANSPORT_EXCEPTIONS,
    CalContentError,
    CalLocalRequestBudgetError,
    CalNetworkError,
    CalRateLimitCooldownError,
    CalRequestValidationError,
    CalResponseTooLargeError,
    CalUpstreamError,
)

_TRANSIENT_STATUS_CODES = frozenset({500, 502, 503, 504})
# CAL's word-analysis pages, as source-URL paths (R-024, R-030, R-103).
_WORD_ANALYSIS_PATHS = frozenset({"/getlex.php", "/bablex.php"})
_MAX_PUBLIC_MESSAGE_CHARS = 500
_UNEXPECTED_CONTENT_TYPE_PREFIX = "CAL returned unexpected content type "
_MAINTENANCE_PAGE_PREFIX = "CAL maintenance page returned"
_GENERIC_CONTENT_MESSAGE = "CAL response content was rejected as unsafe"


class CalInputError(ValueError):
    """Intentional caller-input failure safe to expose through the MCP boundary."""


class CalRejectedInputError(CalInputError):
    """Caller input that CAL itself answered with an explicit rejection (R-052)."""


class CalOutOfRangeError(CalRejectedInputError):
    """Caller input that CAL answered but that lies outside CAL's range (e.g. a page)."""


class CalParseError(CalContentError):
    """Base class for fail-closed CAL semantic/parser drift."""


class PublicErrorKind(StrEnum):
    INVALID_INPUT = "invalid_input"
    NETWORK = "network"
    LOCAL_RATE_LIMIT = "local_rate_limit"
    UPSTREAM_HTTP = "upstream_http"
    RESPONSE_TOO_LARGE = "response_too_large"
    CONTENT = "content"
    PARSER_DRIFT = "parser_drift"


@dataclass(frozen=True, slots=True)
class PublicToolError:
    kind: PublicErrorKind
    operation: str
    upstream_reached: bool | None
    retryable: bool
    message: str
    source_url: str | None = None
    status_code: int | None = None

    def __post_init__(self) -> None:
        # SDK validation does not originate in our typed exception classifier.
        # Enforce the public message invariant on every construction path.
        object.__setattr__(self, "message", _safe_text(self.message))

    def to_dict(self) -> dict[str, object]:
        return {
            "error": {
                "kind": self.kind.value,
                "operation": self.operation,
                "upstream_reached": self.upstream_reached,
                "retryable": self.retryable,
                "message": self.message,
                "source_url": self.source_url,
                "status_code": self.status_code,
            }
        }


def classify_public_tool_error(operation: str, error: BaseException) -> PublicToolError | None:
    """Classify only explicitly allowlisted CAL-MCP failures for public serialization."""

    if isinstance(error, CalRejectedInputError):
        return PublicToolError(
            kind=PublicErrorKind.INVALID_INPUT,
            operation=operation,
            upstream_reached=True,
            retryable=False,
            message=_safe_message(error),
        )
    if isinstance(error, CalInputError):
        return PublicToolError(
            kind=PublicErrorKind.INVALID_INPUT,
            operation=operation,
            upstream_reached=False,
            retryable=False,
            message=_safe_message(error),
        )
    if isinstance(error, CalRequestValidationError):
        return PublicToolError(
            kind=PublicErrorKind.INVALID_INPUT,
            operation=operation,
            upstream_reached=False,
            retryable=False,
            message=_safe_message(error),
        )
    if isinstance(error, CalNetworkError):
        # The client chains the original transport exception. Share its retryable
        # exception allowlist, so terminal HTTP/OSError failures are not advertised
        # as retryable while exhausted timeouts and network failures still are.
        cause = error.__cause__
        retryable = cause is None or isinstance(cause, _RETRYABLE_TRANSPORT_EXCEPTIONS)
        return PublicToolError(
            kind=PublicErrorKind.NETWORK,
            operation=operation,
            upstream_reached=None,
            retryable=retryable,
            message=_safe_message(error),
        )
    if isinstance(error, CalLocalRequestBudgetError):
        return PublicToolError(
            kind=PublicErrorKind.LOCAL_RATE_LIMIT,
            operation=operation,
            upstream_reached=error.upstream_reached,
            retryable=True,
            message=_safe_message(error),
        )
    if isinstance(error, CalRateLimitCooldownError):
        # A 429 pause may be retried after it ends. CAL asks clients to stop after a
        # 403 (R-103), so a pause started by one is not advertised as retryable.
        return PublicToolError(
            kind=PublicErrorKind.UPSTREAM_HTTP,
            operation=operation,
            upstream_reached=False,
            retryable=error.status_code == 429,
            message=_safe_message(error),
            status_code=error.status_code,
        )
    if isinstance(error, CalUpstreamError):
        source_url = _trusted_cal_url(error.url)
        message = f"CAL returned HTTP {error.status_code}"
        if error.status_code == 429:
            # The source URL has no fixed length. Place operational advice
            # before it so the 500-character public message cap cannot hide it.
            if error.cooldown_seconds is not None:
                message = f"{message}; local cooldown at least {error.cooldown_seconds} seconds"
            if error.retry_after_seconds is not None:
                message = f"{message}; CAL Retry-After {error.retry_after_seconds} seconds"
        # CAL's access policy asks clients to stop on 403 (R-103). The pause covers every
        # CAL page. Place it before the source URL so the 500-character public message
        # cap cannot hide it.
        paused = (
            ""
            if error.status_code != 403 or error.cooldown_seconds is None
            else (
                "CAL-MCP paused all new CAL requests for at least "
                f"{error.cooldown_seconds} seconds and does not retry automatically. "
            )
        )
        if (
            source_url is not None
            and error.status_code == 403
            and urlsplit(source_url).path in _WORD_ANALYSIS_PATHS
        ):
            # The maintainer has authorized CAL-MCP within its limits; a new refusal
            # does not establish its cause. Keep the link and do not suggest bypassing CAL.
            message = (
                "CAL returned HTTP 403 for its word-analysis page. CAL refused access; "
                f"the reason is not established by this response. {paused}Respect CAL's "
                "access rules and rate limits. The page may be available in a web browser: "
                f"{source_url}"
            )
        elif paused:
            message = f"{message}. {paused}".rstrip()
            if source_url is not None:
                message = f"{message} Refused page: {source_url}"
        elif source_url is not None:
            message = f"{message} for {source_url}"
        return PublicToolError(
            kind=PublicErrorKind.UPSTREAM_HTTP,
            operation=operation,
            upstream_reached=True,
            retryable=error.status_code == 429 or error.status_code in _TRANSIENT_STATUS_CODES,
            message=_safe_text(message),
            source_url=source_url,
            status_code=error.status_code,
        )
    if isinstance(error, CalResponseTooLargeError):
        source_url = _trusted_cal_url(error.url)
        message = f"CAL response exceeded configured {error.max_response_bytes}-byte limit"
        if source_url is not None:
            message = f"{message} for {source_url}"
        return PublicToolError(
            kind=PublicErrorKind.RESPONSE_TOO_LARGE,
            operation=operation,
            upstream_reached=True,
            retryable=False,
            message=_safe_text(message),
            source_url=source_url,
        )
    if isinstance(error, CalParseError):
        return PublicToolError(
            kind=PublicErrorKind.PARSER_DRIFT,
            operation=operation,
            upstream_reached=True,
            retryable=False,
            message=_safe_message(error),
            source_url=_error_source_url(error),
        )
    if isinstance(error, CalContentError):
        return PublicToolError(
            kind=PublicErrorKind.CONTENT,
            operation=operation,
            upstream_reached=True,
            retryable=False,
            message=_safe_content_message(error),
            source_url=_error_source_url(error),
        )
    return None


def _error_source_url(error: CalContentError) -> str | None:
    url = getattr(error, "url", None)
    return None if url is None else _trusted_cal_url(url)


def _trusted_cal_url(value: str | None) -> str | None:
    # urlsplit silently strips some controls. Validate the original string before parsing
    # because it is the original string that will be published as source_url.
    if type(value) is not str or any(not 0x21 <= ord(char) <= 0x7E for char in value):
        return None
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or parsed.hostname != "cal.huc.edu"
        or port is not None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        return None
    return value


def _safe_content_message(error: CalContentError) -> str:
    text = " ".join(str(error).split())
    if text.startswith(_UNEXPECTED_CONTENT_TYPE_PREFIX):
        # Content-Type is an untrusted HTTP header, including its parameters and subtype.
        # Never serialize any substring of it, even after stripping a response URL.
        return "CAL returned an unexpected content type"
    if text.startswith(_MAINTENANCE_PAGE_PREFIX):
        return "CAL returned a probable maintenance page"
    return _GENERIC_CONTENT_MESSAGE


def _safe_message(error: BaseException) -> str:
    return _safe_text(str(error))


def _safe_text(value: str) -> str:
    text = " ".join(value.split())
    if not text:
        return "CAL-MCP operation failed"
    return text[:_MAX_PUBLIC_MESSAGE_CHARS]


__all__ = [
    "CalInputError",
    "CalParseError",
    "PublicErrorKind",
    "PublicToolError",
    "classify_public_tool_error",
]
