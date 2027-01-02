"""Opt-in live check of cal_compare_api with the user's own CAL API key.

Skipped unless CAL_MCP_LIVE_COMPARE_API_SMOKE=1 and CAL_API_KEY are set, so normal and CI runs
make no CAL request and need no key. It makes one request (one unit). A difference in the
documented names means that CAL's API changed: update docs/tools/comparison.md. Never store a
key in the repository, a workflow or a CI secret.
"""

import json
import os

import pytest
from mcp import Client

from cal_mcp.server import mcp


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.skipif(
    os.environ.get("CAL_MCP_LIVE_COMPARE_API_SMOKE") != "1"
    or not os.environ.get("CAL_API_KEY", "").strip(),
    reason="opt-in: set CAL_MCP_LIVE_COMPARE_API_SMOKE=1 and CAL_API_KEY",
)
async def test_genesis_comparison():
    async with Client(mcp, raise_exceptions=True) as client:
        result = await client.call_tool(
            "cal_compare_api", {"witness1": "540011", "witness2": "51001", "passages": "2201-2203"}
        )
    if os.environ["CAL_API_KEY"].strip() in json.dumps(result.structured_content):
        pytest.fail("CAL key disclosure")
    assert not result.is_error
    data = result.structured_content
    assert data["provenance"]["source_url"].startswith("https://cal.huc.edu/compare_api.php?")
    assert data["provenance"]["retrieved_at"]
    d = data["comparison"]
    assert [w["prefix"] for w in d["witnesses"]] == ["540011", "51001"]
    assert len(d["passages"]) == 3
    for i, p in enumerate(d["passages"], 1):
        assert p["lines"][0]["coord"] == f"540011220{i}"
        assert p["lines"][1]["coord"].startswith(f"51001220{i}")
        assert p["comparisons"][0]["pairs"]
        assert all(line["words"] and line["morphemes"] for line in p["lines"])
        pairs = p["comparisons"][0]["pairs"]
        assert {pair["status"] for pair in pairs} <= {"same_lemma", "form", "same_root", "moved"}
        assert all(set(gap) == {"base", "other"} for gap in p["comparisons"][0]["gaps"])
    assert set(d["totals"]["2"]) <= {
        "same_lemma",
        "form",
        "same_root",
        "moved",
        "unmatched_base",
        "unmatched_other",
    }
    assert data["status"] == "compared"
