from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceService,
    KwicScopeKind,
    parse_kwic_dialect_options,
    parse_kwic_result,
    parse_text_concordance_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"


def _fixture_response(name: str, url: str) -> CalResponse:
    return CalResponse(
        status_code=200,
        url=url,
        body=(FIXTURES / name).read_bytes(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 5, tzinfo=UTC),
    )


def test_text_concordance_preserves_frequency_lemma_gloss_and_kwic_link() -> None:
    page = parse_text_concordance_page(
        _fixture_response(
            "concordance_text_13250.html",
            "https://cal.huc.edu/newconcord.php?text=13250&cset=S",
        ),
        requested_text_id="13250",
        requested_charset="S",
    )

    assert [(item.frequency, item.lemma_key, item.gloss) for item in page.lemmas] == [
        (4, ")b N", "father"),
        (2, "br N", "son"),
        (6, "mlk N", "king"),
    ]
    assert page.lemmas[-1].kwic_url == (
        "https://cal.huc.edu/showKWIC.php?lemma=mlk+N&charset=S&texts=13250"
    )


def test_multi_text_kwic_preserves_order_duplicates_context_and_empty_scope() -> None:
    page = parse_kwic_result(
        _fixture_response(
            "kwic_texts_mlk.html",
            "https://cal.huc.edu/showdialectKWIC.php",
        ),
        lemma_key="mlk N",
        scope_kind=KwicScopeKind.TEXTS,
        scope_ids=("12250", "13250"),
    )

    assert page.total == 3
    assert page.empty_scope_ids == ("12250",)
    assert [hit.target_coordinate for hit in page.hits] == [
        "1325003",
        "1325006",
        "1325006",
    ]
    assert [hit.file_id for hit in page.hits] == ["13250", "13250", "13250"]
    assert page.hits[0].subtext_id is None
    assert page.hits[0].charset == "R"
    assert "wy$kb" in page.hits[0].context
    assert page.hits[1].context != page.hits[2].context
    assert page.hits[0].full_context_url.startswith("https://cal.huc.edu/get_a_kwicchapter.php?")


def test_explicit_zero_total_kwic_is_empty_not_parser_drift() -> None:
    page = parse_kwic_result(
        _fixture_response(
            "kwic_texts_empty.html",
            "https://cal.huc.edu/showdialectKWIC.php",
        ),
        lemma_key="qzxk N",
        scope_kind=KwicScopeKind.TEXTS,
        scope_ids=("13250",),
    )

    assert page.total == 0
    assert page.hits == ()
    assert page.empty_scope_ids == ("13250",)


def test_dialect_selector_preserves_current_cal_ids_and_labels() -> None:
    page = parse_kwic_dialect_options(
        _fixture_response(
            "kwic_dialects_aryk2_a.html",
            "https://cal.huc.edu/dKWIC.php?lemma=%29ryk%232+A",
        ),
        lemma_key=")ryk#2 A",
    )

    assert [(item.dialect_id, item.label) for item in page.dialects] == [
        ("1", "Old Aramaic"),
        ("2", "Imperial/Official Aramaic"),
        ("3", "Biblical Aramaic"),
        ("6", "Syriac"),
        ("71", "Babylonian Talmudic"),
        ("74", "Mandaic"),
    ]


def test_one_dialect_kwic_preserves_subtext_charset_context_and_target() -> None:
    page = parse_kwic_result(
        _fixture_response(
            "kwic_dialect_aryk2_a_biblical.html",
            "https://cal.huc.edu/show1dialectKWIC.php?lemma=%29ryk%232&pos=A&texts=3",
        ),
        lemma_key=")ryk#2 A",
        scope_kind=KwicScopeKind.DIALECT,
        scope_ids=("3",),
    )

    assert page.total == 1
    assert page.empty_scope_ids == ()
    hit = page.hits[0]
    assert hit.file_id == "31000"
    assert hit.subtext_id == "4"
    assert hit.target_coordinate == "31000414"
    assert hit.charset == "H"
    assert "אֲרִיךְ" in hit.context


def test_positive_total_must_equal_number_of_parsed_target_links() -> None:
    body = (
        (FIXTURES / "kwic_texts_mlk.html")
        .read_text()
        .replace("total examples: 3", "total examples: 4")
    )
    response = CalResponse(
        status_code=200,
        url="https://cal.huc.edu/showdialectKWIC.php",
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 5, tzinfo=UTC),
    )

    with pytest.raises(ConcordanceParseError):
        parse_kwic_result(
            response,
            lemma_key="mlk N",
            scope_kind=KwicScopeKind.TEXTS,
            scope_ids=("12250", "13250"),
        )


