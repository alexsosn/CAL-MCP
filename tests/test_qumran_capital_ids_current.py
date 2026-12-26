"""Issue #458: two Qumran texts have a capital letter in their CAL identifiers."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import ConcordanceService
from cal_mcp.errors import CalInputError
from cal_mcp.identifiers import is_cal_machine_coordinate, is_cal_subtext_id
from cal_mcp.texts import TextParseError, TextService, parse_text_catalogue_page
from cal_mcp.token_analysis import TokenAnalysisService

FIXTURE = (
    Path(__file__).parent / "fixtures" / "cal" / "text_catalogue_qumran_capital_ids_current.html"
)


def _response(body: str, url: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=url,
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
    )


def _catalogue(body: str) -> CalResponse:
    return _response(body, "https://cal.huc.edu/showsubtexts.php?subtext=44408")


def _page(coordinate: str) -> str:
    return (
        '<center><a href="/get_file_info.php?coord=444086Q8" target="info">'
        "44408: 6Q8=6QGiants</a></center>"
        '<table class="text-display"><tr><td valign="top">6Q8 01:02  </td><td>'
        f'<a href="getlex.php?coord={coordinate}&word=0&hasvariant=0">[,,,,</a> '
        f'<a href="getlex.php?coord={coordinate}&word=1&hasvariant=0">w)mr</a> '
        "</td></tr></table>"
    )


class Transport:
    def __init__(self, body: str) -> None:
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        url = f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}"
        return _response(self.body, url)


def test_catalogue_keeps_capital_letter_ids() -> None:
    page = parse_text_catalogue_page(_catalogue(FIXTURE.read_text(encoding="utf-8")))

    assert [(text.file_id, text.subtext_id, text.label) for text in page.texts] == [
        ("44408", "533", "4Q533=4QEnGiantse"),
        ("44408", "6Q8", "6Q8=6QGiants"),
        ("44001", "7A", "11QtgJob column 07A"),
    ]


def test_an_unknown_id_still_fails_and_is_named() -> None:
    body = FIXTURE.read_text(encoding="utf-8").replace("sub=6Q8", "sub=6Q-8")

    with pytest.raises(TextParseError, match="'6Q-8'"):
        parse_text_catalogue_page(_catalogue(body))


def test_a_long_unknown_id_is_cut_in_the_error() -> None:
    body = FIXTURE.read_text(encoding="utf-8").replace("sub=6Q8", "sub=" + "x" * 500)

    with pytest.raises(TextParseError) as error:
        parse_text_catalogue_page(_catalogue(body))
    assert "x" * 40 + "…" in str(error.value)
    assert len(str(error.value)) < 200


@pytest.mark.anyio
async def test_text_page_opens_a_capital_letter_text() -> None:
    transport = Transport(_page("444086Q80102"))

    result = await TextService(CalHttpClient(transport=transport)).page("44408", subtext_id="6Q8")

    assert result.page is not None
    assert result.page.lines[0].coordinate == "444086Q80102"
    assert dict(transport.requests[0].params)["sub"] == "6Q8"


@pytest.mark.anyio
@pytest.mark.parametrize("coordinate", ["444085300102", "444087Q80102", "440017A012301"])
async def test_text_page_rejects_rows_of_another_text(coordinate: str) -> None:
    service = TextService(CalHttpClient(transport=Transport(_page(coordinate))))

    with pytest.raises(TextParseError):
        await service.page("44408", subtext_id="6Q8")


@pytest.mark.anyio
async def test_text_information_sends_the_capital_letter_id() -> None:
    transport = Transport("<html></html>")

    with pytest.raises(TextParseError):
        await TextService(CalHttpClient(transport=transport)).information("44408", subtext_id="6Q8")

    assert dict(transport.requests[0].params)["coord"] == "444086Q8"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "target"),
    [("22352", "9A", "22352123"), ("44408", "6Q8", "444080102"), ("44408", "6Q8", "444085300102")],
)
async def test_a_decimal_kwic_target_does_not_fit_a_capital_letter_text(
    file_id: str, subtext_id: str, target: str
) -> None:
    transport = Transport("<html></html>")

    with pytest.raises(CalInputError):
        await ConcordanceService(CalHttpClient(transport=transport)).kwic_full_context(
            file_id, target, "H", subtext_id=subtext_id
        )
    assert transport.requests == []


@pytest.mark.anyio
async def test_token_analysis_sends_a_capital_letter_coordinate() -> None:
    transport = Transport("<html></html>")

    with pytest.raises(Exception) as error:
        await TokenAnalysisService(CalHttpClient(transport=transport)).analyze("444086Q80102", 2)

    assert not isinstance(error.value, CalInputError)
    assert dict(transport.requests[0].params)["coord"] == "444086Q80102"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("6Q8", True),
        ("7A", True),
        ("11Q10", True),
        ("6Q", False),
        ("6A8", False),
        ("Q8", False),
        ("6QQ8", False),
        ("6q8", False),
        ("6Q8a", False),
        ("6Q8 ", False),
        ("6Q8\n", False),
    ],
)
def test_capital_letter_subtext_grammar_is_narrow(value: str, expected: bool) -> None:
    assert is_cal_subtext_id(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("444086Q80102", True),
        ("440017A012301", True),
        ("444086Q", False),
        ("544086Q80102", False),
        ("444086QQ0102", False),
        ("444086Q80102\n", False),
    ],
)
def test_capital_letter_coordinates_are_accepted_only_in_qumran_files(
    value: str, expected: bool
) -> None:
    assert is_cal_machine_coordinate(value) is expected


@pytest.mark.anyio
async def test_a_capital_letter_id_does_not_become_a_cpa_category() -> None:
    transport = Transport(FIXTURE.read_text(encoding="utf-8"))

    with pytest.raises(CalInputError):
        await TextService(CalHttpClient(transport=transport)).catalogue(category_id="550007A")
    assert transport.requests == []
