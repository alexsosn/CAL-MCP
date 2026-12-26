"""cal_colloc_api: lemmas near one another, with the user's own CAL API key (#454, D-044).

The answers below are synthetic: they have the shape of CAL's answers (R-131) but are not
recorded responses. What the tool shares with cal_kwic_api is tested in test_kwic_api.py.
"""

from __future__ import annotations

import asyncio
import copy
import importlib
import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx2
import pytest
from mcp import Client

import cal_mcp.client as client_module
from cal_mcp.api_key import KEY_REQUEST, ApiKeySetting, CalApiKey, CalApiKeyRequiredError
from cal_mcp.client import (
    CalClientConfig,
    CalHttpClient,
    CalNetworkError,
    CalRequest,
    CalResponse,
    CalUpstreamError,
)
from cal_mcp.colloc_api import CollocApiService
from cal_mcp.errors import (
    CalInputError,
    CalParseError,
    CalRejectedInputError,
    classify_public_tool_error,
)

pytestmark = pytest.mark.anyio

SECRET = "cal_TESTONLYSECRETVALUE0123"
CONFIGURED = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})
OPERATION = "cal_colloc_api"
WORDS = [["mlk N"], ["swsy N", "rk$ N"]]
NEOFITI = {"text_ids": ["54001"]}
TOTALS: dict[str, Any] = {
    "requested": ["mlk N", "swsy N|rk$ N"],
    "searched": [["mlk N"], ["swsy N", "sws N", "rk$ N"]],
    "scope": ["54001"],
    "within": 5,
    "order": "either",
    "total": 1,
}
HITS: dict[str, Any] = {
    **TOTALS,
    "page": 1,
    "pages": 1,
    "hits": [
        {
            "distance": 2,
            "words": [
                {"lemma": "mlk N", "coord": "5400110101", "word_num": 4, "parsing": "mlk N03"},
                {"lemma": "swsy N", "coord": "5400110101", "word_num": 2, "parsing": "swsy N02"},
            ],
            "lines": [{"coord": "5400110101", "line": "synthetic line"}],
        }
    ],
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class RecordingTransport:
    def __init__(self, answer: object, status_code: int = 200) -> None:
        self.answer = answer
        self.status_code = status_code
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return CalResponse(
            status_code=self.status_code,
            url=f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}",
            body=json.dumps(self.answer).encode(),
            content_type="application/json; charset=utf-8",
            retrieved_at=datetime(2026, 12, 25, 21, 30, tzinfo=UTC),
            units_remaining=1999,
            units_limit=2000,
        )


def _service(answer: object, status_code: int = 200) -> tuple[CollocApiService, RecordingTransport]:
    transport = RecordingTransport(answer, status_code)
    client = CalHttpClient(config=CalClientConfig(retry_backoff_seconds=0), transport=transport)
    return CollocApiService(client, CONFIGURED), transport


async def test_one_search_is_sent_and_cals_answer_passed_on() -> None:
    service, transport = _service(HITS)
    result = (await service.search(WORDS, **NEOFITI)).to_dict()
    assert [(request.method, request.path) for request in transport.requests] == [
        ("GET", "colloc_api.php")
    ]
    assert transport.requests[0].params == (
        ("lemma1", "mlk N"),
        ("lemma2", "swsy N|rk$ N"),
        ("within", "5"),
        ("texts", "54001"),
    )
    assert result["status"] == "found"
    assert result["words"] == WORDS
    assert (result["within"], result["any_order"], result["page"]) == (5, True, 1)
    assert result["collocations"] == HITS
    assert result["quota"] == {"units_remaining": 1999, "units_limit": 2000}
    provenance = result["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["source_url"] == "https://cal.huc.edu/dKWIC.php?lemma=mlk+N"
    assert provenance["api_url"].startswith("https://cal.huc.edu/colloc_api.php?lemma1=mlk+N")
    assert provenance["retrieved_via"] == "cal_json_api"


async def test_every_option_reaches_cal() -> None:
    answer = {
        **TOTALS,
        "requested": ["mlk N", "byt N", "br N"],
        "scope": ["6"],
        "within": 50,
        "order": "forward",
    }
    service, transport = _service(answer)
    await service.search(
        [["mlk N"], ["byt N"], ["br N"]],
        within=50,
        any_order=False,
        dialect_id="6",
        count_only=True,
        include_xrefs=False,
    )
    assert transport.requests[0].params == (
        ("lemma1", "mlk N"),
        ("lemma2", "byt N"),
        ("lemma3", "br N"),
        ("within", "50"),
        ("order", "forward"),
        ("dialect", "6"),
        ("xrefs", "0"),
        ("count_only", "1"),
    )


@pytest.mark.parametrize(
    "words",
    [
        [],
        [["mlk N"]],
        [["mlk N"]] * 4,
        "mlk N",
        ["mlk N", "swsy N"],
        [["mlk N"], []],
        [["mlk N"], ["swsy"]],
        [["mlk N"], ["swsy N|rk$ N"]],
        [["mlk N"], ["swsy|rk$ N"]],
        [["mlk| N"], ["swsy N"]],
        [["|mlk N"], ["swsy N"]],
        [["mlk N"], ["swsy N", "swsy N"]],
        [["mlk N"], ["Tb N", "+b N"]],
        [["mlk N"], [f"{letter} N" for letter in "bgdhwzxyk"]],
        [["mlk N"], [5]],
    ],
)
async def test_invalid_words_make_no_request(words: Any) -> None:
    service, transport = _service(HITS)
    with pytest.raises(CalInputError):
        await service.search(words, **NEOFITI)
    assert transport.requests == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"within": 0},
        {"within": 51},
        {"within": True},
        {"within": "5"},
        {"dialect_id": "54"},
        {"page": 0},
        {"page": 2, "count_only": True},
    ],
)
async def test_invalid_options_make_no_request(arguments: dict[str, Any]) -> None:
    service, transport = _service(HITS)
    with pytest.raises(CalInputError):
        await service.search(WORDS, **{**NEOFITI, **arguments})
    assert transport.requests == []


