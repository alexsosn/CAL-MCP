"""Every tool refuses an argument it does not have (#456)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from mcp import Client

from cal_mcp.client import CalHttpClient
from cal_mcp.release_surface import CURRENT_PUBLIC_TOOLS
from cal_mcp.server import mcp

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("a rejected call must not reach the CAL client")

    monkeypatch.setattr(CalHttpClient, "fetch", refuse)


def _error(result: Any) -> dict[str, Any]:
    assert result.is_error is True
    assert isinstance(result.structured_content, dict)
    error = result.structured_content["error"]
    assert isinstance(error, dict)
    return error


async def test_every_input_schema_is_closed() -> None:
    async with Client(mcp, raise_exceptions=True) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == CURRENT_PUBLIC_TOOLS
    assert [t.name for t in tools if t.input_schema.get("additionalProperties") is not False] == []


async def test_every_tool_refuses_an_unknown_argument_before_any_request() -> None:
    async with Client(mcp, raise_exceptions=True) as client:
        for tool in (await client.list_tools()).tools:
            error = _error(await client.call_tool(tool.name, {"sorce": "secret-value"}))
            assert error["kind"] == "invalid_input", tool.name
            assert error["operation"] == tool.name
            assert error["upstream_reached"] is False
            assert error["retryable"] is False
            assert "sorce" in error["message"]
            assert "secret-value" not in str(error)
            for name in tool.input_schema.get("properties", {}):
                assert name in error["message"], (tool.name, name)


async def test_a_misspelled_option_beside_valid_arguments_is_refused() -> None:
    async with Client(mcp, raise_exceptions=True) as client:
        arguments = {"value": "מלכא", "target": "syriac"}
        error = _error(
            await client.call_tool("cal_convert_script", {**arguments, "sorce": "hebrew"})
        )
        assert "sorce" in error["message"]
        accepted = await client.call_tool("cal_convert_script", arguments)
    assert accepted.is_error is False
    # A successful result is repeated as compact JSON, an error as one readable line.
    assert json.loads(accepted.content[0].text) == accepted.structured_content
    assert "\n" not in accepted.content[0].text


async def test_an_error_keeps_its_readable_line() -> None:
    async with Client(mcp, raise_exceptions=True) as client:
        result = await client.call_tool("cal_text_page", {"file": "13250"})
    message = _error(result)["message"]
    assert result.content[0].text == f"cal_text_page: invalid_input: {message}"


async def test_long_and_many_unknown_names_are_cut() -> None:
    stray = {f"{'x' * 500}{number}": 1 for number in range(50)}
    async with Client(mcp, raise_exceptions=True) as client:
        error = _error(await client.call_tool("cal_convert_to_code", {"value": "mlk", **stray}))
    assert len(error["message"]) <= 500


async def test_request_metadata_is_not_an_argument() -> None:
    async with Client(mcp, raise_exceptions=True) as client:
        result = await client.call_tool(
            "cal_convert_to_code", {"value": "מלך"}, meta={"example.org/trace": "1"}
        )
    assert result.is_error is False
