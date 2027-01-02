"""Keyless installed-wheel check of the CAL JSON API tools for the tagged release gate.

Offline: the server under test has no CAL API key, so it must answer without any CAL request.
"""

from __future__ import annotations

import copy
import importlib
import json
import shutil
import socket
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.types import CallToolResult, Tool

from cal_mcp import keyless_api_smoke
from cal_mcp.api_key import CAL_API_KEY_ENV, KEY_REQUEST
from cal_mcp.keyless_api_smoke import (
    KEYLESS_API_CASE,
    KEYLESS_API_CASES,
    KEYLESS_COLLOC_API_CASE,
    KEYLESS_KWIC_API_CASE,
    evaluate_keyless_result,
    server_environment,
)
from cal_mcp.stdio_live_smoke import SmokeCase, SmokeOutcome


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError("the keyless API check must not contact CAL")

    monkeypatch.setattr(socket.socket, "connect", deny_connect)


async def _real_keyless_answer(
    monkeypatch: pytest.MonkeyPatch, case: SmokeCase = KEYLESS_API_CASE
) -> tuple[Tool, CallToolResult]:
    monkeypatch.delenv(CAL_API_KEY_ENV, raising=False)
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        result = await client.call_tool(case.tool, dict(case.arguments))
    return tools[case.tool], result


def _with_payload(result: CallToolResult, payload: Any, *, is_error: bool = True) -> CallToolResult:
    return CallToolResult(
        content=list(result.content), structured_content=payload, is_error=is_error
    )


def test_keyless_case_is_fixed() -> None:
    assert KEYLESS_API_CASE.name == "token_analysis_api_keyless"
    assert KEYLESS_API_CASE.tool == "cal_token_analysis_api"
    assert KEYLESS_API_CASE.arguments == {"coordinate": "11200204", "word_index": 6}
    assert KEYLESS_API_CASE.needs_provenance is False
    assert KEYLESS_API_CASE.from_case is None
    assert KEYLESS_KWIC_API_CASE.name == "kwic_api_keyless"
    assert KEYLESS_KWIC_API_CASE.tool == "cal_kwic_api"
    assert KEYLESS_COLLOC_API_CASE.name == "colloc_api_keyless"
    assert KEYLESS_COLLOC_API_CASE.tool == "cal_colloc_api"
    assert [c.tool for c in KEYLESS_API_CASES[3:]] == [
        "cal_line_analysis_api",
        "cal_greek_text_api",
        "cal_compare_api",
    ]
    assert KEYLESS_API_CASES[:3] == (
        KEYLESS_API_CASE,
        KEYLESS_KWIC_API_CASE,
        KEYLESS_COLLOC_API_CASE,
    )


def test_server_environment_never_carries_a_key() -> None:
    environment = server_environment(
        {CAL_API_KEY_ENV: "not-a-real-key", "PATH": "/usr/bin", "HOME": "/home/user"},
        report_path="/private/attempts.json",
    )
    assert CAL_API_KEY_ENV not in environment
    assert "not-a-real-key" not in environment.values()
    assert environment["PATH"] == "/usr/bin"
    assert environment["CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS"] == "25"
    assert environment["CAL_MCP_LIVE_SMOKE_REPORT_PATH"] == "/private/attempts.json"


@pytest.mark.anyio
@pytest.mark.parametrize("case", KEYLESS_API_CASES, ids=lambda case: case.tool)
async def test_real_server_without_a_key_passes(
    monkeypatch: pytest.MonkeyPatch, no_network: None, case: SmokeCase
) -> None:
    tool, result = await _real_keyless_answer(monkeypatch, case)
    assert evaluate_keyless_result(tool, result, case) == SmokeOutcome(
        case.name, "ok", "api_key_required without a CAL request"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", "api_key_invalid"),
        ("operation", "cal_token_analysis"),
        ("upstream_reached", True),
        ("upstream_reached", None),
        ("retryable", True),
        ("source_url", "https://cal.huc.edu/getlex_api.php"),
        ("status_code", 401),
        ("message", ""),
        ("message", "no key"),
    ],
)
async def test_any_other_error_fails(
    monkeypatch: pytest.MonkeyPatch, no_network: None, field: str, value: object
) -> None:
    tool, result = await _real_keyless_answer(monkeypatch)
    payload = copy.deepcopy(result.structured_content)
    assert isinstance(payload, dict)
    payload["error"][field] = value
    outcome = evaluate_keyless_result(tool, _with_payload(result, payload))
    assert outcome.category == "harness"


