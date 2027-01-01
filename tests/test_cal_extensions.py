"""The line, bibliography-tag and JLA operations (#474, #475, #476, D-048)."""

from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from cal_mcp.api_key import ApiKeySetting, CalApiKeyInvalidError, CalApiKeyRequiredError
from cal_mcp.client import (
    CalHttpClient,
    CalRequest,
    CalResponse,
    CalSearchInterruptedError,
    CalUpstreamError,
)
from cal_mcp.errors import (
    CalInputError,
    CalParseError,
    CalRejectedInputError,
    classify_public_tool_error,
)
from cal_mcp.extensions import (
    jla,
    line_api,
    parse_jla_browse,
    parse_jla_entry,
    parse_line,
    parse_tags,
    tags,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
COORD = "11200204"
KEY = "private-test-token"
SETTING = ApiKeySetting.from_environment({"CAL_API_KEY": KEY})
NOW = datetime(2027, 1, 1, tzinfo=UTC)


def fixture(name: str) -> bytes:
    return (FIXTURES / f"{name}_current.html").read_bytes()


def response(body: str | bytes, *, status: int = 200, path: str = "x") -> CalResponse:
    return CalResponse(
        status_code=status,
        url=f"https://cal.huc.edu/{path}",
        body=body.encode() if isinstance(body, str) else body,
        content_type="text/html",
        retrieved_at=NOW,
    )


class Transport:
    """Answers every request with one body, or raises, and records the requests."""

    def __init__(self, body: str | bytes = b"", status: int = 200, error: Exception | None = None):
        self.body = body.encode() if isinstance(body, str) else body
        self.status = status
        self.error = error
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: object) -> CalResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        query = "&".join(f"{name}={value}" for name, value in request.params)
        api = request.path.endswith("_api.php")
        return CalResponse(
            status_code=self.status,
            url=f"https://cal.huc.edu/{request.path}" + (f"?{query}" if query else ""),
            body=self.body,
            content_type="application/json" if api else "text/html; charset=UTF-8",
            retrieved_at=NOW,
            units_remaining=12 if api else None,
            units_limit=100 if api else None,
        )


def line(*words: dict[str, Any], **fields: Any) -> str:
    return json.dumps({"coord": COORD, "word_count": len(words), "words": list(words)} | fields)


WORD = {"coord": COORD, "word_num": 0, "type": "parse", "variants": []}


# --- cal_line_analysis_api ---------------------------------------------------------------


@pytest.mark.parametrize(
    "word",
    [
        WORD,
        {"word_num": 0, "error": "no data"},
        # The guide's other kind of word has no variants (R-105).
        {"coord": COORD, "word_num": 0, "type": "prose_comment", "form": "x", "comment": "n"},
        {"coord": COORD, "word_num": 0, "type": "something_new", "detail": [1]},
        {"type": "parse", "variants": []},
        {"word_num": 0, "error": {"code": 7}},
        # Each word states its own position, so a gap or an unstated one loses nothing.
        WORD | {"word_num": 3},
        {"coord": None, "word_num": None, "error": "no data"},
    ],
    ids=[
        "parse",
        "error",
        "prose-comment",
        "new-type",
        "no-echo",
        "structured-error",
        "gap",
        "null",
    ],
)
def test_line_passes_on_every_kind_of_word(word: dict[str, Any]) -> None:
    status, answer = parse_line(response(line(word, new_field=1)), COORD, KEY)

    assert status == "found"
    assert answer["words"] == [word]
    assert answer["new_field"] == 1


def test_line_without_a_word_count_is_accepted() -> None:
    assert parse_line(response(line(WORD, word_count=None)), COORD, KEY)[0] == "found"


def test_line_adds_text_beside_cal_markup() -> None:
    word = WORD | {"variants": [{"gloss_html": "to <i>go</i> out"}]}

    _, answer = parse_line(response(line(word)), COORD, KEY)

    assert answer["words"][0]["variants"] == [
        {"gloss_html": "to <i>go</i> out", "gloss_text": "to go out"}
    ]


