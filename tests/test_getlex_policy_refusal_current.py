"""Issue #372: CAL's robots policy refuses getlex.php to CAL-MCP with HTTP 403.

Since 2026-11-20 CAL's robots.txt disallows ``/getlex.php`` for agents it has not listed,
and nginx answers CAL-MCP with 403 there while browsers still get the page (R-096, D-027).
CAL-MCP keeps identifying honestly and makes the same single user-driven request, so token
analysis recovers by itself if CAL allows CAL-MCP. Until then the tool says so explicitly,
and the release smoke accepts exactly this refusal for its token-analysis case.
"""

from __future__ import annotations

import asyncio
import importlib
from types import SimpleNamespace

import pytest

from cal_mcp.client import CalUpstreamError
from cal_mcp.errors import PublicErrorKind, classify_public_tool_error
from cal_mcp.stdio_live_smoke import SmokeOutcome

GETLEX = "https://cal.huc.edu/getlex.php?coord=7102601002203&word=0"


def _batch():
    return importlib.import_module("cal_mcp.pre_release_smoke")


# --- the tool's public error -------------------------------------------------------------


def test_getlex_403_explains_cal_policy_and_points_to_the_browser_page() -> None:
    error = classify_public_tool_error("cal_token_analysis", CalUpstreamError(403, GETLEX))

    assert error is not None
    assert error.kind is PublicErrorKind.UPSTREAM_HTTP
    assert error.status_code == 403
    assert error.upstream_reached is True
    assert error.retryable is False
    assert error.source_url == GETLEX
    assert "robots.txt" in error.message
    assert "browser" in error.message
    assert GETLEX in error.message


@pytest.mark.parametrize(
    ("status", "url"),
    [
        (403, "https://cal.huc.edu/get_file_info.php?coord=6042013"),
        (500, GETLEX),
        (404, GETLEX),
    ],
)
def test_other_upstream_errors_keep_the_generic_message(status: int, url: str) -> None:
    error = classify_public_tool_error("cal_token_analysis", CalUpstreamError(status, url))

    assert error is not None
    assert error.message == f"CAL returned HTTP {status} for {url}"


# --- the release smoke --------------------------------------------------------------------


def _error_result(status: int, source_url: str | None, kind: str = "upstream_http"):
    return SimpleNamespace(
        is_error=True,
        structured_content={
            "error": {
                "kind": kind,
                "operation": "cal_token_analysis",
                "upstream_reached": True,
                "retryable": False,
                "message": "x",
                "source_url": source_url,
                "status_code": status,
            }
        },
    )


class _FakeClient:
    """Every tool succeeds, except the token-analysis call, which returns ``token_result``."""

    def __init__(self, token_result, *, failing_tool: str = "cal_token_analysis") -> None:
        self.token_result = token_result
        self.failing_tool = failing_tool
        self.calls: list[str] = []

    async def list_tools(self):
        return SimpleNamespace(
            tools=[
                SimpleNamespace(name=name, output_schema={"type": "object"})
                for name in importlib.import_module("cal_mcp.release_surface").CURRENT_PUBLIC_TOOLS
            ]
        )

    async def call_tool(self, name: str, arguments: dict[str, object]):
        self.calls.append(name)
        if name == self.failing_tool:
            return self.token_result
        case = next(case for case in _batch().BATCH_CASES if case.tool == name)
        key = _batch().REQUIRED_CONTENT_FIELDS[case.name]
        return SimpleNamespace(
            is_error=False, structured_content={key: [{"value": "row"}], "status": "found"}
        )


def _run(fake, monkeypatch) -> tuple[SmokeOutcome, ...]:
    batch = _batch()

    def evaluate(case, tool, result):
        # Mirrors evaluate_tool_result: any upstream_http error is "unavailable".
        if result.is_error:
            return SmokeOutcome(case.name, "unavailable", "CAL upstream unavailable or unsafe")
        return SmokeOutcome(case.name, "ok", "success")

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(batch, "evaluate_tool_result", evaluate)
    return asyncio.run(batch.run_cases(fake, sleep=no_sleep))


