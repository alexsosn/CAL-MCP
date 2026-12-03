from __future__ import annotations

import asyncio
import bisect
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
_MAX_RATE_LIMIT_RETRY_SECONDS = 2
_RATE_LIMIT_COOLDOWN_SECONDS = 60
_ROLLING_WINDOW_SECONDS = 60.0
_DEFAULT_ROLLING_WINDOW_ATTEMPTS = 8
_GETLEX_ROLLING_WINDOW_ATTEMPTS = 6
_GETLEX_PATH = "getlex.php"
_MAX_ROLLING_WINDOW_ATTEMPTS = 25


class CalClientError(RuntimeError):
    """Base class for CAL HTTP adapter failures."""


class CalRequestValidationError(CalClientError):
    """Raised before transport when a request is outside the CAL boundary."""


class CalNetworkError(CalClientError):
    """Raised when a CAL transport operation cannot complete safely."""


class CalRateLimitCooldownError(CalClientError):
    """A prior CAL HTTP 429 suppresses this new request before transport."""

    def __init__(self, remaining_seconds: int) -> None:
        self.remaining_seconds = remaining_seconds
        super().__init__(
            f"CAL rate-limit cooldown active; retry after at least {remaining_seconds} seconds"
        )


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
    ) -> None:
        self.status_code = status_code
        self.url = url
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


@dataclass(frozen=True, slots=True)
class CalFetchResult(Generic[T]):
    value: T
    source_url: str
    retrieved_at: datetime
    cache_hit: bool
    cache_age_seconds: float | None = None


