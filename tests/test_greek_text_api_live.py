"""Opt-in live check of cal_greek_text_api with the user's own CAL API key (#491).

Skipped unless CAL_MCP_LIVE_GREEK_TEXT_API_SMOKE=1 and CAL_API_KEY are set, so normal and CI
runs make no CAL request and need no key. The key needs CAL's kwic scope. When enabled it makes
six requests (six units) for coordinate layouts that a wrong rule would break, and checks that
the key appears nowhere in a result. A difference means CAL's API changed: update
docs/tools/syriac.md. Never store a key in the repository, a workflow or a CI secret.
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
        os.environ.get("CAL_MCP_LIVE_GREEK_TEXT_API_SMOKE") != "1"
        or not os.environ.get(CAL_API_KEY_ENV, "").strip(),
        reason="opt-in: set CAL_MCP_LIVE_GREEK_TEXT_API_SMOKE=1 and CAL_API_KEY to run",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_live_texts_have_the_documented_fields() -> None:
    key = ApiKeySetting.from_environment(os.environ).key
    assert key is not None
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        for book, chapter, first, last in (
            ("Psalms", 23, "G2027023001", "G2027023006"),
            ("Daniel", 1, "G20350010101", "G20350010121"),
            ("Bel", 1, "G20350020001", "G20350020022"),
            ("2 Peter", 1, "G3061101", "G3061121"),
            ("Jude", 1, "G30650101", "G30650125"),
            ("1 Kings", 7, "G201007011", "G201007511"),
        ):
            result = await client.call_tool(
                "cal_greek_text_api", {"book": book, "chapter": chapter}
            )
            payload = json.dumps(result.structured_content, ensure_ascii=False)
            if key.header_value() in payload:
                pytest.fail("the CAL API key appears in the tool result")
            assert result.is_error is False, payload
            assert result.structured_content is not None
            assert result.structured_content["status"] == "found"
            text = result.structured_content["text"]
            assert set(text) == {"requested", "truncated", "greek", "peshitta"}
            assert text["truncated"] is False
            assert (text["greek"][0]["coord"], text["greek"][-1]["coord"]) == (first, last)
            assert text["peshitta"]
            for line in (*text["greek"], *text["peshitta"]):
                assert set(line) == {"coord", "line"}
                assert line["line"].strip()