def test_the_cal_policy_refusal_is_reported_and_the_batch_continues(monkeypatch) -> None:
    batch = _batch()
    fake = _FakeClient(_error_result(403, GETLEX))

    outcomes = _run(fake, monkeypatch)

    assert [case.tool for case in batch.BATCH_CASES] == fake.calls
    token = next(item for item in outcomes if item.case == "token_analysis")
    assert token.category == "upstream_policy"
    assert "not verified" in token.message
    assert all(item.category == "ok" for item in outcomes if item.case != "token_analysis")
    assert batch.complete_batch(outcomes, 13)


@pytest.mark.parametrize(
    "result",
    [
        # Another endpoint, or another coordinate or word than the case asked for.
        _error_result(403, "https://cal.huc.edu/get_file_info.php?coord=6042013"),
        _error_result(403, "https://cal.huc.edu/bablex.php?coord=7102601002203&word=0"),
        _error_result(403, "https://cal.huc.edu/getlex.php?coord=7102601002204&word=0"),
        _error_result(403, "https://cal.huc.edu/getlex.php?coord=7102601002203&word=1"),
        _error_result(403, GETLEX + "&extra=1"),
        _error_result(403, None),
        # Other failures of the same page.
        _error_result(500, GETLEX),
        _error_result(429, GETLEX),
        _error_result(404, GETLEX),
        _error_result(403, GETLEX, kind="content"),
    ],
)
def test_any_other_token_analysis_failure_still_fails_the_batch(result, monkeypatch) -> None:
    batch = _batch()
    fake = _FakeClient(result)

    outcomes = _run(fake, monkeypatch)

    assert outcomes[-1].case == "token_analysis"
    assert outcomes[-1].category == "unavailable"
    assert fake.calls[-1] == "cal_token_analysis"
    assert not batch.complete_batch(outcomes, 13)


def test_the_refusal_is_accepted_only_for_the_token_analysis_case(monkeypatch) -> None:
    batch = _batch()
    fake = _FakeClient(_error_result(403, GETLEX), failing_tool="cal_kwic_texts")

    outcomes = _run(fake, monkeypatch)

    assert outcomes[-1].case == "kwic_texts"
    assert outcomes[-1].category == "unavailable"
    assert not batch.complete_batch(outcomes, 13)


def test_complete_batch_allows_upstream_policy_only_for_token_analysis() -> None:
    batch = _batch()
    passed = [SmokeOutcome(case.name, "ok", "success") for case in batch.BATCH_CASES]
    token_index = next(
        index for index, case in enumerate(batch.BATCH_CASES) if case.name == "token_analysis"
    )
    with_refusal = list(passed)
    with_refusal[token_index] = SmokeOutcome("token_analysis", "upstream_policy", "refused")
    assert batch.complete_batch(tuple(with_refusal), 13)

    for index, case in enumerate(batch.BATCH_CASES):
        if case.name == "token_analysis":
            continue
        elsewhere = list(passed)
        elsewhere[index] = SmokeOutcome(case.name, "upstream_policy", "refused")
        assert not batch.complete_batch(tuple(elsewhere), 13)


def test_a_long_url_cannot_push_the_advice_out_of_the_public_message() -> None:
    long_url = "https://cal.huc.edu/getlex.php?coord=" + "7" * 600 + "&word=0"

    error = classify_public_tool_error("cal_token_analysis", CalUpstreamError(403, long_url))

    assert error is not None
    assert len(error.message) <= 500
    assert error.message.startswith("CAL returned HTTP 403")
    assert "robots.txt" in error.message
    assert "web browser" in error.message
    assert error.source_url == long_url


# --- end to end: real server, real error mapping, real evaluator (review of #373) ----------


