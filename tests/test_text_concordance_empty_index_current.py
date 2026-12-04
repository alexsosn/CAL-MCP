from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceService,
    TextConcordanceStatus,
    parse_text_concordance_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
SOURCE_URL = "https://cal.huc.edu/newconcord.php?text=74420&cset=S"
RETRIEVED_AT = datetime(2026, 12, 3, tzinfo=UTC)


def _response(body: bytes, url: str = SOURCE_URL) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=url,
        body=body,
        content_type="text/html; charset=UTF-8",
        retrieved_at=RETRIEVED_AT,
    )


def _fixture() -> bytes:
    return (FIXTURES / "text_concordance_74420_no_data_current.html").read_bytes()


_INSTRUCTION = "<p>Select a link to view a full KWIC of a particular lemma in this text.</p>"
_MARKER = "<p>no data found for 74420</p>"


def _page(*card_lines: str, text_id: str = "74420", instruction: str = _INSTRUCTION) -> bytes:
    lines = "\n".join(card_lines)
    return f"""
    <html><body>
    <div class="summary-card">
    <h3>Frequencies of lemmas in text {text_id}</h3>
    {instruction}
    {lines}
    </div>
    </body></html>
    """.encode()


def test_cal_no_data_index_is_not_found_with_no_lemmas() -> None:
    page = parse_text_concordance_page(
        _response(_fixture()), requested_text_id="74420", requested_charset="S"
    )

    assert page.status is TextConcordanceStatus.NOT_FOUND
    assert page.lemmas == ()


def test_cal_no_data_marker_tolerates_surrounding_whitespace() -> None:
    page = parse_text_concordance_page(
        _response(_page("<p>  no data found for\n 74420 </p>")),
        requested_text_id="74420",
        requested_charset="S",
    )

    assert page.status is TextConcordanceStatus.NOT_FOUND


def test_cal_no_data_marker_may_be_followed_by_linked_page_chrome() -> None:
    page = parse_text_concordance_page(
        _response(
            _page(
                _MARKER,
                '<div class="cal-footer"><a href="/newtextmenu.html">Text Browser</a></div>',
            )
        ),
        requested_text_id="74420",
        requested_charset="S",
    )

    assert page.status is TextConcordanceStatus.NOT_FOUND


def test_cal_no_data_marker_may_follow_the_heading_directly() -> None:
    page = parse_text_concordance_page(
        _response(_page(_MARKER, instruction="")),
        requested_text_id="74420",
        requested_charset="S",
    )

    assert page.status is TextConcordanceStatus.NOT_FOUND


