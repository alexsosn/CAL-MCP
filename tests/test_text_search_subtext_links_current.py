"""Issues #171 and #480: non-Mandaic showsubtexts.php links in text search results.

See docs/research/issue-171-text-search-subtext-links.md and research.md R-141.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.texts import (
    TextParseError,
    TextProvenance,
    TextSearchResult,
    parse_text_search_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
NEOFITI = FIXTURES / "text_search_neofiti_subtexts_current.html"
ONKELOS = FIXTURES / "text_search_onkelos_subtexts_current.html"
PESHITTA = FIXTURES / "text_search_peshitta_unicode_current.html"
GIANTS = FIXTURES / "text_search_giants_subtexts_current.html"
GINZA = FIXTURES / "text_search_ginza.html"


def _parse(body: bytes):
    return parse_text_search_page(
        CalResponse(
            status_code=200,
            url="https://cal.huc.edu/newsearchtxts.php",
            body=body,
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 9, 30, tzinfo=UTC),
        )
    )


def _shape(match):
    return (
        match.file_id,
        match.subtext_id,
        match.category_id,
        match.follow_up_tool,
    )


def test_neofiti_is_a_catalogue_node() -> None:
    (match,) = _parse(NEOFITI.read_bytes()).matches

    assert _shape(match) == (None, None, "54001", "cal_text_catalogue")
    assert match.label == "TN (Targum Neofiti)"
    assert match.description is not None
    assert match.description.startswith("book 1 chapter 2 verse 2")


def test_onkelos_result_names_a_catalogue_node_not_a_file() -> None:
    (match,) = _parse(ONKELOS.read_bytes()).matches

    assert _shape(match) == (None, None, "70703012", "cal_text_catalogue")
    assert match.label == "HS 3030"


def test_peshitta_mixes_text_links_and_unicode_catalogue_nodes() -> None:
    matches = _parse(PESHITTA.read_bytes()).matches

    assert [_shape(match) for match in matches] == [
        ("62018", None, None, "cal_text_page"),
        (None, None, "62001", "cal_text_catalogue"),
        (None, None, "62002", "cal_text_catalogue"),
        (None, None, "6203504", "cal_text_catalogue"),
    ]


def test_a_subtext_with_a_letter_opens_as_a_text() -> None:
    matches = _parse(GIANTS.read_bytes()).matches

    subtexts = ("", "123", "124", "203", "226", "530", "531", "532", "533")
    assert [_shape(match) for match in matches] == [
        *((None, None, f"44408{subtext}", "cal_text_catalogue") for subtext in subtexts),
        # CAL's own link for 6Q8 opens an empty list, so the text itself is named.
        ("44408", "6Q8", None, "cal_text_page"),
    ]
    assert matches[-1].label == "6Q8=6QGiants"
    assert matches[-1].description is None


def test_mandaic_subdivided_results_are_catalogue_nodes() -> None:
    matches = _parse(GINZA.read_bytes()).matches

    assert [_shape(match) for match in matches] == [
        (None, None, "74410", "cal_text_catalogue"),
        (None, None, "74411", "cal_text_catalogue"),
    ]


def test_mandaic_collection_link_in_roman_script_is_still_a_catalogue_node() -> None:
    body = GINZA.read_bytes().replace(b"subtext=74410&amp;cset=M", b"subtext=74410&amp;cset=R")

    assert _shape(_parse(body).matches[0]) == (None, None, "74410", "cal_text_catalogue")


@pytest.mark.parametrize(
    ("href", "message"),
    [
        (b"/showsubtexts.php?subtext=54001&cset=X", "invalid cset"),
        (b"/showsubtexts.php?subtext=54001", "invalid cset"),
        (b"/showsubtexts.php?subtext=54001&cset=H&cset=R", "invalid cset"),
        (b"/showsubtexts.php?subtext=5400a&cset=H", "invalid file identifier: '5400a'"),
        (b"/showsubtexts.php?subtext=44408Q&cset=H", "invalid file identifier: '44408Q'"),
        (b"/showsubtexts.php?subtext=444086Q8&cset=X", "invalid cset"),
        # Lettered numbers were not seen for Mandaic texts, nor for CPA ones in this script
        (b"/showsubtexts.php?subtext=55002001a&cset=H", "invalid file identifier"),
        (b"/showsubtexts.php?subtext=74425001a&cset=M", "invalid file identifier"),
        # Mandaic selector outside the Mandaic collection
        (b"/showsubtexts.php?subtext=54001&cset=M", "invalid cset"),
    ],
)
def test_unrecognised_subtext_links_fail_closed(href: bytes, message: str) -> None:
    body = NEOFITI.read_bytes().replace(b"/showsubtexts.php?subtext=54001&cset=H", href)

    with pytest.raises(TextParseError, match=message):
        _parse(body)


def test_mandaic_collection_link_in_another_script_fails_closed() -> None:
    body = GINZA.read_bytes().replace(b"subtext=74410&amp;cset=M", b"subtext=74410&amp;cset=H")

    with pytest.raises(TextParseError, match="invalid cset"):
        _parse(body)


def test_search_match_fields_are_serialized() -> None:
    page = _parse(PESHITTA.read_bytes())
    result = TextSearchResult(
        matches=page.matches,
        provenance=TextProvenance(
            source="CAL",
            source_url="https://cal.huc.edu/newsearchtxts.php",
            retrieved_at=datetime(2026, 9, 30, tzinfo=UTC),
            operation="search",
        ),
    )

    matches = result.to_dict()["matches"]
    assert isinstance(matches, list)
    assert matches[0]["file_id"] == "62018"
    assert matches[0]["category_id"] is None
    assert matches[0]["follow_up_tool"] == "cal_text_page"
    assert matches[1]["file_id"] is None
    assert matches[1]["category_id"] == "62001"
    assert matches[1]["follow_up_tool"] == "cal_text_catalogue"


def test_xx_nodes_keep_their_position_without_promising_a_reader() -> None:
    body = PESHITTA.read_bytes().replace(b"62001", b"XX2335303").replace(b"62002", b"XX2335320")
    matches = _parse(body).matches
    assert [_shape(match) for match in matches] == [
        ("62018", None, None, "cal_text_page"),
        (None, None, "XX2335303", None),
        (None, None, "XX2335320", None),
        (None, None, "6203504", "cal_text_catalogue"),
    ]


def test_xx_only_search_serializes_the_listed_node_without_a_reader() -> None:
    page = _parse(
        b"<h3>CAL search for texts like: papyrus. Click on the file number to view.</h3>"
        b'<div><a href="/showsubtexts.php?subtext=XX2335303&cset=R"><b>XX2335303 </a></b>'
        b": MiscPapFrags.13: B.3.c.55 Papyrus Fragments 13</div>"
    )
    result = TextSearchResult(
        matches=page.matches,
        provenance=TextProvenance(
            source="CAL",
            source_url="https://cal.huc.edu/newsearchtxts.php",
            retrieved_at=datetime(2026, 12, 30, tzinfo=UTC),
            operation="search",
        ),
    )
    assert result.to_dict()["matches"] == [
        {
            "category_id": "XX2335303",
            "file_id": None,
            "subtext_id": None,
            "follow_up_tool": None,
            "label": "MiscPapFrags.13",
            "description": "B.3.c.55 Papyrus Fragments 13",
        }
    ]


@pytest.mark.parametrize(
    "href",
    [
        b"https://outside.example/showsubtexts.php?subtext=XX2335303&cset=R",
        b"/other/showsubtexts.php?subtext=XX2335303&cset=R",
        b"/showsubtexts.php?subtext=XX2335303&cset=R#other",
        b"/showsubtexts.php?subtext=XX2335303&cset=R&file=54001",
        b"/showsubtexts.php?subtext=XX2335303&cset=R&cset=R",
        b"/showsubtexts.php?subtext=XX2335303&cset=M",
        b"/showsubtexts.php?subtext=XX2335304&cset=R",
    ],
)
def test_xx_node_requires_an_unambiguous_cal_link(href: bytes) -> None:
    body = NEOFITI.read_bytes().replace(b"54001", b"XX2335303")
    with pytest.raises(TextParseError):
        _parse(body.replace(b"/showsubtexts.php?subtext=XX2335303&cset=H", href))


@pytest.mark.parametrize(
    "value", [b"XX", b"XX233530A", b"XX233530", b"XX23353030", b"XX2335303%2F"]
)
def test_malformed_xx_node_still_fails(value: bytes) -> None:
    with pytest.raises(TextParseError):
        _parse(NEOFITI.read_bytes().replace(b"54001", value))
