"""Keyless installed-wheel check of the six CAL JSON API tools for the tagged release gate.

The release workflow never holds a CAL API key (D-031), so it cannot call CAL's JSON API.
Instead it starts the installed server without ``CAL_API_KEY`` and requires each tool's
documented ``api_key_required`` answer, with its key-request guidance, and no CAL request at
all. Keyed live checks stay opt-in local runs (``tests/test_token_analysis_api_live.py``,
``tests/test_compare_api_live.py``, ``tests/test_line_analysis_api_live.py``,
``tests/test_greek_text_api_live.py``, ``tests/test_kwic_api_live.py`` and
``tests/test_colloc_api_live.py``).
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
KEYLESS_KWIC_API_CASE = SmokeCase(
    "kwic_api_keyless",
    "cal_kwic_api",
    {"lemma_key": "mlk N", "dialect_id": "6", "count_only": True},
    needs_provenance=False,
)
KEYLESS_COLLOC_API_CASE = SmokeCase(
    "colloc_api_keyless",
    "cal_colloc_api",
    {"words": [["mlk N"], ["swsy N", "rk$ N"]], "text_ids": ["54001"]},
    needs_provenance=False,
)
KEYLESS_API_CASES = (
    KEYLESS_API_CASE,
    KEYLESS_KWIC_API_CASE,
    KEYLESS_COLLOC_API_CASE,
    SmokeCase(
        "line_analysis_api_keyless",
        "cal_line_analysis_api",
        {"coordinate": "7441000101"},
        needs_provenance=False,
    ),
    SmokeCase(
        "greek_text_api_keyless",
        "cal_greek_text_api",
        {"book": "Psalms", "chapter": 23},
        needs_provenance=False,
    ),
    SmokeCase(
        "compare_api_keyless",
        "cal_compare_api",
        {"witness1": "540011", "witness2": "51001", "passages": "2201"},
        needs_provenance=False,
    ),
)

_EXPECTED_ERROR: Mapping[str, object] = {
    "kind": "api_key_required",
    "upstream_reached": False,
    "retryable": False,
    "source_url": None,
    "status_code": None,
}
_ERROR_FIELDS = frozenset({*_EXPECTED_ERROR, "operation", "message", "key_request"})


def evaluate_keyless_result(
    tool: Tool, result: CallToolResult, case: SmokeCase = KEYLESS_API_CASE
) -> SmokeOutcome:
    """Accept only the documented no-key error; never copy error text into the report."""

    name = case.name
    if tool.name != case.tool:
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
    expected = {**_EXPECTED_ERROR, "operation": case.tool}
    if any(error[field] != value for field, value in expected.items()):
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


async def run_keyless(executable: str) -> tuple[list[SmokeOutcome], int]:
    with TemporaryDirectory(prefix="cal-mcp-keyless-api-smoke-") as directory:
        report_path = Path(directory) / "attempts.json"
        env = server_environment(os.environ, report_path=str(report_path))
        async with Client(StdioServerParameters(command=executable, env=env)) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            outcomes = []
            for case in KEYLESS_API_CASES:
                tool = listed.get(case.tool)
                if tool is None:
                    outcomes.append(
                        SmokeOutcome(case.name, "harness", "required public MCP tool missing")
                    )
                    continue
                result = await client.call_tool(case.tool, dict(case.arguments))
                outcomes.append(evaluate_keyless_result(tool, result, case))
        return outcomes, _read_actual_attempts(report_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Keyless installed CAL-MCP check of the CAL JSON API tools (no CAL request)"
    )
    parser.add_argument("--executable", help="exact installed cal-mcp executable on PATH")
    arguments = parser.parse_args()
    executable = arguments.executable or shutil.which("cal-mcp")
    if not executable:
        print(json.dumps({"status": "failed", "category": "harness"}), file=sys.stderr)
        raise SystemExit(1)

    try:
        outcomes, actual_attempts = asyncio.run(run_keyless(executable))
    except Exception:
        print(json.dumps({"status": "failed", "category": "harness"}), file=sys.stderr)
        raise SystemExit(1) from None

    passed = (
        [outcome.case for outcome in outcomes] == [case.name for case in KEYLESS_API_CASES]
        and all(outcome.category == "ok" for outcome in outcomes)
        and actual_attempts == 0
    )
    report = {
        "status": "passed" if passed else "failed",
        "actual_cal_transport_attempts": actual_attempts,
        "cases": [asdict(outcome) for outcome in outcomes],
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
