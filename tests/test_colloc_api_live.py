"""Opt-in live check of cal_colloc_api with the user's own CAL API key (#454).

Skipped unless CAL_MCP_LIVE_COLLOC_API_SMOKE=1 and CAL_API_KEY are set, so normal and CI runs
make no CAL request and need no key. The key needs CAL's colloc scope. When enabled it makes one
request (one unit) and checks the fields CAL documented and that the key appears nowhere in the
result. A difference means CAL's API changed: update docs/tools/concordance.md. Never store a
key in the repository, a workflow or a CI secret.
"""

from __future__ import annotations

import importlib
import json
import os

import pytest
from mcp import Client

from cal_mcp.api_key import CAL_API_KEY_ENV, ApiKeySetting

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.environ.get("CAL_MCP_LIVE_COLLOC_API_SMOKE") != "1"
        or not os.environ.get(CAL_API_KEY_ENV, "").strip(),
        reason="opt-in: set CAL_MCP_LIVE_COLLOC_API_SMOKE=1 and CAL_API_KEY to run",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_live_matches_have_the_documented_fields() -> None:
    key = ApiKeySetting.from_environment(os.environ).key
    assert key is not None
    server_module = importlib.import_module("cal_mcp.server")
    arguments = {"words": [["mlk N"], ["swsy N", "rk$ N"]], "within": 30, "text_ids": ["54001"]}
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool("cal_colloc_api", arguments)
    payload = json.dumps(result.structured_content, ensure_ascii=False)
    if key.header_value() in payload:
        pytest.fail("the CAL API key appears in the tool result")
    assert result.is_error is False, payload
    assert result.structured_content is not None
    assert result.structured_content["status"] == "found"
    page = result.structured_content["collocations"]
    assert set(page) == {
        "requested",
        "searched",
        "scope",
        "within",
        "order",
        "total",
        "page",
        "pages",
        "hits",
        "text_status",
    }
    assert page["text_status"] == {"54001": "searched"}
    assert page["total"] >= 1
    for hit in page["hits"]:
        assert set(hit) == {"distance", "variant_only", "words", "lines"}
        assert 0 <= hit["distance"] <= 30
        assert len(hit["words"]) == 2
        assert all(
            set(word) == {"lemma", "coord", "word_num", "parsing", "variant_only"}
            for word in hit["words"]
        )
        assert all(set(line) == {"coord", "line"} for line in hit["lines"])
        assert {word["coord"] for word in hit["words"]} <= {line["coord"] for line in hit["lines"]}
