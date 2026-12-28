"""Issue #484: texts whose numbers or lines have letters (research.md R-142).

The rows are reduced from CAL pages of 2026-12-28; each keeps one or two words.
"""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError
from cal_mcp.identifiers import is_cal_machine_coordinate, is_cal_subtext_id
from cal_mcp.texts import TextParseError, TextService, parse_text_catalogue_page
from cal_mcp.token_analysis import TokenAnalysisService


def _response(body: str, url: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=url,
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 28, tzinfo=UTC),
    )


class Transport:
    def __init__(self, body: str) -> None:
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return _response(
            self.body, f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}"
        )


def _page(file_id: str, shown: str, *coordinates: str) -> str:
    rows = "".join(
        f'<tr><td valign="top">line {index}  </td><td>'
        f'<a href="getlex.php?coord={coordinate}&word=0&hasvariant=0" rel="nofollow">mlk</a> '
        "</td></tr>"
        for index, coordinate in enumerate(coordinates)
    )
    return (
        f'<center><a href="/get_file_info.php?coord={file_id}{shown}" target="info">'
        f'{file_id}: a text</a></center><table class="text-display">{rows}</table>'
    )


async def _open(file_id: str, subtext_id: str, body: str):
    transport = Transport(body)
    result = await TextService(CalHttpClient(transport=transport)).page(
        file_id, subtext_id=subtext_id
    )
    assert dict(transport.requests[0].params)["sub"] == subtext_id
    return result


def _list(*subtexts: tuple[str, str]) -> CalResponse:
    links = "".join(
        f'<div><a class="book-link" href="/get_a_chapter.php?file={file_id}&sub={subtext}&cset=H">'
        f"text {subtext}</a></div>"
        for file_id, subtext in subtexts
    )
    return _response(
        f"<html><body>{links}</body></html>", "https://cal.huc.edu/showsubtexts.php?subtext=54"
    )


@pytest.mark.parametrize(
    ("file_id", "subtext_id"),
    [
        ("54003", "M101"),
        ("54003", "M239I"),
        ("27351", "C01"),
        ("27351", "D18"),
        ("27550", "A01"),
        ("27550", "B10"),
        ("22556", "X11"),
        ("26300", "10r"),
        # A form CAL has not used yet must not hide the rest of the list.
        ("27351", "E1b2"),
        ("23302", "123456789"),
    ],
)
def test_a_list_keeps_every_number_cal_prints(file_id: str, subtext_id: str) -> None:
    page = parse_text_catalogue_page(_list((file_id, "001"), (file_id, subtext_id)))

    assert [text.subtext_id for text in page.texts] == ["001", subtext_id]


@pytest.mark.parametrize("subtext_id", ["C-01", "C 01", "M101M102M"])
def test_a_list_still_refuses_what_is_not_a_number(subtext_id: str) -> None:
    with pytest.raises(TextParseError, match="unsupported subtext_id"):
        parse_text_catalogue_page(_list(("27351", subtext_id)))


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "shown", "coordinates"),
    [
        ("27351", "C01", "C01", ("27351C01R101", "27351C01V251")),
        ("27550", "A01", "A01", ("27550A01R01", "27550A01V14")),
        ("22556", "X11", "X11", ("22556X11R01", "22556X11R07")),
        ("22556", "001", "001", ("22556001R01", "22556001V04")),
        ("54003", "M102", "M102", ("54003M10202",)),
        # CAL shows the whole chapter and marks an interlinear line with I.
        ("54003", "M239I", "M239", ("54003M23918", "54003M23927I")),
        # CAL drops the last character: 10r shows both sides of the papyrus.
        ("26300", "10r", "10", ("2630010r001", "2630010v002")),
        ("26300", "010", "01", ("26300010001", "26300010012")),
    ],
)
async def test_the_text_opens(
    file_id: str, subtext_id: str, shown: str, coordinates: tuple[str, ...]
) -> None:
    result = await _open(file_id, subtext_id, _page(file_id, shown, *coordinates))

    assert result.page is not None
    assert result.page.text.subtext_id == subtext_id
    assert tuple(line.coordinate for line in result.page.lines) == coordinates


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "shown", "coordinate"),
    [
        ("27351", "C01", "C01", "27351C02R101"),
        ("27351", "C01", "C02", "27351C01R101"),
        ("27351", "C01", "C01", "27351C01r101"),
        ("22556", "001", "001", "22556002R01"),
        ("54003", "M102", "M102", "54003M10302"),
        ("26300", "10r", "10", "2630011r001"),
        ("26300", "10r", "11", "2630010r001"),
        ("26300", "10r", "10", "26300100001"),
        # CAL lists no such numbers; they must not show papyrus 1 or 10.
        ("26300", "019", "01", "26300010001"),
        ("26300", "10z", "10", "2630010r001"),
        # Only the Samaria papyri are shown under a shorter number.
        ("26350", "010", "01", "26350010001"),
    ],
)
async def test_rows_of_another_text_are_refused(
    file_id: str, subtext_id: str, shown: str, coordinate: str
) -> None:
    with pytest.raises(TextParseError):
        await _open(file_id, subtext_id, _page(file_id, shown, coordinate))


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "shown", "coordinate"),
    [
        ("22556", "001", "001", "22556001R01"),
        ("27351", "C01", "C01", "27351C01V251"),
        ("54003", "M239I", "M239", "54003M23927I"),
        ("26300", "10r", "10", "2630010v001"),
        ("26300", "010", "01", "26300010001"),
        ("13200", "202", "202", "13200202a01"),
    ],
)
async def test_a_line_without_word_links_keeps_its_coordinate(
    file_id: str, subtext_id: str, shown: str, coordinate: str
) -> None:
    body = _page(file_id, shown).replace(
        "</table>",
        f'<tr><td valign="top"><a href="comment.php?coord={coordinate}">line 1</a></td>'
        "<td>mlk</td></tr></table>",
    )

    result = await _open(file_id, subtext_id, body)

    assert result.page is not None
    assert result.page.lines[0].coordinate == coordinate


