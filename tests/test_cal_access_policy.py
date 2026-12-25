"""CAL's published Automated Access Policy (12/02/2026), tested offline (#394).

R-103 records the policy. Word-analysis (parsing-tag) pages must be spaced no closer
than 10 s; clients send one request at a time and stop on HTTP 403 or 429. KWIC and
concordance pages share the word-analysis spacing (#396, D-030). No test here makes a
network request: transports are fakes and time is a fake monotonic clock.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import httpx2
import pytest

from cal_mcp.client import (
    CalClientConfig,
    CalHttpClient,
    CalLocalRequestBudgetError,
    CalNetworkError,
    CalRateLimitCooldownError,
    CalRequest,
    CalResponse,
    CalUpstreamError,
)
from cal_mcp.errors import CalParseError, PublicErrorKind, classify_public_tool_error
from cal_mcp.pre_release_smoke import terminal_backpressure


class Clock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


def request(n: int, path: str = "getlex.php") -> CalRequest:
    return CalRequest("GET", path, (("word", str(n)),))


def response(
    status: int = 200,
    *,
    retry_after: str | None = None,
    url: str = "https://cal.huc.edu/getlex.php?coord=620430101&word=0",
) -> CalResponse:
    return CalResponse(
        status_code=status,
        url=url,
        body=b"<html>fixture</html>",
        content_type="text/html",
        retrieved_at=datetime(2026, 12, 4, tzinfo=UTC),
        retry_after=retry_after,
    )


def body(r: CalResponse) -> bytes:
    return r.body


class Recorder:
    """A fake transport that records when each request started and returned."""

    def __init__(self, clock: Clock, *, duration: float = 0.0) -> None:
        self.clock = clock
        self.duration = duration
        self.starts: list[float] = []
        self.returns: list[float] = []
        self.paths: list[str] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self.statuses: list[int] = []

    async def __call__(self, req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.starts.append(self.clock())
        self.paths.append(req.path)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(0)
            self.clock.now += self.duration
            status = self.statuses.pop(0) if self.statuses else 200
            return response(status)
        finally:
            self.in_flight -= 1
            self.returns.append(self.clock())


# --- Word-analysis (parsing-tag) spacing ------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("getlex.php", "getlex.php"),
        ("getlex.php", "bablex.php"),
        ("bablex.php", "getlex.php"),
        ("/GetLex.php", "cgi-bin/BABLEX.PHP"),
    ],
)
async def test_word_analysis_starts_strictly_more_than_ten_seconds_after_previous_return(
    first: str, second: str
) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=2.0)
    # An explicit programmatic config with no pacing and no rolling cap still spaces them.
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0, first), parser=body, cache_namespace="spacing")
    await client.fetch(request(1, second), parser=body, cache_namespace="spacing")
    assert transport.starts[0] == 100.0
    assert transport.returns[0] == 102.0
    gap = transport.starts[1] - transport.returns[0]
    assert 10.0 < gap <= 10.01 + time.get_clock_info("monotonic").resolution


@pytest.mark.anyio
async def test_cache_hits_and_other_endpoints_do_not_wait_for_word_analysis_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock)
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="mixed")
    cached = await client.fetch(request(0), parser=body, cache_namespace="mixed")
    assert cached.cache_hit
    await client.fetch(request(1, "cal_entry_web.php"), parser=body, cache_namespace="mixed")
    await client.fetch(request(2, "showtargum.php"), parser=body, cache_namespace="mixed")
    assert clock.sleeps == []
    assert transport.starts == [100.0, 100.0, 100.0]


@pytest.mark.anyio
async def test_concurrent_word_analyses_are_sent_one_at_a_time_with_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.5)
    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=8, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await asyncio.gather(
        *(client.fetch(request(n), parser=body, cache_namespace="burst") for n in range(5))
    )
    assert transport.max_in_flight == 1
    assert len(transport.starts) == 5
    for previous_return, next_start in zip(transport.returns, transport.starts[1:], strict=False):
        assert next_start > previous_return + 10.0


@pytest.mark.anyio
async def test_other_endpoints_are_not_blocked_while_word_analyses_wait() -> None:
    clock = Clock()
    release = asyncio.Event()
    starts: list[str] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        starts.append(req.path)
        return response()

    async def slow_sleep(seconds: float) -> None:
        await release.wait()
        clock.now += seconds

    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=2, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=slow_sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="other")
    waiting = asyncio.ensure_future(client.fetch(request(1), parser=body, cache_namespace="other"))
    await asyncio.sleep(0)
    await client.fetch(request(2, "searchdicts.php"), parser=body, cache_namespace="other")
    assert starts == ["getlex.php", "searchdicts.php"]
    release.set()
    await waiting
    assert starts == ["getlex.php", "searchdicts.php", "getlex.php"]


@pytest.mark.anyio
async def test_a_seventh_pending_word_analysis_fails_fast_without_cal_traffic() -> None:
    clock = Clock()
    transport = Recorder(clock)
    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=8, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    results = await asyncio.gather(
        *(client.fetch(request(n), parser=body, cache_namespace="queue") for n in range(7)),
        return_exceptions=True,
    )
    rejected = [r for r in results if isinstance(r, BaseException)]
    assert len(rejected) == 1
    assert isinstance(rejected[0], CalLocalRequestBudgetError)
    assert rejected[0].upstream_reached is False
    assert rejected[0].remaining_seconds >= 10
    assert len(transport.starts) == 6


@pytest.mark.anyio
@pytest.mark.parametrize("duration", [0.0, 0.4, 3.0])
async def test_no_closed_sixty_second_interval_holds_seven_word_analyses(
    duration: float,
) -> None:
    """The R-097 ceiling (six getlex.php per minute) follows from the strict spacing."""
    clock = Clock()
    transport = Recorder(clock, duration=duration)
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    for n in range(13):
        path = "bablex.php" if n % 3 == 0 else "getlex.php"
        await client.fetch(request(n, path), parser=body, cache_namespace="ceiling")
    # A request reaches CAL between its start and its return.
    for k in range(len(transport.starts) - 6):
        assert transport.starts[k + 6] > transport.returns[k] + 60.0


@pytest.mark.anyio
@pytest.mark.parametrize("duration", [0.0, 2.5])
async def test_concurrent_bursts_never_put_seven_word_analyses_in_sixty_seconds(
    duration: float,
) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=duration)
    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=8, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    rejected: list[BaseException] = []
    n = 0
    for size in (6, 7, 6):
        burst = []
        for _ in range(size):
            path = "bablex.php" if n % 4 == 0 else "getlex.php"
            burst.append(client.fetch(request(n, path), parser=body, cache_namespace="bursts"))
            n += 1
        results = await asyncio.gather(*burst, return_exceptions=True)
        rejected += [r for r in results if isinstance(r, BaseException)]
    assert len(rejected) == 1
    assert isinstance(rejected[0], CalLocalRequestBudgetError)
    assert transport.max_in_flight == 1
    assert len(transport.starts) == 18
    # A request reaches CAL between its start and its return, so seven of them fit in a
    # closed 60 s interval only if the seventh starts within 60 s of the first's return.
    for k in range(len(transport.starts) - 6):
        assert transport.starts[k + 6] > transport.returns[k] + 60.0


@pytest.mark.anyio
@pytest.mark.parametrize(
    "path",
    [
        "GetLex.php",
        "/GETLEX.PHP",
        "getlex.php/extra",
        "cgi-bin/getlex.php",
        "BabLex.php/extra",
        "cgi-bin/bablex.php/x",
    ],
)
async def test_word_analysis_path_aliases_share_the_spacing(path: str) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=0.5)
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="alias")
    await client.fetch(request(1, path), parser=body, cache_namespace="alias")
    await client.fetch(request(2), parser=body, cache_namespace="alias")
    # The client sends the path without its one optional leading slash.
    assert transport.paths == ["getlex.php", path.removeprefix("/"), "getlex.php"]
    for previous_return, next_start in zip(transport.returns, transport.starts[1:], strict=False):
        assert next_start > previous_return + 10.0


@pytest.mark.anyio
async def test_failed_word_analysis_extends_spacing_by_the_connect_timeout() -> None:
    clock = Clock()
    starts: list[float] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        starts.append(clock())
        if req.params == (("word", "0"),):
            raise httpx2.ConnectError("synthetic")
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0, connect_timeout_seconds=4.0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    with pytest.raises(CalNetworkError):
        await client.fetch(request(0), parser=body, cache_namespace="failed")
    await client.fetch(request(1), parser=body, cache_namespace="failed")
    # A failed request may still be in transit, so the margin is added.
    assert 14.0 < starts[1] - starts[0] <= 14.01


@pytest.mark.anyio
async def test_cancelled_word_analysis_extends_spacing_by_the_connect_timeout() -> None:
    clock = Clock()
    block = asyncio.Event()
    starts: list[float] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        starts.append(clock())
        if req.params == (("word", "0"),):
            await block.wait()
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    stuck = asyncio.ensure_future(client.fetch(request(0), parser=body, cache_namespace="cancel"))
    while not starts:
        await asyncio.sleep(0)
    clock.now += 1.0
    stuck.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stuck
    await client.fetch(request(1), parser=body, cache_namespace="cancel")
    assert 16.0 < starts[1] - 100.0 <= 16.01  # 1 s in flight + 5 s margin + 10 s


@pytest.mark.anyio
async def test_retry_after_a_transient_error_also_waits_for_word_analysis_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    transport.statuses = [503, 200]
    client = CalHttpClient(
        config=CalClientConfig(max_retries=1, retry_backoff_seconds=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="retry")
    assert len(transport.starts) == 2
    assert transport.starts[1] > transport.returns[0] + 10.0


@pytest.mark.anyio
async def test_word_analysis_spacing_wait_does_not_use_up_the_attempt_timeout() -> None:
    clock = Clock()
    transport = Recorder(clock)

    async def real_sleep(seconds: float) -> None:
        clock.now += seconds
        if seconds >= 1.0:
            # Longer than the whole per-attempt timeout below, in real time.
            await asyncio.sleep(0.2)

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0, total_timeout_seconds=0.1),
        transport=transport,
        clock=clock,
        sleep=real_sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="timeout")
    await client.fetch(request(1), parser=body, cache_namespace="timeout")
    assert len(transport.starts) == 2


@pytest.mark.anyio
async def test_cooldown_started_while_waiting_stops_the_waiting_word_analysis() -> None:
    clock = Clock()
    transport = Recorder(clock)
    transport.statuses = [200, 429]
    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=2, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="cooldown")
    waiting = asyncio.ensure_future(
        client.fetch(request(1), parser=body, cache_namespace="cooldown")
    )
    with pytest.raises(CalUpstreamError):
        await client.fetch(request(2, "searchdicts.php"), parser=body, cache_namespace="cooldown")
    with pytest.raises(CalRateLimitCooldownError):
        await waiting
    assert transport.paths == ["getlex.php", "searchdicts.php"]


@pytest.mark.anyio
async def test_a_denied_transport_hook_sends_nothing_and_starts_no_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock)
    hooks = 0

    def before_attempt() -> None:
        nonlocal hooks
        hooks += 1
        if hooks == 1:
            raise RuntimeError("denied by smoke hook")

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
        before_transport_attempt=before_attempt,
    )
    with pytest.raises(RuntimeError, match="denied by smoke hook"):
        await client.fetch(request(0), parser=body, cache_namespace="hook")
    await client.fetch(request(1), parser=body, cache_namespace="hook")
    assert transport.starts == [100.0]
    assert clock.sleeps == []


@pytest.mark.anyio
async def test_word_analyses_also_count_against_the_ordinary_rolling_cap() -> None:
    clock = Clock()
    transport = Recorder(clock)
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0, max_cal_attempts_per_60s=2),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0, "searchdicts.php"), parser=body, cache_namespace="cap")
    await client.fetch(request(1), parser=body, cache_namespace="cap")
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(request(2), parser=body, cache_namespace="cap")
    assert transport.paths == ["searchdicts.php", "getlex.php"]


@pytest.mark.anyio
async def test_an_injected_clock_that_sleep_does_not_advance_cannot_hang_word_analysis() -> None:
    clock = Clock()
    transport = Recorder(clock)
    slept: list[float] = []

    async def unrelated_sleep(seconds: float) -> None:
        slept.append(seconds)  # does not advance the injected clock

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=unrelated_sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="frozen")
    await asyncio.wait_for(
        client.fetch(request(1), parser=body, cache_namespace="frozen"), timeout=5
    )
    assert slept == pytest.approx([10.001 + time.get_clock_info("monotonic").resolution])
    assert len(transport.starts) == 2


@pytest.mark.anyio
async def test_an_early_asyncio_timer_cannot_shorten_word_analysis_spacing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """asyncio may fire a timer up to the clock resolution early (15.625 ms on Windows)."""
    resolution = 0.015625
    monkeypatch.setattr("cal_mcp.client._TIMER_RESOLUTION_SECONDS", resolution)
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    slept: list[float] = []

    async def earliest_asyncio_wake(seconds: float) -> None:
        slept.append(seconds)
        clock.now += seconds - resolution
        await asyncio.sleep(0)

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=earliest_asyncio_wake,
    )
    await client.fetch(request(0), parser=body, cache_namespace="early")
    await client.fetch(request(1), parser=body, cache_namespace="early")
    assert transport.starts[1] > transport.returns[0] + 10.0
    assert len(slept) == 1


@pytest.mark.anyio
async def test_an_injected_sleep_that_wakes_early_is_followed_by_another_sleep() -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    slept: list[float] = []

    async def early_once(seconds: float) -> None:
        slept.append(seconds)
        clock.now += seconds - 0.05 if len(slept) == 1 else seconds
        await asyncio.sleep(0)

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=early_once,
    )
    await client.fetch(request(0), parser=body, cache_namespace="early-once")
    await client.fetch(request(1), parser=body, cache_namespace="early-once")
    assert transport.starts[1] > transport.returns[0] + 10.0
    assert len(slept) == 2


@pytest.mark.anyio
async def test_a_creeping_injected_clock_cannot_make_the_spacing_wait_spin() -> None:
    reads = 0

    def creeping_clock() -> float:
        nonlocal reads
        reads += 1
        return 100.0 + reads * 1e-6

    slept: list[float] = []

    async def yielding_sleep(seconds: float) -> None:
        slept.append(seconds)
        assert len(slept) < 100, "the spacing wait is spinning"
        await asyncio.sleep(0)

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del req, config
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=creeping_clock,
        sleep=yielding_sleep,
    )
    await client.fetch(request(0), parser=body, cache_namespace="creep")
    await asyncio.wait_for(
        client.fetch(request(1), parser=body, cache_namespace="creep"), timeout=5
    )
    assert len(slept) == 3


@pytest.mark.anyio
async def test_a_sleep_that_never_yields_cannot_block_the_event_loop() -> None:
    slept: list[float] = []

    async def no_op_sleep(seconds: float) -> None:
        slept.append(seconds)
        assert len(slept) < 100, "the spacing wait is spinning"

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del req, config
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=time.monotonic,
        sleep=no_op_sleep,
    )
    began = time.monotonic()
    await client.fetch(request(0), parser=body, cache_namespace="no-op")
    await client.fetch(request(1), parser=body, cache_namespace="no-op")
    assert len(slept) == 3
    assert time.monotonic() - began < 2.0


# --- Stop on 403 or 429 -----------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["getlex.php", "cal_entry_web.php"])
async def test_403_is_never_retried_and_pauses_new_cal_requests(path: str) -> None:
    clock = Clock()
    transport = Recorder(clock)
    transport.statuses = [403]
    client = CalHttpClient(
        config=CalClientConfig(max_retries=3, retry_backoff_seconds=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    with pytest.raises(CalUpstreamError) as refused:
        await client.fetch(request(0, path), parser=body, cache_namespace="403")
    assert refused.value.status_code == 403
    assert refused.value.cooldown_seconds == 60
    assert len(transport.starts) == 1

    clock.now = 159.999
    with pytest.raises(CalRateLimitCooldownError) as paused:
        await client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="403")
    assert paused.value.status_code == 403
    assert paused.value.remaining_seconds == 1
    assert len(transport.starts) == 1

    clock.now = 160.0
    await client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="403")
    assert len(transport.starts) == 2


@pytest.mark.anyio
async def test_cached_results_stay_available_during_a_403_pause() -> None:
    clock = Clock()
    transport = Recorder(clock)
    transport.statuses = [200, 403]
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    await client.fetch(request(0, "searchdicts.php"), parser=body, cache_namespace="cached")
    with pytest.raises(CalUpstreamError):
        await client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="cached")
    cached = await client.fetch(
        request(0, "searchdicts.php"), parser=body, cache_namespace="cached"
    )
    assert cached.cache_hit
    assert len(transport.starts) == 2


@pytest.mark.anyio
@pytest.mark.parametrize("hint", ["1", "2"])
async def test_429_with_a_short_retry_after_is_not_retried(hint: str) -> None:
    clock = Clock()
    attempts = 0

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        nonlocal attempts
        del req, config
        attempts += 1
        return response(429, retry_after=hint) if attempts == 1 else response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=3, retry_backoff_seconds=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    with pytest.raises(CalUpstreamError) as stopped:
        await client.fetch(request(0, "searchdicts.php"), parser=body, cache_namespace="429")
    assert stopped.value.status_code == 429
    assert stopped.value.retry_after_seconds == int(hint)
    assert stopped.value.cooldown_seconds == 60
    assert attempts == 1
    assert clock.sleeps == []
    with pytest.raises(CalRateLimitCooldownError) as paused:
        await client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="429")
    assert paused.value.status_code == 429
    assert attempts == 1


def test_a_403_pause_is_reported_with_its_own_status_and_is_not_retryable() -> None:
    public = classify_public_tool_error("cal_gloss_search", CalRateLimitCooldownError(42, 403))
    assert public is not None
    assert public.kind is PublicErrorKind.UPSTREAM_HTTP
    assert public.status_code == 403
    assert public.upstream_reached is False
    # CAL asks clients to stop after a 403: no retry-after advice.
    assert public.retryable is False
    assert public.source_url is None
    assert "HTTP 403" in public.message
    assert "paused all new CAL requests" in public.message
    assert "do not retry automatically" in public.message
    assert "retry after" not in public.message

    rate_limited = classify_public_tool_error("cal_gloss_search", CalRateLimitCooldownError(42))
    assert rate_limited is not None
    assert rate_limited.status_code == 429
    assert rate_limited.retryable is True
    assert "retry after at least 42 seconds" in rate_limited.message


@pytest.mark.parametrize(
    ("url", "word_analysis"),
    [
        ("https://cal.huc.edu/getlex.php?coord=620430101&word=0", True),
        ("https://cal.huc.edu/bablex.php?coord=7102201073127&word=5", True),
        ("https://cal.huc.edu/searchdicts.php?word=" + "x" * 600, False),
    ],
)
def test_a_403_reports_the_pause_on_every_page_before_the_source_url(
    url: str, word_analysis: bool
) -> None:
    public = classify_public_tool_error(
        "cal_token_analysis", CalUpstreamError(403, url, cooldown_seconds=60)
    )
    assert public is not None
    assert public.status_code == 403
    assert public.upstream_reached is True
    assert public.retryable is False
    assert len(public.message) <= 500
    assert "paused all new CAL requests for at least 60 seconds" in public.message
    assert "does not retry automatically" in public.message
    assert ("word-analysis page" in public.message) is word_analysis


@pytest.mark.anyio
async def test_a_suppressed_call_after_a_real_403_is_not_retryable() -> None:
    clock = Clock()
    transport = Recorder(clock)
    transport.statuses = [403]
    client = CalHttpClient(
        config=CalClientConfig(max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    with pytest.raises(CalUpstreamError):
        await client.fetch(request(0, "searchdicts.php"), parser=body, cache_namespace="stop")
    with pytest.raises(CalRateLimitCooldownError) as paused:
        await client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="stop")
    public = classify_public_tool_error("cal_gloss_search", paused.value)
    assert public is not None
    assert public.status_code == 403
    assert public.retryable is False


@pytest.mark.anyio
async def test_a_later_429_does_not_turn_a_403_pause_retryable() -> None:
    clock = Clock()
    release_429 = asyncio.Event()
    sent: list[str] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        sent.append(req.path)
        if req.path == "searchdicts.php":
            await release_429.wait()
            return response(429, url="https://cal.huc.edu/searchdicts.php?word=1")
        return response(403, url="https://cal.huc.edu/cal_entry_web.php?word=0")

    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=2, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    in_flight = asyncio.ensure_future(
        client.fetch(request(1, "searchdicts.php"), parser=body, cache_namespace="mix")
    )
    await asyncio.sleep(0)
    with pytest.raises(CalUpstreamError) as refused:
        await client.fetch(request(0, "cal_entry_web.php"), parser=body, cache_namespace="mix")
    assert refused.value.status_code == 403
    # The 429 that was already in flight returns later and extends the pause.
    clock.now += 5.0
    release_429.set()
    with pytest.raises(CalUpstreamError) as limited:
        await in_flight
    assert limited.value.status_code == 429
    # Until the 403 pause ends, suppressed calls still report the stop.
    with pytest.raises(CalRateLimitCooldownError) as during_403:
        await client.fetch(request(2, "searchdicts.php"), parser=body, cache_namespace="mix")
    public = classify_public_tool_error("cal_gloss_search", during_403.value)
    assert public is not None
    assert public.status_code == 403
    assert public.retryable is False
    # After the 403 pause ends, the rest of the 429 pause is a 429 again.
    clock.now = 100.0 + 61.0
    with pytest.raises(CalRateLimitCooldownError) as after_403:
        await client.fetch(request(3, "searchdicts.php"), parser=body, cache_namespace="mix")
    public = classify_public_tool_error("cal_gloss_search", after_403.value)
    assert public is not None
    assert public.status_code == 429
    assert public.retryable is True
    assert sent == ["searchdicts.php", "cal_entry_web.php"]


def test_release_smoke_batches_treat_403_as_terminal_backpressure() -> None:
    for reached in (True, False):
        assert terminal_backpressure(
            SimpleNamespace(  # type: ignore[arg-type]
                is_error=True,
                structured_content={
                    "error": {
                        "kind": "upstream_http",
                        "status_code": 403,
                        "upstream_reached": reached,
                    }
                },
            )
        )


# --- One request at a time --------------------------------------------------------------


@pytest.mark.anyio
async def test_live_default_client_sends_one_request_at_a_time() -> None:
    import cal_mcp.server as server

    live = CalHttpClient()
    try:
        assert live.config.max_concurrency == 1
        assert live.config.min_request_interval_seconds == 3.0
    finally:
        await live.aclose()

    async with server.app_lifespan(server.mcp) as context:
        assert context.client.config.max_concurrency == 1

    async def fake(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del req, config
        return response()

    # Offline fakes keep the programmatic default.
    assert CalHttpClient(transport=fake).config.max_concurrency == 2


@pytest.mark.anyio
async def test_live_like_config_combines_pacing_rolling_cap_and_word_analysis_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock, duration=0.5)
    # The settings the live default client uses (CalHttpClient() with the real transport).
    client = CalHttpClient(
        config=CalClientConfig(
            max_concurrency=1,
            min_request_interval_seconds=3.0,
            max_cal_attempts_per_60s=8,
            max_retries=0,
        ),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    paths = ["getlex.php", "searchdicts.php"] * 4
    await asyncio.gather(
        *(
            client.fetch(request(n, path), parser=body, cache_namespace="live-like")
            for n, path in enumerate(paths)
        )
    )
    assert transport.max_in_flight == 1
    assert sorted(transport.paths) == sorted(paths)
    starts = transport.starts
    assert starts == sorted(starts)
    for previous, following in zip(starts, starts[1:], strict=False):
        assert following - previous >= 3.0
    word_analyses = [
        (start, end)
        for start, end, path in zip(starts, transport.returns, transport.paths, strict=True)
        if path == "getlex.php"
    ]
    for (_, previous_return), (next_start, _) in zip(
        word_analyses, word_analyses[1:], strict=False
    ):
        assert next_start > previous_return + 10.0
    # Eight starts in this run, all admitted by the rolling cap of eight per 60 s.
    assert len(starts) == 8
    # A ninth CAL request inside the same minute fails locally instead of waiting.
    assert starts[-1] - starts[0] < 60.0
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(request(99, "searchdicts.php"), parser=body, cache_namespace="x")
    assert len(transport.starts) == 8


# --- KWIC and concordance pages (#396) --------------------------------------------------
# D-030: CAL's KWIC and concordance pages join the word-analysis pages in one queue. Each
# starts strictly more than 10 s after the previous such page returned.

KWIC_AND_CONCORDANCE_PATHS = [
    "dKWIC.php",
    "showdialectKWIC.php",
    "show1dialectKWIC.php",
    "showKWIC.php",
    "get_a_kwicchapter.php",
    "newconcord.php",
    "showtargumKWIC.php",
    "getOMT.php",
    "getNMT.php",
]

# Pages that stay on the ordinary policy (one at a time, >= 3 s, <= 8 per 60 s live).
ORDINARY_PATHS = [
    "cal_entry_web.php",
    "browseSKEYheaders.php",
    "get_a_chapter.php",
    "showtargum.php",
    "getOmtlemma.php",
    "getNmtlemma.php",
    "searchcits.php",
    "newsearchmngs.php",
    "newsearchtxts.php",
    "searchdicts.php",
]


def spacing_client(transport: Recorder, clock: Clock) -> CalHttpClient:
    # An explicit programmatic config with no pacing and no rolling cap still spaces them.
    return CalHttpClient(
        config=CalClientConfig(max_concurrency=8, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )


@pytest.mark.anyio
@pytest.mark.parametrize("path", KWIC_AND_CONCORDANCE_PATHS)
async def test_kwic_and_concordance_pages_start_more_than_ten_seconds_after_previous_return(
    path: str,
) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=2.0)
    client = spacing_client(transport, clock)
    await client.fetch(request(0, path), parser=body, cache_namespace="heavy")
    await client.fetch(request(1, path), parser=body, cache_namespace="heavy")
    gap = transport.starts[1] - transport.returns[0]
    assert 10.0 < gap <= 10.01 + time.get_clock_info("monotonic").resolution


@pytest.mark.anyio
@pytest.mark.parametrize("path", KWIC_AND_CONCORDANCE_PATHS)
@pytest.mark.parametrize("word_analysis_first", [True, False])
async def test_kwic_and_word_analysis_pages_share_one_spacing(
    path: str, word_analysis_first: bool
) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    client = spacing_client(transport, clock)
    order = ["getlex.php", path] if word_analysis_first else [path, "getlex.php"]
    for n, step in enumerate(order):
        await client.fetch(request(n, step), parser=body, cache_namespace="shared")
    assert transport.paths == order
    assert transport.starts[1] > transport.returns[0] + 10.0


@pytest.mark.anyio
@pytest.mark.parametrize("path", ORDINARY_PATHS)
async def test_ordinary_pages_do_not_wait_after_a_kwic_page(path: str) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    client = spacing_client(transport, clock)
    await client.fetch(request(0, "show1dialectKWIC.php"), parser=body, cache_namespace="o")
    await client.fetch(request(1, path), parser=body, cache_namespace="o")
    assert clock.sleeps == []
    assert transport.starts[1] == transport.returns[0]


@pytest.mark.anyio
async def test_concurrent_kwic_pages_are_sent_one_at_a_time_with_spacing() -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.5)
    client = spacing_client(transport, clock)
    paths = ["showtargumKWIC.php", "getlex.php", "newconcord.php", "dKWIC.php", "getOMT.php"]
    await asyncio.gather(
        *(
            client.fetch(request(n, path), parser=body, cache_namespace="burst")
            for n, path in enumerate(paths)
        )
    )
    assert transport.max_in_flight == 1
    assert sorted(transport.paths) == sorted(paths)
    for previous_return, next_start in zip(transport.returns, transport.starts[1:], strict=False):
        assert next_start > previous_return + 10.0


@pytest.mark.anyio
async def test_a_seventh_pending_kwic_or_word_analysis_page_fails_fast() -> None:
    clock = Clock()
    transport = Recorder(clock)
    client = spacing_client(transport, clock)
    paths = ["getlex.php", "show1dialectKWIC.php", "get_a_kwicchapter.php"] * 2 + ["dKWIC.php"]
    results = await asyncio.gather(
        *(
            client.fetch(request(n, path), parser=body, cache_namespace="queue")
            for n, path in enumerate(paths)
        ),
        return_exceptions=True,
    )
    rejected = [r for r in results if isinstance(r, BaseException)]
    assert len(rejected) == 1
    assert isinstance(rejected[0], CalLocalRequestBudgetError)
    assert rejected[0].upstream_reached is False
    assert len(transport.starts) == 6


def _kwic_and_concordance_tool_calls() -> list[tuple[str, str, Callable[[CalHttpClient], Any]]]:
    from cal_mcp.concordance import ConcordanceService
    from cal_mcp.targum import TargumService
    from cal_mcp.targum_concordance_examples import TargumConcordanceExamplesService
    from cal_mcp.targum_examples import TargumReflexExamplesService

    return [
        (
            "cal_text_concordance",
            "newconcord.php",
            lambda c: ConcordanceService(c).text_concordance("13250"),
        ),
        (
            "cal_kwic_texts",
            "showdialectKWIC.php",
            lambda c: ConcordanceService(c).kwic_texts("mlk N", ["12250"]),
        ),
        ("cal_kwic_dialects", "dKWIC.php", lambda c: ConcordanceService(c).kwic_dialects("mlk N")),
        (
            "cal_kwic_dialect",
            "show1dialectKWIC.php",
            lambda c: ConcordanceService(c).kwic_dialect("mlk N", "1"),
        ),
        (
            "cal_kwic_full_context",
            "get_a_kwicchapter.php",
            lambda c: ConcordanceService(c).kwic_full_context(
                "11200", "11200206", "T", subtext_id="2"
            ),
        ),
        (
            "cal_targum_concordance",
            "showtargumKWIC.php",
            lambda c: TargumService(c).concordance("q+l V"),
        ),
        (
            "cal_targum_concordance_examples",
            "show1dialectKWIC.php",
            lambda c: TargumConcordanceExamplesService(c).examples("q+l V", ["81004"]),
        ),
        (
            "cal_targum_reflex_examples (onqelos)",
            "getOMT.php",
            lambda c: TargumReflexExamplesService(c).examples("onqelos", "1751", "tyq#2 N"),
        ),
        (
            "cal_targum_reflex_examples (neofiti)",
            "getNMT.php",
            lambda c: TargumReflexExamplesService(c).examples("neofiti", "1751", "tyq#2 N"),
        ),
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "tool_call", _kwic_and_concordance_tool_calls(), ids=lambda tool_call: tool_call[0]
)
async def test_each_kwic_and_concordance_tool_waits_more_than_ten_seconds_after_the_last(
    tool_call: tuple[str, str, Callable[[CalHttpClient], Any]],
) -> None:
    """The real request each tool builds is spaced; the fixture page itself does not parse."""
    _, page, call = tool_call
    clock = Clock()
    transport = Recorder(clock, duration=2.0)
    client = spacing_client(transport, clock)
    for _ in range(2):
        # The fake page is not a real CAL page, so parsing fails after the request returned.
        with pytest.raises(CalParseError):
            await call(client)
    assert transport.paths == [page, page]
    assert transport.starts[1] > transport.returns[0] + 10.0


@pytest.mark.anyio
@pytest.mark.parametrize("path", KWIC_AND_CONCORDANCE_PATHS)
async def test_cached_kwic_and_concordance_results_do_not_wait(path: str) -> None:
    clock = Clock()
    transport = Recorder(clock, duration=1.0)
    client = spacing_client(transport, clock)
    await client.fetch(request(0, path), parser=body, cache_namespace="cached")
    cached = await client.fetch(request(0, path), parser=body, cache_namespace="cached")
    assert cached.cache_hit
    assert clock.sleeps == []
    assert len(transport.starts) == 1


@pytest.mark.anyio
async def test_api_window_counts_actual_attempts_separately_from_html() -> None:
    from dataclasses import replace

    clock = Clock()
    recorder = Recorder(clock)

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        result = await recorder(req, config)
        if req.path == "getlex_api.php":
            return replace(result, content_type="application/json", body=b"{}")
        return result

    client = CalHttpClient(
        config=CalClientConfig(max_cal_attempts_per_60s=8, min_request_interval_seconds=3),
        clock=clock,
        sleep=clock.sleep,
        transport=transport,
    )

    async def api(i: int) -> None:
        await client.fetch(request(i, "getlex_api.php"), parser=body, cache_namespace="api")

    await client.fetch(request(1), parser=body, cache_namespace="html")
    await api(0)
    await api(0)
    await asyncio.gather(*(api(i) for i in range(1, 30)))
    assert len(recorder.starts) == 31
    assert recorder.starts[-1] - recorder.starts[0] < 60
    await client.fetch(request(2), parser=body, cache_namespace="html")
    await api(30)
    assert len(recorder.starts) == 33
    api_starts = [
        start
        for start, path in zip(recorder.starts, recorder.paths, strict=True)
        if path == "getlex_api.php"
    ]
    assert api_starts[30] - api_starts[0] >= 60


@pytest.mark.anyio
async def test_api_retry_takes_a_slot_and_exact_minute_releases_one() -> None:
    from dataclasses import replace

    clock = Clock()
    recorder = Recorder(clock)
    recorder.statuses = [500, 200]

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        return replace(await recorder(req, config), content_type="application/json", body=b"{}")

    client = CalHttpClient(
        config=CalClientConfig(retry_backoff_seconds=0),
        clock=clock,
        sleep=clock.sleep,
        transport=transport,
    )

    async def fetch(i: int) -> None:
        await client.fetch(request(i, "getlex_api.php"), parser=body, cache_namespace="retry")

    for i in range(29):
        await fetch(i)
    assert recorder.starts == pytest.approx([100 + 2 * i for i in range(30)], abs=0.1 * 30)
    await fetch(29)
    assert 60 <= recorder.starts[-1] - recorder.starts[0] < 62


def _json_transport(recorder: Recorder) -> Callable[[CalRequest, CalClientConfig], Any]:
    from dataclasses import replace

    async def transport(req: CalRequest, cfg: CalClientConfig) -> CalResponse:
        result = await recorder(req, cfg)
        if req.path != "getlex_api.php":
            return result
        return replace(result, content_type="application/json", body=b"{}")

    return transport


def _api_client(
    clock: Clock, recorder: Recorder, **config: Any
) -> tuple[CalHttpClient, Callable[[int], Any]]:
    client = CalHttpClient(
        config=CalClientConfig(**config),
        clock=clock,
        sleep=clock.sleep,
        transport=_json_transport(recorder),
    )

    async def fetch(i: int) -> None:
        await client.fetch(request(i, "getlex_api.php"), parser=body, cache_namespace="api")

    return client, fetch


@pytest.mark.anyio
@pytest.mark.parametrize("gap", [0.0, 0.1, 0.5, 1.5, 2.0])
async def test_steady_api_use_waits_for_a_slot_instead_of_failing(gap: float) -> None:
    clock = Clock()
    recorder = Recorder(clock, duration=0.3)
    _, fetch = _api_client(clock, recorder)
    for i in range(70):
        await fetch(i)
        clock.now += gap
    starts = recorder.starts
    assert len(starts) == 70
    # No rolling 60 s holds more than 30 starts, and no wait exceeds the 2 s spacing.
    assert all(later - first >= 60 for first, later in zip(starts, starts[30:], strict=False))
    assert max(clock.sleeps, default=0.0) <= 2.01


@pytest.mark.anyio
async def test_api_burst_beyond_a_minute_fails_locally() -> None:
    clock = Clock()
    recorder = Recorder(clock)
    _, fetch = _api_client(clock, recorder)
    results = await asyncio.gather(*(fetch(i) for i in range(35)), return_exceptions=True)
    refused = [item for item in results if item is not None]
    assert len(refused) == 5
    assert all(isinstance(item, CalLocalRequestBudgetError) for item in refused)
    assert len(recorder.starts) == 30
    # Refused requests leave the queue, so a later call works.
    await fetch(99)
    assert len(recorder.starts) == 31


@pytest.mark.anyio
@pytest.mark.parametrize("base", [0.1, 0.7, 100.3, 731.9])
async def test_full_api_window_waits_when_the_clock_lands_on_the_boundary(base: float) -> None:
    # An exact sleep used to end the wait one rounding step before the window freed a slot.
    clock = Clock()
    clock.now = base
    recorder = Recorder(clock)
    _, fetch = _api_client(clock, recorder)
    for i in range(150):
        await fetch(i)
    starts = recorder.starts
    assert all(later - first >= 60 for first, later in zip(starts, starts[30:], strict=False))


@pytest.mark.anyio
async def test_api_burst_does_not_hold_up_other_pages() -> None:
    clock = Clock()
    recorder = Recorder(clock, duration=0.3)
    client, fetch = _api_client(clock, recorder, max_concurrency=1)

    async def page() -> None:
        await asyncio.sleep(0)
        await client.fetch(request(1, "oneentry.php"), parser=body, cache_namespace="html")

    await asyncio.gather(*(fetch(i) for i in range(30)), page())
    started = recorder.starts[recorder.paths.index("oneentry.php")]
    assert started - recorder.starts[0] < 10


@pytest.mark.anyio
async def test_waiting_for_an_api_slot_does_not_use_up_the_request_timeout() -> None:
    clock = Clock()
    recorder = Recorder(clock)

    async def slow_sleep(seconds: float) -> None:
        await clock.sleep(seconds)
        await asyncio.sleep(0.3)  # Real time, longer than the timeout below.

    client = CalHttpClient(
        config=CalClientConfig(total_timeout_seconds=0.1, max_retries=0, max_concurrency=4),
        clock=clock,
        sleep=slow_sleep,
        transport=_json_transport(recorder),
    )
    await client.fetch(request(0, "getlex_api.php"), parser=body, cache_namespace="api")
    await client.fetch(request(1, "getlex_api.php"), parser=body, cache_namespace="api")
    assert len(recorder.starts) == 2


@pytest.mark.anyio
async def test_api_attempt_hook_runs_once_per_attempt_and_can_refuse() -> None:
    clock = Clock()
    recorder = Recorder(clock)
    recorder.statuses = [500, 200, 200]
    calls: list[float] = []

    def hook() -> None:
        calls.append(clock.now)
        if len(calls) == 3:
            raise CalLocalRequestBudgetError(1)

    client = CalHttpClient(
        config=CalClientConfig(retry_backoff_seconds=0),
        clock=clock,
        sleep=clock.sleep,
        transport=_json_transport(recorder),
        before_transport_attempt=hook,
    )

    async def fetch(i: int) -> None:
        await client.fetch(request(i, "getlex_api.php"), parser=body, cache_namespace="api")

    await fetch(0)
    assert calls == recorder.starts and len(calls) == 2
    refused_at = clock.now
    with pytest.raises(CalLocalRequestBudgetError):
        await fetch(1)
    assert len(recorder.starts) == 2
    # The refused attempt took no slot: the next call starts without a new wait.
    waited = len(clock.sleeps)
    await fetch(2)
    assert len(recorder.starts) == 3 and len(clock.sleeps) == waited
    assert clock.now - refused_at < 3


@pytest.mark.anyio
@pytest.mark.parametrize("status", [403, 429])
async def test_refusal_stops_api_calls_that_are_already_waiting(status: int) -> None:
    clock = Clock()
    recorder = Recorder(clock)
    recorder.statuses = [200, 200]
    client, fetch = _api_client(clock, recorder, max_concurrency=4)
    await fetch(0)

    async def refused_page() -> None:
        await asyncio.sleep(0)
        recorder.statuses = [status]
        with pytest.raises(CalUpstreamError):
            await client.fetch(request(1, "oneentry.php"), parser=body, cache_namespace="html")

    gate = asyncio.Event()

    async def slow_sleep(seconds: float) -> None:
        await gate.wait()
        await clock.sleep(seconds)

    client._sleep = slow_sleep
    waiting = asyncio.create_task(fetch(1))
    await asyncio.sleep(0)
    client._next_attempt_at = 0.0
    await refused_page()
    gate.set()
    with pytest.raises(CalRateLimitCooldownError):
        await waiting
    assert recorder.paths == ["getlex_api.php", "oneentry.php"]
