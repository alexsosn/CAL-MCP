from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Generic, TypeVar, cast
from urllib.parse import urlencode, urljoin, urlsplit

import httpx2

from cal_mcp import __version__
from cal_mcp.api_key import CalApiKey
from cal_mcp.request_policy import CacheRecord, MemoryResponseCache

T = TypeVar("T")

CAL_BASE_URL = "https://cal.huc.edu/"
_TRANSIENT_STATUS_CODES = frozenset({500, 502, 503, 504})
_RETRYABLE_TRANSPORT_EXCEPTIONS = (
    TimeoutError,
    httpx2.TimeoutException,
    httpx2.NetworkError,
)
_HTML_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_MAX_RETRY_BACKOFF_SECONDS = 1.0
_DEFAULT_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_RESPONSE_BYTES = 16 * 1024 * 1024
_MAX_STREAM_CHUNK_BYTES = 64 * 1024
_MAX_REQUEST_INTERVAL_SECONDS = 5.0
_RATE_LIMIT_COOLDOWN_SECONDS = 60
# CAL's Automated Access Policy asks clients to stop on these statuses (R-103, D-029).
_STOP_STATUS_CODES = frozenset({403, 429})
_ROLLING_WINDOW_SECONDS = 60.0
_DEFAULT_ROLLING_WINDOW_ATTEMPTS = 8
_MAX_ROLLING_WINDOW_ATTEMPTS = 25
_LIVE_MAX_CONCURRENCY = 1
# CAL's heavy pages share one queue, each starting more than 10 s after the previous one
# returned. CAL asks for at least 10 s between word-analysis (parsing-tag) pages and
# "more spacing" for KWIC concordances (R-103); D-029 covers the word-analysis pages and
# D-030 adds the KWIC and concordance pages, until CAL says which pages need what.
_HEAVY_PAGE_PATHS = frozenset(
    name.casefold()
    for name in (
        # Word analysis: getlex.php, and bablex.php for the Babylonian Talmud (D-029).
        "getlex.php",
        "bablex.php",
        # KWIC and concordance searches (D-030).
        "dKWIC.php",
        "showdialectKWIC.php",
        "show1dialectKWIC.php",
        "showKWIC.php",
        "get_a_kwicchapter.php",
        "newconcord.php",
        "showtargumKWIC.php",
        "getOMT.php",
        "getNMT.php",
    )
)
# CAL's authenticated JSON API (R-105, D-031). Only these paths ever get the user's key,
# answer in JSON, and report their "no data" answer as HTTP 404 with a JSON body.
_API_PATHS = frozenset(
    {
        "getlex_api.php",
        "getlex_line_api.php",
        "kwic_api.php",
        "colloc_api.php",
        "text_api.php",
        "compare_api.php",
    }
)
# A concordance search of a large dialect takes CAL several seconds (R-127), and a search for
# nearby words took it 32 (R-131). They get more time, as (read, total) seconds, and a search
# that was cut off once sent is not repeated: it may still be running at CAL and each one
# costs a unit. Its HTTP 400 explains what was wrong with the search (D-043).
_API_SEARCH_TIMEOUTS = {
    "getlex_line_api.php": (30.0, 35.0),
    "compare_api.php": (30.0, 35.0),
    "kwic_api.php": (30.0, 35.0),
    "colloc_api.php": (50.0, 55.0),
}
# These mean that the search was never sent, so it can be retried as usual.
_NOT_SENT_EXCEPTIONS = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)
# Of the transient statuses only this one says that CAL did not take the search on.
_NOT_STARTED_STATUS = 503
_API_WINDOW_LIMIT = 30
# At most a minute's worth of API requests may wait; further ones fail locally.
_API_MAX_PENDING = _API_WINDOW_LIMIT
_API_MAX_WAITS = 3
_API_KEY_HEADER = "X-API-Key"
_JSON_CONTENT_TYPES = frozenset({"application/json"})
_API_NOT_FOUND_STATUS = 404
_MAX_UNITS_DIGITS = 9
_HEAVY_PAGE_SPACING_SECONDS = 10.0
_HEAVY_PAGE_MAX_PENDING = 6
# Sleep granularity that makes the spacing strictly longer than 10 s.
_HEAVY_PAGE_SPACING_STEP_SECONDS = 0.001
# asyncio may fire a timer up to the monotonic clock's resolution early (15.625 ms on
# Windows before Python 3.13). Padding the wait by it lets the default clock and sleep
# pass the boundary after a single sleep.
_TIMER_RESOLUTION_SECONDS = time.get_clock_info("monotonic").resolution
# Further sleeps allowed when an injected sleep still wakes before the boundary. Bounded,
# so a clock that creeps forward or a sleep that does not wait cannot spin.
_HEAVY_PAGE_MAX_RESLEEPS = 2


class CalClientError(RuntimeError):
    """Base class for CAL HTTP adapter failures."""


class CalRequestValidationError(CalClientError):
    """Raised before transport when a request is outside the CAL boundary."""