@pytest.mark.parametrize(
    "body",
    [
        "changed",
        "[]",
        line(WORD, coord="11200205"),
        line(WORD, word_count=2),
        line(WORD, words={"0": WORD}),
        line(WORD, words=["x"]),
        line(WORD, WORD),
        line(WORD | {"coord": "11200205"}),
        line(WORD | {"form": KEY}),
        # A lone surrogate cannot be sent on as UTF-8.
        line({"word_num": 0, "error": "\ud800"}),
    ],
    ids=[
        "no-json",
        "no-object",
        "other-line",
        "count",
        "words-no-list",
        "word-no-object",
        "repeated-index",
        "other-coordinate",
        "key",
        "surrogate",
    ],
)
def test_line_refuses_an_answer_that_is_not_about_the_line(body: str) -> None:
    with pytest.raises(CalParseError) as info:
        parse_line(response(body), COORD, KEY)
    assert KEY not in str(info.value)


def test_line_keeps_cal_explanations() -> None:
    message = "Coordinate matches 3 lines: use a longer one"
    with pytest.raises(CalRejectedInputError, match=message):
        parse_line(response(json.dumps({"error": message}), status=400), COORD, KEY)

    status, answer = parse_line(response('{"error": "no such line"}', status=404), COORD, KEY)
    assert (status, answer) == ("not_found", {"error": "no such line"})

    with pytest.raises(CalParseError):
        parse_line(response("{}", status=404), COORD, KEY)


@pytest.mark.anyio
async def test_line_request_result_and_cache() -> None:
    transport = Transport(line(WORD))
    async with CalHttpClient(transport=transport, api_key=SETTING.key) as client:
        first = await line_api(client, SETTING, COORD)
        first["analysis"]["words"].clear()  # type: ignore[index]
        second = await line_api(client, SETTING, COORD)

    assert [(r.method, r.path, r.params) for r in transport.requests] == [
        ("GET", "getlex_line_api.php", (("coord", COORD), ("hasvariant", "0")))
    ]
    assert first["quota"] == {"units_remaining": 12, "units_limit": 100}
    assert second["quota"] is None
    assert second["analysis"] == json.loads(line(WORD))
    assert second["provenance"] == {
        "source": "CAL",
        "source_url": f"https://cal.huc.edu/getlex.php?coord={COORD}&word=0",
        "api_url": f"https://cal.huc.edu/getlex_line_api.php?coord={COORD}&hasvariant=0",
        "retrieved_at": NOW.isoformat(),
        "retrieved_via": "cal_json_api",
    }
    assert KEY not in json.dumps([first, second])


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "expected", "text"),
    [
        (400, CalRejectedInputError, "CAL rejected the line: bad"),
        (401, CalUpstreamError, "CAL_API_KEY"),
        (403, CalUpstreamError, "not authorized"),
        (429, CalUpstreamError, "daily quota"),
        (500, CalUpstreamError, "HTTP 500. CAL may have charged one unit per word"),
        ("timeout", CalSearchInterruptedError, "one unit per word"),
    ],
)
async def test_line_failures_are_not_repeated(
    status: int | str, expected: type[Exception], text: str
) -> None:
    transport = (
        Transport(error=TimeoutError())
        if status == "timeout"
        else Transport('{"error": "bad"}', int(status))
    )
    async with CalHttpClient(transport=transport, api_key=SETTING.key) as client:
        with pytest.raises(expected) as info:
            await line_api(client, SETTING, COORD)

    error = classify_public_tool_error("cal_line_analysis_api", info.value)
    assert error is not None
    assert text in error.message
    assert KEY not in str(error)
    assert len(transport.requests) == 1


@pytest.mark.anyio
async def test_line_needs_a_key_and_a_coordinate() -> None:
    transport = Transport(line(WORD))
    async with CalHttpClient(transport=transport) as client:
        with pytest.raises(CalApiKeyRequiredError):
            await line_api(client, ApiKeySetting.from_environment({}), COORD)
        with pytest.raises(CalApiKeyInvalidError):
            await line_api(client, ApiKeySetting.from_environment({"CAL_API_KEY": "a b"}), COORD)
        with pytest.raises(CalInputError):
            await line_api(client, SETTING, "not a coordinate")
    assert transport.requests == []


