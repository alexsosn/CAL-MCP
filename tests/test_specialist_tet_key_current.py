"""Issue #366: CAL can echo a lemma key's `+` (ṭ) as `T`."""

from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import pytest

from cal_mcp.bibliography import BibliographyParseError, BibliographyService
from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.targum import TargumParseError, TargumService
from cal_mcp.targum_concordance_examples import (
    TargumConcordanceExamplesParseError,
    TargumConcordanceExamplesService,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
CONCORDANCE = FIXTURES / "targum_concordance_qtl_tet_current.html"
EXAMPLES = FIXTURES / "targum_concordance_examples_qtl_81004_tet_current.html"
BIBLIOGRAPHY = FIXTURES / "bibliography_lemma_qtl_tet_current.html"
STAMP = datetime(2026, 12, 2, tzinfo=UTC)
CAL = "https://cal.huc.edu/"


def _client(fixture: Path, key: str, *replacements: tuple[str, str]) -> CalHttpClient:
    lemma, pos = key.split()
    request = {
        CONCORDANCE: CalRequest(
            "POST", "showtargumKWIC.php", data=(("lemma", lemma), ("pos", pos))
        ),
        EXAMPLES: CalRequest(
            "GET",
            "show1dialectKWIC.php",
            params=(("lemma", lemma), ("pos", pos), ("texts", "81004"), ("charset", "H")),
        ),
        BIBLIOGRAPHY: CalRequest("GET", "getbiblemma.php", params=(("myauthor", key),)),
    }[fixture]
    url = CAL + request.path
    if request.params:
        url += "?" + urlencode(request.params)

    body = fixture.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in body
        body = body.replace(old, new)

    async def transport(sent: CalRequest, config: CalClientConfig) -> CalResponse:
        assert sent == request
        return CalResponse(200, url, body.encode(), "text/html; charset=UTF-8", STAMP)

    return CalHttpClient(transport=transport)


@pytest.mark.anyio
async def test_targum_concordance_accepts_tet_echoes_and_keeps_cal_example_links() -> None:
    async with _client(CONCORDANCE, "q+l V") as client:
        result = await TargumService(client).concordance("q+l V")

    assert result.lemma_key == result.provenance.lemma_key == "q+l V"
    assert result.provenance.source_url == CAL + "showtargumKWIC.php"
    assert result.provenance.retrieved_at == STAMP
    assert result.total == 218
    assert [(row.label, row.count) for row in result.rows] == [("Onqelos", 210), ("TgJob", 8)]
    assert result.rows[1].example_url == (
        CAL + "show1dialectKWIC.php?lemma=qTl&pos=V&texts=81004&charset=H"
    )
    assert result.to_dict()["rows"][1]["text_ids"] == ["81004"]


@pytest.mark.anyio
@pytest.mark.parametrize("heading_key", ["qTl V", "q+l V"])
async def test_targum_examples_keep_the_requested_hits_with_empty_related_forms(
    heading_key: str,
) -> None:
    async with _client(EXAMPLES, "q+l V", ("qTl V", heading_key)) as client:
        result = await TargumConcordanceExamplesService(client).examples("q+l V", ["81004"])

    assert result.lemma_key == result.provenance.lemma_key == "q+l V"
    assert result.provenance.source_url == (
        CAL + "show1dialectKWIC.php?lemma=q%2Bl&pos=V&texts=81004&charset=H"
    )
    assert result.provenance.retrieved_at == STAMP
    assert result.total == 1
    (hit,) = result.hits
    assert (hit.file_id, hit.target_coordinate) == ("81004", "8100401151")


@pytest.mark.anyio
async def test_bibliography_lemma_preserves_key_and_cal_heading() -> None:
    async with _client(BIBLIOGRAPHY, "q+l V") as client:
        result = await BibliographyService(client).lemma("q+l V")

    assert result.query == result.provenance.submitted_query == "q+l V"
    assert result.provenance.source_url == CAL + "getbiblemma.php?myauthor=q%2Bl+V"
    assert result.provenance.retrieved_at == STAMP
    assert result.heading == "CAL Bibliography for qTl V"
    (record,) = result.records
    assert record.citation.startswith("Tropper, J.")
    assert record.links[0].query_value == "BA"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("key", "echo"),
    [("q+l V", "ql V"), ("q+l+ V", "qTl+ V"), ("q+l V", "kTl V"), ("qtl V", "qTl V")],
)
async def test_partial_or_different_tet_heading_fails_closed(key: str, echo: str) -> None:
    async with _client(CONCORDANCE, key, ("counts for qTl V", f"counts for {echo}")) as client:
        with pytest.raises(TargumParseError, match="heading does not match"):
            await TargumService(client).concordance(key)
    async with _client(EXAMPLES, key, ("qTl V", echo)) as client:
        with pytest.raises(TargumConcordanceExamplesParseError, match="heading contradicts"):
            await TargumConcordanceExamplesService(client).examples(key, ["81004"])
    async with _client(BIBLIOGRAPHY, key, ("qTl V", echo)) as client:
        with pytest.raises(BibliographyParseError, match="heading does not match"):
            await BibliographyService(client).lemma(key)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ('lemma "qTl V"', 'lemma "qTl N"', "statement names another lemma"),
        ("lemma=qTl&amp;pos=V", "lemma=ql&amp;pos=V", "link contradicts"),
    ],
)
async def test_targum_concordance_rejects_conflicting_echoes(
    old: str, new: str, error: str
) -> None:
    async with _client(CONCORDANCE, "q+l V", (old, new)) as client:
        with pytest.raises(TargumParseError, match=error):
            await TargumService(client).concordance("q+l V")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("<b>q+l V</b> in dialect", "<b>qTl V</b> in dialect"),
        ("<b>k+l V</b> in dialect 81004", "<b>k+l V</b> in dialect 81005"),
        ("No examples found for <b>k+l V", "<b>1</b> examples found for <b>k+l V"),
        ("<b>k+l V</b> in dialect 81004", "<b>q+l V</b> in dialect 81004"),
        ("Grand total: <b>1", "Grand total: <b>2"),
    ],
)
async def test_targum_examples_reject_conflicting_summaries(old: str, new: str) -> None:
    async with _client(EXAMPLES, "q+l V", (old, new)) as client:
        with pytest.raises(TargumConcordanceExamplesParseError, match="total"):
            await TargumConcordanceExamplesService(client).examples("q+l V", ["81004"])


