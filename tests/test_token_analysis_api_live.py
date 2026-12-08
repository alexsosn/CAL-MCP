"""Opt-in live check of cal_token_analysis_api with the user's own CAL API key (#403).

Skipped unless both CAL_MCP_LIVE_API_SMOKE=1 and CAL_API_KEY are set in the environment, so
normal and CI runs make no CAL request and need no key. When enabled it makes one tool call:
one getlex_api.php request (one unit of the key's daily quota; a transient 5xx is retried
once) through the real server, and checks that CAL answers for the word, that the key appears
nowhere in the result, and that the analysis still has the shape CAL's guide documents. The
tool passes CAL's JSON on whatever its shape (D-031); a shape difference here means CAL's API
changed and docs/tools/token-analysis.md and tests/cal_api_documented_shape.py need updating.
Never store a key in the repository, a workflow or a CI secret for this check.
"""

from __future__ import annotations

import importlib
import json
import os
from typing import Any

import pytest
from cal_api_documented_shape import documented_shape_differences
from mcp import Client

from cal_mcp.api_key import CAL_API_KEY_ENV, ApiKeySetting, ApiKeyStatus, CalApiKey

ENABLED = os.environ.get("CAL_MCP_LIVE_API_SMOKE") == "1" and bool(
    os.environ.get(CAL_API_KEY_ENV, "").strip()
)

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        not ENABLED, reason="opt-in: set CAL_MCP_LIVE_API_SMOKE=1 and CAL_API_KEY to run"
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _call_without_leak(key: CalApiKey) -> tuple[bool, Any] | None:
    """Call the tool once; return (is_error, structured content), or None if the key leaked.

    The key stays inside its redacting CalApiKey object, so no frame holds it in plain text,
    and a leaked result is dropped before the caller fails (also with --showlocals).
    """
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(
            "cal_token_analysis_api", {"coordinate": "11200204", "word_index": 6}
        )
    leaked = key.header_value() in json.dumps(
        result.structured_content, ensure_ascii=False, default=str
    ) or any(key.header_value() in getattr(item, "text", "") for item in result.content)
    if leaked:
        return None
    return result.is_error, result.structured_content


async def test_one_live_word_analysis_through_the_api() -> None:
    setting = ApiKeySetting.from_environment(os.environ)
    assert setting.status is ApiKeyStatus.CONFIGURED
    assert setting.key is not None

    outcome = await _call_without_leak(setting.key)
    if outcome is None:
        pytest.fail("the CAL API key appears in the tool result")
    is_error, payload = outcome
    assert is_error is False
    assert isinstance(payload, dict)
    assert payload["status"] == "found"
    assert payload["analysis"]["type"] == "parse"
    quota = payload["quota"]
    assert isinstance(quota["units_remaining"], int)
    assert isinstance(quota["units_limit"], int)
    provenance = payload["provenance"]
    assert provenance["source_url"] == "https://cal.huc.edu/getlex.php?coord=11200204&word=6"
    assert provenance["api_url"].startswith("https://cal.huc.edu/getlex_api.php?")
    assert provenance["retrieved_via"] == "cal_json_api"
    differences = documented_shape_differences(payload["analysis"])
    assert differences == [], "CAL's API changed; update the docs and the documented shape"