# --- cal_bibliography_tags ---------------------------------------------------------------


def test_root_tags_keep_sections_and_groups() -> None:
    rows = parse_tags(response(fixture("bibliography_tags_root")), None, None)

    found = {(r["section"], r["label"]): r for r in rows}
    dialects, topics = "Texts by Dialect", "General Topics"
    assert found[dialects, "Daniel"] == {
        "label": "Daniel",
        "section": dialects,
        "group": "Biblical Aramaic",
        "general_class": "Biblical Aramaic",
        "subclass": "Daniel",
    }
    assert found[dialects, "JBA"]["group"] == "Babylonian"
    assert found[dialects, "CPA"]["group"] == "Palestinian"
    # CAL does not indent these two, so the Palestinian group has ended.
    assert "group" not in found[dialects, "LJLA"]
    assert "group" not in found[dialects, "Modern Aramaic"]
    assert found[dialects, "NENA dialects"]["group"] == "Modern Aramaic"
    assert found[topics, "Aramaic Origin of OT books"]["subclass"] == "AramaicOrigin"
    assert found[topics, "Targums"] == {
        "label": "Targums",
        "section": topics,
        "general_class": "Targums",
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("name", "arguments", "path", "params", "last"),
    [
        ("root", (None, None), "allsigs.html", (), {"general_class": "Targums"}),
        (
            "qumran",
            ("Qumran", None),
            "browsegclass.php",
            (("generalclass", "Qumran"),),
            {"general_class": "Qumran", "subclass": "Qumran Enoch"},
        ),
        (
            "enoch",
            ("Qumran", "Qumran Enoch"),
            "browsesigla.php",
            (("subclass", "Qumran Enoch"), ("generalclass", "Qumran")),
            {"keyword": "6Q8"},
        ),
    ],
)
async def test_each_tag_level_is_one_request(
    name: str,
    arguments: tuple[str | None, str | None],
    path: str,
    params: tuple[tuple[str, str], ...],
    last: dict[str, str],
) -> None:
    transport = Transport(fixture(f"bibliography_tags_{name}"))
    async with CalHttpClient(transport=transport) as client:
        result = await tags(client, *arguments)

    assert [(r.method, r.path, r.params) for r in transport.requests] == [("GET", path, params)]
    choices = result["choices"]
    assert isinstance(choices, list)
    assert last.items() <= choices[-1].items()
    provenance = result["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["source"] == "CAL"
    assert provenance["source_url"].startswith(f"https://cal.huc.edu/{path}")
    assert provenance["retrieved_at"] == NOW.isoformat()


@pytest.mark.parametrize(
    ("prefix", "echo"),
    [
        # CAL's full lexicon echoes "&" unescaped (R-071).
        ("&lt", b"&lt"),
        ("&lt", b"&amp;lt"),
        # CAL writes one letter as both T and + (R-093).
        ("qqT", b"qqT"),
        ("qqT", b"qq+"),
    ],
)
def test_jla_no_headwords_echo_in_cal_spellings(prefix: str, echo: bytes) -> None:
    body = fixture("jla_browse_qqq").replace(b"with: qqq", b"with: " + echo)
    assert browse(body, prefix)["status"] == "not_found"


def test_jla_next_page_is_found_by_its_address() -> None:
    body = fixture("jla_browse_ml")
    assert b"NEXT PAGE" in body
    assert browse(body.replace(b"NEXT PAGE", "more »".encode()))["next_continuation"] == "mls a"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"SELECTIONS FOR Qumran<", b"SELECTIONS FOR Hatra<"),
        (b"browsesigla.php?subclass=Qumran Enoch", b"elsewhere.php?subclass=Qumran Enoch"),
        (b"Qumran Enoch&generalclass=Qumran", b"Qumran Enoch&generalclass=Hatra"),
        (b"</body>", b"<p>Cave 12, not yet linked</p></body>"),
        (b'">Qumran Enoch</a>', b'">Qumran Enoch</a> see also Enoch'),
        (b'">Qumran Enoch</a>', b'"></a>'),
        (b"Giants</a>", b"Giants \xff</a>"),
    ],
    ids=["heading", "path", "class", "unlinked-row", "text-beside-link", "no-label", "encoding"],
)
def test_changed_tag_page_is_drift(old: bytes, new: bytes) -> None:
    body = fixture("bibliography_tags_qumran")
    assert old in body

    with pytest.raises(CalParseError):
        parse_tags(response(body.replace(old, new)), "Qumran", None)


