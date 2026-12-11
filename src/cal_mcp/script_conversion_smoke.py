"""Installed-wheel check of ``cal_convert_script`` for the tagged release gate.

``cal_convert_script`` converts locally and never contacts CAL, so the live batches do not cover
it. The release workflow starts the installed server, converts one fixed word and requires the
documented result, labelled as CAL-MCP's own conversion, with no CAL request at all.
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

from cal_mcp.keyless_api_smoke import server_environment
from cal_mcp.stdio_live_smoke import SmokeCase, SmokeOutcome, _read_actual_attempts

SCRIPT_CONVERSION_CASE = SmokeCase(
    "script_conversion_local",
    "cal_convert_script",
    {"value": "מלכא", "target": "syriac"},
    needs_provenance=False,
)

# The whole documented result except the notice, whose wording may change; it must still say
# that this is not CAL's rendering.
_EXPECTED_PAYLOAD: Mapping[str, object] = {
    "original": "מלכא",
    "source": "hebrew",
    "target": "syriac",
    "transliteration_style": None,
    "complete": True,
    "local_conversion": True,
    "omitted_signs": [],
    "words": [
        {
            "original": "מלכא",
            "candidates": ["ܡܠܟܐ"],
            "cal_code_candidates": ["mlk)"],
            "source_ambiguities": [],
            "target_ambiguities": [],
            "unconvertible": [],
            "omitted": [],
            "error": None,
        }
    ],
}
_NOTICE_MARKER = "not CAL's rendering"


def _canonical(value: object) -> str:
    """JSON text, so that ``1`` never passes for ``true`` and key order does not matter."""

    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def evaluate_conversion_result(tool: Tool, result: CallToolResult) -> SmokeOutcome:
    """Accept only the documented conversion; never copy tool output into the report."""

    name = SCRIPT_CONVERSION_CASE.name
    if tool.name != SCRIPT_CONVERSION_CASE.tool:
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
    if result.is_error:
        return SmokeOutcome(name, "harness", "the conversion failed")
    notice = payload.get("notice")
    if not isinstance(notice, str) or _NOTICE_MARKER not in notice:
        return SmokeOutcome(name, "harness", "missing local-conversion notice")
    rest = {field: value for field, value in payload.items() if field != "notice"}
    if _canonical(rest) != _canonical(_EXPECTED_PAYLOAD):
        return SmokeOutcome(name, "harness", "not the documented conversion")
    return SmokeOutcome(name, "ok", "local conversion without a CAL request")


async def run_conversion(executable: str) -> tuple[SmokeOutcome, int]:
    with TemporaryDirectory(prefix="cal-mcp-script-conversion-smoke-") as directory:
        report_path = Path(directory) / "attempts.json"
        env = server_environment(os.environ, report_path=str(report_path))
        async with Client(StdioServerParameters(command=executable, env=env)) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
            tool = listed.get(SCRIPT_CONVERSION_CASE.tool)
            if tool is None:
                outcome = SmokeOutcome(
                    SCRIPT_CONVERSION_CASE.name, "harness", "required public MCP tool missing"
                )
            else:
                result = await client.call_tool(
                    SCRIPT_CONVERSION_CASE.tool, dict(SCRIPT_CONVERSION_CASE.arguments)
                )
                outcome = evaluate_conversion_result(tool, result)
        return outcome, _read_actual_attempts(report_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Installed CAL-MCP check of cal_convert_script (no CAL request)"
    )
    parser.add_argument("--executable", help="exact installed cal-mcp executable on PATH")
    arguments = parser.parse_args()
    executable = arguments.executable or shutil.which("cal-mcp")
    if not executable:
        print(json.dumps({"status": "failed", "category": "harness"}), file=sys.stderr)
        raise SystemExit(1)

    try:
        outcome, actual_attempts = asyncio.run(run_conversion(executable))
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