@pytest.mark.anyio
async def test_missing_or_changed_key_request_fails(
    monkeypatch: pytest.MonkeyPatch, no_network: None
) -> None:
    tool, result = await _real_keyless_answer(monkeypatch)
    payload = copy.deepcopy(result.structured_content)
    assert isinstance(payload, dict)
    assert payload["error"]["key_request"] == dict(KEY_REQUEST)

    missing = copy.deepcopy(payload)
    del missing["error"]["key_request"]
    assert evaluate_keyless_result(tool, _with_payload(result, missing)).category == "harness"

    changed = copy.deepcopy(payload)
    changed["error"]["key_request"]["email_to"] = "someone@example.org"
    assert evaluate_keyless_result(tool, _with_payload(result, changed)).category == "harness"


@pytest.mark.anyio
async def test_an_answer_without_a_key_or_an_untyped_error_fails(
    monkeypatch: pytest.MonkeyPatch, no_network: None
) -> None:
    tool, result = await _real_keyless_answer(monkeypatch)
    payload = result.structured_content
    assert evaluate_keyless_result(tool, _with_payload(result, payload, is_error=False)) == (
        SmokeOutcome("token_analysis_api_keyless", "harness", "answered without a CAL API key")
    )
    assert evaluate_keyless_result(tool, _with_payload(result, None)).category == "harness"
    assert evaluate_keyless_result(tool, _with_payload(result, {"error": "x"})).category == (
        "harness"
    )
    other_tool = tool.model_copy(update={"name": "cal_token_analysis"})
    assert evaluate_keyless_result(other_tool, result).category == "harness"


@pytest.mark.anyio
async def test_installed_server_without_a_key_makes_no_cal_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The cal-mcp of this interpreter's environment, not an older global install on PATH.
    beside = Path(sys.executable).with_name("cal-mcp")
    executable = str(beside) if beside.exists() else shutil.which("cal-mcp")
    assert executable is not None
    # Even a key in the runner's own environment never reaches the server under test.
    monkeypatch.setenv(CAL_API_KEY_ENV, "not-a-real-key")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    outcomes, attempts = await keyless_api_smoke.run_keyless(executable)
    assert [outcome.case for outcome in outcomes] == [case.name for case in KEYLESS_API_CASES]
    assert all(outcome.category == "ok" for outcome in outcomes), outcomes
    assert attempts == 0


def test_main_requires_ok_and_zero_cal_attempts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ok = [
        SmokeOutcome(case.name, "ok", "api_key_required without a CAL request")
        for case in KEYLESS_API_CASES
    ]

    async def fake_run(executable: str, outcomes: list[SmokeOutcome], attempts: int) -> Any:
        return outcomes, attempts

    monkeypatch.setattr("sys.argv", ["keyless_api_smoke", "--executable", "/bin/cal-mcp"])
    monkeypatch.setattr(keyless_api_smoke, "run_keyless", lambda e: fake_run(e, ok, 0))
    keyless_api_smoke.main()
    assert json.loads(capsys.readouterr().out) == {
        "status": "passed",
        "actual_cal_transport_attempts": 0,
        "cases": [
            {
                "case": name,
                "category": "ok",
                "message": "api_key_required without a CAL request",
            }
            for name in (
                "token_analysis_api_keyless",
                "kwic_api_keyless",
                "colloc_api_keyless",
                "line_analysis_api_keyless",
                "greek_text_api_keyless",
                "compare_api_keyless",
            )
        ],
    }

    failed = SmokeOutcome("kwic_api_keyless", "harness", "MCP output schema mismatch")
    # A CAL request, a failed case or a missing case each fail the gate.
    for outcomes, attempts in ((ok, 1), ([ok[0], failed], 0), (ok[:1], 0), (ok[:2], 0), ([], 0)):
        monkeypatch.setattr(
            keyless_api_smoke,
            "run_keyless",
            lambda e, outcomes=outcomes, attempts=attempts: fake_run(e, outcomes, attempts),
        )
        with pytest.raises(SystemExit):
            keyless_api_smoke.main()
        assert json.loads(capsys.readouterr().out)["status"] == "failed"

    async def broken(executable: str) -> Any:
        raise RuntimeError("server did not start")

    monkeypatch.setattr(keyless_api_smoke, "run_keyless", broken)
    with pytest.raises(SystemExit):
        keyless_api_smoke.main()
    captured = capsys.readouterr()
    assert json.loads(captured.err) == {"status": "failed", "category": "harness"}