@pytest.mark.anyio
async def test_targum_examples_reject_a_hit_outside_the_requested_form() -> None:
    summary = "<div><b>1</b> examples found for <b>q+l V</b> in dialect 81004</div><br>"
    async with _client(EXAMPLES, "q+l V", (summary, ""), ("<p>", summary + "<p>")) as client:
        with pytest.raises(TargumConcordanceExamplesParseError, match="count"):
            await TargumConcordanceExamplesService(client).examples("q+l V", ["81004"])


@pytest.mark.anyio
async def test_targum_examples_keep_single_form_requirement_for_a_key_without_plus() -> None:
    async with _client(EXAMPLES, "mlk N", ("qTl V", "mlk N"), ("q+l V", "mlk N")) as client:
        with pytest.raises(TargumConcordanceExamplesParseError, match="total"):
            await TargumConcordanceExamplesService(client).examples("mlk N", ["81004"])


# Guards the #368 review found untested (each survived a mutation removing it).


@pytest.mark.anyio
async def test_targum_concordance_rejects_title_and_heading_in_different_spellings() -> None:
    # A deliberately conservative choice, not an observed CAL rule: each spelling alone is
    # accepted, but the <title> and a body heading must name the key the same way. (The
    # attestation statement may differ; R-093 records CAL mixing spellings across a page.)
    heading = "<body>\n<h1>CAL: Targum KWIC counts for q+l V</h1>"
    async with _client(CONCORDANCE, "q+l V", ("<body>", heading)) as client:
        with pytest.raises(TargumParseError, match="heading does not match"):
            await TargumService(client).concordance("q+l V")


@pytest.mark.anyio
async def test_targum_examples_reject_a_second_positive_form_with_only_unrendered_hits() -> None:
    # Totals agree (1 + 1 = 2), but the second form's hit is only CAL's "line not found"
    # notice, so it would otherwise be dropped without trace.
    second_form = (
        "<div>error: line not found for 8100402011</div><br>"
        "<div><b>1</b> examples found for <b>k+l V"
    )
    async with _client(
        EXAMPLES,
        "q+l V",
        ("<div>No examples found for <b>k+l V", second_form),
        ("Grand total: <b>1", "Grand total: <b>2"),
    ) as client:
        with pytest.raises(TargumConcordanceExamplesParseError, match="total"):
            await TargumConcordanceExamplesService(client).examples("q+l V", ["81004"])


@pytest.mark.anyio
@pytest.mark.parametrize("echo", ["\\$Tr N", "$Tr N", "\\$+r N", "$+r N"])
async def test_bibliography_lemma_accepts_escaped_and_t_spelled_echoes_together(echo: str) -> None:
    # CAL backslash-escapes "$" (R-075) and may also write "+" as "T" (R-093).
    async with _client(BIBLIOGRAPHY, "$+r N", ("qTl V", echo)) as client:
        result = await BibliographyService(client).lemma("$+r N")

    assert result.query == "$+r N"
    assert result.heading == f"CAL Bibliography for {echo}"
