"""Installed-wheel check of cal_convert_script for the tagged release gate.

Offline: the tool converts locally, so the server under test must answer without any CAL request.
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

from cal_mcp import script_conversion_smoke
from cal_mcp.script_conversion_smoke import SCRIPT_CONVERSION_CASE, evaluate_conversion_result
from cal_mcp.stdio_live_smoke import SmokeOutcome

OK = SmokeOutcome("script_conversion_local", "ok", "local conversion without a CAL request")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError("the script conversion check must not contact CAL")

    monkeypatch.setattr(socket.socket, "connect", deny_connect)


async def _real_answer() -> tuple[Tool, CallToolResult]:
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        result = await client.call_tool(
            SCRIPT_CONVERSION_CASE.tool, dict(SCRIPT_CONVERSION_CASE.arguments)
        )
    return tools[SCRIPT_CONVERSION_CASE.tool], result


def _with_payload(
    result: CallToolResult, payload: Any, *, is_error: bool = False
) -> CallToolResult:
    return CallToolResult(
        content=list(result.content), structured_content=payload, is_error=is_error
    )


def test_case_is_fixed() -> None:
    assert SCRIPT_CONVERSION_CASE.name == "script_conversion_local"
    assert SCRIPT_CONVERSION_CASE.tool == "cal_convert_script"
    assert SCRIPT_CONVERSION_CASE.arguments == {"value": "מלכא", "target": "syriac"}
    assert SCRIPT_CONVERSION_CASE.needs_provenance is False
    assert SCRIPT_CONVERSION_CASE.from_case is None


@pytest.mark.anyio
async def test_real_server_passes(no_network: None) -> None:
    tool, result = await _real_answer()
    assert evaluate_conversion_result(tool, result) == OK


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("source",), "syriac"),
        (("target",), "hebrew"),
        (("complete",), False),
        (("local_conversion",), False),
        (("notice",), "CAL's rendering"),
        (("words", 0, "candidates"), ["ܡܠܟ"]),
        (("words", 0, "candidates"), ["ܡܠܟܐ", "ܡܠܟܐ"]),
        (("words", 0, "cal_code_candidates"), ["mlk"]),
        (("words", 0, "error"), "no letter"),
        # Found in review: each of these passed while only some fields were compared.
        (("complete",), 1),
        (("local_conversion",), 1),
        (("transliteration_style",), "ipa"),
        (("extra",), None),
        (("words", 0, "extra"), None),
        (("words", 0, "source_ambiguities"), [{"index": 0, "input": "מ", "cal_codes": ["m"]}]),
        (("words", 0, "target_ambiguities"), [{"cal_code": "m", "outputs": ["ܡ"]}]),
    ],
)
async def test_any_other_answer_fails(
    no_network: None, path: tuple[str | int, ...], value: object
) -> None:
    tool, result = await _real_answer()
    payload = copy.deepcopy(result.structured_content)
    assert isinstance(payload, dict)
    target: Any = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    outcome = evaluate_conversion_result(tool, _with_payload(result, payload))
    assert outcome.category == "harness", (path, value)


@pytest.mark.anyio
async def test_an_error_or_a_missing_schema_fails(no_network: None) -> None:
    tool, result = await _real_answer()
    payload = result.structured_content
    assert evaluate_conversion_result(tool, _with_payload(result, payload, is_error=True)) != OK
    assert evaluate_conversion_result(tool, _with_payload(result, {"words": []})) != OK
    bare = tool.model_copy(update={"output_schema": None})
    assert evaluate_conversion_result(bare, result) != OK
    other = tool.model_copy(update={"name": "cal_convert_to_code"})
    assert evaluate_conversion_result(other, result) != OK


@pytest.mark.anyio
async def test_installed_server_makes_no_cal_request(monkeypatch: pytest.MonkeyPatch) -> None:
    # The cal-mcp of this interpreter's environment, not an older global install on PATH.
    beside = Path(sys.executable).with_name("cal-mcp")
    executable = str(beside) if beside.exists() else shutil.which("cal-mcp")
    assert executable is not None
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    outcome, attempts = await script_conversion_smoke.run_conversion(executable)
    assert outcome == OK
    assert attempts == 0


def test_main_requires_ok_and_zero_cal_attempts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_run(outcome: SmokeOutcome, attempts: int) -> Any:
        return outcome, attempts

    monkeypatch.setattr("sys.argv", ["script_conversion_smoke", "--executable", "/bin/cal-mcp"])
    monkeypatch.setattr(script_conversion_smoke, "run_conversion", lambda e: fake_run(OK, 0))
    script_conversion_smoke.main()
    assert json.loads(capsys.readouterr().out) == {
        "status": "passed",
        "actual_cal_transport_attempts": 0,
        "cases": [
            {
                "case": "script_conversion_local",
                "category": "ok",
                "message": "local conversion without a CAL request",
            }
        ],
    }

    monkeypatch.setattr(script_conversion_smoke, "run_conversion", lambda e: fake_run(OK, 1))
    with pytest.raises(SystemExit) as exit_info:
        script_conversion_smoke.main()
    assert exit_info.value.code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "failed"

    failed = SmokeOutcome("script_conversion_local", "harness", "MCP output schema mismatch")
    monkeypatch.setattr(script_conversion_smoke, "run_conversion", lambda e: fake_run(failed, 0))
    with pytest.raises(SystemExit):
        script_conversion_smoke.main()