async def test_the_same_word_may_stand_in_two_positions() -> None:
    service, _ = _service({**TOTALS, "requested": ["mlk N", "mlk N"]})
    result = await service.search([["mlk N"], ["mlk N"]], count_only=True, **NEOFITI)
    assert result.to_dict()["status"] == "found"


async def test_eight_alternatives_are_accepted() -> None:
    keys = [f"{letter} N" for letter in "bgdhwzxy"]
    service, transport = _service({**TOTALS, "requested": ["mlk N", "|".join(keys)]})
    await service.search([["mlk N"], keys], count_only=True, **NEOFITI)
    assert transport.requests[0].params[1] == ("lemma2", "|".join(keys))


async def test_cals_spelling_and_order_of_alternatives_are_accepted() -> None:
    service, _ = _service({**TOTALS, "requested": ["hd) P", "+b N|mlk N"]})
    await service.search([["hd) R"], ["mlk N", "Tb N"]], count_only=True, **NEOFITI)


@pytest.mark.parametrize(
    "change",
    [
        {"requested": ["mlk N"]},
        {"requested": "mlk N"},
        {"requested": ["mlk N", "swsy N"]},
        {"requested": ["swsy N|rk$ N", "mlk N"]},
        {"requested": ["mlk N", None]},
        {"within": 6},
        {"within": None},
        {"within": True},
        {"order": "forward"},
        {"scope": ["54002"]},
        {"page": 2},
        {"total": 0},
        {"total": None},
        {"hits": []},
        {"hits": None},
    ],
)
async def test_an_answer_to_another_question_fails(change: dict[str, Any]) -> None:
    service, _ = _service({**HITS, **change})
    with pytest.raises(CalParseError):
        await service.search(WORDS, **NEOFITI)


async def test_nothing_nearby_differs_from_an_unknown_lemma() -> None:
    service, _ = _service({**HITS, "total": 0, "pages": 0, "hits": []})
    assert (await service.search(WORDS, **NEOFITI)).to_dict()["status"] == "no_hits"

    unsearched = {**HITS, "total": 0, "hits": [], "text_status": {"54001": "not_lemmatized"}}
    service, _ = _service(unsearched)
    result = (await service.search(WORDS, **NEOFITI)).to_dict()
    assert (result["status"], result["collocations"]) == ("not_searched", unsearched)

    error = {"error": "no lexicon entry and no hits for 'zzzzq N'"}
    service, _ = _service(error, 404)
    result = (await service.search([["mlk N"], ["zzzzq N"]], **NEOFITI)).to_dict()
    assert (result["status"], result["collocations"]) == ("not_found", error)


async def test_a_mistyped_alternative_and_new_fields_are_passed_on() -> None:
    answer = {**HITS, "not_in_lexicon": ["rk$ N"], "added_later": {"a": [1]}}
    service, _ = _service(answer)
    assert (await service.search(WORDS, **NEOFITI)).collocations == answer


async def test_cals_reason_for_a_refused_search_reaches_the_caller() -> None:
    service, transport = _service({"error": "every word is too common"}, 400)
    with pytest.raises(CalRejectedInputError) as caught:
        await service.search(WORDS, **NEOFITI)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.kind.value == "invalid_input"
    assert "too common" in public.message
    assert len(transport.requests) == 1


async def test_an_echoed_key_never_leaves_the_server() -> None:
    service, _ = _service({**HITS, "note": SECRET})
    with pytest.raises(CalParseError) as caught:
        await service.search(WORDS, **NEOFITI)
    assert SECRET not in str(caught.value)