def test_empty_tag_page() -> None:
    empty = (
        '<a href="http://cal.huc.edu/">CAL</a><a href="/allsigs.html">back</a>'
        "<p>NO CURRENT ENTRIES FOR: Ezra</p>"
    )
    assert parse_tags(response(empty), "Biblical Aramaic", "Ezra") == []
    with pytest.raises(CalParseError):
        parse_tags(
            response(empty + '<a href="getbibsigla.php?myauthor=x">x</a>'),
            "Biblical Aramaic",
            "Ezra",
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "arguments", [(None, "Ezra"), ("", None), (" Qumran", None), ("a\nb", None), ("x" * 121, None)]
)
async def test_invalid_tags_make_no_request(arguments: tuple[str | None, str | None]) -> None:
    transport = Transport()
    async with CalHttpClient(transport=transport) as client:
        with pytest.raises(CalInputError):
            await tags(client, *arguments)
    assert transport.requests == []


# --- cal_jla -----------------------------------------------------------------------------


def browse(body: bytes, prefix: str | None = None) -> dict[str, Any]:
    return parse_jla_browse(response(body, path="browseJLAKEYheaders.php?first3=ml"), prefix)


def test_jla_browse_follows_cal_columns_and_next_page() -> None:
    page = browse(fixture("jla_browse_ml"))

    assert page["status"] == "found"
    assert page["next_continuation"] == "mls a"
    # Down each column, not across the rows.
    keys = [entry["lemma_key"] for entry in page["entries"]]
    assert keys.index("ml) N") == 0
    assert keys.index("mlyt N") < keys.index("mlk#2 N")
    entries = {entry["lemma_key"]: entry for entry in page["entries"]}
    # The gloss has markup in CAL's page, and CAL lists this entry under a second form.
    assert entries["mlyt N"]["gloss"] == "glacis, millo"
    assert entries["mylppwn N"] == {
        "lemma_key": "mylppwn N",
        "headword": "מילפפון",
        "part_of_speech": "n.m.",
        "gloss": "a type of melon",
        "listed_under": "מלפפון",
    }
    assert "listed_under" not in entries["ml) N"]


def test_jla_browse_reads_one_column_without_closing_tags() -> None:
    page = browse(fixture("jla_browse_mlk"))

    assert [(e["lemma_key"], e["part_of_speech"], e["gloss"]) for e in page["entries"]] == [
        ("mlk V", "vb. e(a)/u", "to rule; to advise; to promise"),
        ("mlk N", "n.m.", "king"),
        ("mlk#2 N", "n.m.", "counsel"),
    ]
    assert page["next_continuation"] is None


def test_jla_prefix_without_headwords_is_not_found() -> None:
    for prefix in (None, "qqq"):
        assert browse(fixture("jla_browse_qqq"), prefix) == {
            "status": "not_found",
            "entries": [],
            "next_continuation": None,
        }
    with pytest.raises(CalParseError):
        browse(fixture("jla_browse_qqq"), "zzq")


