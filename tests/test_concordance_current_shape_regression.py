from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceProvenance,
    TextConcordanceResult,
    parse_text_concordance_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
SOURCE_URL = "https://cal.huc.edu/newconcord.php?text=13250&cset=S"


def _response(body: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=SOURCE_URL,
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 6, tzinfo=UTC),
    )


def test_current_inline_text_concordance_preserves_ordered_semantics() -> None:
    response = CalResponse(
        status_code=200,
        url=SOURCE_URL,
        body=(FIXTURES / "concordance_text_13250_inline_current.html").read_bytes(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 6, tzinfo=UTC),
    )

    page = parse_text_concordance_page(
        response,
        requested_text_id="13250",
        requested_charset="S",
    )

    assert [(item.frequency, item.lemma_key, item.gloss) for item in page.lemmas] == [
        (4, ")b N", "father"),
        (1, ")x)b PN", "proper noun"),
        (1, ")xzyhw PN", "proper noun"),
    ]
    assert page.lemmas[0].kwic_url == (
        "https://cal.huc.edu/showKWIC.php?lemma=%29b+N&charset=S&texts=13250"
    )


def test_current_inline_mode_rejects_frequency_row_without_kwic_link() -> None:
    body = """
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    4:.......<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=13250">)b N</a>: father<br>
    2:.......br N: son<br>
    </span>
    </body></html>
    """

    with pytest.raises(ConcordanceParseError):
        parse_text_concordance_page(
            _response(body),
            requested_text_id="13250",
            requested_charset="S",
        )


def test_current_inline_mode_rejects_kwic_row_without_frequency() -> None:
    body = """
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    4:.......<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=13250">)b N</a>: father<br>
    <a href="/showKWIC.php?lemma=br+N&amp;charset=S&amp;texts=13250">br N</a>: son<br>
    </span>
    </body></html>
    """

    with pytest.raises(ConcordanceParseError):
        parse_text_concordance_page(
            _response(body),
            requested_text_id="13250",
            requested_charset="S",
        )


# Blank gloss layout observed on 2026-12-03 in CAL text 71022:
# https://cal.huc.edu/newconcord.php?text=71022&cset=S
# The row contents below are synthetic.
# A one-row page with a blank gloss stays accepted (#390): one row cannot show whether CAL left
# the gloss blank or moved it, and rejecting it could break a real single-lemma index.
@pytest.mark.parametrize("gloss_markup", ["", " &nbsp; "])
def test_current_inline_mode_preserves_empty_gloss(gloss_markup: str) -> None:
    body = f"""
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    4:.......<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts=13250">term</a>:
    {gloss_markup}<br>
    </span>
    </body></html>
    """

    page = parse_text_concordance_page(
        _response(body),
        requested_text_id="13250",
        requested_charset="S",
    )

    (row,) = page.lemmas
    assert (row.frequency, row.lemma_key, row.label, row.gloss) == (4, ")b N", "term", "")
    assert row.kwic_url == "https://cal.huc.edu/showKWIC.php?lemma=%29b+N&charset=S&texts=13250"
    assert row.cal_reports_no_data is False

    result = TextConcordanceResult(
        text_id="13250",
        script="semitic",
        lemmas=page.lemmas,
        provenance=ConcordanceProvenance(
            source="CAL",
            source_url=SOURCE_URL,
            retrieved_at=datetime(2026, 9, 6, tzinfo=UTC),
            operation="text_concordance",
            text_id="13250",
        ),
    )
    lemmas = result.to_dict()["lemmas"]
    assert isinstance(lemmas, list)
    assert lemmas[0]["gloss"] == ""


@pytest.mark.parametrize(
    ("text_id", "delimiter", "message"),
    [
        ("13250", "", "lacks frequency or gloss delimiter"),
        ("71022", ":", "row link contradicts the request"),
    ],
)
def test_current_inline_mode_rejects_malformed_blank_gloss_row(
    text_id: str, delimiter: str, message: str
) -> None:
    body = f"""
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    4:.......<a href="/showKWIC.php?lemma=%29b+N&amp;charset=S&amp;texts={text_id}">term</a>
    {delimiter}<br>
    </span>
    </body></html>
    """

    with pytest.raises(ConcordanceParseError, match=message):
        parse_text_concordance_page(
            _response(body),
            requested_text_id="13250",
            requested_charset="S",
        )


_ROWS = (
    (4, "%29b+N", ")b N", "father"),
    (2, "br+N", "br N", "son"),
    (1, "lylyt%29+N", "lylyt) N", "night"),
)


