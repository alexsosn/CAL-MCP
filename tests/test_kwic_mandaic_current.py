"""Issue #380. Reduced equivalents of CAL's 2026-12-03 Mandaic KWIC responses."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceService,
    KwicFullContextPage,
    KwicScopeKind,
    parse_kwic_full_context_page,
    parse_kwic_result,
)

KWIC_URL = "https://cal.huc.edu/show1dialectKWIC.php?lemma=lyly%232&pos=N&texts=74"
JOHN_URL = "https://cal.huc.edu/get_a_kwicchapter.php?file=74402&sub=004&cset=M&target=7440200406"
AMULET_URL = "https://cal.huc.edu/get_a_kwicchapter.php?file=74702&sub=17&cset=M&target=7470217R12"
PLAIN_URL = "https://cal.huc.edu/get_a_kwicchapter.php?file=74799&sub=0&cset=M&target=74799014"
RETRIEVED_AT = datetime(2026, 12, 3, tzinfo=UTC)

JOHN_HIT = """
<p><span class="mono">7440200405</span> before<br>
<a href="/get_a_kwicchapter.php?file=74402&sub=004&cset=M&target=7440200406">
<span class="mono">7440200406</span></a> <b><span class="red">liliata</span></b><br>
<span class="mono">7440200407</span> after<br></p>
"""
KWIC = f"""
<div>Looking for <b>lyly#2 N</b> in  74<br></div>
{JOHN_HIT}
{JOHN_HIT}
<div><b>2</b> examples found for <b>lyly#2 N</b> in dialect 74</div>
<p><a href="/get_a_kwicchapter.php?file=74423&sub=0&cset=M&target=744230469">
<span class="mono">744230469</span></a> <b><span class="red">lilita</span></b><br></p>
<div><b>1</b> example found for <b>lly N</b> in dialect 74</div>
<div>Grand total: <b>3</b> examples across all forms</div>
"""
JOHN = """
<a href="/get_file_info.php?coord=74402">74402: John Book</a>
<table><tr style="font-weight:bold;"><td>004:06</td><td>
<a href="getlex.php?coord=7440200406&word=0&hasvariant=0">liliata</a>
</td></tr></table>
"""
AMULET = """
<a href="/get_file_info.php?coord=74702">74702: MandAm</a>
<table>
<tr style="font-weight:bold;"><td>MandAm 17.R12</td><td>
<a href="getlex.php?coord=7470217R12&word=0&hasvariant=0">lilita</a></td></tr>
<tr><td>MandAm 17.R22</td><td>
<a href="getlex.php?coord=7470217R22&word=2&hasvariant=0">word</a>
<a href="getlex.php?coord=7470217R22&word=3&hasvariant=0"></a></td></tr>
</table>
"""
PLAIN = """
<a href="/get_file_info.php?coord=74799">74799: </a>
<table>
<tr><td>013</td><td>before</td></tr>
<tr><td colspan="2"><hr></td></tr>
<tr style="font-weight:bold;"><td>014</td><td>liliata</td></tr>
<tr><td colspan="2"><hr></td></tr>
<tr><td><a href="comment.php?coord=74799020">020</a></td><td>after</td></tr>
</table>
"""


def _response(url: str, body: str) -> CalResponse:
    return CalResponse(200, url, body.encode(), "text/html; charset=UTF-8", RETRIEVED_AT)


class _FakeClock:
    """Fake monotonic time, so CAL's heavy-page spacing (D-030) does not really sleep."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.mark.anyio
async def test_mandaic_kwic_hits_round_trip_to_context() -> None:
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        if request.path == "show1dialectKWIC.php":
            return _response(KWIC_URL, KWIC)
        assert request.path == "get_a_kwicchapter.php"
        return _response(JOHN_URL, JOHN)

    clock = _FakeClock()
    client = CalHttpClient(transport=transport, clock=clock, sleep=clock.sleep)
    try:
        service = ConcordanceService(client)
        result = await service.kwic_dialect("lyly#2 N", "74")
        assert result.total == 3
        assert [
            (hit.target_coordinate, hit.form_lemma_key, hit.charset) for hit in result.hits
        ] == [
            ("7440200406", "lyly#2 N", "M"),
            ("7440200406", "lyly#2 N", "M"),
            ("744230469", "lly N", "M"),
        ]
        assert result.provenance.source_url == KWIC_URL
        assert result.provenance.retrieved_at == RETRIEVED_AT
        hit = result.hits[0]
        context = await service.kwic_full_context(
            hit.file_id, hit.target_coordinate, hit.charset, subtext_id=hit.subtext_id
        )
        assert context.lines[0].coordinate == hit.target_coordinate
        assert context.lines[0].tokens[0].text == "liliata"
        assert context.provenance.source_url == hit.full_context_url == JOHN_URL
        assert context.provenance.retrieved_at == RETRIEVED_AT
    finally:
        await client.aclose()
    assert len(requests) == 2
    assert dict(requests[1].params) == {
        "file": "74402",
        "sub": "004",
        "cset": "M",
        "target": "7440200406",
    }


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("cset=M", "cset=X", "unknown charset"),
        ('href="/get_a_kwicchapter', 'href="https://elsewhere.test/get_a_kwicchapter', "origin"),
        ("target=7440200406", "target=7440200407", "differs from its coordinate"),
    ],
)
def test_mandaic_kwic_validates_hit_links(old: str, new: str, error: str) -> None:
    with pytest.raises(ConcordanceParseError, match=error):
        parse_kwic_result(
            _response(KWIC_URL, KWIC.replace(old, new, 1)),
            lemma_key="lyly#2 N",
            scope_kind=KwicScopeKind.DIALECT,
            scope_ids=("74",),
        )


def test_mandaic_amulet_context_accepts_a_terminal_empty_slot() -> None:
    context = parse_kwic_full_context_page(
        _response(AMULET_URL, AMULET),
        requested_file_id="74702",
        requested_subtext_id="17",
        requested_target_coordinate="7470217R12",
        requested_charset="M",
    )
    assert [row.coordinate for row in context.lines] == ["7470217R12", "7470217R22"]
    assert [token.word_index for token in context.lines[1].tokens] == [2]


def _plain_page(body: str) -> KwicFullContextPage:
    return parse_kwic_full_context_page(
        _response(PLAIN_URL, body),
        requested_file_id="74799",
        requested_subtext_id="0",
        requested_target_coordinate="74799014",
        requested_charset="M",
    )


def test_plain_mandaic_context_binds_the_marked_target_and_preserves_comments() -> None:
    page = _plain_page(PLAIN)

    assert [line.coordinate for line in page.lines] == [None, "74799014", "74799020"]
    assert [line.display_coordinate for line in page.lines] == ["013", "014", "020"]
    assert all(not line.tokens for line in page.lines)
    assert page.lines[-1].comment_url == "https://cal.huc.edu/comment.php?coord=74799020"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (' style="font-weight:bold;"', ""),
        ("<td>014</td>", "<td>015</td>"),
        ("coord=74799020", "coord=74798020"),
        ('href="comment.php', 'href="https://elsewhere.test/comment.php'),
    ],
)
def test_plain_mandaic_context_rejects_mismatched_target_or_comment(old: str, new: str) -> None:
    with pytest.raises(ConcordanceParseError):
        _plain_page(PLAIN.replace(old, new))