@pytest.mark.parametrize(
    ("new", "gloss"),
    [
        (b"to <i>go</i> out", "to go out"),
        (b'king <span class="x">(royal)</span> ruler', "king (royal) ruler"),
        ('king, see <span class="heb">שליט</span>'.encode(), "king, see שליט"),
        (b"king <pos>pl.</pos> kings", "king pl. kings"),
        (b"king<br>ruler", "king ruler"),
        (b"king<p>ruler", "king ruler"),
        (b'king</span><span class="gloss">ruler', "king ruler"),
        (b"", None),
    ],
)
def test_jla_gloss_is_kept_whole(new: bytes, gloss: str | None) -> None:
    body = fixture("jla_browse_mlk").replace(b"> king<", b">" + new + b"<")

    entries = browse(body)["entries"]

    assert entries[1]["gloss"] == gloss
    assert entries[1]["headword"] == browse(fixture("jla_browse_mlk"))["entries"][1]["headword"]
    assert entries[1]["part_of_speech"] == "n.m."
    assert len(entries) == 3


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'class="smalltype"', b'class="other"'),
        (b"JLAentry.php?lemma=mlk N", b"JLAentry2.php?lemma=mlk N"),
        (b"</table>", b"<tr><td>mlkyn, see mlk</td></tr></table>"),
        (b"</table>", b"<tr>mlkyn, see mlk</table>"),
        (b"> king<", b"> king</span> or ruler<"),
        (b"> king</span>", b"> king"),
        (b"</table>", b"</table><p>List truncated at 48 entries</p>"),
        (b"</table>", b'</table><a href="browseJLAKEYheaders.php?direction=0&sortkey=a">BACK</a>'),
        (b"first", b"\xff"),
        (
            b"</table>",
            b"</table>" + b'<a href="/elsewhere.php?direction=1&sortkey=a">NEXT PAGE</a>',
        ),
        (
            b"</table>",
            b"</table>"
            + b'<a href="browseJLAKEYheaders.php?direction=1&sortkey=a">NEXT PAGE</a>' * 2,
        ),
    ],
    ids=[
        "table",
        "entry-link",
        "unlinked-cell",
        "text-outside-cells",
        "text-outside-fields",
        "unclosed-field",
        "text-below",
        "other-link-below",
        "encoding",
        "next-path",
        "two-next",
    ],
)
def test_changed_jla_browse_is_drift(old: bytes, new: bytes) -> None:
    body = fixture("jla_browse_mlk")
    assert old in body

    with pytest.raises(CalParseError):
        browse(body.replace(old, new))


def test_jla_entry_returns_cal_lines() -> None:
    page = parse_jla_entry(response(fixture("jla_entry_mlkw_citations")), "mlkw N", True)

    assert (page["status"], page["lemma_key"], page["citations"]) == ("found", "mlkw N", True)
    text = "\n".join(page["lines"])  # type: ignore[arg-type]
    assert "kingdom" in text
    assert "kingship, reign Com. Ezra 4:24" in text
    assert "©" not in text


def test_jla_entry_of_one_line_is_enough() -> None:
    body = (
        '<div><a href="JLAentry.php?lemma=mlkw+N&cits=all">view citations</a></div>'
        "<div>return to search page</div><div>kingdom</div>"
        "<div>© The Comprehensive Aramaic Lexicon ©</div>"
    )
    assert parse_jla_entry(response(body), "mlkw N", False)["lines"] == ["kingdom"]