def _inline_page(glosses: tuple[str, ...]) -> str:
    rows = "\n".join(
        f'{frequency}:.......<a href="/showKWIC.php?lemma={key}&amp;charset=S&amp;texts=13250">'
        f"{label}</a>:{gloss}<br>"
        for (frequency, key, label, _), gloss in zip(_ROWS, glosses, strict=False)
    )
    return f"""
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    {rows}
    </span>
    </body></html>
    """


# Synthetic layout drift (#390): CAL moves or drops every gloss, so each row ends at the colon.
@pytest.mark.parametrize(
    "glosses",
    [
        ("", ""),
        ("", "", ""),
        (" &nbsp; ", " ", "&nbsp;"),
    ],
)
def test_current_inline_mode_rejects_page_where_every_gloss_is_blank(
    glosses: tuple[str, ...],
) -> None:
    with pytest.raises(ConcordanceParseError, match="no row has a gloss"):
        parse_text_concordance_page(
            _response(_inline_page(glosses)),
            requested_text_id="13250",
            requested_charset="S",
        )


# Real 71022 shape (R-101): one blank gloss among glossed rows stays an empty string.
@pytest.mark.parametrize("blank_index", [0, 1, 2])
def test_current_inline_mode_keeps_one_blank_gloss_among_glossed_rows(blank_index: int) -> None:
    glosses = tuple("" if index == blank_index else f" {row[3]}" for index, row in enumerate(_ROWS))

    page = parse_text_concordance_page(
        _response(_inline_page(glosses)),
        requested_text_id="13250",
        requested_charset="S",
    )

    assert [item.gloss for item in page.lemmas] == [
        "" if index == blank_index else row[3] for index, row in enumerate(_ROWS)
    ]
    assert [item.lemma_key for item in page.lemmas] == [")b N", "br N", "lylyt) N"]


def test_current_inline_mode_keeps_one_blank_ordinary_row_beside_a_no_data_row() -> None:
    page = parse_text_concordance_page(
        _response(_inline_page(("", " no data found for br N"))),
        requested_text_id="13250",
        requested_charset="S",
    )

    assert [(item.gloss, item.cal_reports_no_data) for item in page.lemmas] == [
        ("", False),
        ("no data found for br N", True),
    ]


def _generated_page(rows: list[tuple[str, bool]]) -> str:
    """Build distinct ordinary rows; ``(gloss, no_data)`` pairs, CAL marker when ``no_data``."""

    letters = "bgdklmnpqrst"
    lines = []
    for index, (gloss, no_data) in enumerate(rows):
        label = f"{letters[index // len(letters)]}{letters[index % len(letters)]} N"
        rendered = f" no data found for {label}" if no_data else gloss
        lines.append(
            f'1:.......<a href="/showKWIC.php?lemma={label.replace(" ", "+")}'
            f'&amp;charset=S&amp;texts=13250">{label}</a>:{rendered}<br>'
        )
    body = "\n".join(lines)
    return f"""
    <html><body>
    <div>Frequencies of lemmas in text 13250</div>
    <span>
    {body}
    </span>
    </body></html>
    """


# #390 review: CAL's no-data marker must not hide all-blank ordinary rows, e.g. if CAL's gloss
# lookup went empty for real entries while no-data rows kept their marker.
@pytest.mark.parametrize(
    "rows",
    [
        [("", False), ("", False), ("", True)],
        [("", True), ("", False), ("", False)],
        [("", False), ("", True), (" &nbsp; ", False), ("", True)],
        [("", False)] * 50 + [("", True)],
    ],
)
def test_current_inline_mode_rejects_blank_ordinary_rows_beside_no_data_rows(
    rows: list[tuple[str, bool]],
) -> None:
    with pytest.raises(ConcordanceParseError, match="no row has a gloss"):
        parse_text_concordance_page(
            _response(_generated_page(rows)),
            requested_text_id="13250",
            requested_charset="S",
        )


@pytest.mark.parametrize("count", [2, 3])
def test_current_inline_mode_accepts_page_of_only_no_data_rows(count: int) -> None:
    page = parse_text_concordance_page(
        _response(_generated_page([("", True)] * count)),
        requested_text_id="13250",
        requested_charset="S",
    )

    assert len(page.lemmas) == count
    assert all(item.cal_reports_no_data for item in page.lemmas)
    assert all(item.gloss.startswith("no data found for ") for item in page.lemmas)


def test_current_inline_mode_keeps_blank_rows_when_another_ordinary_row_has_a_gloss() -> None:
    page = parse_text_concordance_page(
        _response(_generated_page([("", False)] * 3 + [(" son", False), ("", True)])),
        requested_text_id="13250",
        requested_charset="S",
    )

    assert [(item.gloss, item.cal_reports_no_data) for item in page.lemmas][:4] == [
        ("", False),
        ("", False),
        ("", False),
        ("son", False),
    ]
    assert page.lemmas[4].cal_reports_no_data is True
