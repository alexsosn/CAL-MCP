"""Issue #277: do not claim a full CAL lexicon miss from a truncated browse page."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError
from cal_mcp.lexicon import (
    LemmaRef,
    LexiconLookupService,
    LexiconParseError,
    _browse_prefix,
    _query_matches,
    parse_browse_page,
)

STAMP = datetime(2026, 10, 10, tzinfo=UTC)
CURSOR = "bjw@ bnjn b"
PAGE = (
    "<html><body>"
    '<div><a href="/oneentry.php?cits=all&amp;lemma=byt+N">byt n.m. house</a></div>'
    "<div>house</div>"
    '<a href="browseSKEYheaders.php?direction=1&amp;sortkey=bjw%40%20bnjn%20b">'
    "NEXT PAGE</a>"
    "</body></html>"
)


def response(body: str = PAGE, *, prefix: str = "byt") -> CalResponse:
    return CalResponse(
        status_code=200,
        url=f"https://cal.huc.edu/browseSKEYheaders.php?first3=%22{prefix}%22",
        body=body.encode("utf-8"),
        content_type="text/html",
        retrieved_at=STAMP,
    )


def test_lookup_parser_exposes_existing_cal_browse_cursor() -> None:
    page = parse_browse_page(response())
    assert [row.lemma_key for row in page.entries] == ["byt N"]
    assert page.next_continuation == CURSOR


@pytest.mark.parametrize(
    "bad",
    [
        "https://evil.example/browseSKEYheaders.php?direction=1&sortkey=br",
        "browseSKEYheaders.php?direction=2&sortkey=br",
        "browseSKEYheaders.php?direction=1&sortkey=br&extra=1",
        "browseSKEYheaders.php?direction=1&sortkey=br#fragment",
        "oneentry.php?direction=1&sortkey=br",
    ],
)
def test_lookup_parser_rejects_unsafe_continuation_links(bad: str) -> None:
    mutated = PAGE.replace(
        "browseSKEYheaders.php?direction=1&amp;sortkey=bjw%40%20bnjn%20b",
        bad.replace("&", "&amp;"),
    )
    with pytest.raises(LexiconParseError):
        parse_browse_page(response(mutated))


def test_lookup_parser_rejects_duplicate_browse_next_links() -> None:
    duplicated = PAGE.replace(
        "</body>",
        '<a href="browseSKEYheaders.php?direction=1&amp;sortkey=br">NEXT PAGE</a></body>',
    )
    with pytest.raises(LexiconParseError):
        parse_browse_page(response(duplicated))


@pytest.mark.anyio
async def test_missing_lemma_on_page_with_next_is_truncated_without_extra_get() -> None:
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        return response()

    service = LexiconLookupService(CalHttpClient(transport=transport))
    result = await service.lookup("byt mlkw")
    payload = result.to_dict()
    assert payload["status"] == "truncated"
    assert payload["matches"] == []
    assert payload["entry"] is None
    assert payload["browse_truncated"] is True
    assert payload["browse_continuations"] == [{"prefix": "byt", "continuation": CURSOR}]
    assert payload["provenance"]["source"] == "CAL"
    assert requests == [
        CalRequest(
            method="GET",
            path="browseSKEYheaders.php",
            params=(("first3", '"byt"'),),
        )
    ]


@pytest.mark.anyio
async def test_complete_browse_no_match_remains_actual_not_found() -> None:
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        html = PAGE.split('<a href="browseSKEYheaders.php?direction=1')[0]
        return response(html + "</body></html>")

    result = await LexiconLookupService(CalHttpClient(transport=transport)).lookup("byt mlkw")
    payload = result.to_dict()
    assert payload["status"] == "not_found"
    assert payload["browse_truncated"] is False
    assert payload["browse_continuations"] == []
    assert len(requests) == 1


def test_machine_cal_at_separator_is_not_a_third_consonant() -> None:
    assert _browse_prefix("xd@(sr") == "xd"
    assert _browse_prefix("byt mlkw") == "byt"


def test_machine_multiword_lemma_is_exact_match_for_cal_or_split_word_input() -> None:
    candidate = LemmaRef(
        lemma_key="xd@(sr b",
        headwords=("ḥədˁesrē",),
        pronunciation=None,
        part_of_speech="num.",
        gloss="eleven",
    )
    assert _query_matches("xd@(sr", candidate)
    palace = LemmaRef(
        lemma_key="byt@mlkw N",
        headwords=("bēṯ malkā",),
        pronunciation=None,
        part_of_speech="n.m.",
        gloss="palace",
    )
    assert _query_matches("byt mlkw", palace)
    assert not _query_matches("byt mlk", palace)


@pytest.mark.anyio
async def test_explicit_off_page_lemma_selection_is_truncated_not_invalid() -> None:
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        return response()

    service = LexiconLookupService(CalHttpClient(transport=transport))
    result = await service.lookup("byt", lemma_key="byt@mlkw N")
    data = result.to_dict()
    assert data["status"] == "truncated"
    assert data["entry"] is None
    assert [item["lemma_key"] for item in data["matches"]] == ["byt N"]
    assert data["browse_continuations"] == [{"prefix": "byt", "continuation": CURSOR}]
    assert len(requests) == 1


@pytest.mark.anyio
async def test_explicit_unknown_lemma_selection_on_complete_page_is_invalid() -> None:
    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del request, config
        return response(
            PAGE.split('<a href="browseSKEYheaders.php?direction=1')[0] + "</body></html>"
        )

    service = LexiconLookupService(CalHttpClient(transport=transport))
    with pytest.raises(CalInputError):
        await service.lookup("byt", lemma_key="byt@mlkw N")


@pytest.mark.anyio
async def test_real_current_cal_xd_multiword_browse_row_is_selected_for_entry() -> None:
    """Use the actual reduced 2026-10-10 source fixture, not an invented lemma row."""
    fixture = (
        Path(__file__).parent / "fixtures" / "cal" / "browse_xd_numeral_current.html"
    ).read_text(encoding="utf-8")
    requests: list[CalRequest] = []

    class EntrySelected(Exception):
        pass

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        if request.path == "browseSKEYheaders.php":
            return response(fixture, prefix="xd")
        raise EntrySelected

    client = CalHttpClient(transport=transport)
    with pytest.raises(EntrySelected):
        await LexiconLookupService(client).lookup("xd@(sr")
    assert requests == [
        CalRequest(method="GET", path="browseSKEYheaders.php", params=(("first3", '"xd"'),)),
        CalRequest(method="GET", path="cal_entry_web.php", params=(("lemma", "xd@(sr b"),)),
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("query", ["מִן", "ב_ר", "ܒܲܪ", "mn", "שמלקֶ", "ma"])
async def test_lookup_to_browse(query: str) -> None:
    from cal_mcp.lexicon_browse import LexiconBrowseService

    requests = []

    async def transport(request, config):
        requests.append(request)
        return response()

    async with CalHttpClient(transport=transport) as client:
        result = await LexiconLookupService(client).lookup(query)
        assert result.to_dict()["matches_complete"] is False
        prefix, cursor = result.browse_continuations[0]
        page = await LexiconBrowseService(client).browse(prefix, continuation=cursor)
        assert page.prefix == ("שמל" if query == "שמלקֶ" else query)
        assert len(requests) == 2
        assert dict(requests[-1].params) == {"direction": "1", "sortkey": CURSOR}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("query", "key"),
    [
        (None, "br#2 N"),
        ("mn@(lm", "mn@(lm X"),
        ("mn (lm", "mn@(lm X"),
        (None, "bwlbrK PN"),
        (None, "+b N"),
        ("qṭl", "q+l V"),
        ("qTl", "q+l V"),
        ("קטל", "q+l V"),
        (None, "w_ c"),
    ],
)
async def test_direct_entry(query, key):
    from test_lexicon_ambiguity_expansion import _entry_response

    requests = []

    async def transport(request, config):
        requests.append(request)
        return _entry_response(key, "test")

    async with CalHttpClient(transport=transport) as client:
        result = await LexiconLookupService(client).lookup(query, lemma_key=key)
    assert requests == [
        CalRequest(method="GET", path="cal_entry_web.php", params=(("lemma", key),))
    ]
    assert result.entry.lemma.lemma_key == key
    assert result.provenance.browse_prefixes == ()
    assert result.to_dict()["matches_complete"] is True


@pytest.mark.anyio
async def test_direct_missing_and_invalid():
    from dataclasses import replace

    requests = []

    async def transport(request, config):
        requests.append(request)
        return replace(
            response(),
            status_code=404,
            url="https://cal.huc.edu/cal_entry_web.php?lemma=br%23999+N",
        )

    async with CalHttpClient(transport=transport) as client:
        service = LexiconLookupService(client)
        for key in [None, "", "br#0 N", "br N&x", "br\tN"]:
            with pytest.raises(CalInputError):
                await service.lookup(lemma_key=key)
        result = await service.lookup(lemma_key="br#999 N")
    assert result.status.value == "not_found"
    assert result.provenance.retrieved_at == STAMP
    assert len(requests) == 1


@pytest.mark.anyio
async def test_exact_selectors_from_other_tools_reach_the_entry_request():
    from test_lexicon_ambiguity_expansion import _entry_response
    from test_targum_reflex_examples_numbered_suffix_current import _body, _parse
    from test_text_concordance_no_data_rows_current import _fixture
    from test_text_concordance_no_data_rows_current import _parse as concordance

    from cal_mcp.lexicon import parse_lexicon_entry
    from cal_mcp.lexicon_browse import parse_lexicon_browse_page
    from cal_mcp.search import parse_gloss_search_page
    from cal_mcp.token_analysis import parse_token_analysis_page

    def fixture(name):
        return response((Path(__file__).parent / "fixtures/cal" / name).read_text())

    browse = parse_lexicon_browse_page(fixture("browse_crossrefs_structural.html"))
    keys = [
        browse.entries[0].lemma_key,
        next(r.target_lemma_key for r in browse.rows if r.target_lemma_key),
        parse_gloss_search_page(fixture("search_gloss_camel.html")).matches[1].lemma.lemma_key,
        parse_token_analysis_page(fixture("token_analysis_single.html"))
        .candidates[0]
        .lemma.lemma_key,
        parse_lexicon_entry(fixture("entry_br_n.html"), lemma_key="br N").derivatives[1].lemma_key,
        concordance(_fixture()).lemmas[-2].lemma_key,
        _parse(_body(), lemma_key="hpk V04").entry_lemma_key,
    ]
    requests = []

    async def transport(request, config):
        requests.append(request)
        return _entry_response(dict(request.params)["lemma"], "example")

    async with CalHttpClient(transport=transport) as client:
        for key in keys:
            result = await LexiconLookupService(client).lookup(lemma_key=key)
            assert result.entry.lemma.lemma_key == key
    assert [dict(r.params)["lemma"] for r in requests] == keys


@pytest.mark.anyio
@pytest.mark.parametrize("partial", [True, False])
@pytest.mark.parametrize(("count", "status"), [(0, "not_found"), (1, "found"), (2, "ambiguous")])
async def test_match_scope(partial, count, status):
    from test_lexicon_ambiguity_expansion import _entry_response

    body = PAGE
    if not partial:
        body = body.split('<a href="browseSKEYheaders.php?direction=1')[0] + "</body></html>"
    if count == 2:
        body = body.replace(
            "<body>", '<body><div><a href="/oneentry.php?lemma=byt%232+N">byt n.m.</a></div>'
        )

    async def transport(request, config):
        if request.path == "cal_entry_web.php":
            return _entry_response("byt N", "byt")
        return response(body)

    async with CalHttpClient(transport=transport) as client:
        result = await LexiconLookupService(client).lookup("byt" if count else "byth")
    assert result.status.value == ("truncated" if partial and not count else status)
    assert result.to_dict()["matches_complete"] is not partial
    assert len(result.matches) == count


@pytest.mark.anyio
async def test_bad_selectors_never_reach_transport():
    from cal_mcp.lexicon_browse import LexiconBrowseService

    async def transport(request, config):
        pytest.fail(f"unexpected request: {request.path}")

    async with CalHttpClient(transport=transport) as client:
        for stem in ("@br", "b@@r", "br@", "-", "_", "<br>", "br?", "&lem=", "br__", "b" * 10000):
            with pytest.raises(CalInputError):
                await LexiconLookupService(client).lookup(lemma_key=stem + " N")
        for prefix in ("?", "/", "<>", "---", "_", "br?", "b#", "..."):
            with pytest.raises(CalInputError):
                await LexiconBrowseService(client).browse(prefix, continuation=CURSOR)
            with pytest.raises(CalInputError):
                await LexiconLookupService(client).lookup(prefix)


@pytest.mark.anyio
async def test_empty_complete_page_excludes_incompatible_selection():
    async def transport(request, config):
        return response(
            PAGE.split('<a href="browseSKEYheaders.php?direction=1')[0] + "</body></html>"
        )

    async with CalHttpClient(transport=transport) as client:
        with pytest.raises(CalInputError, match="lemma_key"):
            await LexiconLookupService(client).lookup("zzz", lemma_key="br N")


def test_continuation_instructions_expose_both_origins():
    from cal_mcp.server import cal_lexicon_browse, mcp

    for guidance in (mcp.instructions, cal_lexicon_browse.__doc__):
        assert "browse_continuations" in guidance and "next_continuation" in guidance


@pytest.mark.anyio
@pytest.mark.parametrize("query", ["zzz", "byt"])
async def test_rejected_selection_distinguishes_live_and_cached_browse(query):
    from cal_mcp.errors import classify_public_tool_error

    async def transport(request, config):
        return response(
            PAGE.split('<a href="browseSKEYheaders.php?direction=1')[0] + "</body></html>"
        )

    async with CalHttpClient(transport=transport) as client:
        for reached in (True, False):
            with pytest.raises(CalInputError) as caught:
                await LexiconLookupService(client).lookup(query, lemma_key="br N")
            error = classify_public_tool_error("cal_lexicon_lookup", caught.value)
            assert error.upstream_reached is reached


@pytest.mark.anyio
@pytest.mark.parametrize("key", [" br N", "br N "])
async def test_exact_key_never_silently_trims_input(key):
    async def transport(request, config):
        pytest.fail("unexpected request")

    async with CalHttpClient(transport=transport) as client:
        with pytest.raises(CalInputError, match="lemma_key"):
            await LexiconLookupService(client).lookup(lemma_key=key)


def test_native_prefix_limits_include_combining_marks():
    assert _browse_prefix("מ" + "ִ" * 31) == "מ" + "ִ" * 31
    with pytest.raises(CalInputError):
        _browse_prefix("מ" + "ִ" * 32)