def _is_getlex_path(path: str) -> bool:
    """Whether a validated, normalized request path may reach a CAL getlex.php script.

    Conservative: any path segment named getlex.php (in any letter case) counts.
    """
    return _GETLEX_PATH in path.casefold().split("/")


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
    def __init__(self, config: CalClientConfig) -> None:
        timeout = httpx2.Timeout(
            config.read_timeout_seconds,
            connect=config.connect_timeout_seconds,
            read=config.read_timeout_seconds,
        )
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
        headers = {"Content-Type": "application/x-www-form-urlencoded"} if request.data else None
        chunk_size = min(_MAX_STREAM_CHUNK_BYTES, config.max_response_bytes + 1)

        async with self._client.stream(
            request.method.upper(),
            url,
            params=list(request.params),
            content=form_content,
            headers=headers,
        ) as response:
            if response.status_code >= 300:
                return CalResponse(
                    status_code=response.status_code,
                    url=str(response.url),
                    body=b"",
                    content_type=response.headers.get("content-type"),
                    retrieved_at=datetime.now(UTC),
                    retry_after=(
                        response.headers.get("retry-after") if response.status_code == 429 else None
                    ),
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
    ) -> None:
        # Live CAL traffic is paced by default. Injected/offline fake transports
        # retain their fast direct-client behavior unless pacing is requested.
        self.config = (
            config
            if config is not None
            else CalClientConfig(
                min_request_interval_seconds=3.0 if transport is None else 0.0,
                max_cal_attempts_per_60s=(
                    _DEFAULT_ROLLING_WINDOW_ATTEMPTS if transport is None else None
                ),
            )
        )
        self._before_transport_attempt = before_transport_attempt
        self._clock = clock
        self._sleep = sleep
        self._pace_lock = asyncio.Lock()
        self._next_attempt_at = 0.0
        self._rate_limited_until = 0.0
        self._recent_transport_starts: deque[float] = deque()
        # getlex.php requests are counted from when each transport call returned
        # (requests still in flight hold a slot); see _check_getlex_window.
        self._recent_getlex_returns: deque[float] = deque()
        self._getlex_in_flight = 0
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
        if transport is None:
            self._transport_owner = _Httpx2Transport(self.config)
            self._transport: Transport = self._transport_owner
        else:
            self._transport = transport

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
            self._validate_content(response)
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
        started_at = self._clock()
        rate_limit_retry_used = False
        prior_http_response = False
        rate_limit_retry_guard: tuple[float, CalUpstreamError] | None = None
        for attempt in range(self.config.max_retries + 1):
            try:
                response = await self._request_once(
                    request, rate_limit_retry_guard=rate_limit_retry_guard
                )
                prior_http_response = True
            except asyncio.CancelledError:
                if rate_limit_retry_used:
                    # A previous CAL 429 must stay protective even if the
                    # queued/retrying caller cancels before any 200 response.
                    self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)
                raise
            except _RETRYABLE_TRANSPORT_EXCEPTIONS as exc:
                if attempt >= self.config.max_retries:
                    self._protect_failed_429_retry(rate_limit_retry_used)
                    if isinstance(exc, (TimeoutError, httpx2.TimeoutException)):
                        raise CalNetworkError("CAL request timeout") from exc
                    raise CalNetworkError("CAL network request failed") from exc
                try:
                    await self._backoff(attempt)
                except asyncio.CancelledError:
                    if rate_limit_retry_used:
                        self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)
                    raise
                continue
            except (httpx2.HTTPError, OSError) as exc:
                self._protect_failed_429_retry(rate_limit_retry_used)
                raise CalNetworkError("CAL non-retryable transport request failed") from exc
            except CalUpstreamError as exc:
                # A 429 retry can be canceled by its deadline while queued.
                # That rejection is terminal and must also protect later calls.
                if exc.status_code == 429:
                    cooldown = max(_RATE_LIMIT_COOLDOWN_SECONDS, exc.retry_after_seconds or 0)
                    self._set_rate_limit_cooldown(cooldown)
                    exc.cooldown_seconds = cooldown
                else:
                    self._protect_failed_429_retry(rate_limit_retry_used)
                raise
            except CalLocalRequestBudgetError as exc:
                if rate_limit_retry_used and rate_limit_retry_guard is not None:
                    # A real CAL 429 was already observed in this operation.
                    # Never advise retrying before the 60-second circuit breaker.
                    self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)
                    original_429 = rate_limit_retry_guard[1]
                    original_429.cooldown_seconds = _RATE_LIMIT_COOLDOWN_SECONDS
                    raise original_429 from exc
                exc.upstream_reached = prior_http_response
                raise
            except CalClientError:
                # The transport can reject a response before returning one,
                # e.g. when a streamed CAL page exceeds the byte limit.
                self._protect_failed_429_retry(rate_limit_retry_used)
                raise

            if response.status_code == 429:
                hint = self._retry_after_seconds(response)
                if (
                    hint is not None
                    and hint <= _MAX_RATE_LIMIT_RETRY_SECONDS
                    and not rate_limit_retry_used
                    and attempt < self.config.max_retries
                    and self._clock() + hint < started_at + self.config.total_timeout_seconds
                ):
                    rate_limit_retry_used = True
                    rate_limit_retry_guard = (
                        started_at + self.config.total_timeout_seconds,
                        CalUpstreamError(429, response.url, retry_after_seconds=hint),
                    )
                    # Other operations must respect this CAL Retry-After too.
                    self._set_rate_limit_cooldown(hint)
                    try:
                        await self._sleep(hint)
                    except asyncio.CancelledError:
                        # No successful retry followed the observed 429.
                        self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)
                        raise
                    continue
                cooldown = max(_RATE_LIMIT_COOLDOWN_SECONDS, hint or 0)
                self._set_rate_limit_cooldown(cooldown)
                raise CalUpstreamError(
                    429,
                    response.url,
                    retry_after_seconds=hint,
                    cooldown_seconds=cooldown,
                )
            if response.status_code in _TRANSIENT_STATUS_CODES:
                if attempt < self.config.max_retries:
                    try:
                        await self._backoff(attempt)
                    except asyncio.CancelledError:
                        if rate_limit_retry_used:
                            self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)
                        raise
                    continue
                self._protect_failed_429_retry(rate_limit_retry_used)
                raise CalUpstreamError(response.status_code, response.url)
            if response.status_code >= 300:
                self._protect_failed_429_retry(rate_limit_retry_used)
                raise CalUpstreamError(response.status_code, response.url)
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

    def _set_rate_limit_cooldown(self, seconds: int) -> None:
        self._rate_limited_until = max(self._rate_limited_until, self._clock() + seconds)

    def _protect_failed_429_retry(self, retry_used: bool) -> None:
        # A later network/HTTP error must not erase the earlier CAL 429.
        if retry_used:
            self._set_rate_limit_cooldown(_RATE_LIMIT_COOLDOWN_SECONDS)

    def _reject_during_cooldown(self) -> None:
        remaining = self._rate_limited_until - self._clock()
        if remaining > 0:
            raise CalRateLimitCooldownError(math.ceil(remaining))

    @staticmethod
    def _check_window(starts: deque[float], limit: int, now: float) -> None:
        cutoff = now - _ROLLING_WINDOW_SECONDS
        while starts and starts[0] <= cutoff:
            starts.popleft()
        if len(starts) >= limit:
            remaining = starts[0] + _ROLLING_WINDOW_SECONDS - now
            raise CalLocalRequestBudgetError(max(1, math.ceil(remaining)))

    def _check_getlex_window(self, now: float) -> None:
        # CAL limits getlex.php to six requests per minute as they arrive. A request that
        # returns normally reached CAL no later than its return, so a slot is held while
        # the call is in flight and freed only strictly more than 60 s after it returned.
        # Then no closed 60 s interval at CAL can contain a seventh such request, whatever
        # the network delay. A failed or abandoned request may still be in transit, so its
        # slot is held for an extra connect timeout (see _record_getlex_return).
        returns = self._recent_getlex_returns
        cutoff = now - _ROLLING_WINDOW_SECONDS
        while returns and returns[0] < cutoff:
            returns.popleft()
        used = len(returns) + self._getlex_in_flight
        if used < _GETLEX_ROLLING_WINDOW_ATTEMPTS:
            return
        must_expire = used - _GETLEX_ROLLING_WINDOW_ATTEMPTS + 1
        if must_expire <= len(returns):
            remaining = returns[must_expire - 1] + _ROLLING_WINDOW_SECONDS - now
        else:
            # In-flight requests return within the total timeout (plus the in-transit margin).
            remaining = (
                self.config.total_timeout_seconds
                + self.config.connect_timeout_seconds
                + _ROLLING_WINDOW_SECONDS
            )
        raise CalLocalRequestBudgetError(math.floor(remaining) + 1)

    def _check_rolling_window(self, now: float, *, is_getlex: bool) -> None:
        limit = self.config.max_cal_attempts_per_60s
        if limit is not None:
            self._check_window(self._recent_transport_starts, limit, now)
        if is_getlex:
            self._check_getlex_window(now)

    def _record_transport_start(self, now: float, *, is_getlex: bool) -> None:
        if self.config.max_cal_attempts_per_60s is not None:
            self._recent_transport_starts.append(now)
        if is_getlex:
            self._getlex_in_flight += 1

    def _record_getlex_return(self, *, in_transit_margin: float = 0.0) -> None:
        self._getlex_in_flight -= 1
        bisect.insort(self._recent_getlex_returns, self._clock() + in_transit_margin)

    async def _reserve_attempt(
        self,
        *,
        is_getlex: bool,
        rate_limit_retry_guard: tuple[float, CalUpstreamError] | None = None,
    ) -> None:
        self._reject_during_cooldown()
        interval = self.config.min_request_interval_seconds
        if interval <= 0 and self.config.max_cal_attempts_per_60s is None and not is_getlex:
            if rate_limit_retry_guard is not None:
                deadline, original_429 = rate_limit_retry_guard
                if self._clock() >= deadline:
                    raise original_429
            if self._before_transport_attempt is not None:
                self._before_transport_attempt()
            return
        async with self._pace_lock:
            self._reject_during_cooldown()
            now = self._clock()
            # Evaluate before sleeping so exhausted callers fail fast locally.
            self._check_rolling_window(now, is_getlex=is_getlex)
            delay = max(0.0, self._next_attempt_at - now) if interval > 0 else 0.0
            if rate_limit_retry_guard is not None:
                deadline, original_429 = rate_limit_retry_guard
                if now + delay >= deadline:
                    # A short Retry-After hint does not justify dispatching
                    # a retry after other callers have filled the pacing queue.
                    raise original_429
            if delay > 0:
                await self._sleep(delay)
            self._reject_during_cooldown()
            now = self._clock()
            if rate_limit_retry_guard is not None and now >= deadline:
                raise original_429
            self._check_rolling_window(now, is_getlex=is_getlex)
            if self._before_transport_attempt is not None:
                self._before_transport_attempt()
            # No await lies between admission and the actual transport call.
            self._record_transport_start(now, is_getlex=is_getlex)
            if interval > 0:
                self._next_attempt_at = now + interval

    async def _request_once(
        self,
        request: CalRequest,
        *,
        rate_limit_retry_guard: tuple[float, CalUpstreamError] | None = None,
    ) -> CalResponse:
        is_getlex = _is_getlex_path(request.path)
        async with self._semaphore:
            async with asyncio.timeout(self.config.total_timeout_seconds):
                await self._reserve_attempt(
                    is_getlex=is_getlex,
                    rate_limit_retry_guard=rate_limit_retry_guard,
                )
                if not is_getlex:
                    return await self._transport(request, self.config)
                # _reserve_attempt counted this getlex request as in flight.
                try:
                    response = await self._transport(request, self.config)
                except BaseException:
                    # Failed, timed out or cancelled: the request may still reach CAL.
                    self._record_getlex_return(
                        in_transit_margin=self.config.connect_timeout_seconds
                    )
                    raise
                self._record_getlex_return()
                return response

    async def _backoff(self, attempt: int) -> None:
        delay = min(
            self.config.retry_backoff_seconds * (2**attempt),
            _MAX_RETRY_BACKOFF_SECONDS,
        )
        if delay > 0:
            await asyncio.sleep(delay)

    def _validate_content(self, response: CalResponse) -> None:
        media_type = (response.content_type or "").split(";", 1)[0].strip().lower()
        if media_type not in _HTML_CONTENT_TYPES:
            raise CalContentError(
                f"CAL returned unexpected content type {response.content_type!r} for {response.url}"
            )

        prefix = response.body[:8192].decode("utf-8", errors="ignore").lower()
        if "<title>maintenance" in prefix or "<title>service unavailable" in prefix:
            raise CalContentError(f"CAL maintenance page returned for {response.url}")
