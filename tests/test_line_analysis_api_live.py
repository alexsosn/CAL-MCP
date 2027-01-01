"""Opt-in live check of cal_line_analysis_api with the user's own CAL API key (#474).

Skipped unless both CAL_MCP_LIVE_LINE_API_SMOKE=1 and CAL_API_KEY are set, so normal and CI
runs make no CAL request and need no key. When enabled it reads one line of five positions,
which costs five units of the key's daily quota; the key needs CAL's ``getlex_line``
endpoint. The tool passes CAL's JSON on whatever its shape (D-031). A shape difference here
means that CAL's API changed and that the docs and tests/cal_api_documented_shape.py need
updating. Never store a key in the repository, a workflow or a CI secret for this check.
"""

from __future__ import annotations

import importlib
import json
import os
from typing import Any

import pytest
from cal_api_documented_shape import documented_shape_differences
from mcp import Client

from cal_mcp.api_key import CAL_API_KEY_ENV, ApiKeySetting, CalApiKey

COORDINATE = "7441000101"
ENABLED = os.environ.get("CAL_MCP_LIVE_LINE_API_SMOKE") == "1" and bool(
    os.environ.get(CAL_API_KEY_ENV, "").strip()
)

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        not ENABLED, reason="opt-in: set CAL_MCP_LIVE_LINE_API_SMOKE=1 and CAL_API_KEY to run"
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _call_without_leak(key: CalApiKey) -> tuple[bool, Any] | None:
    """Call the tool once; return (is_error, structured content), or None if the key leaked."""
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool("cal_line_analysis_api", {"coordinate": COORDINATE})
    leaked = key.header_value() in json.dumps(
        result.structured_content, ensure_ascii=False, default=str
    ) or any(key.header_value() in getattr(item, "text", "") for item in result.content)
    return None if leaked else (result.is_error, result.structured_content)


async def test_one_live_line_through_the_api() -> None:
    setting = ApiKeySetting.from_environment(os.environ)
    assert setting.key is not None

    outcome = await _call_without_leak(setting.key)
    if outcome is None:
        pytest.fail("the CAL API key appears in the tool result")
    is_error, payload = outcome
    assert is_error is False
    assert payload["status"] == "found"
    assert isinstance(payload["quota"]["units_remaining"], int)
    analysis = payload["analysis"]
    assert analysis["word_count"] == len(analysis["words"]) == 5
    for index, word in enumerate(analysis["words"]):
        if "error" in word:
            continue
        assert (word["coord"], word["word_num"]) == (COORDINATE, index)
        fields = {name: value for name, value in word.items() if name not in ("coord", "word_num")}
        assert documented_shape_differences(fields) == [], "CAL's API changed; update the docs"
