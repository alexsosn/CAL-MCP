"""Small synthetic comparison records. No CAL text is stored here."""

import json
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest

from cal_mcp.api_key import ApiKeySetting, CalApiKeyInvalidError, CalApiKeyRequiredError
from cal_mcp.client import (
    CalClientConfig,
    CalHttpClient,
    CalRequest,
    CalResponse,
    CalSearchInterruptedError,
    CalUpstreamError,
)
from cal_mcp.compare_api import compare, selectors
from cal_mcp.errors import (
    CalInputError,
    CalParseError,
    CalRejectedInputError,
    classify_public_tool_error,
)

pytestmark = pytest.mark.anyio
SECRET = "cal_TESTONLYSECRETVALUE0123"
KEY = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})


@pytest.fixture
def anyio_backend():
    return "asyncio"


def answer():
    return {
        "witnesses": [{"prefix": "540011", "label": "A"}, {"prefix": "51001", "label": "B"}],
        "passages": [
            {
                "lines": [
                    {
                        "coord": coord,
                        "words": [{"form": "א"}],
                        "morphemes": [{"word": 0}],
                        "variants": [],
                    }
                    for coord in ("5400112201", "5100101071")
                ],
                "comparisons": [
                    {
                        "witness": 2,
                        "pairs": [{"base": 0, "other": 0, "status": "same_lemma"}],
                        "variants": [],
                        "gaps": [],
                    }
                ],
            }
        ],
        "totals": {"2": {"same_lemma": 1}},
        "extra": {"future": True},
    }


class Transport:
    def __init__(self, status=200):
        self.status = status
        self.payload = answer()
        self.requests = []

    async def __call__(self, request: CalRequest, config: CalClientConfig):
        self.requests.append(request)
        return CalResponse(
            status_code=self.status,
            url=f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}",
            body=json.dumps(self.payload).encode(),
            content_type="application/json",
            retrieved_at=datetime.now(UTC),
            units_remaining=5,
            units_limit=10,
        )


async def read(t, key=KEY):
    return await compare(CalHttpClient(transport=t), key, "540011", "51001", "2201:0107")


async def test_exact_request_and_json():
    t = Transport()
    result = await read(t)
    assert result["comparison"] == t.payload
    assert result["status"] == "compared"
    assert result["quota"]["units_remaining"] == 5
    assert result["provenance"]["retrieved_at"]
    assert (
        result["provenance"]["source_url"]
        == "https://cal.huc.edu/compare_api.php?witness1=540011&witness2=51001&passages=2201%3A0107"
    )
    assert len(t.requests) == 1 and t.requests[0].method == "GET"
    assert SECRET not in json.dumps(result)


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "01-51",
        "001-02",
        "02-01",
        "01-50,51",
        ",".join(["2201"] * 51),
        "1:2:3",
        "::",
        "1,,2",
        "1:",
        "١",
        "1&check=1",
        "1\n2",
        "1-2-3",
    ],
)
def test_bad_passages(value):
    with pytest.raises(CalInputError):
        selectors(["51001", "540011"], value)


def test_forms_and_limits():
    assert len(selectors(["51001", "540011"], "0001-0050")) == 50
    assert (
        selectors(["51001", "540011", "62001", "12345A"], "01:02:03:04, 07 08-09")[-1] == ["09"] * 4
    )
    for prefix in ("1234", "١٢٣٤٥", "12345?", "1" * 21):
        with pytest.raises(CalInputError):
            selectors(["51001", prefix], "01")


@pytest.mark.parametrize(
    "value,exc", [("", CalApiKeyRequiredError), ("bad key", CalApiKeyInvalidError)]
)
async def test_no_request(value, exc):
    t = Transport()
    with pytest.raises(exc):
        await read(t, ApiKeySetting.from_environment({"CAL_API_KEY": value}))
    assert not t.requests


@pytest.mark.parametrize(
    "mutation",
    ["order", "coordinate", "longer", "count", "index", "echo", "error", "pairs", "surrogate"],
)
async def test_drift(mutation):
    t = Transport()
    d = t.payload
    p = d["passages"][0]
    if mutation == "order":
        d["witnesses"].reverse()
    if mutation == "coordinate":
        p["lines"][1]["coord"] = "510019999"
    if mutation == "count":
        p["comparisons"].clear()
    if mutation == "index":
        p["comparisons"][0]["witness"] = True
    if mutation == "echo":
        d["extra"] = {SECRET: 1}
    if mutation == "error":
        d["error"] = "failure"
    if mutation == "longer":
        p["lines"][0]["coord"] += "XX"
    if mutation == "pairs":
        del p["comparisons"][0]["pairs"]
    if mutation == "surrogate":
        d["extra"] = "\ud800"
    with pytest.raises(CalParseError):
        await read(t)


