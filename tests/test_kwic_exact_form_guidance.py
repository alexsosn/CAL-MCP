"""Issue #381: public KWIC guidance must distinguish omission from zero."""

from __future__ import annotations

import pytest
from mcp import Client

import cal_mcp.server as server_module


@pytest.mark.anyio
async def test_kwic_descriptions_distinguish_exact_form_counts() -> None:
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    dialect = " ".join((tools["cal_kwic_dialect"].description or "").split())
    texts = " ".join((tools["cal_kwic_texts"].description or "").split())
    assert "no exact count" in dialect
    assert "not zero" in dialect
    assert "requested_form_listed" in dialect
    assert "exact submitted key" in dialect
    assert "explicit zero" in dialect
    assert "no per-form summaries" in texts
    assert "exact-form count" in texts
    assert "requested_form_listed" in texts
    assert "not an exact-form count" in texts
