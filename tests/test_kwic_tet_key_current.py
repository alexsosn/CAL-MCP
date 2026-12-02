"""Issue #360: KWIC for lemma keys that write ṭ as ``+``.

CAL lemma keys write ṭ as ``+`` (``)s+l N``); CAL's documented input code writes it as
``T``. The one-dialect page searches the ``+`` key correctly but echoes it as ``)sTl N`` in
its heading. The text-scoped form drops ``+`` and only finds the lemma when it is submitted
as ``)sTl``. See R-091.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import ConcordanceParseError, ConcordanceService, KwicResult

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
DIALECT = FIXTURES / "kwic_dialect_astl_tet_heading_current.html"
TEXTS = FIXTURES / "kwic_texts_astl_60040_tet_current.html"
RETRIEVED_AT = datetime(2026, 12, 2, tzinfo=UTC)
DIALECT_URL = "https://cal.huc.edu/show1dialectKWIC.php?lemma=%29s%2Bl&pos=N&texts=6"
TEXTS_URL = "https://cal.huc.edu/showdialectKWIC.php"


class _Transport:
    def __init__(self, url: str, body: bytes) -> None:
        self.url = url
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return CalResponse(
            status_code=200,
            url=self.url,
            body=self.body,
            content_type="text/html; charset=UTF-8",
            retrieved_at=RETRIEVED_AT,
        )


async def _kwic_dialect(lemma_key: str, body: bytes) -> tuple[KwicResult, _Transport]:
    transport = _Transport(DIALECT_URL, body)
    client = CalHttpClient(transport=transport)
    try:
        return await ConcordanceService(client).kwic_dialect(lemma_key, "6"), transport
    finally:
        await client.aclose()


async def _kwic_texts(lemma_key: str, body: bytes) -> tuple[KwicResult, _Transport]:
    transport = _Transport(TEXTS_URL, body)
    client = CalHttpClient(transport=transport)
    try:
        result = await ConcordanceService(client).kwic_texts(lemma_key, ["60040"], script="syriac")
        return result, transport
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_dialect_kwic_accepts_cal_t_spelling_of_a_plus_key_in_the_heading() -> None:
    result, transport = await _kwic_dialect(")s+l N", DIALECT.read_bytes())

    # The key is submitted unchanged: CAL searches it correctly.
    assert dict(transport.requests[0].params) == {"lemma": ")s+l", "pos": "N", "texts": "6"}
    assert result.lemma_key == ")s+l N"
    assert result.total == 2
    assert result.requested_form_listed is True
    # CAL's form summaries keep "+", and each hit keeps the form CAL grouped it under.
    assert [(form.lemma_key, form.total) for form in result.forms] == [
        (")s+l N", 1),
        (")c+l) N", 1),
        (")c+l N", 0),
        ("(c+l N", 0),
    ]
    assert [(hit.form_lemma_key, hit.file_id, hit.target_coordinate) for hit in result.hits] == [
        (")s+l N", "60040", "6004011436"),
        (")c+l) N", "60453", "6045341S1580827"),
    ]


@pytest.mark.anyio
async def test_dialect_kwic_still_accepts_a_literal_plus_heading() -> None:
    body = DIALECT.read_bytes().replace(b"<b>)sTl N</b>", b"<b>)s+l N</b>")

    result, _ = await _kwic_dialect(")s+l N", body)

    assert result.total == 2


@pytest.mark.anyio
@pytest.mark.parametrize(
    "heading",
    [
        b"<b>)sl N</b>",  # "+" dropped: CAL searched another key.
        b"<b>)sTl V</b>",  # Same letters, different key suffix.
        b"<b>)cTl N</b>",  # "T" spelling of a different key.
        b"<b>)STl N</b>",  # A letter changed alongside the "T".
    ],
)
async def test_dialect_kwic_heading_naming_another_key_still_fails_closed(heading: bytes) -> None:
    body = DIALECT.read_bytes().replace(b"<b>)sTl N</b>", heading)

    with pytest.raises(ConcordanceParseError, match="heading does not match"):
        await _kwic_dialect(")s+l N", body)


@pytest.mark.anyio
async def test_dialect_kwic_does_not_accept_t_for_a_key_without_plus() -> None:
    # "T" stands in only for a "+" of the requested key, never for another letter
    # (here taw "t", whose key differs from ṭ ")s+l N").
    with pytest.raises(ConcordanceParseError, match="heading does not match"):
        await _kwic_dialect(")stl N", DIALECT.read_bytes())


@pytest.mark.anyio
async def test_text_kwic_submits_cal_t_spelling_and_keeps_the_canonical_key() -> None:
    result, transport = await _kwic_texts(")s+l N", TEXTS.read_bytes())

    assert dict(transport.requests[0].data) == {
        "lemma": ")sTl",
        "pos": "N",
        "texts": "60040",
        "charset": "S",
    }
    assert result.lemma_key == ")s+l N"
    assert result.provenance.lemma_key == ")s+l N"
    assert result.total == 1
    assert [(hit.file_id, hit.subtext_id, hit.target_coordinate) for hit in result.hits] == [
        ("60040", "114", "6004011436")
    ]


@pytest.mark.anyio
async def test_text_kwic_with_plus_dropped_by_cal_still_fails_closed() -> None:
    body = TEXTS.read_bytes().replace(b"Looking for )sTl N", b"Looking for )sl N")

    with pytest.raises(ConcordanceParseError, match="heading does not match"):
        await _kwic_texts(")s+l N", body)


@pytest.mark.anyio
async def test_text_kwic_without_plus_submits_the_key_unchanged() -> None:
    # Only the submitted spelling is under test; the reused hit is not checked against the key.
    body = TEXTS.read_bytes().replace(b"Looking for )sTl N", b"Looking for mlk N")

    result, transport = await _kwic_texts("mlk N", body)

    assert dict(transport.requests[0].data)["lemma"] == "mlk"
    assert result.lemma_key == "mlk N"


# Keys with several ṭ: every "+" is written as "T", never only some of them.
SEVERAL_TET_KEY = "+s+l N"


@pytest.mark.anyio
async def test_dialect_kwic_accepts_a_heading_writing_every_plus_as_t() -> None:
    body = DIALECT.read_bytes().replace(b"<b>)sTl N</b>", b"<b>TsTl N</b>")

    result, transport = await _kwic_dialect(SEVERAL_TET_KEY, body)

    assert dict(transport.requests[0].params)["lemma"] == "+s+l"
    assert result.lemma_key == SEVERAL_TET_KEY


@pytest.mark.anyio
@pytest.mark.parametrize("heading", [b"<b>Ts+l N</b>", b"<b>+sTl N</b>", b"<b>sl N</b>"])
async def test_dialect_kwic_rejects_a_heading_converting_only_some_plus_signs(
    heading: bytes,
) -> None:
    body = DIALECT.read_bytes().replace(b"<b>)sTl N</b>", heading)

    with pytest.raises(ConcordanceParseError, match="heading does not match"):
        await _kwic_dialect(SEVERAL_TET_KEY, body)


@pytest.mark.anyio
async def test_text_kwic_submits_every_plus_as_t() -> None:
    body = TEXTS.read_bytes().replace(b"Looking for )sTl N", b"Looking for TsTl N")

    result, transport = await _kwic_texts(SEVERAL_TET_KEY, body)

    assert dict(transport.requests[0].data)["lemma"] == "TsTl"
    assert result.lemma_key == SEVERAL_TET_KEY
