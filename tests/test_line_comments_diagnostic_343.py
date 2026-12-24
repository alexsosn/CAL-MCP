"""Safe offline invariants for a targeted, two-request CAL comment drift diagnostic."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from cal_mcp.client import CalResponse
from cal_mcp.line_comments_diagnostic import select_comment_coordinate, summarize_response

FIXTURES = Path(__file__).parent / "fixtures" / "cal"


def _response(filename: str, coordinate: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=f"https://cal.huc.edu/comment.php?coord={coordinate}",
        body=(FIXTURES / filename).read_bytes(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 10, tzinfo=UTC),
    )


def test_positive_comment_structural_summary_excludes_raw_content() -> None:
    response = _response("text_line_comments_pj_gen8_21.html", "8100110821")
    report = summarize_response(response, "8100110821")
    assert report["parse_status"] == "found"
    assert report["title_matches"] is True
    assert report["summary_cards"] == 1
    assert report["record_count"] == 2
    assert "וקבל" not in json.dumps(report, ensure_ascii=False)
    assert "source_text" not in report
    assert "body" not in report
    assert "html" not in report


def test_empty_comment_report_preserves_explicit_empty_state_without_raw_text() -> None:
    report = summarize_response(
        _response("text_line_comments_none.html", "999999999999"),
        "999999999999",
    )
    assert report["parse_status"] == "no_citations"
    assert report["empty_marker_count"] == 1
    assert report["record_count"] == 1
    assert report["parser_reason"] is None


def test_wrong_title_yields_only_an_allowlisted_reason() -> None:
    raw = _response("text_line_comments_none.html", "999999999999")
    altered = CalResponse(
        status_code=200,
        url=raw.url,
        body=raw.body.replace(b"999999999999</title>", b"111</title>", 1),
        content_type=raw.content_type,
        retrieved_at=raw.retrieved_at,
    )
    report = summarize_response(altered, "999999999999")
    assert report["parse_status"] == "drift"
    assert report["parser_reason"] == "title_identity"
    assert "CAL: citations" not in json.dumps(report)


def test_comment_selector_uses_only_exact_cal_returned_canonical_link() -> None:
    page = SimpleNamespace(
        lines=[
            SimpleNamespace(coordinate="1325001", comment_url=None),
            SimpleNamespace(
                coordinate="1325002",
                comment_url="https://cal.huc.edu/comment.php?coord=1325002",
            ),
        ]
    )
    assert select_comment_coordinate(page) == "1325002"


def test_selector_never_falls_back_to_a_line_without_a_comment_url() -> None:
    page = SimpleNamespace(lines=[SimpleNamespace(coordinate="1325001", comment_url=None)])
    assert select_comment_coordinate(page) is None


def test_selector_rejects_external_or_modified_comment_urls() -> None:
    for url in (
        "https://evil.example/comment.php?coord=1325002",
        "http://cal.huc.edu/comment.php?coord=1325002",
        "https://cal.huc.edu/comment.php?coord=1325002&extra=1",
        "https://cal.huc.edu/comment.php?coord=1325002#frag",
        "https://cal.huc.edu/comment.php?coord=1325003",
    ):
        page = SimpleNamespace(lines=[SimpleNamespace(coordinate="1325002", comment_url=url)])
        assert select_comment_coordinate(page) is None


def test_unsafe_nested_comment_markup_gets_finite_diagnostic_reason() -> None:
    raw = _response("text_line_comments_pj_gen8_21.html", "8100110821")
    altered = CalResponse(
        status_code=200,
        url=raw.url,
        body=raw.body.replace(
            b'<div class="summary-card">',
            b'<div class="summary-card"><p><p>',
            1,
        ),
        content_type=raw.content_type,
        retrieved_at=raw.retrieved_at,
    )
    report = summarize_response(altered, "8100110821")
    assert report["parse_status"] == "drift"
    assert report["structure_error"] == "nested_records"
    assert report["parser_reason"] == "nested_records"


def test_summary_outline_is_bounded_to_tag_names_not_cal_text() -> None:
    report = summarize_response(
        _response("text_line_comments_pj_gen8_21.html", "8100110821"),
        "8100110821",
    )
    assert isinstance(report["summary_tags"], list)
    assert "p" in report["summary_tags"]
    assert "span" in report["summary_tags"]
    assert len(report["summary_tags"]) <= 32
    block_tags = {"div", "p", "table", "tr", "td", "th", "ul", "li"}
    inline_tags = {"span", "br", "a", "b", "i", "em", "strong"}
    assert set(report["summary_tags"]) <= block_tags | inline_tags | {"other"}
    assert "ܡܐ" not in json.dumps(report, ensure_ascii=False)


def test_span_structure_records_nesting_and_css_roles_without_any_text() -> None:
    coordinate = "1325002"
    body = (
        "<html><head><title>CAL: citations and comments for 1325002</title></head>"
        '<body><div class="summary-card"><p>'
        '<span class="heb"><span class="syr">SECRET-SYRIAC</span></span>'
        '<span class="rom">SECRET-TRANSLATION</span>'
        "</p></div></body></html>"
    )
    response = CalResponse(
        status_code=200,
        url=f"https://cal.huc.edu/comment.php?coord={coordinate}",
        body=body.encode("utf-8"),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 11, 15, tzinfo=UTC),
    )
    report = summarize_response(response, coordinate)
    assert report["span_structure"] == [
        {"css_class": "heb", "parent_span": None, "depth": 0},
        {"css_class": "syr", "parent_span": "heb", "depth": 1},
        {"css_class": "rom", "parent_span": None, "depth": 0},
    ]
    assert "SECRET" not in json.dumps(report)


def test_span_class_tokens_are_ascii_and_length_bounded() -> None:
    coordinate = "1325002"
    body = (
        "<html><head><title>CAL: citations and comments for 1325002</title></head>"
        '<body><div class="summary-card"><p>'
        '<span class="ܥܒܪܝ">PRIVATE</span>'
        '<span class="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA">PRIVATE</span>'
        "</p></div></body></html>"
    )
    response = CalResponse(
        status_code=200,
        url=f"https://cal.huc.edu/comment.php?coord={coordinate}",
        body=body.encode("utf-8"),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 11, 15, tzinfo=UTC),
    )
    report = summarize_response(response, coordinate)
    assert [span["css_class"] for span in report["span_structure"]] == ["other", "other"]
    assert "PRIVATE" not in json.dumps(report)


def test_unrecognized_ascii_role_is_not_disclosed() -> None:
    from dataclasses import replace

    response = _response("text_line_comments_pj_gen8_21.html", "8100110821")
    response = replace(
        response, body=response.body.replace(b'class="heb"', b'class="privateRole"', 1)
    )
    report = summarize_response(response, "8100110821")
    assert report["parse_status"] == "drift"
    assert "privateRole" not in json.dumps(report)
