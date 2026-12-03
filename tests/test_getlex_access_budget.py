"""Maintainer-agreed getlex admission policy, tested without CAL traffic (#374)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from cal_mcp.client import (
    CalClientConfig,
    CalHttpClient,
    CalLocalRequestBudgetError,
    CalRateLimitCooldownError,
    CalRequest,
    CalResponse,
    CalUpstreamError,
)


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)


def request(n: int, path: str = "getlex.php") -> CalRequest:
    return CalRequest("GET", path, (("word", str(n)),))


def response(status: int = 200, *, retry_after: str | None = None) -> CalResponse:
    return CalResponse(
        status_code=status,
        url="https://cal.huc.edu/getlex.php?word=0",
        body=b"<html>fixture</html>",
        content_type="text/html",
        retrieved_at=datetime(2026, 12, 3, tzinfo=UTC),
        retry_after=retry_after,
    )


@pytest.mark.anyio
@pytest.mark.parametrize("overall_limit", [None, 8, 25])
async def test_getlex_has_fixed_six_start_ceiling_and_exact_expiry(
    overall_limit: int | None,
) -> None:
    clock = Clock()
    starts: list[float] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        assert req.path == "getlex.php"
        starts.append(clock())
        return response()

    client = CalHttpClient(
        config=CalClientConfig(
            min_request_interval_seconds=3,
            max_cal_attempts_per_60s=overall_limit,
            max_retries=0,
        ),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    for n in range(6):
        path = "/getlex.php" if n % 2 else "getlex.php"
        await client.fetch(request(n, path), parser=lambda r: r.body, cache_namespace="getlex")
    cached = await client.fetch(request(0), parser=lambda r: r.body, cache_namespace="getlex")
    assert cached.cache_hit
    with pytest.raises(CalLocalRequestBudgetError) as exc:
        await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="getlex")
    assert exc.value.remaining_seconds == 45
    assert starts == pytest.approx([100, 103, 106, 109, 112, 115])
    clock.now = 159.999
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="getlex")
    clock.now = 160.0
    await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="getlex")
    assert starts[-1] == 160.0


@pytest.mark.anyio
async def test_getlex_and_overall_budgets_are_independent_but_both_enforced() -> None:
    clock = Clock()
    paths: list[str] = []

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        paths.append(req.path)
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_cal_attempts_per_60s=8, max_retries=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    for n in range(6):
        await client.fetch(request(n), parser=lambda r: r.body, cache_namespace="mixed")
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="mixed")
    for n in range(2):
        await client.fetch(
            request(n, "get_file_info.php"), parser=lambda r: r.body, cache_namespace="mixed"
        )
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(
            request(2, "get_file_info.php"), parser=lambda r: r.body, cache_namespace="mixed"
        )
    assert paths == ["getlex.php"] * 6 + ["get_file_info.php"] * 2


@pytest.mark.anyio
async def test_concurrent_getlex_calls_cannot_exceed_six_even_without_overall_budget() -> None:
    starts = 0

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        nonlocal starts
        del req, config
        starts += 1
        await asyncio.sleep(0)
        return response()

    client = CalHttpClient(
        config=CalClientConfig(max_concurrency=8, max_retries=0),
        transport=transport,
        clock=Clock(),
    )
    results = await asyncio.gather(
        *(
            client.fetch(request(n), parser=lambda r: r.body, cache_namespace="concurrent")
            for n in range(9)
        ),
        return_exceptions=True,
    )
    assert starts == 6
    assert sum(isinstance(result, CalLocalRequestBudgetError) for result in results) == 3


@pytest.mark.anyio
async def test_getlex_retry_consumes_slot_even_without_overall_budget() -> None:
    starts = 0

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        nonlocal starts
        del req, config
        starts += 1
        return response(503 if starts == 6 else 200)

    client = CalHttpClient(
        config=CalClientConfig(max_retries=1, retry_backoff_seconds=0),
        transport=transport,
        clock=Clock(),
    )
    for n in range(5):
        await client.fetch(request(n), parser=lambda r: r.body, cache_namespace="retry")
    with pytest.raises(CalLocalRequestBudgetError) as exc:
        await client.fetch(request(5), parser=lambda r: r.body, cache_namespace="retry")
    assert exc.value.upstream_reached is True
    assert starts == 6


@pytest.mark.anyio
async def test_getlex_budget_blocks_short_429_retry_without_erasing_upstream_error() -> None:
    clock = Clock()
    starts = 0

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        nonlocal starts
        del req, config
        starts += 1
        return response(429, retry_after="1") if starts == 6 else response()

    client = CalHttpClient(
        config=CalClientConfig(max_retries=1, retry_backoff_seconds=0),
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
    )
    for n in range(5):
        await client.fetch(request(n), parser=lambda r: r.body, cache_namespace="429")
    with pytest.raises(CalUpstreamError) as exc:
        await client.fetch(request(5), parser=lambda r: r.body, cache_namespace="429")
    assert exc.value.status_code == 429
    assert starts == 6
    with pytest.raises(CalRateLimitCooldownError):
        await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="429")
    assert starts == 6


@pytest.mark.anyio
async def test_getlex_denied_transport_hook_consumes_no_endpoint_slot() -> None:
    clock = Clock()
    attempts = 0
    hooks = 0

    async def transport(req: CalRequest, config: CalClientConfig) -> CalResponse:
        nonlocal attempts
        del req, config
        attempts += 1
        return response()

    def before_attempt() -> None:
        nonlocal hooks
        hooks += 1
        if hooks == 1:
            raise RuntimeError("denied by smoke hook")

    client = CalHttpClient(
        transport=transport,
        clock=clock,
        before_transport_attempt=before_attempt,
    )
    with pytest.raises(RuntimeError, match="denied by smoke hook"):
        await client.fetch(request(0), parser=lambda r: r.body, cache_namespace="hook")
    for n in range(6):
        await client.fetch(request(n), parser=lambda r: r.body, cache_namespace="hook")
    with pytest.raises(CalLocalRequestBudgetError):
        await client.fetch(request(6), parser=lambda r: r.body, cache_namespace="hook")
    assert attempts == 6
    assert hooks == 7
