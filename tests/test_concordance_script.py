"""Issue #409: one script vocabulary for the concordance and KWIC tools (R-108, D-032)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import ConcordanceService

FIXTURES = Path(__file__).parent / "fixtures" / "cal"


class RecordingTransport:
    def __init__(self, name: str, url: str) -> None:
        self.body = (FIXTURES / name).read_bytes()
        self.url = url
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return CalResponse(
            status_code=200,
            url=self.url,
            body=self.body,
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 9, tzinfo=UTC),
        )


def _concordance_url(charset: str) -> str:
    return f"https://cal.huc.edu/newconcord.php?text=13250&cset={charset}"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("script", "charset"),
    [
        ("semitic", "S"),
        ("syriac", "S"),
        ("transliteration", "R"),
        ("cal_code", "R"),
        ("unicode_transliteration", "T"),
        ("hebrew", "H"),
    ],
)
async def test_text_concordance_script_sets_the_kwic_link_charset(
    script: str, charset: str
) -> None:
    fixture = FIXTURES / "text_concordance_13250_transliteration_current.html"
    body = fixture.read_bytes().replace(b"charset=T&", f"charset={charset}&".encode())
    transport = RecordingTransport(fixture.name, _concordance_url(charset))
    transport.body = body
    client = CalHttpClient(transport=transport)
    try:
        result = await ConcordanceService(client).text_concordance("13250", script=script)
    finally:
        await client.aclose()

    assert [request.params for request in transport.requests] == [
        (("text", "13250"), ("cset", charset))
    ]
    assert result.script == script
    assert result.lemmas[0].label == "ˀb, ˀbˀ n.m."
    assert result.lemmas[0].kwic_url == (
        f"https://cal.huc.edu/showKWIC.php?lemma=%29b+N&charset={charset}&texts=13250"
    )


@pytest.mark.anyio
async def test_transliteration_keeps_requesting_cal_code() -> None:
    """D-032: the older name is deprecated, never repurposed to CAL's transliteration."""
    fixture = FIXTURES / "text_concordance_13250_transliteration_current.html"
    transport = RecordingTransport(fixture.name, _concordance_url("R"))
    transport.body = fixture.read_bytes().replace(b"charset=T&", b"charset=R&")
    client = CalHttpClient(transport=transport)
    try:
        await ConcordanceService(client).text_concordance("13250", script="transliteration")
    finally:
        await client.aclose()

    assert dict(transport.requests[0].params)["cset"] == "R"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("script", "charset"),
    [
        ("roman", "R"),
        ("cal_code", "R"),
        ("unicode_transliteration", "T"),
        ("hebrew", "H"),
        ("syriac", "S"),
    ],
)
async def test_kwic_texts_script_sets_cals_charset(script: str, charset: str) -> None:
    transport = RecordingTransport(
        "kwic_texts_mlk_13250_transliteration_current.html",
        "https://cal.huc.edu/showdialectKWIC.php",
    )
    client = CalHttpClient(transport=transport)
    try:
        result = await ConcordanceService(client).kwic_texts("mlk N", ["13250"], script=script)
    finally:
        await client.aclose()

    assert dict(transport.requests[0].data)["charset"] == charset
    assert result.provenance.script == script


@pytest.mark.anyio
async def test_kwic_texts_in_transliteration_keeps_reversed_bdo_coordinates() -> None:
    transport = RecordingTransport(
        "kwic_texts_mlk_13250_transliteration_current.html",
        "https://cal.huc.edu/showdialectKWIC.php",
    )
    client = CalHttpClient(transport=transport)
    try:
        result = await ConcordanceService(client).kwic_texts(
            "mlk N", ["13250"], script="unicode_transliteration"
        )
    finally:
        await client.aclose()

    assert result.total == 6
    assert [hit.target_coordinate for hit in result.hits] == [
        "1325003",
        "1325006",
        "1325006",
        "1325008",
        "1325009",
        "1325012",
    ]
    assert {hit.charset for hit in result.hits} == {"T"}
    assert result.hits[0].target_text == "mlk"
    assert result.hits[0].context.startswith("wyškb | ʾby")
    assert result.hits[0].full_context_url == (
        "https://cal.huc.edu/get_a_kwicchapter.php?file=13250&sub=&cset=T&target=1325003"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("operation", "args", "script"),
    [
        ("text_concordance", ("13250",), "roman"),
        ("text_concordance", ("13250",), "serto"),
        ("text_concordance", ("13250",), "mandaic"),
        ("text_concordance", ("13250",), "T"),
        ("kwic_texts", ("mlk N", ["13250"]), "semitic"),
        ("kwic_texts", ("mlk N", ["13250"]), "transliteration"),
        ("kwic_texts", ("mlk N", ["13250"]), "serto"),
        ("kwic_texts", ("mlk N", ["13250"]), "U"),
    ],
)
async def test_unsupported_scripts_fail_before_transport(
    operation: str, args: tuple[object, ...], script: str
) -> None:
    transport = RecordingTransport(
        "kwic_texts_mlk_13250_transliteration_current.html",
        "https://cal.huc.edu/showdialectKWIC.php",
    )
    client = CalHttpClient(transport=transport)
    try:
        with pytest.raises(ValueError, match="script"):
            await getattr(ConcordanceService(client), operation)(*args, script=script)
    finally:
        await client.aclose()

    assert transport.requests == []