class CalNetworkError(CalClientError):
    """Raised when a CAL transport operation cannot complete safely."""


class CalSearchInterruptedError(CalNetworkError):
    """A CAL API search ended after it was sent; it must not be repeated as it is (D-043)."""


class CalRateLimitCooldownError(CalClientError):
    """A prior CAL HTTP 429 or 403 suppresses this new request before transport."""

    def __init__(
        self, remaining_seconds: int, status_code: int = 429, *, api_stop: bool = False
    ) -> None:
        self.remaining_seconds = remaining_seconds
        self.status_code = status_code
        # True for a CAL API request during a pause that a CAL API 429 started: it may be
        # the key's daily quota, so no retry-after advice (D-031).
        self.api_stop = api_stop and status_code == 429
        if self.api_stop:
            message = (
                "CAL's API answered a recent request with HTTP 429 (daily quota used up, "
                "which resets at 00:00 UTC, or rate limit hit); CAL-MCP paused all new CAL "
                f"requests (at least {remaining_seconds} more seconds). Do not retry "
                "automatically; ask the user"
            )
        elif status_code == 429:
            message = (
                f"CAL rate-limit cooldown active; retry after at least {remaining_seconds} seconds"
            )
        else:
            # CAL asks clients to stop after a 403 (R-103): give no retry-after advice.
            message = (
                f"CAL refused a recent request with HTTP {status_code}; CAL-MCP paused all "
                f"new CAL requests (at least {remaining_seconds} more seconds). CAL asks "
                "automated clients to stop after a refusal: do not retry automatically; ask "
                "the user before trying again"
            )
        super().__init__(message)


class CalLocalRequestBudgetError(CalClientError):
    """An adapter-side rolling quota rejected a request without CAL I/O."""

    def __init__(self, remaining_seconds: int) -> None:
        self.remaining_seconds = remaining_seconds
        self.upstream_reached = False
        super().__init__(
            "CAL-MCP local transport budget exhausted; "
            f"retry after at least {remaining_seconds} seconds"
        )


class CalUpstreamError(CalClientError):
    """Raised for non-successful CAL HTTP responses."""

    def __init__(
        self,
        status_code: int,
        url: str,
        *,
        retry_after_seconds: int | None = None,
        cooldown_seconds: int | None = None,
        retrieved_at: datetime | None = None,
    ) -> None:
        self.status_code = status_code
        self.url = url
        self.retrieved_at = retrieved_at
        self.retry_after_seconds = retry_after_seconds
        self.cooldown_seconds = cooldown_seconds
        super().__init__(f"CAL returned HTTP {status_code} for {url}")


class CalContentError(CalClientError):
    """Raised when a successful HTTP response is unsafe to parse as CAL HTML."""

    # The CAL response URL, set by ``CalHttpClient`` when validation or parsing rejects a page.
    url: str | None = None


class CalResponseTooLargeError(CalContentError):
    """Raised while streaming when a CAL response exceeds the configured byte limit."""

    def __init__(self, url: str, max_response_bytes: int) -> None:
        self.url = url
        self.max_response_bytes = max_response_bytes
        super().__init__(
            f"CAL response exceeded configured {max_response_bytes}-byte limit for {url}"
        )


class _SingleFlightLeaderCancelled(Exception):
    """Internal signal that a shared request generation lost its owning caller."""


@dataclass(frozen=True, slots=True)
class CalRequest:
    method: str
    path: str
    params: tuple[tuple[str, str], ...] = ()
    data: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class CalResponse:
    status_code: int
    url: str
    body: bytes
    content_type: str | None
    retrieved_at: datetime
    retry_after: str | None = None
    # CAL API quota headers (X-Units-Remaining, X-Units-Limit); None elsewhere.
    units_remaining: int | None = None
    units_limit: int | None = None


@dataclass(frozen=True, slots=True)
class CalFetchResult(Generic[T]):
    value: T
    source_url: str
    retrieved_at: datetime
    cache_hit: bool
    cache_age_seconds: float | None = None
    # Quota reported by this live CAL API response; always None for a cache hit.
    units_remaining: int | None = None
    units_limit: int | None = None


def _is_api_path(path: str) -> bool:
    """Whether a validated, normalized request path is CAL's authenticated JSON API."""
    return path.lstrip("/").casefold() in _API_PATHS


def _is_api_search_path(path: str) -> bool:
    """Whether the path is a CAL API search, which is slow and explains a 400."""
    return _search_timeouts(path) is not None


def _search_timeouts(path: str) -> tuple[float, float] | None:
    """The read and total timeout in seconds of a CAL API search path."""
    return _API_SEARCH_TIMEOUTS.get(path.lstrip("/").casefold())


def may_have_run_search(path: str, status_code: int) -> bool:
    """Whether a failed CAL API search may still have run and used a unit (D-043)."""
    return (
        _is_api_search_path(path)
        and status_code in _TRANSIENT_STATUS_CODES
        and status_code != _NOT_STARTED_STATUS
    )


