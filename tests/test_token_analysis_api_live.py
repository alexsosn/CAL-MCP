"""Opt-in live check of cal_token_analysis_api with the user's own CAL API key (#403).

Skipped unless both CAL_MCP_LIVE_API_SMOKE=1 and CAL_API_KEY are set in the environment, so
normal and CI runs make no CAL request and need no key. When enabled it makes one tool call:
one getlex_api.php request (one unit of the key's daily quota; a transient 5xx is retried
once) through the real server, and checks
that CAL's answer parses and that the key appears nowhere in the result. Never store a key in
the repository, a workflow or a CI secret for this check.
"""

from __future__ import annotations

import importlib
import json
import os

import pytest
from mcp import Client

from cal_mcp.api_key import CAL_API_KEY_ENV, ApiKeySetting, ApiKeyStatus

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


async def test_one_live_word_analysis_through_the_api() -> None:
    setting = ApiKeySetting.from_environment(os.environ)
    assert setting.status is ApiKeyStatus.CONFIGURED
    assert setting.key is not None

    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(
            "cal_token_analysis_api", {"coordinate": "11200204", "word_index": 6}
        )

    # Check for the key before any assertion that could print the result, and keep it in no
    # local variable: pytest must never print it (also not with --showlocals).
    leaked = setting.key.header_value() in json.dumps(
        result.structured_content, ensure_ascii=False, default=str
    ) or any(setting.key.header_value() in getattr(item, "text", "") for item in result.content)
    assert not leaked, "the CAL API key appears in the tool result"
    assert result.is_error is False
    payload = result.structured_content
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