async def test_passages_are_sent_as_given():
    t = Transport()
    passage = t.payload["passages"][0]
    passage["lines"][1]["coord"] = "5100122011"
    second = json.loads(json.dumps(passage).replace("2201", "2202"))
    t.payload["passages"].append(second)
    result = await compare(CalHttpClient(transport=t), KEY, "540011", "51001", "2201-2202")
    assert dict(t.requests[0].params)["passages"] == "2201-2202"
    assert result["comparison"] == t.payload


async def test_a_renamed_field_does_not_lose_the_answer():
    t = Transport()
    del t.payload["totals"]
    line = t.payload["passages"][0]["lines"][1]
    line["parts"] = line.pop("morphemes")
    assert (await read(t))["comparison"] == t.payload


async def test_missing_is_preserved():
    t = Transport()
    p = t.payload["passages"][0]
    p["lines"][1] = {"coord": "510010107", "missing": True}
    p["comparisons"] = [{"witness": 2, "not_comparable": True}]
    t.payload["totals"] = []
    result = await read(t)
    assert (result["status"], result["comparison"]) == ("not_compared", t.payload)


async def test_one_comparable_witness_is_enough():
    t = Transport()
    passage = t.payload["passages"][0]
    t.payload["witnesses"].append({"prefix": "62001", "label": "C"})
    passage["lines"].append({"coord": "620012201", "missing": True})
    passage["comparisons"].append({"witness": 3, "not_comparable": True})
    result = await compare(
        CalHttpClient(transport=t), KEY, "540011", "51001", "2201:0107:2201", "62001"
    )
    assert result["status"] == "compared"
    assert dict(t.requests[0].params)["witness3"] == "62001"


async def test_cal_reason_for_a_rejected_comparison_is_passed_on():
    t = Transport(400)
    t.payload = {"error": "bad passage"}
    with pytest.raises(CalRejectedInputError) as caught:
        await read(t)
    error = classify_public_tool_error("cal_compare_api", caught.value)
    assert (error.kind.value, error.retryable) == ("invalid_input", False)
    assert error.message == "CAL rejected the comparison: bad passage"


@pytest.mark.parametrize(
    ("status", "retryable", "fragment"),
    [
        (401, False, "cal_targum_parallel"),
        (403, False, "not public"),
        (429, False, "daily quota"),
        (500, False, "may still have used a unit"),
        (502, False, "may still have used a unit"),
    ],
)
async def test_upstream_errors(status, retryable, fragment):
    t = Transport(status)
    with pytest.raises(CalUpstreamError) as caught:
        await read(t)
    error = classify_public_tool_error("cal_compare_api", caught.value)
    assert len(t.requests) == 1 and error.status_code == status
    assert error.retryable is retryable and fragment in error.message
    assert SECRET not in str(error)


async def test_an_interrupted_comparison_is_not_repeated():
    requests = []

    async def transport(request, config):
        requests.append(request)
        raise TimeoutError

    with pytest.raises(CalSearchInterruptedError) as caught:
        await read(transport)
    error = classify_public_tool_error("cal_compare_api", caught.value)
    assert len(requests) == 1 and error.retryable is False
    assert "fewer passages" in error.message


async def test_the_fourth_witness_needs_the_third():
    t = Transport()
    with pytest.raises(CalInputError):
        await compare(CalHttpClient(transport=t), KEY, "51001", "540011", "2201", None, "62001")
    assert not t.requests


async def test_the_tool_passes_every_argument_on(monkeypatch):
    from mcp import Client

    import cal_mcp.server as server

    calls = []

    async def fake(client, setting, *args):
        calls.append(args)
        return {"status": "compared"}

    monkeypatch.setattr(server, "compare", fake)
    arguments = {f"witness{n}": f"5100{n}" for n in range(1, 5)} | {"passages": "0101"}
    async with Client(server.mcp, raise_exceptions=True) as client:
        assert not (await client.call_tool("cal_compare_api", arguments)).is_error
        tools = (await client.list_tools()).tools
    assert calls == [("51001", "51002", "0101", "51003", "51004")]
    description = " ".join(
        next(t.description for t in tools if t.name == "cal_compare_api").split()
    )
    for expected in ("cal_text_page", "missing", "not_comparable", "ask for a few"):
        assert expected in description