def _interrupted_search(exc: Exception) -> CalSearchInterruptedError:
    if isinstance(exc, (TimeoutError, httpx2.TimeoutException)):
        return CalSearchInterruptedError(
            "CAL did not finish this search in time, and it may still have used a unit. CAL-MCP "
            "did not repeat it. Ask for less, such as one dialect or a few texts"
        )
    return CalSearchInterruptedError(
        "The connection to CAL broke during this search, and it may still have used a unit. "
        "CAL-MCP did not repeat it; ask the user before trying again"
    )


def _is_api_answer(path: str, status_code: int) -> bool:
    """Whether an API error status carries a documented JSON answer for the parser."""
    return (status_code == _API_NOT_FOUND_STATUS and _is_api_path(path)) or (
        status_code == 400 and _is_api_search_path(path)
    )


def _api_units(value: str | None) -> int | None:
    """A CAL quota header as a non-negative integer, or None when absent or malformed."""
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdecimal()
        or len(value) > _MAX_UNITS_DIGITS
    ):
        return None
    return int(value)


def _is_heavy_page_path(path: str) -> bool:
    """Whether a validated, normalized request path may reach one of CAL's heavy pages.

    Conservative: any path segment named like a heavy page (in any letter case) counts.
    """
    return not _HEAVY_PAGE_PATHS.isdisjoint(path.casefold().split("/"))


def _is_finite_config_number(value: int | float) -> bool:
    """Treat unrepresentable huge integers as invalid rather than leaking OverflowError."""
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class CalClientConfig:
    connect_timeout_seconds: float = 5.0
    read_timeout_seconds: float = 10.0
    total_timeout_seconds: float = 15.0
    max_concurrency: int = 2
    max_retries: int = 1
    retry_backoff_seconds: float = 0.25
    max_response_bytes: int = _DEFAULT_MAX_RESPONSE_BYTES
    cache_enabled: bool = True
    cache_max_entries: int = 128
    cache_ttl_seconds: float = 900.0
    user_agent: str = f"CAL-MCP/{__version__} (+https://github.com/alexsosn/CAL-MCP)"
    min_request_interval_seconds: float = 0.0
    max_cal_attempts_per_60s: int | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("connect_timeout_seconds", self.connect_timeout_seconds),
            ("read_timeout_seconds", self.read_timeout_seconds),
            ("total_timeout_seconds", self.total_timeout_seconds),
            ("retry_backoff_seconds", self.retry_backoff_seconds),
            ("cache_ttl_seconds", self.cache_ttl_seconds),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a number")

        for name, value in (
            ("connect_timeout_seconds", self.connect_timeout_seconds),
            ("read_timeout_seconds", self.read_timeout_seconds),
            ("total_timeout_seconds", self.total_timeout_seconds),
            ("cache_ttl_seconds", self.cache_ttl_seconds),
        ):
            if not _is_finite_config_number(value) or value <= 0:
                raise ValueError(f"{name} must be finite and > 0")

        if (
            not _is_finite_config_number(self.retry_backoff_seconds)
            or not 0 <= self.retry_backoff_seconds <= _MAX_RETRY_BACKOFF_SECONDS
        ):
            raise ValueError(
                "retry_backoff_seconds must be finite and between 0 and "
                f"{_MAX_RETRY_BACKOFF_SECONDS:g}"
            )
        interval = self.min_request_interval_seconds
        if (
            isinstance(interval, bool)
            or not isinstance(interval, (int, float))
            or not _is_finite_config_number(interval)
            or not 0 <= interval <= _MAX_REQUEST_INTERVAL_SECONDS
        ):
            raise ValueError(
                f"min_request_interval_seconds must be finite and between 0 and "
                f"{_MAX_REQUEST_INTERVAL_SECONDS:g}"
            )
        max_attempts = self.max_cal_attempts_per_60s
        if max_attempts is not None and (
            type(max_attempts) is not int or not 1 <= max_attempts <= _MAX_ROLLING_WINDOW_ATTEMPTS
        ):
            raise ValueError("max_cal_attempts_per_60s must be None or an integer between 1 and 25")
        if not isinstance(self.cache_enabled, bool):
            raise ValueError("cache_enabled must be a boolean")
        for name, value in (
            ("max_concurrency", self.max_concurrency),
            ("max_retries", self.max_retries),
            ("cache_max_entries", self.cache_max_entries),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
        if not 1 <= self.max_concurrency <= 8:
            raise ValueError("max_concurrency must be between 1 and 8")
        if not 0 <= self.max_retries <= 3:
            raise ValueError("max_retries must be between 0 and 3")
        if isinstance(self.max_response_bytes, bool) or not isinstance(
            self.max_response_bytes, int
        ):
            raise ValueError("max_response_bytes must be an integer")
        if not 1 <= self.max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError(f"max_response_bytes must be between 1 and {_MAX_RESPONSE_BYTES}")
        if not 0 <= self.cache_max_entries <= 4096:
            raise ValueError("cache_max_entries must be between 0 and 4096")
        if self.cache_ttl_seconds > 86400:
            raise ValueError("cache_ttl_seconds must not exceed 86400")
        if not isinstance(self.user_agent, str):
            raise ValueError("user_agent must be a string")
        if not self.user_agent.strip():
            raise ValueError("user_agent must not be empty")
        if any(not 0x20 <= ord(char) <= 0x7E for char in self.user_agent):
            raise ValueError("user_agent must contain only printable ASCII characters")


Transport = Callable[[CalRequest, CalClientConfig], Awaitable[CalResponse]]


class _Httpx2Transport:
    def __init__(self, config: CalClientConfig, *, api_key: CalApiKey | None = None) -> None:
        self._api_key = api_key
        timeout = httpx2.Timeout(
            config.read_timeout_seconds,
            connect=config.connect_timeout_seconds,
            read=config.read_timeout_seconds,
        )
        self._timeout = timeout
        limits = httpx2.Limits(
            max_connections=config.max_concurrency,
            max_keepalive_connections=config.max_concurrency,
        )
        self._client = httpx2.AsyncClient(
            timeout=timeout,
            limits=limits,
            headers={"User-Agent": config.user_agent},
            follow_redirects=False,
        )

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        url = urljoin(CAL_BASE_URL, request.path.lstrip("/"))
        form_content = urlencode(request.data).encode("utf-8") if request.data else None
        headers: dict[str, str] = {}
        if request.data:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        api = _is_api_path(request.path)
        if api and self._api_key is not None:
            # The key goes only to CAL's API endpoint, only in this header. Redirects are
            # not followed, so it cannot be forwarded to another URL.
            headers[_API_KEY_HEADER] = self._api_key.header_value()
        search_timeouts = _search_timeouts(request.path)
        timeout = self._timeout
        if search_timeouts is not None:
            timeout = httpx2.Timeout(
                max(config.read_timeout_seconds, search_timeouts[0]),
                connect=config.connect_timeout_seconds,
            )
        chunk_size = min(_MAX_STREAM_CHUNK_BYTES, config.max_response_bytes + 1)

        async with self._client.stream(
            request.method.upper(),
            url,
            params=list(request.params),
            content=form_content,
            headers=headers or None,
            timeout=timeout,
        ) as response:
            units_remaining = _api_units(response.headers.get("x-units-remaining")) if api else None
            units_limit = _api_units(response.headers.get("x-units-limit")) if api else None
            # The API's documented "no data" answer is a 404 with a JSON body, and a rejected
            # search a 400 with one, which the parser checks; every other error status keeps
            # its body unread.
            if response.status_code >= 300 and not _is_api_answer(
                request.path, response.status_code
            ):
                return CalResponse(
                    status_code=response.status_code,
                    url=str(response.url),
                    body=b"",
                    content_type=response.headers.get("content-type"),
                    retrieved_at=datetime.now(UTC),
                    retry_after=(
                        response.headers.get("retry-after") if response.status_code == 429 else None
                    ),
                    units_remaining=units_remaining,
                    units_limit=units_limit,
                )

            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=chunk_size):
                if len(body) + len(chunk) > config.max_response_bytes:
                    raise CalResponseTooLargeError(str(response.url), config.max_response_bytes)
                body.extend(chunk)

            return CalResponse(
                status_code=response.status_code,
                url=str(response.url),
                body=bytes(body),
                content_type=response.headers.get("content-type"),
                retrieved_at=datetime.now(UTC),
                units_remaining=units_remaining,
                units_limit=units_limit,
            )

    async def aclose(self) -> None:
        await self._client.aclose()