@pytest.mark.anyio
async def test_mixed_texts_beside_recto_lines_are_refused() -> None:
    body = _page("22556", "001", "22556001R01", "22556002001")

    with pytest.raises(TextParseError):
        await _open("22556", "001", body)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "named"),
    [("26300", "11r", "11"), ("54003", "M101", "M101")],
)
async def test_a_text_without_lines_is_not_found(file_id: str, subtext_id: str, named: str) -> None:
    body = (
        f'<center><a href="/get_file_info.php?coord={file_id}{named}" target="info">'
        f"{file_id}: a text</a><p><b>Click on a word for lexical analysis</b>.<br>"
        f'<a href="get_a_chapter.php?file={file_id}&sub={subtext_id}&cset=R&variants=0">'
        "Hide manuscript variants</a></center>"
        f"NO LINES FOR {file_id} {named} ARE CURRENTLY STORED<br>"
        '<table class="text-display"></table>'
    )

    result = await _open(file_id, subtext_id, body)

    assert result.page is None


@pytest.mark.anyio
@pytest.mark.parametrize("subtext_id", ["C0", "C", "M10", "M1", "M101J", "6Q", "R01", "C001"])
async def test_a_shortened_or_unknown_number_is_not_sent(subtext_id: str) -> None:
    transport = Transport("<html></html>")

    with pytest.raises(CalInputError, match="shortened"):
        await TextService(CalHttpClient(transport=transport)).page("27351", subtext_id=subtext_id)
    assert transport.requests == []


@pytest.mark.parametrize("value", ["A01", "B10", "C01", "D18", "X11", "M101", "M239I"])
def test_known_numbers_match_only_whole(value: str) -> None:
    assert is_cal_subtext_id(value)
    assert not is_cal_subtext_id(value + "\n")
    assert not is_cal_subtext_id(value.lower())


@pytest.mark.anyio
@pytest.mark.parametrize(
    "coordinate",
    ["27351C01R101", "22556001V04", "54003M10202", "54003M23927I", "2630010r001"],
)
async def test_a_word_can_be_analysed(coordinate: str) -> None:
    transport = Transport("<html></html>")

    with pytest.raises(Exception) as error:
        await TokenAnalysisService(CalHttpClient(transport=transport)).analyze(coordinate, 0)

    assert not isinstance(error.value, CalInputError)
    assert dict(transport.requests[0].params)["coord"] == coordinate


@pytest.mark.parametrize(
    "value", ["27351C01", "27351C01R", "27351C0R1", "22556R01", "54003M101", "54003M10202J", "R01"]
)
def test_incomplete_line_coordinates_are_refused(value: str) -> None:
    assert not is_cal_machine_coordinate(value)