def _real_token_403(monkeypatch) -> tuple[object, object]:
    """Call the real in-process server with CAL answering getlex.php with 403."""
    from datetime import UTC, datetime

    from mcp import Client

    import cal_mcp.server as server_module
    from cal_mcp.client import CalClientConfig, CalHttpClient, CalResponse

    async def transport(request, config):
        del config
        assert request.path == "getlex.php"
        return CalResponse(
            status_code=403,
            url=GETLEX,
            body=b"<html><body>403 Forbidden</body></html>",
            content_type="text/html",
            retrieved_at=datetime(2026, 12, 2, tzinfo=UTC),
        )

    def client_factory() -> CalHttpClient:
        return CalHttpClient(
            config=CalClientConfig(max_retries=0, retry_backoff_seconds=0), transport=transport
        )

    monkeypatch.setattr(server_module, "CalHttpClient", client_factory)

    async def call():
        async with Client(server_module.mcp, raise_exceptions=True) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            result = await client.call_tool(
                "cal_token_analysis", {"coordinate": "7102601002203", "word_index": 0}
            )
        return tools, result

    return asyncio.run(call())


def _run_with_real_token_evaluation(monkeypatch, token_result, tools) -> tuple[SmokeOutcome, ...]:
    batch = _batch()
    real_evaluate = batch.evaluate_tool_result

    class Client:
        async def list_tools(self):
            return SimpleNamespace(tools=list(tools.values()))

        async def call_tool(self, name, arguments):
            if name == "cal_token_analysis":
                return token_result
            case = next(case for case in batch.BATCH_CASES if case.tool == name)
            key = batch.REQUIRED_CONTENT_FIELDS[case.name]
            return SimpleNamespace(
                is_error=False, structured_content={key: [{"value": "row"}], "status": "found"}
            )

    def evaluate(case, tool, result):
        # The real evaluator for token analysis; the other cases are not under test here.
        if case.tool == "cal_token_analysis":
            return real_evaluate(case, tool, result)
        return SmokeOutcome(case.name, "ok", "success")

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(batch, "evaluate_tool_result", evaluate)
    return asyncio.run(batch.run_cases(Client(), sleep=no_sleep))


def _with_error(result, **changes):
    payload = dict(result.structured_content)
    payload["error"] = {**payload["error"], **changes}
    return SimpleNamespace(is_error=True, structured_content=payload, content=result.content)


def test_real_server_403_is_accepted_as_cal_policy_refusal(monkeypatch) -> None:
    tools, result = _real_token_403(monkeypatch)
    batch = _batch()

    error = result.structured_content["error"]
    assert error["upstream_reached"] is True
    assert error["source_url"] == GETLEX
    outcomes = _run_with_real_token_evaluation(monkeypatch, result, tools)

    token = next(item for item in outcomes if item.case == "token_analysis")
    assert token.category == "upstream_policy"
    assert batch.complete_batch(outcomes, 13)


@pytest.mark.parametrize(
    "changes",
    [
        {"upstream_reached": False},
        {"upstream_reached": None},
        {"source_url": "https://cal.huc.edu/getlex.php?coord=%37102601002203&word=0"},
        {"source_url": "https://cal.huc.edu:/getlex.php?coord=7102601002203&word=0"},
        {"source_url": GETLEX + "#"},
        {"source_url": "https://CAL.huc.edu/getlex.php?coord=7102601002203&word=0"},
        {"source_url": "https://cal.huc.edu/getlex.php?word=0&coord=7102601002203"},
        {"source_url": "https://cal.huc.edu/getlex.php?coord=7102601002203&word=0&word=0"},
        {"operation": "cal_kwic_texts"},
    ],
)
def test_real_evaluator_variants_of_the_refusal_fail_the_batch(changes, monkeypatch) -> None:
    tools, result = _real_token_403(monkeypatch)
    batch = _batch()

    outcomes = _run_with_real_token_evaluation(monkeypatch, _with_error(result, **changes), tools)

    assert outcomes[-1].case == "token_analysis"
    assert outcomes[-1].category in {"unavailable", "harness"}
    assert not batch.complete_batch(outcomes, 13)


def test_a_malformed_error_envelope_is_a_harness_failure_not_a_policy_refusal(monkeypatch) -> None:
    # Everything else matches the accepted refusal, but the evaluator rejects the envelope.
    tools, result = _real_token_403(monkeypatch)
    batch = _batch()

    outcomes = _run_with_real_token_evaluation(
        monkeypatch, _with_error(result, unexpected_field="x"), tools
    )

    assert outcomes[-1].case == "token_analysis"
    assert outcomes[-1].category == "harness"
    assert not batch.complete_batch(outcomes, 13)