_KWIC_ROW = (
    '4:.......<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=74420">term</a>:'
    " father<br>"
)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(_page("<p>no data found for 74421</p>"), id="marker-for-another-text"),
        pytest.param(_page("<p>no data found for 7442</p>"), id="marker-for-a-prefix"),
        pytest.param(_page("<p>No data found for 74420</p>"), id="marker-in-other-case"),
        pytest.param(
            _page("<p>no data found for 74420</p>", "<p>no data found for 74420</p>"),
            id="repeated-marker",
        ),
        pytest.param(
            _page("<p>no data found for 74420</p>", f"<div>{_KWIC_ROW}</div>"),
            id="marker-with-lemma-row",
        ),
        pytest.param(
            _page(f"<div>{_KWIC_ROW}</div>", "<p>no data found for 74420</p>"),
            id="lemma-row-then-marker",
        ),
        pytest.param(
            _page("<p>no data found for 74420</p>", "<p>3: father</p>"),
            id="marker-with-unlinked-frequency-row",
        ),
        pytest.param(
            _page(
                "<p>no data found for 74420</p>",
                '<p><a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=74420">'
                "term</a></p>",
            ),
            id="marker-with-stray-kwic-link",
        ),
        pytest.param(
            _page(f"<div>{_KWIC_ROW}</div>", "<p>no data found for 74421</p>"),
            id="foreign-marker-beside-valid-rows",
        ),
        pytest.param(
            _page(
                _MARKER,
                '<p><a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=74420"></a></p>',
            ),
            id="marker-with-empty-text-kwic-link",
        ),
        pytest.param(
            _page(_MARKER, '<p>(4) <a href="/showKWIC2.php?lemma=%29b+N">x</a> father</p>'),
            id="marker-with-rows-in-another-format",
        ),
        pytest.param(
            _page(
                _MARKER,
                "<table><tr><td>4</td><td>"
                '<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=74420">term</a>'
                "</td><td>: father</td></tr></table>",
            ),
            id="marker-with-legacy-table-row",
        ),
        pytest.param(
            _page("<p>Index notes</p>", _MARKER),
            id="marker-after-two-lines",
        ),
        pytest.param(
            _page(_MARKER, instruction='<p><a href="/newtextmenu.html">Text Browser</a></p>'),
            id="marker-after-a-linked-line",
        ),
        pytest.param(
            _page(
                instruction="",
            ).replace(b"<h3>", b"<p>no data found for 74420</p><h3>"),
            id="marker-before-heading",
        ),
        pytest.param(
            _page('<p><a href="/newtextmenu.html">no data found for 74420</a></p>', instruction=""),
            id="marker-as-footer-link-text",
        ),
        pytest.param(
            _page(_MARKER, "<p>ˀb, ˀbˀ n.m.: father</p>"),
            id="marker-then-unlinked-row",
        ),
        pytest.param(
            _page(_MARKER, "<p>ˀb, ˀbˀ n.m. (4): father</p>"),
            id="marker-then-row-with-trailing-frequency",
        ),
        pytest.param(
            _page(_MARKER, "<!-- see showKWIC.php -->"),
            id="marker-with-showkwic-anywhere-in-body",
        ),
        pytest.param(_page(), id="heading-without-marker-or-rows"),
        pytest.param(
            _page("<p>no data found for 74420</p>", text_id="74421"),
            id="heading-for-another-text",
        ),
    ],
)
def test_malformed_no_data_index_is_parser_drift(body: bytes) -> None:
    with pytest.raises(ConcordanceParseError):
        parse_text_concordance_page(
            _response(body), requested_text_id="74420", requested_charset="S"
        )


def test_ordinary_index_is_found() -> None:
    page = parse_text_concordance_page(
        _response(_page(f"<div>{_KWIC_ROW}</div>")),
        requested_text_id="74420",
        requested_charset="S",
    )

    assert page.status is TextConcordanceStatus.FOUND
    assert [row.gloss for row in page.lemmas] == ["father"]


class _RecordingTransport:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return _response(self.body)


@pytest.mark.anyio
async def test_service_returns_not_found_with_provenance_from_one_request() -> None:
    transport = _RecordingTransport(_fixture())
    service = ConcordanceService(CalHttpClient(transport=transport))

    result = await service.text_concordance("74420")

    assert transport.requests == [
        CalRequest(method="GET", path="newconcord.php", params=(("text", "74420"), ("cset", "S")))
    ]
    assert result.status is TextConcordanceStatus.NOT_FOUND
    payload = result.to_dict()
    assert payload["status"] == "not_found"
    assert payload["lemmas"] == []
    assert payload["text_id"] == "74420"
    assert payload["provenance"] == {
        "source": "CAL",
        "source_url": SOURCE_URL,
        "retrieved_at": RETRIEVED_AT.isoformat(),
        "operation": "text_concordance",
        "lemma_key": None,
        "text_id": "74420",
        "scope_ids": ["74420"],
        "script": "semitic",
    }


@pytest.mark.anyio
async def test_service_reports_found_for_an_ordinary_index() -> None:
    transport = _RecordingTransport(_page(f"<div>{_KWIC_ROW}</div>"))
    service = ConcordanceService(CalHttpClient(transport=transport))

    payload = (await service.text_concordance("74420")).to_dict()

    assert payload["status"] == "found"
    assert [row["gloss"] for row in payload["lemmas"]] == ["father"]
