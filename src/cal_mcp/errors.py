from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

from cal_mcp.api_key import (
    CAL_API_GUIDE_URL,
    KEY_REQUEST,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import (
    _RETRYABLE_TRANSPORT_EXCEPTIONS,
    CalContentError,
    CalLocalRequestBudgetError,
    CalNetworkError,
    CalRateLimitCooldownError,
    CalRequestValidationError,
    CalResponseTooLargeError,
    CalSearchInterruptedError,
    CalUpstreamError,
    may_have_run_search,
)

_TRANSIENT_STATUS_CODES = frozenset({500, 502, 503, 504})
# CAL's word-analysis pages, as source-URL paths (R-024, R-030, R-103).
_WORD_ANALYSIS_PATHS = frozenset({"/getlex.php", "/bablex.php"})
# CAL's authenticated JSON API (R-105, D-031).
# The searches among them: CAL opens each for a key separately, under this name.
_API_SEARCH_ENDPOINTS = {"/kwic_api.php": "kwic", "/colloc_api.php": "colloc"}
_COMPARE_PATH = "/compare_api.php"
_COMPARE_KEYLESS = (
    "cal_targum_parallel can display one biblical verse without a key but does not align morphemes."
)
_GREEK_TEXT_PATH = "/text_api.php"
_LINE_ANALYSIS_PATH = "/getlex_line_api.php"
_API_PATHS = frozenset(
    {
        "/getlex_api.php",
        _COMPARE_PATH,
        _LINE_ANALYSIS_PATH,
        _GREEK_TEXT_PATH,
        *_API_SEARCH_ENDPOINTS,
    }
)
_API_SEARCH_OPERATIONS = frozenset({"cal_kwic_api", "cal_colloc_api"})
_NO_FALLBACK = (
    "CAL-MCP does not switch to CAL's public word-analysis page instead; "
    "cal_token_analysis works without a key."
)
# After an API 403 or 429 CAL asks clients to stop; suggesting another tool would spend
# CAL's other limits to get around the key's (D-031).
_STOP = (
    "CAL-MCP does not switch to CAL's public word-analysis page. Do not retry or work "
    "around it automatically; ask the user."
)
_KWIC_NO_FALLBACK = (
    "CAL-MCP does not switch to CAL's public KWIC pages instead; cal_kwic_texts and "
    "cal_kwic_dialect work without a key."
)
_KWIC_STOP = (
    "CAL-MCP does not switch to CAL's public KWIC pages. Do not retry or work around it "
    "automatically; ask the user."
)
_GREEK_TEXT_KEYLESS = (
    "cal_text_page shows the Peshitta without a key; CAL has no public page of the Greek text."
)
_GREEK_TEXT_STOP = "Do not retry or work around it automatically; ask the user."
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
    API_KEY_REQUIRED = "api_key_required"
    API_KEY_INVALID = "api_key_invalid"


@dataclass(frozen=True, slots=True)
class PublicToolError:
    kind: PublicErrorKind
    operation: str
    upstream_reached: bool | None
    retryable: bool
    message: str
    source_url: str | None = None
    status_code: int | None = None
    # Only for api_key_required: how to ask CAL for a key and configure it.
    key_request: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        # SDK validation does not originate in our typed exception classifier.
        # Enforce the public message invariant on every construction path.
        object.__setattr__(self, "message", _safe_text(self.message))

    def to_dict(self) -> dict[str, object]:
        error: dict[str, object] = {
            "kind": self.kind.value,
            "operation": self.operation,
            "upstream_reached": self.upstream_reached,
            "retryable": self.retryable,
            "message": self.message,
            "source_url": self.source_url,
            "status_code": self.status_code,
        }
        if self.key_request is not None:
            error["key_request"] = dict(self.key_request)
        return {"error": error}


def classify_public_tool_error(operation: str, error: BaseException) -> PublicToolError | None:
    """Classify only explicitly allowlisted CAL-MCP failures for public serialization."""

    if isinstance(error, CalApiKeyRequiredError):
        keyless = (
            "cal_kwic_texts and cal_kwic_dialect search CAL's concordance without a key."
            if operation in _API_SEARCH_OPERATIONS
            else _COMPARE_KEYLESS
            if operation == "cal_compare_api"
            else _GREEK_TEXT_KEYLESS
            if operation == "cal_greek_text_api"
            else "cal_token_analysis gives CAL's word analysis without a key."
        )
        return PublicToolError(
            kind=PublicErrorKind.API_KEY_REQUIRED,
            operation=operation,
            upstream_reached=False,
            retryable=False,
            message=(
                f"{operation} needs your own CAL API key, which CAL-MCP reads from the "
                "CAL_API_KEY environment variable of its server; none is set, so no CAL "
                f"request was made. {keyless} To ask the CAL project for a key, see key_request."
            ),
            key_request=KEY_REQUEST,
        )
    if isinstance(error, CalApiKeyInvalidError):
        return PublicToolError(
            kind=PublicErrorKind.API_KEY_INVALID,
            operation=operation,
            upstream_reached=False,
            retryable=False,
            message=(
                "CAL_API_KEY is set, but its value cannot be sent as a CAL API key: it must be "
                "one line of printable ASCII characters without spaces. No CAL request was "
                "made. Check the setting in your MCP client; never paste the key into a chat."
            ),
        )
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
        # as retryable while exhausted timeouts and network failures still are. A CAL API
        # search that was cut off may still run and cost a unit, so it is not (D-043).
        cause = error.__cause__
        retryable = not isinstance(error, CalSearchInterruptedError) and (
            cause is None or isinstance(cause, _RETRYABLE_TRANSPORT_EXCEPTIONS)
        )
        return PublicToolError(
            kind=PublicErrorKind.NETWORK,
            operation=operation,
            upstream_reached=None,
            retryable=retryable,
            message=(
                "Line analysis interrupted. CAL may have charged one unit per word. "
                "Ask the user before trying again."
                if operation == "cal_line_analysis_api"
                and isinstance(error, CalSearchInterruptedError)
                else "The comparison was interrupted, and CAL may have used a unit for it. Ask the "
                "user before trying again; if it timed out, ask for fewer passages."
                if operation == "cal_compare_api" and isinstance(error, CalSearchInterruptedError)
                else _safe_message(error)
            ),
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
        # 403 (R-103), so a pause started by one is not advertised as retryable; nor is
        # one that a CAL API 429 started, for API requests: it may be the daily quota.
        return PublicToolError(
            kind=PublicErrorKind.UPSTREAM_HTTP,
            operation=operation,
            upstream_reached=False,
            retryable=error.status_code == 429 and not error.api_stop,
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
        path = None if source_url is None else urlsplit(source_url).path
        api = path in _API_PATHS
        search = _API_SEARCH_ENDPOINTS.get(path or "")
        no_fallback = _NO_FALLBACK if search is None else _KWIC_NO_FALLBACK
        stop = _STOP if search is None else _KWIC_STOP
        # CAL grants each endpoint separately: a key for word analysis may lack this one.
        endpoint = "this endpoint" if search is None else f"the {search} endpoint"
        if path == _COMPARE_PATH:
            no_fallback, stop = _COMPARE_KEYLESS, _GREEK_TEXT_STOP
        if path == _GREEK_TEXT_PATH:
            no_fallback, stop = _GREEK_TEXT_KEYLESS, _GREEK_TEXT_STOP
            # CAL opens the Greek text with the kwic permission (R-146).
            endpoint = "the kwic endpoint, which also opens the Greek text"
        search_may_have_run = path is not None and may_have_run_search(path, error.status_code)
        if search_may_have_run and path == _LINE_ANALYSIS_PATH:
            message = f"{message}. CAL may have charged one unit per word. Ask before trying again"
        elif search_may_have_run:
            message = (
                f"{message} during this search, and it may still have used a unit. CAL-MCP did "
                "not repeat it; ask the user before trying again"
            )
        elif api and error.status_code == 401:
            message = (
                "CAL rejected the configured CAL API key (HTTP 401: missing, malformed or "
                "unknown key). Check the CAL_API_KEY setting of the cal-mcp server. "
                f"{no_fallback} Key guide: {CAL_API_GUIDE_URL}"
            )
        elif path == _COMPARE_PATH and error.status_code == 403:
            message = (
                "CAL refused this comparison (HTTP 403: one of the texts is not public, or the "
                f"key is revoked, expired or not authorized for comparisons). {paused}{stop} "
                f"Key guide: {CAL_API_GUIDE_URL}"
            )
        elif api and error.status_code == 403:
            message = (
                "CAL refused the configured CAL API key (HTTP 403: key revoked, expired, or "
                f"not authorized for {endpoint}). {paused}Ask the CAL project about the "
                f"key. {stop} Key guide: {CAL_API_GUIDE_URL}"
            )
        elif api and error.status_code == 429:
            # Keep the cooldown and Retry-After details built above, in the same order.
            details = message.removeprefix("CAL returned HTTP 429")
            message = (
                "CAL's API daily quota is used up or its rate limit was hit (HTTP 429; the "
                f"daily quota resets at 00:00 UTC){details}. {stop}"
            )
        elif (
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
            # An API 429 may be a daily quota that lasts until 00:00 UTC, which CAL does not
            # distinguish from its rate limit: no automatic retry (D-031).
            retryable=(error.status_code == 429 and not api)
            or (error.status_code in _TRANSIENT_STATUS_CODES and not search_may_have_run),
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
