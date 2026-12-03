"""Issue #382. Reduced equivalents of CAL's 2026-12-03 Jerusalem Talmud page."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.texts import TextParseError, TextService, parse_text_page
from cal_mcp.token_analysis import TokenAnalysisService

PAGE_URL = "https://cal.huc.edu/get_a_chapter.php?file=53300&sub=12&page=0"
TOKEN_URL = "https://cal.huc.edu/getlex.php?coord=533001202b0802&word=1"
RETRIEVED_AT = datetime(2026, 12, 3, tzinfo=UTC)
PAGE = """
<a href="/get_file_info.php?coord=5330012">53300: PTalmud Šab</a>
<table class="text-display">
<tr><td>12 02.b:08 )02(</td><td>
<a href="getlex.php?coord=533001202b0802&word=0&hasvariant=0">l)</a>
<a href="getlex.php?coord=533001202b0802&word=1&hasvariant=0">)tynN</a>
</td></tr>
</table>
"""
TOKEN = """
<h2>Click on a headword to see a complete lexicon entry</h2><br>)ty verb G
<table><tr><td><a class="lexlink" href="oneentry.php?lemma=%29ty+V&cits=all">
<span class="lem"><font color="#0000A0">ˀty</font></span>
<span class="rom"><pos>vb. </pos></span>
<span class="mgP">to come, arrive</a></span><br>
</td></tr></table>
<hr><a href="/newtextmenu.html">← Return to the Text Browser</a>
"""


def _response(url: str, body: str) -> CalResponse:
    return CalResponse(200, url, body.encode(), "text/html; charset=UTF-8", RETRIEVED_AT)


@pytest.mark.anyio
async def test_page_and_token_analysis_preserve_the_coordinate_and_provenance() -> None:
    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        if request.path == "get_a_chapter.php":
            assert dict(request.params) == {"file": "53300", "sub": "12", "page": "0"}
            return _response(PAGE_URL, PAGE)
        assert request.path == "getlex.php"
        assert dict(request.params) == {"coord": "533001202b0802", "word": "1"}
        return _response(TOKEN_URL, TOKEN)

    client = CalHttpClient(transport=transport)
    try:
        result = await TextService(client).page("53300", subtext_id="12")
        assert result.page is not None
        token = result.page.lines[0].tokens[1]
        analysis = await TokenAnalysisService(client).analyze(token.coordinate, token.word_index)
    finally:
        await client.aclose()

    assert result.page is not None
    line = result.page.lines[0]
    assert line.coordinate == "533001202b0802"
    assert line.display_coordinate == "12 02.b:08 )02("
    assert [(token.coordinate, token.word_index) for token in line.tokens] == [
        ("533001202b0802", 0),
        ("533001202b0802", 1),
    ]
    assert line.tokens[0].lexical_url == (
        "https://cal.huc.edu/getlex.php?coord=533001202b0802&word=0&hasvariant=0"
    )
    assert result.provenance.source_url == PAGE_URL
    assert result.provenance.retrieved_at == RETRIEVED_AT
    assert analysis.candidates[0].lemma.lemma_key == ")ty V"
    assert analysis.coordinate == token.coordinate
    assert analysis.word_index == token.word_index
    assert analysis.provenance.source_url == TOKEN_URL
    assert analysis.provenance.retrieved_at == RETRIEVED_AT


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (PAGE.replace("533001202b0802", "533001302b0802"), "tractate"),
        (PAGE.replace("533001202b0802", "533001202e0802"), "Jerusalem Talmud coordinate"),
        (PAGE.replace("533001202b0802", "533001202b0902", 1), "multiple machine coordinates"),
    ],
)
def test_jerusalem_talmud_rejects_malformed_or_foreign_coordinates(body: str, error: str) -> None:
    with pytest.raises(TextParseError, match=error):
        parse_text_page(
            _response(PAGE_URL, body),
            requested_file_id="53300",
            requested_subtext_id="12",
            requested_page=1,
        )
