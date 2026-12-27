"""cal_kwic_api: CAL's JSON concordance search with the user's own key (#448, D-043).

The answers below are synthetic: they have the shape of CAL's answers (R-127) but are not
recorded responses.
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
from cal_mcp.api_key import (
    KEY_REQUEST,
    ApiKeySetting,
    CalApiKey,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import (
    CalClientConfig,
    CalContentError,
    CalHttpClient,
    CalNetworkError,
    CalRequest,
    CalResponse,
    CalUpstreamError,
)
from cal_mcp.errors import (
    CalInputError,
    CalParseError,
    CalRejectedInputError,
    classify_public_tool_error,
)
from cal_mcp.kwic_api import KwicApiService

RETRIEVED_AT = datetime(2026, 12, 25, 17, 0, tzinfo=UTC)
SECRET = "cal_TESTONLYSECRETVALUE0123"
CONFIGURED = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})
OPERATION = "cal_kwic_api"

TOTALS: dict[str, Any] = {
    "requested": "hd) R",
    "searched": ["hd) R", "hdh R"],
    "scope": ["54001"],
    "total": 127,
    "counts": {"hd) R": 0, "hdh R": 127},
}
HITS: dict[str, Any] = {
    **TOTALS,
    "page": 1,
    "pages": 2,
    "hits": [
        {
            "coord": "5400113151",
            "word_num": 8,
            "lemma": ["hdh R"],
            "parsing": "hdh P01",
            "line": "synthetic line",
        }
    ],
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _answer(
    payload: object,
    *,
    status_code: int = 200,
    content_type: str = "application/json; charset=utf-8",
) -> CalResponse:
    return CalResponse(
        status_code=status_code,
        url="https://cal.huc.edu/kwic_api.php",
        body=payload if isinstance(payload, bytes) else json.dumps(payload).encode(),
        content_type=content_type,
        retrieved_at=RETRIEVED_AT,
        units_remaining=1999,
        units_limit=2000,
    )


class RecordingTransport:
    def __init__(self, *answers: CalResponse | Exception) -> None:
        self.answers = list(answers)
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        answer = self.answers[min(len(self.requests), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        url = f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}"
        return CalResponse(
            status_code=answer.status_code,
            url=url,
            body=answer.body,
            content_type=answer.content_type,
            retrieved_at=answer.retrieved_at,
            units_remaining=answer.units_remaining,
            units_limit=answer.units_limit,
        )


def _client(transport: RecordingTransport) -> CalHttpClient:
    now = [1000.0]

    async def sleep(seconds: float) -> None:
        now[0] += seconds

    return CalHttpClient(
        config=CalClientConfig(retry_backoff_seconds=0),
        transport=transport,
        clock=lambda: now[0],
        sleep=sleep,
    )


def _service(*answers: CalResponse | Exception) -> tuple[KwicApiService, RecordingTransport]:
    transport = RecordingTransport(*answers)
    return KwicApiService(_client(transport), CONFIGURED), transport


# --- requests --------------------------------------------------------------------------


@pytest.mark.anyio
async def test_text_search_sends_one_request_and_passes_cals_answer_on() -> None:
    service, transport = _service(_answer(HITS))
    result = (await service.search("hd) R", text_ids=["54001"])).to_dict()

    params = (("lemma", "hd) R"), ("texts", "54001"))
    assert transport.requests == [CalRequest(method="GET", path="kwic_api.php", params=params)]
    assert result == {
        "status": "found",
        "lemma_key": "hd) R",
        "dialect_id": None,
        "text_ids": ["54001"],
        "count_only": False,
        "include_xrefs": True,
        "page": 1,
        "kwic": HITS,
        "quota": {"units_remaining": 1999, "units_limit": 2000},
        "provenance": {
            "source": "CAL",
            "source_url": "https://cal.huc.edu/dKWIC.php?lemma=hd%29+R",
            "api_url": f"https://cal.huc.edu/kwic_api.php?{urlencode(params)}",
            "retrieved_via": "cal_json_api",
            "retrieved_at": RETRIEVED_AT.isoformat(),
        },
    }


@pytest.mark.anyio
async def test_every_option_reaches_cal() -> None:
    service, transport = _service(
        _answer({**HITS, "requested": "mlk N", "scope": ["6"], "page": 3})
    )
    await service.search("mlk N", dialect_id="6", include_xrefs=False, page=3)
    assert transport.requests[0].params == (
        ("lemma", "mlk N"),
        ("dialect", "6"),
        ("xrefs", "0"),
        ("page", "3"),
    )


@pytest.mark.anyio
async def test_count_only_returns_the_totals_and_no_page() -> None:
    service, transport = _service(_answer(TOTALS))
    result = (await service.search("hd) R", text_ids=["54001"], count_only=True)).to_dict()
    assert transport.requests[0].params[-1] == ("count_only", "1")
    assert result["kwic"] == TOTALS
    assert result["page"] is None


@pytest.mark.anyio
async def test_eight_texts_are_joined_by_spaces() -> None:
    ids = [f"5400{n}" for n in range(1, 9)]
    service, transport = _service(_answer({**TOTALS, "scope": ids}))
    await service.search("hd) R", text_ids=ids, count_only=True)
    assert transport.requests[0].params[1] == ("texts", " ".join(ids))


@pytest.mark.anyio
@pytest.mark.parametrize(
    "key",
    ["+b N", "Tb N", "(bd#2 V", "kl P", "y$w( PN", "w_ c", "$th b", "mn@(lm X"]
    # CAL's KWIC search accepts these too (R-124), and so do the keyless KWIC tools.
    + ["m%x% N", "byt_lxm GN", "bwlbrK PN"],
)
async def test_cal_keys_are_sent_unchanged(key: str) -> None:
    service, transport = _service(_answer({**TOTALS, "requested": key, "scope": ["53"]}))
    await service.search(key, dialect_id="53", count_only=True)
    assert transport.requests[0].params[0] == ("lemma", key)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"dialect_id": "6", "text_ids": ["54001"]},
        {"text_ids": []},
        {"text_ids": [f"5400{n}" for n in range(1, 10)]},
        {"text_ids": ["54001", "54001"]},
        {"text_ids": ["5400"]},
        {"text_ids": "54001"},
        {"dialect_id": "5"},
        {"dialect_id": "530"},
        {"dialect_id": "٥٣"},
        {"dialect_id": 53},
        {"dialect_id": "53", "page": 0},
        {"dialect_id": "53", "page": True},
        {"dialect_id": "53", "page": 2, "count_only": True},
    ],
)
async def test_invalid_scope_or_page_makes_no_request(arguments: dict[str, Any]) -> None:
    service, transport = _service(_answer(TOTALS))
    with pytest.raises(CalInputError):
        await service.search("hd) R", **arguments)
    assert transport.requests == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "key", ["mlk", "", " mlk N", "mlk  N", "mlk N&dialect=6", "ܡܠܟ N", "m" * 300 + " N"]
)
async def test_invalid_lemma_key_makes_no_request(key: str) -> None:
    service, transport = _service(_answer(TOTALS))
    with pytest.raises(CalInputError):
        await service.search(key, dialect_id="6")
    assert transport.requests == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("value", "error"), [(None, CalApiKeyRequiredError), ("has space", CalApiKeyInvalidError)]
)
async def test_without_a_usable_key_no_request_is_made(
    value: str | None, error: type[Exception]
) -> None:
    transport = RecordingTransport(_answer(TOTALS))
    setting = ApiKeySetting.from_environment({} if value is None else {"CAL_API_KEY": value})
    with pytest.raises(error):
        await KwicApiService(_client(transport), setting).search("mlk N", dialect_id="6")
    assert transport.requests == []


# --- answers ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_unknown_fields_and_values_are_passed_on() -> None:
    payload = {**copy.deepcopy(HITS), "note": {"new": [1, None]}}
    payload["hits"][0]["script"] = "x"
    service, _ = _service(_answer(payload))
    result = await service.search("hd) R", text_ids=["54001"])
    assert result.to_dict()["kwic"] == payload


@pytest.mark.anyio
async def test_dialect_7_is_answered_as_its_three_dialects() -> None:
    payload = {**TOTALS, "scope": ["70", "71", "72"]}
    service, _ = _service(_answer(payload))
    result = await service.search("hd) R", dialect_id="7", count_only=True)
    assert result.to_dict()["dialect_id"] == "7"
    assert result.kwic["scope"] == ["70", "71", "72"]


@pytest.mark.anyio
async def test_a_page_after_the_last_has_no_hits() -> None:
    payload = {**HITS, "page": 99, "hits": []}
    service, _ = _service(_answer(payload))
    result = (await service.search("hd) R", text_ids=["54001"], page=99)).to_dict()
    assert (result["status"], result["page"], result["kwic"]) == ("found", 99, payload)


@pytest.mark.anyio
async def test_zero_occurrences_are_distinct_from_an_unknown_lemma() -> None:
    service, _ = _service(_answer({**TOTALS, "total": 0, "counts": {"hd) R": 0}}))
    result = await service.search("hd) R", text_ids=["54001"], count_only=True)
    assert result.to_dict()["status"] == "no_hits"

    body = {"error": "no such lemma"}
    service, transport = _service(_answer(body, status_code=404))
    first = (await service.search("zzq N", dialect_id="6")).to_dict()
    second = (await service.search("zzq N", dialect_id="6")).to_dict()
    assert first["status"] == second["status"] == "not_found"
    assert first["kwic"] == body
    # A 404 costs a unit, so a repeated question is answered from the cache.
    assert len(transport.requests) == 1
    assert (first["quota"] is None, second["quota"] is None) == (False, True)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("sent", "echoed"), [("Tb N", "+b N"), ("+b N", "Tb N"), ("kl P", "kl R"), ("$th n", "$th b")]
)
async def test_cals_two_spellings_of_one_key_are_the_same_lemma(sent: str, echoed: str) -> None:
    service, _ = _service(_answer({**TOTALS, "requested": echoed, "scope": ["53"]}))
    result = await service.search(sent, dialect_id="53", count_only=True)
    assert result.to_dict()["lemma_key"] == sent


@pytest.mark.anyio
@pytest.mark.parametrize(
    "change",
    [
        {"requested": "hdh R"},
        {"requested": "hd) A"},
        {"requested": None},
        {"scope": ["54002"]},
        {"scope": []},
        {"scope": None},
        {"scope": "54001"},
        {"page": 2},
        {"hits": None},
        {"hits": {}},
        {"hits": []},
        {"total": 0},
        {"total": None},
        {"total": -1},
        {"total": True},
        {"total": "127"},
    ],
)
async def test_an_answer_to_another_question_fails(change: dict[str, Any]) -> None:
    service, _ = _service(_answer({**HITS, **change}))
    with pytest.raises(CalParseError):
        await service.search("hd) R", text_ids=["54001"])


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("dialect_id", "scope"),
    [
        ("6", ["53"]),
        ("7", ["70", "53"]),
        ("7", ["74"]),
        ("7", ["70", "74"]),
        ("53", ["54"]),
        ("53", ["530"]),
        ("53", []),
        ("53", None),
    ],
)
async def test_an_answer_about_another_dialect_fails(dialect_id: str, scope: object) -> None:
    service, _ = _service(_answer({**TOTALS, "scope": scope}))
    with pytest.raises(CalParseError):
        await service.search("hd) R", dialect_id=dialect_id, count_only=True)


@pytest.mark.anyio
async def test_all_requested_texts_may_be_left_out_of_an_empty_result() -> None:
    # CAL leaves restricted texts out; an empty scope is only plausible with a total of 0.
    service, _ = _service(_answer({**TOTALS, "scope": [], "total": 0}))
    result = await service.search("hd) R", text_ids=["54001"], count_only=True)
    assert result.to_dict()["status"] == "no_hits"


@pytest.mark.anyio
async def test_a_page_without_hits_fails_but_totals_need_none() -> None:
    service, _ = _service(_answer(TOTALS))
    with pytest.raises(CalParseError):
        await service.search("hd) R", text_ids=["54001"])
    result = await service.search("hd) R", text_ids=["54001"], count_only=True)
    assert result.to_dict()["status"] == "found"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"[]",
        b"<b>Warning</b>{}",
        b'{"total": NaN}',
        b'{"a":1,"a":2}',
        b"\xff{}",
        b'{"a":' + b"[" * 900 + b"]" * 900 + b"}",
        json.dumps({**HITS, "note": "\ud800"}).encode(),
    ],
)
async def test_malformed_json_fails(body: bytes) -> None:
    service, _ = _service(_answer(body))
    with pytest.raises(CalParseError):
        await service.search("hd) R", text_ids=["54001"])


@pytest.mark.anyio
async def test_html_answer_fails() -> None:
    service, _ = _service(_answer(b"<html></html>", content_type="text/html"))
    with pytest.raises(CalContentError):
        await service.search("hd) R", text_ids=["54001"])


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [200, 400, 404])
async def test_an_echoed_key_never_leaves_the_server(status_code: int) -> None:
    payload = {**HITS, "error": f"key {SECRET}"}
    service, _ = _service(_answer(payload, status_code=status_code))
    with pytest.raises(CalParseError) as caught:
        await service.search("hd) R", text_ids=["54001"])
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert SECRET not in json.dumps(public.to_dict())


@pytest.mark.anyio
async def test_a_caller_cannot_alter_the_cached_answer() -> None:
    service, transport = _service(_answer(HITS))
    first = await service.search("hd) R", text_ids=["54001"])
    first.kwic["hits"].clear()
    second = (await service.search("hd) R", text_ids=["54001"])).to_dict()
    assert second["kwic"] == HITS
    assert second["quota"] is None
    assert len(transport.requests) == 1


# --- errors ----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_cals_reason_for_a_400_reaches_the_caller() -> None:
    service, transport = _service(_answer({"error": "bad dialect"}, status_code=400))
    with pytest.raises(CalRejectedInputError) as caught:
        await service.search("mlk N", dialect_id="99")
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.kind.value == "invalid_input"
    assert public.upstream_reached is True
    assert "bad dialect" in public.message
    assert len(transport.requests) == 1


@pytest.mark.anyio
async def test_a_400_without_cals_error_text_fails_as_drift() -> None:
    service, _ = _service(_answer({"message": "?"}, status_code=400))
    with pytest.raises(CalParseError):
        await service.search("mlk N", dialect_id="99")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(401, "CAL_API_KEY"), (403, "kwic"), (429, "quota")],
)
async def test_refusals_are_not_retried_and_name_no_word_analysis_page(
    status_code: int, expected: str
) -> None:
    service, transport = _service(_answer(b"", status_code=status_code))
    with pytest.raises(CalUpstreamError) as caught:
        await service.search("mlk N", dialect_id="6")
    assert len(transport.requests) == 1
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.retryable is False
    assert expected in public.message
    assert "word-analysis" not in public.message
    assert "cal_token_analysis" not in public.message
    # Not cut off by the public message limit.
    assert len(public.message) < 500


def test_missing_key_message_names_the_keyless_searches() -> None:
    public = classify_public_tool_error(OPERATION, CalApiKeyRequiredError())
    assert public is not None
    assert public.key_request == KEY_REQUEST
    assert "cal_kwic_texts" in public.message
    assert "cal_token_analysis" not in public.message
    assert "kwic" in KEY_REQUEST["email_body"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("error", "advice"),
    [
        (TimeoutError(), "a few texts"),
        (httpx2.ReadTimeout("slow"), "a few texts"),
        (httpx2.ReadError("reset"), "connection"),
        (httpx2.RemoteProtocolError("closed"), "connection"),
    ],
)
async def test_a_search_cut_off_after_it_was_sent_is_not_repeated(
    error: Exception, advice: str
) -> None:
    service, transport = _service(error, _answer(HITS))
    with pytest.raises(CalNetworkError, match=advice) as caught:
        await service.search("mlk N", dialect_id="6")
    assert len(transport.requests) == 1
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert (public.kind.value, public.retryable) == ("network", False)


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [500, 502, 504])
async def test_a_search_that_failed_at_cal_is_not_repeated(status_code: int) -> None:
    service, transport = _service(_answer(b"", status_code=status_code), _answer(HITS))
    with pytest.raises(CalUpstreamError) as caught:
        await service.search("mlk N", dialect_id="6")
    assert len(transport.requests) == 1
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert (public.status_code, public.retryable) == (status_code, False)
    assert "may still have used a unit" in public.message


@pytest.mark.anyio
async def test_an_unavailable_service_stays_retryable() -> None:
    service, transport = _service(_answer(b"", status_code=503))
    with pytest.raises(CalUpstreamError) as caught:
        await service.search("mlk N", dialect_id="6")
    assert len(transport.requests) == 2
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.retryable is True


@pytest.mark.anyio
async def test_an_interrupted_word_analysis_is_still_retried() -> None:
    transport = RecordingTransport(httpx2.ReadError("reset"), _answer({}))
    await _client(transport).fetch(
        CalRequest(method="GET", path="getlex_api.php"),
        parser=lambda response: response,
        cache_namespace="test",
    )
    assert len(transport.requests) == 2


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [httpx2.ConnectTimeout("no"), httpx2.ConnectError("no"), _answer(b"", status_code=503)],
)
async def test_other_transient_failures_are_retried_once(
    failure: CalResponse | Exception,
) -> None:
    service, transport = _service(failure, _answer(HITS))
    result = await service.search("hd) R", text_ids=["54001"])
    assert result.to_dict()["status"] == "found"
    assert len(transport.requests) == 2


@pytest.mark.anyio
async def test_word_analysis_400_keeps_its_ordinary_error() -> None:
    transport = RecordingTransport(_answer({"error": "bad"}, status_code=400))
    with pytest.raises(CalUpstreamError):
        await _client(transport).fetch(
            CalRequest(method="GET", path="getlex_api.php"),
            parser=lambda response: response,
            cache_namespace="test",
        )


# --- transport and server --------------------------------------------------------------


@pytest.mark.anyio
async def test_transport_sends_the_key_waits_longer_and_reads_the_400(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            400,
            headers={"Content-Type": "application/json"},
            content=b'{"error":"bad lemma"}',
            request=request,
        )

    original = httpx2.AsyncClient
    mock = httpx2.MockTransport(handler)
    monkeypatch.setattr(
        client_module.httpx2, "AsyncClient", lambda **kwargs: original(transport=mock, **kwargs)
    )
    config = CalClientConfig()
    transport = client_module._Httpx2Transport(config, api_key=CalApiKey(SECRET))
    try:
        kwic = await transport(
            CalRequest(method="GET", path="kwic_api.php", params=(("lemma", "hd) R"),)), config
        )
        word = await transport(CalRequest(method="GET", path="getlex_api.php"), config)
    finally:
        await transport.aclose()
    assert seen[0].headers["x-api-key"] == SECRET
    assert seen[0].url.params["lemma"] == "hd) R"
    assert (kwic.body, word.body) == (b'{"error":"bad lemma"}', b"")
    assert seen[0].extensions["timeout"]["read"] == 30.0
    assert seen[1].extensions["timeout"]["read"] == 10.0


@pytest.mark.anyio
async def test_total_timeout_covers_a_slow_search() -> None:
    recorded: list[float | None] = []
    original = asyncio.timeout

    def recording_timeout(delay: float | None) -> asyncio.Timeout:
        recorded.append(delay)
        return original(delay)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(client_module.asyncio, "timeout", recording_timeout)
        client = _client(RecordingTransport(_answer(HITS)))
        await KwicApiService(client, CONFIGURED).search("hd) R", text_ids=["54001"])
        await client.fetch(
            CalRequest(method="GET", path="getlex_api.php"),
            parser=lambda response: response,
            cache_namespace="test",
        )
    assert recorded == [35.0, 15.0]


@pytest.mark.anyio
async def test_tool_without_a_key_answers_with_key_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CAL_API_KEY", raising=False)
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, {"lemma_key": "mlk N", "dialect_id": "6"})
    assert result.is_error is True
    assert result.structured_content is not None
    error = result.structured_content["error"]
    assert error["kind"] == "api_key_required"
    assert error["upstream_reached"] is False
    assert error["key_request"] == dict(KEY_REQUEST)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("arguments", "params"),
    [
        (
            {"text_ids": ["54001"], "count_only": True, "include_xrefs": False},
            (("texts", "54001"), ("xrefs", "0"), ("count_only", "1")),
        ),
        ({"dialect_id": "53", "page": 2}, (("dialect", "53"), ("page", "2"))),
    ],
)
async def test_tool_passes_every_argument_on(
    monkeypatch: pytest.MonkeyPatch,
    arguments: dict[str, Any],
    params: tuple[tuple[str, str], ...],
) -> None:
    monkeypatch.setenv("CAL_API_KEY", SECRET)
    server_module = importlib.import_module("cal_mcp.server")
    scope = arguments.get("text_ids") or [arguments["dialect_id"]]
    transport = RecordingTransport(_answer({**HITS, "scope": scope, "page": 2}))
    monkeypatch.setattr(server_module, "CalHttpClient", lambda **_: _client(transport))
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, {"lemma_key": "hd) R", **arguments})
    assert result.is_error is False
    assert [request.params for request in transport.requests] == [(("lemma", "hd) R"), *params)]


# --- fixes from the review before 0.6.0 ------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize("dialect_id", ["1", "2", "3"])
async def test_one_digit_dialects_of_the_keyless_tool_are_explained(dialect_id: str) -> None:
    # cal_kwic_dialects lists these ids, but CAL's API refuses them (R-130).
    service, transport = _service(_answer(TOTALS))
    with pytest.raises(CalInputError, match="cal_kwic_dialects") as caught:
        await service.search("mlk N", dialect_id=dialect_id)
    assert "text_ids" in str(caught.value)
    assert transport.requests == []


@pytest.mark.anyio
async def test_a_page_within_the_result_must_have_hits() -> None:
    service, _ = _service(_answer({**HITS, "page": 2, "pages": 2, "hits": []}))
    with pytest.raises(CalParseError):
        await service.search("hd) R", text_ids=["54001"], page=2)


@pytest.mark.anyio
@pytest.mark.parametrize("page", [100_001, 10**30])
async def test_an_absurd_page_makes_no_request(page: int) -> None:
    service, transport = _service(_answer(HITS))
    with pytest.raises(CalInputError):
        await service.search("hd) R", text_ids=["54001"], page=page)
    assert transport.requests == []


@pytest.mark.anyio
async def test_an_empty_reason_for_a_400_fails_as_drift() -> None:
    service, _ = _service(_answer({"error": " "}, status_code=400))
    with pytest.raises(CalParseError):
        await service.search("mlk N", dialect_id="99")


@pytest.mark.anyio
async def test_an_error_with_status_200_is_not_called_another_lemma() -> None:
    service, _ = _service(_answer({"error": "Server busy"}))
    with pytest.raises(CalParseError, match="an error with status 200"):
        await service.search("mlk N", dialect_id="53")


@pytest.mark.anyio
async def test_a_cancelled_search_is_not_sent_again_for_another_caller() -> None:
    sent = asyncio.Event()
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        sent.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    service = KwicApiService(CalHttpClient(transport=transport), CONFIGURED)
    first = asyncio.create_task(service.search("mlk N", dialect_id="6", count_only=True))
    await sent.wait()
    second = asyncio.create_task(service.search("mlk N", dialect_id="6", count_only=True))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first
    with pytest.raises(CalNetworkError) as caught:
        await asyncio.wait_for(second, 5)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.retryable is False
    assert len(requests) == 1


@pytest.mark.anyio
async def test_the_tool_text_fits_clients_that_cut_long_descriptions() -> None:
    server_module = importlib.import_module("cal_mcp.server")
    # Claude Code cuts server instructions at 4096 characters, so the credit rule comes first.
    opening = server_module.mcp.instructions[:1000]
    assert "credit the Comprehensive Aramaic Lexicon" in opening
    assert "Do not crawl, prefetch, or mirror CAL" in opening
    async with Client(server_module.mcp) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    description = tools[OPERATION].description or ""
    assert len(description) <= 2000
    # How to name the text of a hit, and what CAL's marks mean (#459).
    for expected in ("cal_text_catalogue", "category_id", "broken text", "unclear letter"):
        assert expected in description
    # The codes are in the schema, which is not cut.
    for name in (OPERATION, "cal_colloc_api"):
        codes = tools[name].input_schema["properties"]["dialect_id"]["description"]
        for expected in ("11 Halaf", "31 Ezra", "44 Qumran", "74 Mandaic"):
            assert expected in codes


# --- which texts CAL could search (#478) -----------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("text_status", "expected"),
    [
        ({"12200214": "no_text", "54001": "no_text"}, "not_searched"),
        ({"12200214": "not_lemmatized", "54001": "restricted"}, "not_searched"),
        # A state CAL may add later is not "searched" either.
        ({"12200214": "a_new_state", "54001": "no_text"}, "not_searched"),
        # CAL says nothing about the other text.
        ({"12200214": "no_text"}, "no_hits"),
        ({"54001": "searched"}, "no_hits"),
        ({"54001": "searched", "12200214": "no_text"}, "no_hits"),
        # Without a usable text_status CAL has not said that a text was left out.
        (None, "no_hits"),
        ({}, "no_hits"),
        ([], "no_hits"),
        ({"12200214": None}, "no_hits"),
    ],
)
async def test_a_text_cal_could_not_search_is_not_a_text_without_the_word(
    text_status: object, expected: str
) -> None:
    payload = {**TOTALS, "scope": [], "total": 0, "counts": {}, "text_status": text_status}
    service, _ = _service(_answer(payload))
    result = await service.search("hd) R", text_ids=["12200214", "54001"], count_only=True)
    assert result.to_dict()["status"] == expected
    assert result.to_dict()["kwic"] == payload


@pytest.mark.anyio
async def test_text_status_does_not_hide_occurrences() -> None:
    status = {"54001": "searched", "12200214": "no_text"}
    hit = {**HITS["hits"][0], "variant_only": True}
    payload = {**HITS, "text_status": status, "hits": [hit]}
    service, _ = _service(_answer(payload))
    result = (await service.search("hd) R", text_ids=["54001", "12200214"])).to_dict()
    assert result["status"] == "found"
    assert result["kwic"] == payload


@pytest.mark.anyio
async def test_the_tools_explain_the_new_fields_and_refuse_the_old_argument() -> None:
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        for name, words in (
            (OPERATION, {"lemma_key": "mlk N"}),
            ("cal_colloc_api", {"words": [["mlk N"], ["br N"]]}),
        ):
            description = tools[name].description or ""
            assert len(description) <= 2000
            for expected in ("not_searched", "text_status", "variant_only", "include_xrefs"):
                assert expected in description
            assert "counts 0" not in str(tools[name].input_schema)
            old = await client.call_tool(
                name, {**words, "text_ids": ["54001"], "include_variants": False}
            )
            assert old.is_error is True
            assert "include_xrefs" in str(old.content)