def _broken_kwic(
    *,
    file_id: str = "13250",
    link_text: str = "1325003",
    left: str = "left",
    right: str = "right",
) -> str:
    href = f"/get_a_kwicchapter.php?file={file_id}&amp;sub=&amp;cset=R&amp;target=1325003"
    return (
        "<html><body>"
        "<div>Looking for mlk N in dialect 13250</div>"
        "<div>13250:</div>"
        f'<table><tr><td>{left}</td><td><a href="{href}">'
        f"{link_text}</a></td><td>{right}</td></tr></table>"
        "<div>total examples: 1</div>"
        "</body></html>"
    )


@pytest.mark.parametrize(
    "body",
    [
        _broken_kwic(file_id="oops"),
        _broken_kwic(left="", right=""),
        _broken_kwic(link_text="1325999"),
    ],
)
def test_malformed_or_contextless_target_row_is_parser_drift(body: str) -> None:
    response = CalResponse(
        status_code=200,
        url="https://cal.huc.edu/showdialectKWIC.php",
        body=body.encode(),
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 9, 5, tzinfo=UTC),
    )

    with pytest.raises(ConcordanceParseError):
        parse_kwic_result(
            response,
            lemma_key="mlk N",
            scope_kind=KwicScopeKind.TEXTS,
            scope_ids=("13250",),
        )


class RecordingTransport:
    def __init__(self, responses: dict[str, CalResponse]) -> None:
        self.responses = responses
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return self.responses[request.path]


