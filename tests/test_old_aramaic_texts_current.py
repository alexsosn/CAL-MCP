"""Issues #462-#465: CAL page shapes met while reading Old Aramaic inscriptions (R-134).

The bodies keep CAL's markup and identifiers; the readings are synthetic.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceService,
    parse_kwic_full_context_page,
)
from cal_mcp.errors import CalRejectedInputError
from cal_mcp.texts import TextParseError, parse_text_line_comments_page, parse_text_page

ROOT = "https://cal.huc.edu/"


def _response(body: str, path: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=ROOT + path,
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
    )


def _slot(coordinate: str, word: int, text: str) -> str:
    return (
        f'<a href="getlex.php?coord={coordinate}&word={word}&hasvariant=0" '
        f'rel="nofollow">{text}</a> '
    )


def _row(coordinate: str, shown: str, *words: str) -> str:
    cells = "".join(_slot(coordinate, index, word) for index, word in enumerate(words))
    return f'<tr><td valign="top">{shown}  </td><td>{cells}</td></tr>'


def _table(*rows: str) -> str:
    return f'<table class="text-display">{"".join(rows)}</table>'


ROWS = (
    _row("13200202a05", "202.a:05", "aa", "bb"),
    _row("13200202a06", "202.a:06", "", "cc"),
    _row("13200202b01", "202.b:01", "dd"),
)


def _page_body(*rows: str, coord: str = "13200202") -> str:
    return (
        f'<center><a href="/get_file_info.php?coord={coord}" target="info">13200: Zak</a>'
        f"</center>{_table(*rows)}<hr>"
    )


def _parse_page(body: str, subtext_id: str = "202"):
    return parse_text_page(
        _response(body, f"get_a_chapter.php?file=13200&sub={subtext_id}&page=0"),
        requested_file_id="13200",
        requested_subtext_id=subtext_id,
        requested_page=1,
    )


# --- #462: line coordinates that name a face of the inscription ---


def test_text_page_reads_coordinates_with_a_face_letter() -> None:
    page = _parse_page(_page_body(*ROWS))

    assert page is not None
    assert [line.coordinate for line in page.lines] == [
        "13200202a05",
        "13200202a06",
        "13200202b01",
    ]
    assert [token.word_index for token in page.lines[1].tokens] == [1]
    assert page.lines[1].empty_word_indexes == (0,)


@pytest.mark.parametrize(
    "coordinate",
    ["13200216a05", "13200202A05", "13200202ab05", "13200202a", "13200202a05b", "1320020205a1"],
)
def test_text_page_refuses_face_coordinates_of_another_text_or_shape(coordinate: str) -> None:
    with pytest.raises(TextParseError):
        _parse_page(_page_body(ROWS[0], _row(coordinate, "x", "ee")))


def test_a_decimal_line_of_another_text_is_refused_beside_face_coordinates() -> None:
    with pytest.raises(TextParseError):
        _parse_page(_page_body(ROWS[0], _row("1320021605", "x", "ee")))


@pytest.mark.parametrize(
    ("file_id", "subtext_id", "coordinates"),
    [
        ("55000", "01001", ("5500001001a019001", "5500001001b019001")),
        ("74410", "01", ("7441001a5",)),
        ("53004", "11", ("5300411a05",)),
    ],
)
def test_a_letter_in_another_file_may_name_another_text(
    file_id: str, subtext_id: str, coordinates: tuple[str, ...]
) -> None:
    rows = [_row(coordinate, "x", "aa") for coordinate in coordinates]
    body = _page_body(*rows, coord=file_id + subtext_id).replace("13200: Zak", f"{file_id}: Zak")
    with pytest.raises(TextParseError, match="coordinate"):
        parse_text_page(
            _response(body, f"get_a_chapter.php?file={file_id}&sub={subtext_id}&page=0"),
            requested_file_id=file_id,
            requested_subtext_id=subtext_id,
            requested_page=1,
        )


def test_a_shortened_subtext_does_not_merge_inscriptions() -> None:
    with pytest.raises(TextParseError):
        _parse_page(_page_body(*ROWS, coord="1320020"), subtext_id="20")


def _context_body(*rows: str) -> str:
    return (
        '<center><a href="get_file_info.php?coord=13200202" target="info">13200: Zak</a>'
        f"</center>{_table(*rows)}"
    )


def _context(*rows: str, charset: str = "R"):
    path = f"get_a_kwicchapter.php?file=13200&sub=202&cset={charset}&target=13200202a05"
    body = _context_body(*rows)
    return parse_kwic_full_context_page(
        _response(body, path),
        requested_file_id="13200",
        requested_subtext_id="202",
        requested_target_coordinate="13200202a05",
        requested_charset=charset,
    )


@pytest.mark.parametrize("charset", ["R", "H"])
def test_full_context_reports_empty_word_slots(charset: str) -> None:
    lines = _context(*ROWS, charset=charset).lines

    assert [line.empty_word_indexes for line in lines] == [(), (0,), ()]
    assert lines[1].text == "cc"
    assert [token.word_index for token in lines[1].tokens] == [1]


@pytest.mark.anyio
async def test_full_context_result_lists_empty_word_slots() -> None:
    path = "get_a_kwicchapter.php?file=13200&sub=202&cset=R&target=13200202a05"
    client = CalHttpClient(transport=_Static(_context_body(*ROWS), path))
    try:
        result = await ConcordanceService(client).kwic_full_context(
            "13200", "13200202a05", "R", subtext_id="202"
        )
    finally:
        await client.aclose()

    lines = result.to_dict()["lines"]
    assert isinstance(lines, list)
    assert [line["empty_word_indexes"] for line in lines] == [[], [0], []]


def test_full_context_keeps_a_row_of_empty_slots() -> None:
    line = _context(ROWS[0], _row("13200202a06", "202.a:06", "")).lines[1]

    assert (line.text, line.tokens, line.empty_word_indexes) == ("", (), (0,))


def test_full_context_refuses_an_empty_slot_that_repeats_a_word_index() -> None:
    row = (
        '<tr><td valign="top">202.a:06  </td><td>'
        + _slot("13200202a06", 1, "")
        + _slot("13200202a06", 1, "cc")
        + "</td></tr>"
    )
    with pytest.raises(ConcordanceParseError):
        _context(ROWS[0], row)


# --- #463: romanized line comments ---

UNCERTAIN = '<span class="uncertain">b</span>'


def _comment(source: str, translation: str = "synthetic translation") -> str:
    return (
        f'<p><i>Zak.a11</i> :<span class="rom">{source}</span>\n'
        f':<span class="rom"> {translation}</span><br>\n'
        'See the entire entry for <a href="/oneentry.php?lemma=nsy+V&cits=all"><i>nsy</i></a>'
        " vb. <b>to lift</b></p>"
    )


def _comments(*records: str):
    coordinate = "13200202a11"
    body = (
        f"<title>CAL: citations and comments for {coordinate}</title>"
        f'<div class="summary-card">{"".join(records)}<hr></div>'
    )
    return parse_text_line_comments_page(
        _response(body, f"comment.php?coord={coordinate}"), requested_coordinate=coordinate
    )


@pytest.mark.parametrize(
    ("source", "text", "uncertain"),
    [
        ("a b c", "a b c", False),
        (f"a {UNCERTAIN} c", "a b c", True),
        (f"a {UNCERTAIN}[c {UNCERTAIN}d", "a b[c bd", True),
    ],
)
def test_line_comments_accept_any_number_of_uncertain_readings(
    source: str, text: str, uncertain: bool
) -> None:
    (record,) = _comments(_comment(source)).records

    assert record.source_text == text
    assert record.translation == "synthetic translation"
    assert record.has_uncertain_reading is uncertain


def test_certain_and_uncertain_records_share_a_page() -> None:
    records = _comments(_comment("a b"), _comment(f"a {UNCERTAIN}{UNCERTAIN}")).records

    assert [record.has_uncertain_reading for record in records] == [False, True]


@pytest.mark.parametrize(
    "record",
    [
        _comment("a", f"x {UNCERTAIN}"),
        _comment(f"{UNCERTAIN} c", f"x {UNCERTAIN}"),
        _comment(f'a <span class="uncertain">{UNCERTAIN}</span>'),
        _comment(f'{UNCERTAIN} <span class="uncertain"> </span>'),
        _comment('a <span class="other">b</span>'),
    ],
)
def test_other_markup_in_a_romanized_comment_still_fails(record: str) -> None:
    with pytest.raises(TextParseError):
        _comments(record)


# --- #464: a listed text that CAL holds no lines for ---


def _no_lines(
    *, link: str = "file=12200&sub=214&cset=R&variants=0", marker: str = "12200 214"
) -> str:
    return (
        '<center><a href="/get_file_info.php?coord=12200214" target="info">12200: Pan</a><br>'
        f'<a href="get_a_chapter.php?{link}">Hide manuscript variants</a></center>'
        f"NO LINES FOR {marker} ARE CURRENTLY STORED<br>{_table()}<hr>"
    )


def _parse_no_lines(body: str, cset: str | None = None):
    return parse_text_page(
        _response(body, "get_a_chapter.php?file=12200&sub=214&page=0"),
        requested_file_id="12200",
        requested_subtext_id="214",
        requested_page=1,
        requested_cset=cset,
    )


def test_a_listed_text_without_lines_is_not_found() -> None:
    assert _parse_no_lines(_no_lines()) is None
    assert _parse_no_lines(_no_lines(link="file=12200&sub=214&cset=H&variants=0"), cset="H") is None


@pytest.mark.parametrize(
    ("file_id", "subtext_id", "cset"),
    [
        ("55001", "002", "C"),
        ("74410", "001", "M"),
        ("99999", None, "R"),
        ("55002", None, "C"),
        ("55000", "01001a", "C"),
        ("44408", "6Q8", "R"),
        ("74421", "col", "M"),
    ],
)
def test_no_lines_is_not_found_for_every_kind_of_text(
    file_id: str, subtext_id: str | None, cset: str
) -> None:
    body = _no_lines(
        link=f"file={file_id}&sub={subtext_id or ''}&cset={cset}&variants=0",
        marker=f"{file_id} {subtext_id or ''}".strip(),
    )
    assert (
        parse_text_page(
            _response(body, f"get_a_chapter.php?file={file_id}"),
            requested_file_id=file_id,
            requested_subtext_id=subtext_id,
            requested_page=1,
        )
        is None
    )


@pytest.mark.parametrize(
    "body",
    [
        _no_lines(link="file=12200&sub=215&cset=R&variants=0"),
        _no_lines(link="file=13200&sub=214&cset=R&variants=0"),
        _no_lines(link="file=12200&sub=214&cset=X&variants=0"),
        _no_lines(link="file=12200&sub=214&cset=R&variants=1"),
        _no_lines(marker="12200 215"),
        _no_lines(marker="13200 214"),
    ],
)
def test_a_no_lines_page_for_something_else_is_refused(body: str) -> None:
    with pytest.raises(TextParseError):
        _parse_no_lines(body)


# --- #465: CAL answers for the whole file ---


class _Static:
    def __init__(self, body: str, path: str | None = None) -> None:
        self.body = body
        self.path = path
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return _response(self.body, self.path or request.path)


CONCORDANCE = (
    "<h3>Frequencies of lemmas in text {text}</h3>"
    '<div class="mono">2:....<a href="/showKWIC.php?lemma=%29b+N&charset=S&texts={text}">'
    "b n.m.</a>: father<br></div>"
)


async def _concordance(text_id: str, answered: str):
    transport = _Static(CONCORDANCE.format(text=answered))
    client = CalHttpClient(transport=transport)
    try:
        return await ConcordanceService(client).text_concordance(text_id)
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_concordance_names_the_whole_file_cal_answered_for() -> None:
    with pytest.raises(CalRejectedInputError, match="whole file 13200"):
        await _concordance("13200202", "13200")


@pytest.mark.anyio
@pytest.mark.parametrize("answered", ["13250", "132002021", "1320"])
async def test_concordance_for_an_unrelated_text_is_still_drift(answered: str) -> None:
    with pytest.raises(ConcordanceParseError):
        await _concordance("13200202", answered)


KWIC = (
    "<body>Looking for )mr V in dialect {scope}<br><hr>"
    '<span class="mono"><b>{file}:</b><br>{file}202a11 aa bb<br>'
    '<a href="/get_a_kwicchapter.php?file={file}&sub=202&cset=R&target={file}202a12">'
    "{file}202a12</a> cc &nbsp;<b>dd</b> ee<br>{file}202a13 ff<br></span>"
    "<hr>total examples: 1<br></body>"
)


async def _kwic(text_ids: list[str], file: str):
    client = CalHttpClient(transport=_Static(KWIC.format(file=file, scope=" ".join(text_ids))))
    try:
        return await ConcordanceService(client).kwic_texts(")mr V", text_ids)
    finally:
        await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text_ids", [["13200202"], ["13200", "13200202"], ["13200202", "13200"], ["13250", "13200202"]]
)
async def test_kwic_names_the_whole_file_cal_answered_for(text_ids: list[str]) -> None:
    with pytest.raises(CalRejectedInputError, match="whole file 13200"):
        await _kwic(text_ids, "13200")


@pytest.mark.anyio
async def test_kwic_for_an_unrelated_text_is_still_drift() -> None:
    with pytest.raises(ConcordanceParseError, match="unrequested"):
        await _kwic(["13200202"], "13250")