@pytest.mark.parametrize(
    ("key", "citations", "old", "new"),
    [
        ("mlk N", True, b"", b""),
        ("mlkw N", False, b"", b""),
        ("mlkw N", True, b"return to search page", b"go back"),
        ("mlkw N", True, "©".encode(), b"(c)"),
        ("mlkw N", True, b"kingdom", b"\xff"),
    ],
    ids=["other-key", "other-mode", "start", "end", "encoding"],
)
def test_changed_jla_entry_is_drift(key: str, citations: bool, old: bytes, new: bytes) -> None:
    body = fixture("jla_entry_mlkw_citations")
    assert old in body

    with pytest.raises(CalParseError):
        parse_jla_entry(response(body.replace(old, new) if old else body), key, citations)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("name", "arguments", "path", "params"),
    [
        ("jla_browse_mlk", {"prefix": "mlk"}, "browseJLAKEYheaders.php", (("first3", "mlk"),)),
        ("jla_browse_mlk", {"prefix": "מלך"}, "browseJLAKEYheaders.php", (("first3", "mlk"),)),
        (
            "jla_browse_ml",
            {"continuation": "mls a"},
            "browseJLAKEYheaders.php",
            (("direction", "1"), ("sortkey", "mls a")),
        ),
        (
            "jla_entry_mlkw_citations",
            {"lemma_key": "mlkw N", "citations": True},
            "JLAentry.php",
            (("lemma", "mlkw N"), ("cits", "all")),
        ),
        (
            "jla_entry_qqq_none",
            {"lemma_key": "qqq N"},
            "JLAentry.php",
            (("lemma", "qqq N"), ("cits", "no")),
        ),
    ],
)
async def test_each_jla_operation_is_one_request(
    name: str, arguments: dict[str, Any], path: str, params: tuple[tuple[str, str], ...]
) -> None:
    transport = Transport(fixture(name))
    async with CalHttpClient(transport=transport) as client:
        result = await jla(
            client,
            arguments.get("prefix"),
            arguments.get("lemma_key"),
            arguments.get("citations", False),
            arguments.get("continuation"),
        )

    assert [(r.method, r.path, r.params) for r in transport.requests] == [("GET", path, params)]
    assert result["status"] == ("not_found" if "none" in name else "found")
    assert result["dictionary"] == "Dictionary of the Jewish Literary Aramaic Tradition"
    provenance = result["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["source_url"].startswith(f"https://cal.huc.edu/{path}?")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "arguments",
    [
        (None, None, False, None),
        ("mlk", "mlkw N", False, None),
        ("mlk", None, False, "mls a"),
        ("mlk", None, True, None),
        ("m", None, False, None),
        ("m_", None, False, None),
        ("mlkw", None, False, None),
        ("mlk&x=1", None, False, None),
        (None, "mlkw", False, None),
        (None, " mlkw N ", False, None),
        (None, "<b> N", False, None),
        (None, "m" * 5000 + " N", False, None),
        (None, None, False, "a&b=1"),
    ],
)
async def test_invalid_jla_arguments_make_no_request(
    arguments: tuple[str | None, str | None, bool, str | None],
) -> None:
    transport = Transport()
    async with CalHttpClient(transport=transport) as client:
        with pytest.raises(CalInputError):
            await jla(client, *arguments)
    assert transport.requests == []


def test_server_instructions_name_the_new_tools() -> None:
    instructions = importlib.import_module("cal_mcp.server").mcp.instructions
    for name in ("cal_line_analysis_api", "cal_jla", "cal_bibliography_tags"):
        assert name in instructions


# --- through MCP -------------------------------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "arguments", "body", "path"),
    [
        ("cal_line_analysis_api", {"coordinate": COORD}, line(WORD), "getlex_line_api.php"),
        (
            "cal_bibliography_tags",
            {"general_class": "Qumran", "subclass": "Qumran Enoch"},
            fixture("bibliography_tags_enoch"),
            "browsesigla.php",
        ),
        (
            "cal_jla",
            {"continuation": "mls a"},
            fixture("jla_browse_ml"),
            "browseJLAKEYheaders.php",
        ),
    ],
)
async def test_tools_through_mcp(
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    arguments: dict[str, Any],
    body: str | bytes,
    path: str,
) -> None:
    server = importlib.import_module("cal_mcp.server")
    transport = Transport(body)
    monkeypatch.setenv("CAL_API_KEY", KEY)
    monkeypatch.setattr(
        server,
        "CalHttpClient",
        lambda **options: CalHttpClient(transport=transport, api_key=options.get("api_key")),
    )

    async with Client(server.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(tool, arguments)

    assert result.is_error is False
    payload = result.structured_content
    assert payload["provenance"]["source"] == "CAL"
    assert payload["provenance"]["retrieved_at"] == NOW.isoformat()
    assert [request.path for request in transport.requests] == [path]
    assert KEY not in json.dumps(payload)