class _FakeClock:
    """Fake monotonic time, so CAL's heavy-page spacing (D-030) does not really sleep."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def _service() -> tuple[ConcordanceService, RecordingTransport]:
    transport = RecordingTransport(
        {
            "newconcord.php": _fixture_response(
                "concordance_text_13250.html",
                "https://cal.huc.edu/newconcord.php?text=13250&cset=S",
            ),
            "showdialectKWIC.php": _fixture_response(
                "kwic_texts_mlk.html",
                "https://cal.huc.edu/showdialectKWIC.php",
            ),
            "dKWIC.php": _fixture_response(
                "kwic_dialects_aryk2_a.html",
                "https://cal.huc.edu/dKWIC.php?lemma=%29ryk%232+A",
            ),
            "show1dialectKWIC.php": _fixture_response(
                "kwic_dialect_aryk2_a_biblical.html",
                "https://cal.huc.edu/show1dialectKWIC.php?lemma=%29ryk%232&pos=A&texts=3",
            ),
        }
    )
    clock = _FakeClock()
    client = CalHttpClient(transport=transport, clock=clock, sleep=clock.sleep)
    return ConcordanceService(client), transport


@pytest.mark.anyio
async def test_services_map_each_public_operation_to_exactly_one_cal_request() -> None:
    service, transport = _service()

    concordance = await service.text_concordance("13250", script="semitic")
    text_kwic = await service.kwic_texts("mlk N", ["12250", "13250"], script="roman")
    dialects = await service.kwic_dialects(")ryk#2 A")
    dialect_kwic = await service.kwic_dialect(")ryk#2 A", "3")

    assert concordance.text_id == "13250"
    assert concordance.provenance.script == "semitic"
    assert text_kwic.total == 3
    assert text_kwic.provenance.scope_ids == ("12250", "13250")
    assert dialects.dialects[2].dialect_id == "3"
    assert dialect_kwic.hits[0].target_coordinate == "31000414"

    assert transport.requests == [
        CalRequest(
            method="GET",
            path="newconcord.php",
            params=(("text", "13250"), ("cset", "S")),
        ),
        CalRequest(
            method="POST",
            path="showdialectKWIC.php",
            data=(
                ("lemma", "mlk"),
                ("pos", "N"),
                ("texts", "12250 13250"),
                ("charset", "R"),
            ),
        ),
        CalRequest(
            method="GET",
            path="dKWIC.php",
            params=(("lemma", ")ryk#2 A"),),
        ),
        CalRequest(
            method="GET",
            path="show1dialectKWIC.php",
            params=(("lemma", ")ryk#2"), ("pos", "A"), ("texts", "3")),
        ),
    ]
    assert all("lth" not in dict(request.params + request.data) for request in transport.requests)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("operation", "args", "kwargs"),
    [
        ("text_concordance", ("abc",), {}),
        ("text_concordance", ("13250",), {"script": "roman"}),
        ("kwic_texts", ("mlk", ["13250"]), {}),
        ("kwic_texts", ("mlk !", ["13250"]), {}),
        ("kwic_texts", ("mlk N", []), {}),
        ("kwic_texts", ("mlk N", ["13250", "13250"]), {}),
        ("kwic_texts", ("mlk N", [str(index) for index in range(9)]), {}),
        ("kwic_texts", ("mlk N", ["x"]), {}),
        ("kwic_texts", ("mlk N", ["13250"]), {"script": "semitic"}),
        ("kwic_dialects", ("mlk",), {}),
        ("kwic_dialect", ("mlk N", "x"), {}),
    ],
)
async def test_invalid_concordance_requests_fail_before_transport(
    operation: str,
    args: tuple[object, ...],
    kwargs: dict[str, object],
) -> None:
    service, transport = _service()
    method = getattr(service, operation)

    with pytest.raises(ValueError):
        await method(*args, **kwargs)

    assert transport.requests == []


@pytest.mark.parametrize(
    ("key", "echo"),
    [("hdyn R", "hdyn P"), ("mn@(lm X", "mn@(lm a"), ("mlk b", "mlk n"), ("m+ N", "mT N")],
)
def test_kwic_accepts_parsing_echo_only_for_same_scope(key: str, echo: str) -> None:
    from dataclasses import replace

    response = _fixture_response("kwic_texts_empty.html", "https://cal.huc.edu/showdialectKWIC.php")
    response = replace(response, body=response.body.replace(b"qzxk N", echo.encode()))
    assert (
        parse_kwic_result(
            response, lemma_key=key, scope_kind=KwicScopeKind.TEXTS, scope_ids=("13250",)
        ).total
        == 0
    )
    with pytest.raises(ConcordanceParseError):
        parse_kwic_result(
            response, lemma_key=key, scope_kind=KwicScopeKind.TEXTS, scope_ids=("54001",)
        )


@pytest.mark.parametrize("key", ["l_ plwwT N", "l_ plwy PN", "l_ plywy A"])
def test_concordance_preserves_linked_prefixed_keys(key: str) -> None:
    from dataclasses import replace

    response = _fixture_response(
        "concordance_text_13250.html", "https://cal.huc.edu/newconcord.php?text=13250&cset=S"
    )
    response = replace(
        response, body=response.body.replace(b"br+N", key.replace(" ", "+").encode())
    )
    page = parse_text_concordance_page(response, requested_text_id="13250", requested_charset="S")
    assert page.lemmas[1].lemma_key == key
    assert page.lemmas[1].cal_reports_no_data is False
    marked = replace(
        response,
        body=_generated_link_only_row(key).encode(),
    )
    page = parse_text_concordance_page(marked, requested_text_id="13250", requested_charset="S")
    assert (page.lemmas[0].lemma_key, page.lemmas[0].cal_reports_no_data) == (key, True)


def _generated_link_only_row(key: str) -> str:
    return (
        "<html><body><div>Frequencies of lemmas in text 13250</div><span>"
        f'1:.......<a href="/showKWIC.php?lemma={key.replace(" ", "+")}&amp;charset=S'
        f'&amp;texts=13250">{key}</a>: no data found for {key}<br></span></body></html>'
    )


def test_variant_hint_has_token_evidence_and_does_not_change_lemma() -> None:
    from cal_mcp.lexicon import (
        LemmaRef,
        LexiconEntry,
        LexiconLookupResult,
        LexiconLookupStatus,
        _entry_to_dict,
    )
    from cal_mcp.search import GlossSearchMatch, _gloss_match_to_dict

    for key in ["hd) R", "hd) N"]:
        lemma = LemmaRef(key, (), None, None, "this")
        for item in (
            _entry_to_dict(LexiconEntry(lemma, ()))["lemma"],
            _gloss_match_to_dict(GlossSearchMatch(lemma)),
            LexiconLookupResult(LexiconLookupStatus.AMBIGUOUS, (lemma,)).to_dict()["matches"][0],
        ):
            assert item["lemma_key"] == key
            if key == "hd) R":
                assert item["kwic_variant_hints"] == [
                    {
                        "lemma_key": "hdh R",
                        "observed_on": "2026-12-25",
                        "source_url": "https://cal.huc.edu/getlex.php?coord=5400113151&word=8",
                    }
                ]
            else:
                assert "kwic_variant_hints" not in item


def test_dialect_echo_preserves_lexical_summary_and_rejects_other_keys() -> None:
    from dataclasses import replace

    response = _fixture_response(
        "kwic_dialect_aryk2_a_biblical.html",
        "https://cal.huc.edu/show1dialectKWIC.php?lemma=hdh&pos=R&texts=53",
    )
    data = response.body.replace(b")ryk#2 A in 3", b"hdh P in 53").replace(
        b")ryk#2 A in dialect 3", b"hdh R in dialect 53"
    )

    def parse(body: bytes) -> int:
        page = parse_kwic_result(
            replace(response, body=body),
            lemma_key="hdh R",
            scope_kind=KwicScopeKind.DIALECT,
            scope_ids=("53",),
        )
        assert page.forms[0].lemma_key == "hdh R"
        return page.total

    assert parse(data) == 1
    for wrong in (b"hdh N", b"hd) P", b"hdh#2 P"):
        with pytest.raises(ConcordanceParseError):
            parse(data.replace(b"hdh P", wrong))
    with pytest.raises(ConcordanceParseError):
        parse(data + b"<div>Looking for wrong N in 53</div>")


def test_literal_percent_key_accepts_only_its_literal_echo() -> None:
    # CAL echoed "m%x% N" unchanged (R-124).
    from dataclasses import replace

    response = _fixture_response("kwic_texts_empty.html", "https://cal.huc.edu/showdialectKWIC.php")

    def parse(echo: bytes) -> int:
        return parse_kwic_result(
            replace(response, body=response.body.replace(b"qzxk N", echo)),
            lemma_key="m%x% N",
            scope_kind=KwicScopeKind.TEXTS,
            scope_ids=("13250",),
        ).total

    assert parse(b"m%x% N") == 0
    with pytest.raises(ConcordanceParseError):
        parse(b"mT N")


def test_variant_hint_is_omitted_when_the_dialect_total_already_includes_it() -> None:
    from cal_mcp.concordance import ConcordanceProvenance, KwicForm, KwicResult

    def result(*forms: KwicForm) -> dict[str, object]:
        return KwicResult(
            lemma_key="hd) R",
            scope_kind=KwicScopeKind.DIALECT,
            scope_ids=("53",),
            total=sum(form.total for form in forms),
            hits=(),
            empty_scope_ids=(),
            provenance=ConcordanceProvenance(
                "CAL", "https://cal.huc.edu/", datetime(2026, 12, 25, tzinfo=UTC), "kwic_dialect"
            ),
            forms=forms,
        ).to_dict()

    assert "kwic_variant_hints" not in result(KwicForm("hd) R", 1124), KwicForm("hdh R", 254))
    assert "kwic_variant_hints" not in result(KwicForm("hd) R", 1), KwicForm("hdh R", 0))
    assert "kwic_variant_hints" in result(KwicForm("hd) R", 1124))


def test_unverified_spaced_concordance_key_is_not_whitelisted() -> None:
    from dataclasses import replace

    response = _fixture_response(
        "concordance_text_13250.html", "https://cal.huc.edu/newconcord.php?text=13250&cset=S"
    )
    with pytest.raises(ConcordanceParseError):
        parse_text_concordance_page(
            replace(response, body=response.body.replace(b"br+N", b"l_+wrong+N")),
            requested_text_id="13250",
            requested_charset="S",
        )


@pytest.mark.anyio
async def test_empty_lexical_kwic_gives_attested_hint_without_querying_it() -> None:
    from dataclasses import replace

    response = _fixture_response("kwic_texts_empty.html", "https://cal.huc.edu/showdialectKWIC.php")
    transport = RecordingTransport(
        {"showdialectKWIC.php": replace(response, body=response.body.replace(b"qzxk N", b"hd) P"))}
    )
    async with CalHttpClient(transport=transport) as client:
        service = ConcordanceService(client)
        result = await service.kwic_texts("hd) R", ["13250"])
        assert result.lemma_key == "hd) R" and result.total == 0
        assert result.to_dict()["kwic_variant_hints"] == [
            {
                "lemma_key": "hdh R",
                "observed_on": "2026-12-25",
                "source_url": "https://cal.huc.edu/getlex.php?coord=5400113151&word=8",
            }
        ]
        with pytest.raises(ValueError, match="kwic_url"):
            await service.kwic_texts("l_ plwy PN", ["13250"])
    assert len(transport.requests) == 1
    assert dict(transport.requests[0].data) == {
        "lemma": "hd)",
        "pos": "R",
        "texts": "13250",
        "charset": "R",
    }
