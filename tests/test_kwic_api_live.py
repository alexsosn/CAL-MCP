"""Opt-in live check of cal_kwic_api with the user's own CAL API key (#448).

Skipped unless CAL_MCP_LIVE_KWIC_API_SMOKE=1 and CAL_API_KEY are set, so normal and CI runs
make no CAL request and need no key. The key needs CAL's kwic scope. When enabled it makes three
requests (three units; a transient 5xx is retried once) and checks the fields CAL documented and
that the key appears nowhere in a result. A difference means CAL's API changed: update
docs/tools/concordance.md. Never store a key in the repository, a workflow or a CI secret.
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
        os.environ.get("CAL_MCP_LIVE_KWIC_API_SMOKE") != "1"
        or not os.environ.get(CAL_API_KEY_ENV, "").strip(),
        reason="opt-in: set CAL_MCP_LIVE_KWIC_API_SMOKE=1 and CAL_API_KEY to run",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_live_totals_and_hits_have_the_documented_fields() -> None:
    key = ApiKeySetting.from_environment(os.environ).key
    assert key is not None
    server_module = importlib.import_module("cal_mcp.server")
    arguments = {"lemma_key": "hd) R", "text_ids": ["54001"]}
    results = []
    statuses = []
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        for extra in (
            {"count_only": True},
            {},
            {"count_only": True, "text_ids": ["12200214"]},
        ):
            result = await client.call_tool("cal_kwic_api", {**arguments, **extra})
            payload = json.dumps(result.structured_content, ensure_ascii=False)
            if key.header_value() in payload:
                pytest.fail("the CAL API key appears in the tool result")
            assert result.is_error is False, payload
            assert result.structured_content is not None
            results.append(result.structured_content["kwic"])
            statuses.append(result.structured_content["status"])

    totals, page, unsearched = results
    fields = {"requested", "searched", "scope", "total", "counts", "text_status"}
    assert set(totals) == fields
    assert set(page) == fields | {"page", "pages", "hits"}
    assert page["total"] == totals["total"] > 0
    assert "hdh R" in totals["searched"]
    assert 1 <= len(page["hits"]) <= 100
    assert all(
        set(hit) == {"coord", "word_num", "lemma", "parsing", "variant_only", "line"}
        for hit in page["hits"]
    )
    assert totals["text_status"] == page["text_status"] == {"54001": "searched"}
    # Panamuwa, for which CAL stores no lines (R-140).
    assert statuses == ["found", "found", "not_searched"]
    assert unsearched["text_status"] == {"12200214": "no_text"}
