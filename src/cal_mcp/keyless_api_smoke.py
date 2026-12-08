"""Keyless installed-wheel check of ``cal_token_analysis_api`` for the tagged release gate.

The release workflow never holds a CAL API key (D-031), so it cannot call CAL's JSON API.
Instead it starts the installed server without ``CAL_API_KEY`` and requires the documented
``api_key_required`` answer, with its key-request guidance, and no CAL request at all. A keyed
live check stays an opt-in local run (``tests/test_token_analysis_api_live.py``).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import SchemaError, ValidationError  # type: ignore[import-untyped]
from mcp import Client, StdioServerParameters
from mcp.types import CallToolResult, Tool

from cal_mcp.api_key import CAL_API_KEY_ENV, KEY_REQUEST
from cal_mcp.stdio_live_smoke import SmokeCase, SmokeOutcome, _read_actual_attempts

KEYLESS_API_CASE = SmokeCase(
    "token_analysis_api_keyless",
    "cal_token_analysis_api",
    {"coordinate": "11200204", "word_index": 6},
    needs_provenance=False,
)

_EXPECTED_ERROR: Mapping[str, object] = {
    "kind": "api_key_required",
    "operation": KEYLESS_API_CASE.tool,
    "upstream_reached": False,
    "retryable": False,
    "source_url": None,
    "status_code": None,
}
_ERROR_FIELDS = frozenset({*_EXPECTED_ERROR, "message", "key_request"})


def evaluate_keyless_result(tool: Tool, result: CallToolResult) -> SmokeOutcome:
    """Accept only the documented no-key error; never copy error text into the report."""

    name = KEYLESS_API_CASE.name
    if tool.name != KEYLESS_API_CASE.tool:
        return SmokeOutcome(name, "harness", "wrong tool selected")
    schema = tool.output_schema
    payload = result.structured_content
    if schema is None or not isinstance(payload, dict):
        return SmokeOutcome(name, "harness", "missing structured MCP output or schema")
    try:
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(payload)
    except (SchemaError, ValidationError):
        return SmokeOutcome(name, "harness", "MCP output schema mismatch")
    if not result.is_error:
        return SmokeOutcome(name, "harness", "answered without a CAL API key")
    error = payload.get("error")
    if set(payload) != {"error"} or not isinstance(error, dict) or set(error) != _ERROR_FIELDS:
        return SmokeOutcome(name, "harness", "malformed MCP structured error")
    if any(error[field] != value for field, value in _EXPECTED_ERROR.items()):
        return SmokeOutcome(name, "harness", "not the documented api_key_required error")
    message = error["message"]
    if not isinstance(message, str) or CAL_API_KEY_ENV not in message:
        return SmokeOutcome(name, "harness", "missing key configuration guidance")
    if error["key_request"] != dict(KEY_REQUEST):
        return SmokeOutcome(name, "harness", "missing or changed key_request guidance")
    return SmokeOutcome(name, "ok", "api_key_required without a CAL request")


def server_environment(environ: Mapping[str, str], *, report_path: str) -> dict[str, str]:
    """The server's environment: the runner's own, never a key, and the counted smoke cap."""

    environment = {name: value for name, value in environ.items() if name != CAL_API_KEY_ENV}
    environment["CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS"] = "25"
    environment["CAL_MCP_LIVE_SMOKE_REPORT_PATH"] = report_path
    return environment


async def run_keyless(executable: str) -> tuple[SmokeOutcome, int]:
    with TemporaryDirectory(prefix="cal-mcp-keyless-api-smoke-") as directory:
        report_path = Path(directory) / "attempts.json"
        env = server_environment(os.environ, report_path=str(report_path))
        async with Client(StdioServerParameters(command=executable, env=env)) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            tool = listed.get(KEYLESS_API_CASE.tool)
            if tool is None:
                outcome = SmokeOutcome(
                    KEYLESS_API_CASE.name, "harness", "required public MCP tool missing"
                )
            else:
                result = await client.call_tool(
                    KEYLESS_API_CASE.tool, dict(KEYLESS_API_CASE.arguments)
                )
                outcome = evaluate_keyless_result(tool, result)
        return outcome, _read_actual_attempts(report_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Keyless installed CAL-MCP check of cal_token_analysis_api (no CAL request)"
    )
    parser.add_argument("--executable", help="exact installed cal-mcp executable on PATH")
    arguments = parser.parse_args()
    executable = arguments.executable or shutil.which("cal-mcp")
    if not executable:
        print(json.dumps({"status": "failed", "category": "harness"}), file=sys.stderr)
        raise SystemExit(1)

    try:
        outcome, actual_attempts = asyncio.run(run_keyless(executable))
    except Exception:
        print(json.dumps({"status": "failed", "category": "harness"}), file=sys.stderr)
        raise SystemExit(1) from None

    passed = outcome.category == "ok" and actual_attempts == 0
    report = {
        "status": "passed" if passed else "failed",
        "actual_cal_transport_attempts": actual_attempts,
        "cases": [asdict(outcome)],
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