class CalHttpClient:
    """Single bounded HTTP path for all CAL adapters.

    Endpoint parsers are injected into ``fetch``. Only a successful, validated,
    successfully parsed result is eligible for the process-local cache. Identical
    requests already in flight are coalesced without creating background work.
    """

    def __init__(
        self,
        *,
        config: CalClientConfig | None = None,
        transport: Transport | None = None,
        before_transport_attempt: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        api_key: CalApiKey | None = None,
    ) -> None:
        # Live CAL traffic is paced and sent one request at a time by default.
        # Injected/offline fake transports retain their fast direct-client behavior
        # unless pacing is requested.
        if config is None:
            config = (
                CalClientConfig(
                    max_concurrency=_LIVE_MAX_CONCURRENCY,
                    min_request_interval_seconds=3.0,
                    max_cal_attempts_per_60s=_DEFAULT_ROLLING_WINDOW_ATTEMPTS,
                )
                if transport is None
                else CalClientConfig()
            )
        self.config = config
        self._before_transport_attempt = before_transport_attempt
        self._clock = clock
        self._sleep = sleep
        self._pace_lock = asyncio.Lock()
        self._next_attempt_at = 0.0
        self._rate_limited_until = 0.0
        self._rate_limit_status = 429
        # While a pause started by a 403 lasts, it is reported as a 403 (stop), even if
        # a later 429 extends the pause.
        self._refused_until = 0.0
        # Until then, a pause started by a CAL API 429 is reported to API requests as a
        # stop, not as a retry-after (D-031).
        self._api_stopped_until = 0.0
        self._recent_transport_starts: deque[float] = deque()
        self._api_starts: deque[float] = deque()
        self._api_lock = asyncio.Lock()
        self._api_pending = 0
        # Heavy pages (word analysis, KWIC, concordance) are sent one at a time, each
        # strictly more than 10 s after the previous one returned; see _request_once.
        self._heavy_page_lock = asyncio.Lock()
        self._heavy_page_pending = 0
        self._heavy_page_not_before = 0.0
        self._semaphore = asyncio.Semaphore(self.config.max_concurrency)
        cache_entries = self.config.cache_max_entries if self.config.cache_enabled else 0
        self._cache: MemoryResponseCache[Any] = MemoryResponseCache(
            max_entries=cache_entries,
            ttl_seconds=self.config.cache_ttl_seconds,
            clock=clock,
        )
        self._inflight_guard = asyncio.Lock()
        self._inflight: dict[str, asyncio.Future[CalFetchResult[Any]]] = {}
        self._transport_owner: _Httpx2Transport | None = None
        # The key lives only in the default transport, which adds it to API requests.
        self._has_api_key = api_key is not None
        if transport is None:
            self._transport_owner = _Httpx2Transport(self.config, api_key=api_key)
            self._transport: Transport = self._transport_owner
        else:
            self._transport = transport

    @property
    def has_api_key(self) -> bool:
        """Whether this client was given a CAL API key for CAL's JSON API endpoint."""
        return self._has_api_key

    async def __aenter__(self) -> CalHttpClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: object | None,
    ) -> None:
        del exc_type, exc, traceback
        await self.aclose()

    async def aclose(self) -> None:
        if self._transport_owner is not None:
            await self._transport_owner.aclose()

    async def fetch(
        self,
        request: CalRequest,
        *,
        parser: Callable[[CalResponse], T],
        cache_namespace: str,
    ) -> CalFetchResult[T]:
        normalized = self._validate_and_normalize_request(request)
        if type(cache_namespace) is not str:
            raise CalRequestValidationError("cache_namespace must be a string")
        if not cache_namespace.strip():
            raise CalRequestValidationError("cache_namespace must not be empty")
        key = self._cache_key(cache_namespace, normalized)
        replacement_leader = False

        while True:
            cached = self._cached_result(key)
            if cached is not None:
                return cast(CalFetchResult[T], cached)

            async with self._inflight_guard:
                cached = self._cached_result(key)
                if cached is not None:
                    return cast(CalFetchResult[T], cached)

                future = self._inflight.get(key)
                if future is None:
                    future = asyncio.get_running_loop().create_future()
                    future.add_done_callback(self._consume_unobserved_future_exception)
                    self._inflight[key] = future
                    leader = True
                else:
                    leader = False

            if leader:
                break

            try:
                return cast(CalFetchResult[T], await asyncio.shield(future))
            except _SingleFlightLeaderCancelled:
                if _is_api_search_path(normalized.path):
                    raise CalSearchInterruptedError(
                        "An identical search was cancelled and may still have used a unit. "
                        "CAL-MCP did not repeat it; ask the user before trying again"
                    ) from None
                replacement_leader = True
                continue

        try:
            if replacement_leader:
                await asyncio.sleep(0)
            result = await self._fetch_uncached(normalized, parser=parser, cache_key=key)
        except BaseException as exc:
            if isinstance(exc, asyncio.CancelledError):
                if not future.done():
                    future.set_exception(_SingleFlightLeaderCancelled())
            elif not future.done():
                future.set_exception(exc)
            raise
        else:
            if not future.done():
                future.set_result(cast(CalFetchResult[Any], result))
            return result
        finally:
            if self._inflight.get(key) is future:
                del self._inflight[key]

    def _cached_result(self, key: str) -> CalFetchResult[Any] | None:
        cached = self._cache.get(key)
        if cached is None:
            return None
        record = cached.record
        return CalFetchResult(
            value=record.value,
            source_url=record.source_url,
            retrieved_at=record.retrieved_at,
            cache_hit=True,
            cache_age_seconds=cached.age_seconds,
        )

    async def _fetch_uncached(
        self,
        request: CalRequest,
        *,
        parser: Callable[[CalResponse], T],
        cache_key: str,
    ) -> CalFetchResult[T]:
        response = await self._request_with_retries(request)
        try:
            self._validate_content(response, request.path)
            parsed = parser(response)
        except CalContentError as exc:
            if exc.url is None:
                exc.url = response.url
            raise

        self._cache.put(
            cache_key,
            CacheRecord(
                value=parsed,
                source_url=response.url,
                retrieved_at=response.retrieved_at,
            ),
        )
        return CalFetchResult(
            value=parsed,
            source_url=response.url,
            retrieved_at=response.retrieved_at,
            cache_hit=False,
            units_remaining=response.units_remaining,
            units_limit=response.units_limit,
        )

    @staticmethod
    def _consume_unobserved_future_exception(future: asyncio.Future[CalFetchResult[Any]]) -> None:
        if not future.cancelled():
            future.exception()

    def _validate_and_normalize_request(self, request: CalRequest) -> CalRequest:
        if type(request) is not CalRequest:
            raise CalRequestValidationError("CAL request must be a CalRequest")
        if type(request.method) is not str:
            raise CalRequestValidationError("CAL request method must be a string")
        if type(request.path) is not str:
            raise CalRequestValidationError("CAL request path must be a string")
        # urlsplit strips leading spaces and C0 whitespace; empty ? or #
        # delimiters also disappear. Reject URL-normalized endpoint aliases.
        if (
            any(char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F for char in request.path)
            or "\\" in request.path
            or "%" in request.path
        ):
            raise CalRequestValidationError(
                "CAL request path must use unambiguous literal endpoint components"
            )

        method = request.method.upper().strip()
        if method not in {"GET", "POST"}:
            raise CalRequestValidationError("CAL requests must use GET or POST")
        if not request.path.strip():
            raise CalRequestValidationError("CAL request path must not be empty")

        try:
            parsed = urlsplit(request.path)
        except ValueError:
            # A malformed authority (e.g. an unclosed IPv6 bracket) must be
            # classified as rejected caller input, not an unexpected MCP error.
            raise CalRequestValidationError(
                "CAL request path must be a valid relative CAL endpoint"
            ) from None
        if parsed.scheme or parsed.netloc:
            raise CalRequestValidationError("CAL request path must be relative to cal.huc.edu")
        if parsed.query or parsed.fragment:
            raise CalRequestValidationError(
                "query parameters must be supplied via CalRequest.params"
            )
        if "?" in request.path or "#" in request.path:
            # Even empty query/fragment delimiters are normalized away by
            # urlsplit/urljoin, but keep the existing nonempty-query error.
            raise CalRequestValidationError(
                "CAL request path must not include empty query or fragment delimiters"
            )

        # Exactly one optional leading slash is harmless, but multiple
        # leading slashes and empty/dot segments can alias another URL path.
        if request.path.startswith("//"):
            raise CalRequestValidationError("CAL request path must stay within the CAL site")
        path = parsed.path.lstrip("/")
        if not path or any(segment in {"", ".", ".."} for segment in path.split("/")):
            raise CalRequestValidationError("CAL request path must stay within the CAL site")

        params = self._validate_request_pairs("params", request.params)
        data = self._validate_request_pairs("data", request.data)
        return CalRequest(method=method, path=path, params=params, data=data)

    @staticmethod
    def _validate_request_pairs(
        name: str,
        value: object,
    ) -> tuple[tuple[str, str], ...]:
        if type(value) is not tuple:
            raise CalRequestValidationError(f"CAL request {name} must be a tuple of string pairs")
        for pair in value:
            if (
                type(pair) is not tuple
                or len(pair) != 2
                or type(pair[0]) is not str
                or type(pair[1]) is not str
            ):
                raise CalRequestValidationError(
                    f"CAL request {name} must be a tuple of string pairs"
                )
        return cast(tuple[tuple[str, str], ...], value)

    def _cache_key(self, namespace: str, request: CalRequest) -> str:
        return repr((namespace, request.method, request.path, request.params, request.data))

    async def _request_with_retries(self, request: CalRequest) -> CalResponse:
        prior_http_response = False
        for attempt in range(self.config.max_retries + 1):
            try:
                response = await self._request_once(request)
                prior_http_response = True
            except _RETRYABLE_TRANSPORT_EXCEPTIONS as exc:
                if _is_api_search_path(request.path) and not isinstance(exc, _NOT_SENT_EXCEPTIONS):
                    raise _interrupted_search(exc) from exc
                if attempt >= self.config.max_retries:
                    if isinstance(exc, (TimeoutError, httpx2.TimeoutException)):
                        raise CalNetworkError("CAL request timeout") from exc
                    raise CalNetworkError("CAL network request failed") from exc
                await self._backoff(attempt)
                continue
            except (httpx2.HTTPError, OSError) as exc:
                if _is_api_search_path(request.path) and isinstance(
                    exc, httpx2.RemoteProtocolError
                ):
                    raise _interrupted_search(exc) from exc
                raise CalNetworkError("CAL non-retryable transport request failed") from exc
            except CalLocalRequestBudgetError as exc:
                exc.upstream_reached = prior_http_response
                raise
            except CalRateLimitCooldownError as exc:
                if (
                    exc.status_code == 429
                    and _is_api_path(request.path)
                    and self._clock() < self._api_stopped_until
                ):
                    raise CalRateLimitCooldownError(
                        exc.remaining_seconds, 429, api_stop=True
                    ) from None
                raise

            if response.status_code in _STOP_STATUS_CODES:
                # CAL asks clients to stop on 403 or 429 (R-103): never retry, and
                # pause every new uncached request from this client.
                hint = self._retry_after_seconds(response) if response.status_code == 429 else None
                cooldown = max(_RATE_LIMIT_COOLDOWN_SECONDS, hint or 0)
                self._set_rate_limit_cooldown(
                    cooldown, status_code=response.status_code, api=_is_api_path(request.path)
                )
                raise CalUpstreamError(
                    response.status_code,
                    response.url,
                    retry_after_seconds=hint,
                    cooldown_seconds=cooldown,
                )
            if response.status_code in _TRANSIENT_STATUS_CODES:
                if attempt < self.config.max_retries and not may_have_run_search(
                    request.path, response.status_code
                ):
                    await self._backoff(attempt)
                    continue
                raise CalUpstreamError(response.status_code, response.url)
            if _is_api_answer(request.path, response.status_code):
                # CAL's API answers "no data for this word" with a JSON 404 (R-105) and a
                # bad search with a JSON 400 (R-127): the endpoint parser decides whether
                # this body is that answer.
                return response
            if response.status_code >= 300:
                raise CalUpstreamError(
                    response.status_code, response.url, retrieved_at=response.retrieved_at
                )
            return response

        raise AssertionError("bounded retry loop exhausted unexpectedly")

    @staticmethod
    def _retry_after_seconds(response: CalResponse) -> int | None:
        value = response.retry_after
        if type(value) is not str or not value or len(value) > 64 or not value.isascii():
            return None
        if value.isdecimal():
            if len(value) > 5:
                return None
            seconds = int(value)
            return seconds if 1 <= seconds <= 86400 else None
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                return None
            seconds = math.ceil((when - response.retrieved_at).total_seconds())
            return seconds if 1 <= seconds <= 86400 else None
        except (TypeError, ValueError, OverflowError):
            return None

    def _set_rate_limit_cooldown(self, seconds: int, *, status_code: int, api: bool) -> None:
        until = self._clock() + seconds
        if status_code == 403:
            self._refused_until = max(self._refused_until, until)
        if status_code == 429 and api:
            self._api_stopped_until = max(self._api_stopped_until, until)
        if until > self._rate_limited_until:
            self._rate_limited_until = until
            self._rate_limit_status = status_code

    def _reject_during_cooldown(self) -> None:
        now = self._clock()
        remaining = self._rate_limited_until - now
        if remaining > 0:
            status = 403 if now < self._refused_until else self._rate_limit_status
            raise CalRateLimitCooldownError(math.ceil(remaining), status)

    @staticmethod
    def _check_window(starts: deque[float], limit: int, now: float) -> None:
        cutoff = now - _ROLLING_WINDOW_SECONDS
        while starts and starts[0] <= cutoff:
            starts.popleft()
        if len(starts) >= limit:
            remaining = starts[0] + _ROLLING_WINDOW_SECONDS - now
            raise CalLocalRequestBudgetError(max(1, math.ceil(remaining)))

    def _api_delay(self, now: float) -> float:
        starts = self._api_starts
        if not starts:
            return 0.0
        delay = starts[-1] + _ROLLING_WINDOW_SECONDS / _API_WINDOW_LIMIT - now
        if len(starts) >= _API_WINDOW_LIMIT:
            delay = max(delay, starts[-_API_WINDOW_LIMIT] + _ROLLING_WINDOW_SECONDS - now)
        return delay

    async def _wait_for_api_slot(self) -> None:
        # Starts are about 2 s apart, so a full window frees a slot within about 2 s:
        # wait for it. Like the heavy-page wait, this precedes the semaphore and the
        # per-attempt timeout, so it neither holds up other pages nor uses up the timeout.
        # Sleep slightly past the boundary; a sleep can still wake early, so check again.
        self._reject_during_cooldown()
        for _ in range(_API_MAX_WAITS):
            delay = self._api_delay(self._clock())
            if delay <= 0:
                return
            await self._sleep(delay + _TIMER_RESOLUTION_SECONDS + _HEAVY_PAGE_SPACING_STEP_SECONDS)
            self._reject_during_cooldown()

    def _reserve_api_attempt(self) -> None:
        # One client has one key. Count retries but never cache hits (D-041).
        self._reject_during_cooldown()
        now = self._clock()
        self._check_window(self._api_starts, _API_WINDOW_LIMIT, now)
        if self._before_transport_attempt is not None:
            self._before_transport_attempt()
        self._api_starts.append(now)

    async def _reserve_attempt(self) -> None:
        self._reject_during_cooldown()
        interval = self.config.min_request_interval_seconds
        limit = self.config.max_cal_attempts_per_60s
        if interval <= 0 and limit is None:
            if self._before_transport_attempt is not None:
                self._before_transport_attempt()
            return
        async with self._pace_lock:
            self._reject_during_cooldown()
            now = self._clock()
            # Evaluate before sleeping so exhausted callers fail fast locally.
            if limit is not None:
                self._check_window(self._recent_transport_starts, limit, now)
            delay = max(0.0, self._next_attempt_at - now) if interval > 0 else 0.0
            if delay > 0:
                await self._sleep(delay)
            self._reject_during_cooldown()
            now = self._clock()
            if limit is not None:
                self._check_window(self._recent_transport_starts, limit, now)
            if self._before_transport_attempt is not None:
                self._before_transport_attempt()
            # No await lies between admission and the actual transport call.
            if limit is not None:
                self._recent_transport_starts.append(now)
            if interval > 0:
                self._next_attempt_at = now + interval

    async def _request_once(self, request: CalRequest) -> CalResponse:
        if _is_api_path(request.path):
            if self._api_pending >= _API_MAX_PENDING:
                raise CalLocalRequestBudgetError(math.ceil(_ROLLING_WINDOW_SECONDS))
            self._api_pending += 1
            try:
                async with self._api_lock:
                    await self._wait_for_api_slot()
                    return await self._send(request, heavy=False)
            finally:
                self._api_pending -= 1
        if not _is_heavy_page_path(request.path):
            return await self._send(request, heavy=False)
        # Heavy pages go one at a time, so a queue of more than a minute's
        # worth fails locally instead of waiting. Joining that queue, this request
        # could not have reached CAL for about a minute; advise that wait.
        if self._heavy_page_pending >= _HEAVY_PAGE_MAX_PENDING:
            raise CalLocalRequestBudgetError(
                math.ceil(_HEAVY_PAGE_MAX_PENDING * _HEAVY_PAGE_SPACING_SECONDS)
            )
        self._heavy_page_pending += 1
        try:
            async with self._heavy_page_lock:
                await self._wait_for_heavy_page_spacing()
                return await self._send(request, heavy=True)
        finally:
            self._heavy_page_pending -= 1

    async def _wait_for_heavy_page_spacing(self) -> None:
        # This wait precedes the per-attempt total timeout, which bounds only the
        # ordinary pacing and the request itself. Sleep slightly past the boundary, so
        # the spacing is strictly longer than 10 s, padded by the timer resolution. If
        # an injected sleep still wakes before the boundary, sleep again, at most
        # _HEAVY_PAGE_MAX_RESLEEPS times. Stop at once if the clock did not move: an
        # injected clock that the sleep does not advance would otherwise loop.
        self._reject_during_cooldown()
        last = self._clock()
        for _ in range(1 + _HEAVY_PAGE_MAX_RESLEEPS):
            remaining = self._heavy_page_not_before - last
            if remaining < 0:
                return
            await self._sleep(
                remaining + _TIMER_RESOLUTION_SECONDS + _HEAVY_PAGE_SPACING_STEP_SECONDS
            )
            self._reject_during_cooldown()
            now = self._clock()
            if now <= last:
                return
            last = now

    async def _send(self, request: CalRequest, *, heavy: bool) -> CalResponse:
        async with self._semaphore:
            total = self.config.total_timeout_seconds
            search_timeouts = _search_timeouts(request.path)
            if search_timeouts is not None:
                total = max(total, search_timeouts[1])
            async with asyncio.timeout(total):
                if _is_api_path(request.path):
                    self._reserve_api_attempt()
                else:
                    await self._reserve_attempt()
                if not heavy:
                    return await self._transport(request, self.config)
                try:
                    response = await self._transport(request, self.config)
                except BaseException:
                    # Failed, timed out or cancelled: the request may still reach CAL.
                    self._record_heavy_page_return(
                        in_transit_margin=self.config.connect_timeout_seconds
                    )
                    raise
                self._record_heavy_page_return()
                return response

    def _record_heavy_page_return(self, *, in_transit_margin: float = 0.0) -> None:
        # A request that returned reached CAL no later than its return, so starting the
        # next one strictly more than 10 s later spaces them more than 10 s apart at CAL.
        # Seven such requests then span more than 60 s, which also keeps the agreed
        # ceiling of six getlex.php requests per minute (R-097), whatever other heavy
        # pages are sent in between.
        self._heavy_page_not_before = max(
            self._heavy_page_not_before,
            self._clock() + in_transit_margin + _HEAVY_PAGE_SPACING_SECONDS,
        )

    async def _backoff(self, attempt: int) -> None:
        delay = min(
            self.config.retry_backoff_seconds * (2**attempt),
            _MAX_RETRY_BACKOFF_SECONDS,
        )
        if delay > 0:
            await asyncio.sleep(delay)

    def _validate_content(self, response: CalResponse, path: str) -> None:
        media_type = (response.content_type or "").split(";", 1)[0].strip().lower()
        expected = _JSON_CONTENT_TYPES if _is_api_path(path) else _HTML_CONTENT_TYPES
        if media_type not in expected:
            raise CalContentError(
                f"CAL returned unexpected content type {response.content_type!r} for {response.url}"
            )

        prefix = response.body[:8192].decode("utf-8", errors="ignore").lower()
        if "<title>maintenance" in prefix or "<title>service unavailable" in prefix:
            raise CalContentError(f"CAL maintenance page returned for {response.url}")