async def test_a_caller_cannot_alter_the_cached_answer() -> None:
    service, transport = _service(copy.deepcopy(HITS))
    first = await service.search(WORDS, **NEOFITI)
    first.collocations["hits"].clear()
    second = await service.search(WORDS, **NEOFITI)
    assert second.collocations == HITS
    assert second.to_dict()["quota"] is None
    assert len(transport.requests) == 1


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(401, "CAL_API_KEY"), (403, "colloc endpoint"), (429, "quota")],
)
async def test_refusals_are_not_retried(status_code: int, expected: str) -> None:
    service, transport = _service({"error": "no"}, status_code)
    with pytest.raises(CalUpstreamError) as caught:
        await service.search(WORDS, **NEOFITI)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert expected in public.message
    assert "word-analysis" not in public.message
    assert public.retryable is False
    assert len(transport.requests) == 1


@pytest.mark.parametrize("status_code", [500, 502, 504])
async def test_a_search_that_failed_at_cal_is_not_repeated(status_code: int) -> None:
    service, transport = _service({"error": "no"}, status_code)
    with pytest.raises(CalUpstreamError):
        await service.search(WORDS, **NEOFITI)
    assert len(transport.requests) == 1


async def test_a_timed_out_search_is_not_repeated() -> None:
    service, transport = _service(httpx2.ReadTimeout("slow"))
    with pytest.raises(CalNetworkError) as caught:
        await service.search(WORDS, **NEOFITI)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.retryable is False
    assert len(transport.requests) == 1


async def test_the_key_and_a_longer_timeout_reach_this_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # One search over all Syriac took CAL 32 seconds (R-131).
    seen: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=HITS)

    transport = client_module._Httpx2Transport(CalClientConfig(), api_key=CalApiKey(SECRET))
    await transport._client.aclose()
    transport._client = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    client = CalHttpClient(transport=transport)
    await CollocApiService(client, CONFIGURED).search(WORDS, **NEOFITI)
    await transport._client.aclose()
    assert seen[0].headers["X-API-Key"] == SECRET
    assert SECRET not in str(seen[0].url)
    assert "lemma2=swsy%20N%7Crk%24%20N" in str(seen[0].url).replace("+", "%20")
    assert seen[0].extensions["timeout"]["read"] == 50.0


async def test_the_total_timeout_covers_a_slow_search(monkeypatch: pytest.MonkeyPatch) -> None:
    limits: list[float] = []
    real = asyncio.timeout

    def record(seconds: float) -> Any:
        limits.append(seconds)
        return real(seconds)

    monkeypatch.setattr(client_module.asyncio, "timeout", record)
    service, _ = _service(HITS)
    await service.search(WORDS, **NEOFITI)
    assert limits == [55.0]


@pytest.mark.parametrize("path", ["kwic_api.php", "colloc_api.php"])
async def test_longer_configured_timeouts_are_kept(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    config = CalClientConfig(read_timeout_seconds=80.0, total_timeout_seconds=90.0)
    seen: list[httpx2.Request] = []
    totals: list[float] = []
    real = asyncio.timeout

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={})

    def record(seconds: float) -> Any:
        totals.append(seconds)
        return real(seconds)

    transport = client_module._Httpx2Transport(config, api_key=CalApiKey(SECRET))
    await transport._client.aclose()
    transport._client = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    monkeypatch.setattr(client_module.asyncio, "timeout", record)
    client = CalHttpClient(config=config, transport=transport)
    await client.fetch(
        CalRequest(method="GET", path=path), parser=lambda response: None, cache_namespace="t"
    )
    await transport._client.aclose()
    assert seen[0].extensions["timeout"]["read"] == 80.0
    assert totals == [90.0]


def test_the_missing_key_message_and_request_cover_the_endpoint() -> None:
    public = classify_public_tool_error(OPERATION, CalApiKeyRequiredError())
    assert public is not None
    assert "cal_kwic_texts" in public.message
    assert "colloc" in KEY_REQUEST["email_body"]


async def test_the_tool_passes_every_argument_on(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeResult:
        def to_dict(self) -> dict[str, object]:
            return {"status": "found"}

    async def search(self: object, words: object, **arguments: object) -> FakeResult:
        seen.update(arguments, words=words)
        return FakeResult()

    monkeypatch.setattr(CollocApiService, "search", search)
    arguments = {
        "words": WORDS,
        "within": 7,
        "any_order": False,
        "dialect_id": "54",
        "text_ids": None,
        "count_only": False,
        "include_xrefs": False,
        "page": 3,
    }
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, arguments)
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert result.structured_content == {"status": "found"}
    assert seen == arguments
    description = tools[OPERATION].description or ""
    assert len(description) <= 2000
    assert "ask the user" in description
