"""Two unusual parts of speech in CAL (R-128). They must not hide the whole page."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.lexicon import LexiconParseError, parse_browse_page
from cal_mcp.lexicon_browse import parse_lexicon_browse_page

# Two rows with CAL's markup, reduced from the page for the prefix ``mrx``.
_ROWS = """<table><tr><td><a href="oneentry.php?lemma=mrxqny A&cits=all" target="_self">
<span class="lem"><font color="#0000A0">mrḥqny</font></span>
(<span class="uni">marḥəqānāy</span>) <pos>{pos}</pos>
</a><br>&nbsp;&nbsp;<span class="gloss"> of divorce</span><tr><td>
<a href="oneentry.php?lemma=mrxw N&cits=all" target="_self">
<span class="lem"><font color="#0000A0">mrḥw, mrḥwtˀ</font></span> <pos>n.f.</pos>
</a><br>&nbsp;&nbsp;<span class="gloss"> audacity</span></td></tr></table>"""


def _response(pos: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url="https://cal.huc.edu/browseSKEYheaders.php?first3=%22mrx%22",
        body=_ROWS.format(pos=pos).encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 25, tzinfo=UTC),
    )


@pytest.mark.parametrize("parser", [parse_lexicon_browse_page, parse_browse_page])
def test_comma_after_part_of_speech_keeps_the_row_and_cal_spelling(parser: object) -> None:
    page = parser(_response("adj,"))  # type: ignore[operator]

    first, second = page.entries
    assert first.lemma_key == "mrxqny A"
    assert first.headwords == ("mrḥqny",)
    assert first.pronunciation == "marḥəqānāy"
    assert first.part_of_speech == "adj,"
    assert first.gloss == "of divorce"
    assert second.lemma_key == "mrxw N"


@pytest.mark.parametrize("parser", [parse_lexicon_browse_page, parse_browse_page])
def test_question_mark_in_parentheses_is_part_of_the_part_of_speech(parser: object) -> None:
    page = parser(_response("n.m./f.(?)"))  # type: ignore[operator]

    assert page.entries[0].part_of_speech == "n.m./f.(?)"
    assert page.entries[0].gloss == "of divorce"
    assert page.entries[1].lemma_key == "mrxw N"


@pytest.mark.parametrize("pos", ["adj,,", "zzz,", "n.f.,", ",", "zzz", "(?)", "zzz(?)"])
def test_unknown_marked_part_of_speech_still_fails_closed(pos: str) -> None:
    with pytest.raises(LexiconParseError):
        parse_lexicon_browse_page(_response(pos))
