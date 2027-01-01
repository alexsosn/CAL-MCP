"""Issue #409: read a CAL text page in a chosen script (CAL's ``cset``), R-108 and D-032."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError
from cal_mcp.texts import (
    TextPageResult,
    TextPageStatus,
    TextParseError,
    TextService,
    parse_text_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
TEL_DAN_HEBREW = FIXTURES / "text_page_tel_dan_13250_hebrew_current.html"
TEL_DAN_TRANSLITERATION = FIXTURES / "text_page_tel_dan_13250_transliteration_current.html"
AHIQAR_TRANSLITERATION = FIXTURES / "text_page_ahiqar_23600_transliteration_current.html"
TEL_DAN_DEFAULT = FIXTURES / "text_page_tel_dan.html"
PHILEMON_SYRIAC = FIXTURES / "text_page_philemon_62057_syriac_current.html"
BT_BER_HEBREW = FIXTURES / "text_page_bt_ber_p2_hebrew_current.html"
MANDAIC_SCRIPT = FIXTURES / "text_page_mandaic_74401_12_mandaic_current.html"
CPA_CSET_R = FIXTURES / "text_page_cpa_55000_01001a_cset_r_current.html"
MISSING = FIXTURES / "text_page_missing.html"
GINZA_001 = FIXTURES / "text_page_ginza_right_001_current.html"
MANDAIC_CAL_CODE = FIXTURES / "text_page_mandaic_74401_12_cal_code_current.html"
PLAIN_MANDAIC_TRANSLITERATION = (
    FIXTURES / "text_page_plain_mandaic_74420_transliteration_current.html"
)


class RecordingTransport:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        query = "&".join(f"{name}={value}" for name, value in request.params)
        return CalResponse(
            status_code=200,
            url=f"https://cal.huc.edu/get_a_chapter.php?{query}",
            body=self.body,
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 9, tzinfo=UTC),
        )


async def _page(
    body: bytes,
    file_id: str,
    *,
    subtext_id: str | None = None,
    page: int = 1,
    script: str | None = None,
) -> tuple[TextPageResult, RecordingTransport]:
    transport = RecordingTransport(body)
    client = CalHttpClient(transport=transport)
    try:
        result = await TextService(client).page(
            file_id, subtext_id=subtext_id, page=page, script=script
        )
    finally:
        await client.aclose()
    return result, transport


def _response(body: bytes, url: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=url,
        body=body,
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 9, tzinfo=UTC),
    )


@pytest.mark.anyio
async def test_omitted_script_keeps_the_request_and_reports_null() -> None:
    result, transport = await _page(TEL_DAN_DEFAULT.read_bytes(), "13250")

    assert transport.requests[0].params == (("file", "13250"), ("page", "0"))
    assert result.script is None
    assert result.to_dict()["script"] is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("fixture", "file_id", "subtext_id", "page", "script", "params"),
    [
        (
            TEL_DAN_HEBREW,
            "13250",
            None,
            1,
            "hebrew",
            (("file", "13250"), ("cset", "H"), ("page", "0")),
        ),
        (
            TEL_DAN_TRANSLITERATION,
            "13250",
            None,
            1,
            "unicode_transliteration",
            (("file", "13250"), ("cset", "T"), ("page", "0")),
        ),
        (
            PHILEMON_SYRIAC,
            "62057",
            None,
            1,
            "syriac",
            (("file", "62057"), ("cset", "S"), ("page", "0")),
        ),
        (
            BT_BER_HEBREW,
            "71001",
            None,
            2,
            "hebrew",
            (("file", "71001"), ("cset", "H"), ("page", "1")),
        ),
        (
            MANDAIC_SCRIPT,
            "74401",
            "12",
            1,
            "mandaic",
            (("cset", "J"), ("file", "74401"), ("sub", "12")),
        ),
    ],
)
async def test_script_is_sent_as_cals_cset_and_reported(
    fixture: Path,
    file_id: str,
    subtext_id: str | None,
    page: int,
    script: str,
    params: tuple[tuple[str, str], ...],
) -> None:
    result, transport = await _page(
        fixture.read_bytes(), file_id, subtext_id=subtext_id, page=page, script=script
    )

    assert [request.params for request in transport.requests] == [params]
    assert result.script == script
    assert result.to_dict()["script"] == script
    assert result.page is not None
    assert result.page.lines


@pytest.mark.anyio
async def test_hebrew_tel_dan_keeps_cal_handles_dividers_and_empty_slots() -> None:
    result, _ = await _page(TEL_DAN_HEBREW.read_bytes(), "13250", script="hebrew")

    assert result.page is not None
    first, third = result.page.lines
    assert first.coordinate == "1325001"
    assert first.display_coordinate == "01"
    # CAL renders the word divider as its own linked word and ends the row with an
    # empty lexical slot; neither appears in its Roman renderings (R-108).
    assert [(token.word_index, token.text) for token in first.tokens][:4] == [
        (0, "[\u0660\u0660\u0660"),
        (1, "\u0660\u0660\u0660]\u05de\u05e8"),
        (2, "*"),
        (3, "\u05e2[\u0660\u0660\u0660"),
    ]
    assert first.empty_word_indexes == (6,)
    assert third.coordinate == "1325003"
    assert third.display_coordinate == "03"
    assert third.comment_url == "https://cal.huc.edu/comment.php?coord=1325003"
    assert third.tokens[0].text == "\u05d5\u05d9\u05e9\u05db\u05d1"
    assert third.tokens[0].lexical_url == (
        "https://cal.huc.edu/getlex.php?coord=1325003&word=0&hasvariant=0"
    )
    assert "cset=H" in result.provenance.source_url


@pytest.mark.anyio
async def test_every_transliteration_handle_is_a_hebrew_handle() -> None:
    transliterated, _ = await _page(
        TEL_DAN_TRANSLITERATION.read_bytes(), "13250", script="unicode_transliteration"
    )
    hebrew, _ = await _page(TEL_DAN_HEBREW.read_bytes(), "13250", script="hebrew")

    assert transliterated.page is not None and hebrew.page is not None
    roman = {
        (token.coordinate, token.word_index): token.text
        for line in transliterated.page.lines
        for token in line.tokens
    }
    square = {
        (token.coordinate, token.word_index) for line in hebrew.page.lines for token in line.tokens
    }
    assert roman[("1325001", 3)] == "ʿ[,,,"
    assert roman[("1325003", 0)] == "wyškb"
    assert set(roman) <= square


@pytest.mark.anyio
async def test_syriac_philemon_reads_through_poetic_spans() -> None:
    result, _ = await _page(PHILEMON_SYRIAC.read_bytes(), "62057", script="syriac")

    assert result.page is not None
    (line,) = result.page.lines
    assert line.coordinate == "620570101"
    assert line.display_coordinate == "01"
    assert line.tokens[0].text == "\u0726\u073f\u0730\u0718\u0720\u0733\u0718\u0723"
    assert [token.word_index for token in line.tokens] == list(range(len(line.tokens)))


@pytest.mark.anyio
async def test_hebrew_talmud_page_keeps_navigation_and_empty_bablex_slot() -> None:
    result, _ = await _page(BT_BER_HEBREW.read_bytes(), "71001", page=2, script="hebrew")

    assert result.page is not None
    assert (result.page.page, result.page.page_count, result.page.total_lines) == (2, 50, 2251)
    assert (result.page.previous_page, result.page.next_page) == (1, 3)
    (line,) = result.page.lines
    assert line.coordinate == "7100101003124"
    assert line.tokens[0].lexical_url == "https://cal.huc.edu/bablex.php?coord=7100101003124&word=0"
    assert line.empty_word_indexes == (6,)


@pytest.mark.anyio
async def test_mandaic_script_page_keeps_mandaic_navigation() -> None:
    result, _ = await _page(MANDAIC_SCRIPT.read_bytes(), "74401", subtext_id="12", script="mandaic")

    assert result.page is not None
    assert (result.page.page, result.page.page_count, result.page.next_page) == (1, 20, 2)
    (line,) = result.page.lines
    assert line.coordinate == "74401120758"
    assert line.tokens[0].text == ("\u084c\u0854\u0840\u0841\u0840\u084c\u0840\u0853\u0840\u0849")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("file_id", "subtext_id", "script"),
    [
        ("13250", None, "transliteration"),
        ("13250", None, "roman"),
        ("13250", None, "semitic"),
        ("13250", None, "H"),
        ("13250", None, "Hebrew"),
        ("13250", None, "serto"),
        ("13250", None, ""),
        ("13250", None, 1),
        ("13250", None, True),
        # Mandaic script on a non-Mandaic text gives a partial rendering (R-108).
        ("13250", None, "mandaic"),
        ("62057", None, "mandaic"),
        # CAL's Hebrew rendering of Mandaic texts leaves D, H and J in Roman letters (R-108);
        # its Syriac rendering of them is unverified.
        ("74401", "12", "hebrew"),
        ("74420", None, "hebrew"),
        ("74501", None, "hebrew"),
        ("74401", "12", "syriac"),
        ("74420", None, "syriac"),
        # CAL replaces R and T with its CPA script on CPA texts (R-108).
        ("55000", "01001a", "cal_code"),
        ("55000", "01001a", "unicode_transliteration"),
        ("55000", "01001a", "syriac"),
        ("55430", None, "hebrew"),
    ],
)
async def test_unsupported_script_fails_before_any_request(
    file_id: str, subtext_id: str | None, script: object
) -> None:
    transport = RecordingTransport(b"")
    client = CalHttpClient(transport=transport)
    try:
        with pytest.raises(CalInputError, match="script"):
            await TextService(client).page(file_id, subtext_id=subtext_id, script=script)  # type: ignore[arg-type]
    finally:
        await client.aclose()

    assert transport.requests == []


@pytest.mark.anyio
async def test_cpa_input_error_explains_that_cal_keeps_its_cpa_script() -> None:
    client = CalHttpClient(transport=RecordingTransport(b""))
    try:
        with pytest.raises(CalInputError, match="Christian Palestinian Aramaic"):
            await TextService(client).page("55000", subtext_id="01001a", script="cal_code")
    finally:
        await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("script", ["cal_code", "unicode_transliteration"])
async def test_mandaic_texts_accept_cal_code_and_transliteration(script: str) -> None:
    transport = RecordingTransport(b"<html><body></body></html>")
    client = CalHttpClient(transport=transport)
    try:
        with pytest.raises(TextParseError):
            await TextService(client).page("74501", script=script)
    finally:
        await client.aclose()

    letter = {"cal_code": "R", "unicode_transliteration": "T"}[script]
    assert [request.params for request in transport.requests] == [
        (("cset", letter), ("file", "74501"))
    ]


@pytest.mark.anyio
async def test_mandaic_page_in_cal_code_keeps_its_handles_and_navigation() -> None:
    result, transport = await _page(
        MANDAIC_CAL_CODE.read_bytes(), "74401", subtext_id="12", script="cal_code"
    )

    assert transport.requests[0].params == (("cset", "R"), ("file", "74401"), ("sub", "12"))
    assert result.page is not None
    assert (result.page.page, result.page.page_count, result.page.next_page) == (1, 20, 2)
    (line,) = result.page.lines
    assert line.coordinate == "74401120758"
    assert [(token.word_index, token.text) for token in line.tokens] == [
        (0, "m$abamarai"),
        (1, "blibadakia"),
    ]


@pytest.mark.anyio
async def test_plain_mandaic_text_in_transliteration_keeps_its_plain_row() -> None:
    result, transport = await _page(
        PLAIN_MANDAIC_TRANSLITERATION.read_bytes(), "74420", script="unicode_transliteration"
    )

    assert transport.requests[0].params == (("cset", "T"), ("file", "74420"))
    assert result.page is not None
    (line,) = result.page.lines
    assert line.coordinate is None
    assert line.display_coordinate == "par. 104"
    assert line.tokens == ()
    assert line.text.startswith(", ku\u0161\u1e6da asinkun b\u0161umaihun")


def test_page_rendered_in_another_cset_is_parser_drift() -> None:
    # CAL answered cset=R on this CPA text with its CPA script, and its links say cset=C.
    response = _response(
        CPA_CSET_R.read_bytes(),
        "https://cal.huc.edu/get_a_chapter.php?file=55000&sub=01001a&cset=R&page=0",
    )

    with pytest.raises(TextParseError, match="cset"):
        parse_text_page(
            response,
            requested_file_id="55000",
            requested_subtext_id="01001a",
            requested_page=1,
            requested_cset="R",
        )


@pytest.mark.anyio
async def test_page_echoing_another_script_is_parser_drift() -> None:
    with pytest.raises(TextParseError, match="cset"):
        await _page(TEL_DAN_HEBREW.read_bytes(), "13250", script="syriac")


@pytest.mark.anyio
async def test_script_toggles_that_carry_a_page_are_not_echoes() -> None:
    # Issue #493: on a text of several pages CAL's "View in ..." toggles keep the page number.
    result, transport = await _page(
        AHIQAR_TRANSLITERATION.read_bytes(), "23600", script="unicode_transliteration"
    )

    assert transport.requests[0].params == (("file", "23600"), ("cset", "T"), ("page", "0"))
    assert result.script == "unicode_transliteration"
    assert result.page is not None
    assert (result.page.page, result.page.page_count, result.page.next_page) == (1, 5, 2)
    (line,) = result.page.lines
    assert line.coordinate == "236000001"
    assert [(token.word_index, token.text) for token in line.tokens[2:5]] == [
        (2, "\u02be\u1e25yqr"),
        (3, "\u0161mh"),
        (4, "spr"),
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"cset=T&return=", b"cset=R&return="),
        (b"cset=T&page=0&variants=0", b"cset=R&page=0&variants=0"),
        (b"cset=T&clen=5&page=1", b"cset=R&clen=5&page=1"),
        (b"cset=T&amp;page=all", b"cset=R&amp;page=all"),
    ],
    ids=["ask-ai", "variants", "next", "show-all"],
)
async def test_each_echo_beside_paged_toggles_is_still_checked(old: bytes, new: bytes) -> None:
    body = AHIQAR_TRANSLITERATION.read_bytes()
    assert old in body

    with pytest.raises(TextParseError, match="rendered this text page with cset=R,"):
        await _page(body.replace(old, new), "23600", script="unicode_transliteration")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"cset=T&return=", b"cset=R&return="),
        (b"cset=T&page=0&variants=0", b"cset=R&page=0&variants=0"),
    ],
    ids=["ask-ai", "variants"],
)
async def test_only_a_script_link_can_be_a_toggle(old: bytes, new: bytes) -> None:
    # The label alone does not exempt CAL's other links from the check.
    body = AHIQAR_TRANSLITERATION.read_bytes().replace(old, new)
    for label in (b"Ask AI about a passage", b"Hide manuscript variants"):
        assert label in body
        body = body.replace(label, b"View in another window")

    with pytest.raises(TextParseError, match="rendered this text page with cset=R,"):
        await _page(body, "23600", script="unicode_transliteration")


@pytest.mark.anyio
async def test_toggle_label_may_use_other_whitespace() -> None:
    body = AHIQAR_TRANSLITERATION.read_bytes().replace(b"View in ", b"View&nbsp;in\n")

    result, _ = await _page(body, "23600", script="unicode_transliteration")

    assert result.page is not None


@pytest.mark.anyio
async def test_text_after_a_link_is_not_its_label() -> None:
    link = b'<a href="get_a_chapter.php?file=23600&sub=&cset=R&page=1"></a>View in '
    body = AHIQAR_TRANSLITERATION.read_bytes().replace(b"<table", link + b"<table", 1)

    with pytest.raises(TextParseError, match="rendered this text page with cset=R,"):
        await _page(body, "23600", script="unicode_transliteration")


@pytest.mark.anyio
async def test_variants_link_without_a_page_is_checked() -> None:
    body = TEL_DAN_TRANSLITERATION.read_bytes()
    assert b"cset=T&variants=0" in body

    with pytest.raises(TextParseError, match="rendered this text page with cset=R,"):
        await _page(
            body.replace(b"cset=T&variants=0", b"cset=R&variants=0"),
            "13250",
            script="unicode_transliteration",
        )


@pytest.mark.anyio
async def test_script_toggles_alone_do_not_confirm_the_script() -> None:
    # A toggle naming the requested script offers it; it does not say the page is in it.
    body = (
        b'<html><body><a href="get_a_chapter.php?file=23600&sub=&cset=T&page=0">'
        b"View in <b>Transliteration</b></a></body></html>"
    )

    with pytest.raises(TextParseError, match="repeats no cset"):
        await _page(body, "23600", script="unicode_transliteration")


@pytest.mark.anyio
async def test_page_without_any_cset_echo_is_parser_drift() -> None:
    with pytest.raises(TextParseError, match="cset"):
        await _page(TEL_DAN_DEFAULT.read_bytes(), "13250", script="hebrew")


@pytest.mark.anyio
async def test_navigation_in_another_script_is_parser_drift() -> None:
    body = BT_BER_HEBREW.read_bytes().replace(b"cset=H&clen=5&page=2", b"cset=R&clen=5&page=2", 1)

    with pytest.raises(TextParseError, match="cset"):
        await _page(body, "71001", page=2, script="hebrew")


@pytest.mark.anyio
async def test_mandaic_navigation_in_another_script_is_parser_drift() -> None:
    body = MANDAIC_SCRIPT.read_bytes().replace(b"cset=J&clen=5&page=1", b"cset=M&clen=5&page=1")

    with pytest.raises(TextParseError, match="cset"):
        await _page(body, "74401", subtext_id="12", script="mandaic")


@pytest.mark.anyio
async def test_default_request_still_accepts_a_page_without_echo_links() -> None:
    # Without a script no new check applies: the pre-#409 behaviour is unchanged.
    result, _ = await _page(TEL_DAN_DEFAULT.read_bytes(), "13250")

    assert result.page is not None


@pytest.mark.anyio
async def test_empty_bablex_slot_needs_exactly_coord_and_word() -> None:
    body = BT_BER_HEBREW.read_bytes().replace(
        b'bablex.php?coord=7100101003124&word=6"', b'bablex.php?coord=7100101003124&word=6&x=1"'
    )

    with pytest.raises(TextParseError, match="empty lexical link"):
        await _page(body, "71001", page=2, script="hebrew")


@pytest.mark.anyio
async def test_missing_page_with_a_script_is_not_found() -> None:
    # CAL's no-lines page has no links that could repeat a script; it is still not_found.
    result, transport = await _page(
        MISSING.read_bytes(), "13250", subtext_id="999", script="hebrew"
    )

    assert result.status is TextPageStatus.NOT_FOUND
    assert result.page is None
    assert result.to_dict()["script"] == "hebrew"
    assert ("cset", "H") in transport.requests[0].params


def test_default_request_still_rejects_an_empty_bablex_slot() -> None:
    # Only a page requested in Hebrew script may end its BT rows with an empty bablex.php
    # slot; without a script the pre-#409 check is unchanged.
    response = _response(
        BT_BER_HEBREW.read_bytes(), "https://cal.huc.edu/get_a_chapter.php?file=71001&page=1"
    )

    with pytest.raises(TextParseError, match="empty lexical-link route"):
        parse_text_page(
            response, requested_file_id="71001", requested_subtext_id=None, requested_page=2
        )


@pytest.mark.anyio
async def test_ginza_next_subtext_keeps_the_chosen_script() -> None:
    # Relabelled from the cset=M capture: the cross-subtext link must keep the chosen cset.
    body = GINZA_001.read_bytes().replace(b"cset=M", b"cset=J")

    result, transport = await _page(body, "74410", subtext_id="001", script="mandaic")

    assert result.page is not None
    assert result.page.next_subtext_id == "002"
    assert transport.requests[0].params == (("cset", "J"), ("file", "74410"), ("sub", "001"))
    mixed = (
        GINZA_001.read_bytes()
        .replace(b"cset=M", b"cset=J")
        .replace(b"sub=002&cset=J", b"sub=002&cset=M")
    )
    with pytest.raises(TextParseError):
        await _page(mixed, "74410", subtext_id="001", script="mandaic")


@pytest.mark.anyio
async def test_row_may_not_mix_bablex_tokens_with_a_getlex_empty_slot() -> None:
    body = BT_BER_HEBREW.read_bytes().replace(
        b'bablex.php?coord=7100101003124&word=6"',
        b'getlex.php?coord=7100101003124&word=6&hasvariant=0"',
    )

    with pytest.raises(TextParseError, match="mixes"):
        await _page(body, "71001", page=2, script="hebrew")


@pytest.mark.anyio
async def test_mcp_tool_passes_script_and_reports_it(monkeypatch: pytest.MonkeyPatch) -> None:
    from mcp import Client

    import cal_mcp.server as server_module

    transport = RecordingTransport(PHILEMON_SYRIAC.read_bytes())

    def client_factory() -> CalHttpClient:
        return CalHttpClient(transport=transport)

    monkeypatch.setattr(server_module, "CalHttpClient", client_factory)
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool("cal_text_page", {"file_id": "62057", "script": "syriac"})
        refused = await client.call_tool("cal_text_page", {"file_id": "62057", "script": "serto"})

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["script"] == "syriac"
    assert "cset=S" in result.structured_content["provenance"]["source_url"]
    assert refused.is_error is True
    assert refused.structured_content is not None
    assert refused.structured_content["error"]["kind"] == "invalid_input"
    assert refused.structured_content["error"]["upstream_reached"] is False
    assert [request.params for request in transport.requests] == [
        (("file", "62057"), ("cset", "S"), ("page", "0"))
    ]


@pytest.mark.anyio
async def test_mcp_tool_repeats_no_links_unless_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    """#460: a token carries what CAL says about it once; the full form stays available."""
    import json

    from mcp import Client

    import cal_mcp.server as server_module

    transport = RecordingTransport(PHILEMON_SYRIAC.read_bytes())

    def client_factory() -> CalHttpClient:
        return CalHttpClient(transport=transport)

    monkeypatch.setattr(server_module, "CalHttpClient", client_factory)
    arguments = {"file_id": "62057", "script": "syriac"}
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        short = await client.call_tool("cal_text_page", arguments)
        full = await client.call_tool("cal_text_page", {**arguments, "include_token_links": True})

    assert len(transport.requests) == 1
    assert short.structured_content is not None and full.structured_content is not None
    lines = full.structured_content["page"]["lines"]
    assert any(line["tokens"] for line in lines)
    for line in lines:
        for token in line["tokens"]:
            assert token.pop("coordinate") == line["coordinate"]
            assert f"coord={line['coordinate']}&word={token['word_index']}" in token.pop(
                "lexical_url"
            )
    assert short.structured_content["page"] == full.structured_content["page"]
    # The text copy that some clients show has the same data, without indentation.
    text = short.content[0].text  # type: ignore[union-attr]
    assert json.loads(text) == short.structured_content
    assert "\n" not in text and ": {" not in text
