import json
from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.errors import CalInputError, CalParseError
from cal_mcp.extensions import parse_jla, parse_line, parse_tags
from cal_mcp.texts import TextToken, _token_to_dict


def response(s, status=200):
    return CalResponse(status, "https://cal.huc.edu/", s.encode(), "text/html", datetime.now(UTC))


@pytest.mark.parametrize("links", [True, False])
@pytest.mark.parametrize("text", ["%", "."])
def test_divider(links, text):
    t = TextToken("7441000104", 9, text, "https://cal.huc.edu/getlex.php?coord=7441000104&word=9")
    d = _token_to_dict(t, links)
    assert d["is_lexical"] is False and d["word_index"] == 9 and d["text"] == text
    for word in ("Dhiia", "hual{{H}}ia", "ruhSana"):
        assert _token_to_dict(TextToken(t.coordinate, 8, word, t.lexical_url), False) == {
            "word_index": 8,
            "text": word,
        }


def test_line():
    line = {
        "coord": "11200204",
        "word_count": 2,
        "words": [
            {"coord": "11200204", "word_num": 0, "variants": []},
            {"word_num": 1, "error": "unknown"},
        ],
    }
    assert parse_line(response(json.dumps(line)), "11200204", "secret") == line
    for change in (
        {"word_count": 3},
        {"coord": "11200205"},
        {"words": [{}, {}]},
        {"words": [{"coord": "11200204", "word_num": n} for n in range(2)]},
        {"extra": "secret"},
    ):
        with pytest.raises(CalParseError):
            parse_line(response(json.dumps(line | change)), "11200204", "secret")
    assert parse_line(response('{"error":"missing"}', 404), "11200204", "secret") is None
    with pytest.raises(CalInputError):
        parse_line(response('{"error":"ambiguous"}', 400), "11200204", "secret")


def test_a_prose_comment_does_not_lose_the_line():
    line = {
        "coord": "11200204",
        "word_count": 2,
        "words": [
            {"coord": "11200204", "word_num": 0, "type": "parse", "variants": []},
            {
                "coord": "11200204",
                "word_num": 1,
                "type": "prose_comment",
                "form": "gwgl",
                "comment": "a note",
            },
        ],
    }
    assert parse_line(response(json.dumps(line)), "11200204", "secret") == line


def test_a_line_that_cannot_be_sent_on_is_drift():
    line = {
        "coord": "11200204",
        "word_count": 1,
        "words": [{"word_num": 0, "error": "\ud800"}],
    }
    with pytest.raises(CalParseError):
        parse_line(response(json.dumps(line)), "11200204", "secret")


def test_tags():
    root = (
        "<h1>CAL Subject Bibliography Selection</h1>"
        '<a href="/browsegclass.php?generalclass=Imperial/Official Aramaic">Official</a>'
        '<a href="/browsesigla.php?subclass=Ezra&generalclass=Biblical Aramaic">Ezra</a>'
    )
    assert parse_tags(response(root), None, None)[0]["general_class"] == "Imperial/Official Aramaic"
    assert (
        parse_tags(
            response(
                "<h2>CAL BIBLIOGRAPHY SELECTIONS FOR Biblical Aramaic</h2>"
                + root[root.rindex("<a ") :]
            ),
            "Biblical Aramaic",
            None,
        )[0]["subclass"]
        == "Ezra"
    )
    assert (
        parse_tags(
            response(
                "<h2>CAL BIBLIOGRAPHY SELECTIONS FOR Qumran: Qumran Enoch</h2>"
                '<a href="/getbibsigla.php?myauthor=6Q8">6Q8</a>'
            ),
            "Qumran",
            "Qumran Enoch",
        )[0]["keyword"]
        == "6Q8"
    )
    assert parse_tags(response("NO CURRENT ENTRIES FOR: Ezra"), "Biblical", "Ezra") == []


def test_jla():
    assert (
        parse_jla(
            response(
                '<a href="JLAentry.php?lemma=mlk%232 N&cits=all"><pos>n.m.</pos>'
                '<span class="heb">מלך</span></a><span class="gloss">counsel</span>'
            ),
            None,
            False,
        )["entries"][0]["lemma_key"]
        == "mlk#2 N"
    )
    assert (
        parse_jla(response("NO MEANINGS RECORDED FOR mlkw N"), "mlkw N", False)["status"]
        == "not_found"
    )
    for mode in ("all", "no"):
        example = "Ezra 4:24" if mode == "no" else ""
        data = parse_jla(
            response(
                f'<div><a href="JLAentry.php?lemma=mlkw+N&cits={mode}">toggle</a></div>'
                "<div>return to search page</div>"
                "<div>kingdom</div>"
                f"<div>kingship Com. {example}</div>"
                "<div>© The Comprehensive Aramaic Lexicon</div>"
            ),
            "mlkw N",
            mode == "no",
        )
        assert "kingdom" in data["lines"]
        assert ("Ezra 4:24" in str(data["lines"])) == (mode == "no")


JLA_ROW = (
    '<tr><td><a href="JLAentry.php?lemma=mlk V&cits=all"><pos>vb.</pos>'
    '<span class="heb">מלך</span></a><br><span class="gloss">{}</span>'
)


@pytest.mark.parametrize(
    ("gloss", "expected"),
    [
        (" to rule; to advise", "to rule; to advise"),
        ("to <i>be</i> king", "to be king"),
        ("to rule<br>to advise", "to rule to advise"),
        ("king&amp;queen", "king&queen"),
        (" ", ""),
    ],
)
def test_jla_gloss_keeps_its_words(gloss, expected):
    page = response(JLA_ROW.format(gloss) + JLA_ROW.format("king"))
    entries = parse_jla(page, None, False, "mlk")["entries"]
    assert [entry["gloss"] for entry in entries] == [expected, "king"]
    assert entries[0]["headword"] == "מלך" and entries[0]["part_of_speech"] == "vb."


def test_jla_prefix_without_headwords():
    page = '<table><tr style="text-align:right">There are no headwords beginning with: {}</table>'
    assert parse_jla(response(page.format("zzq")), None, False, "zzq") == {
        "status": "not_found",
        "entries": [],
    }
    for body in (page.format("zzz"), page.format("zzq") + JLA_ROW.format("king"), "changed"):
        with pytest.raises(CalParseError):
            parse_jla(response(body), None, False, "zzq")
    with pytest.raises(CalParseError):
        parse_jla(response(JLA_ROW.replace("gloss", "other")), None, False, "mlk")


def test_drift():
    with pytest.raises(CalParseError):
        parse_tags(response("changed"), None, None)
    with pytest.raises(CalParseError):
        parse_jla(response("changed"), "mlkw N", False)


@pytest.mark.anyio
@pytest.mark.parametrize("status", [200, 400, 401, 403, 404, 429, 500, "timeout"])
async def test_line_transport(status):
    from cal_mcp.api_key import ApiKeySetting
    from cal_mcp.client import CalHttpClient, CalSearchInterruptedError, CalUpstreamError
    from cal_mcp.errors import classify_public_tool_error
    from cal_mcp.extensions import line_api

    key = "private-test-token"
    setting = ApiKeySetting.from_environment({"CAL_API_KEY": key})
    calls = []

    async def transport(req, config):
        calls.append(req)
        assert req.path == "getlex_line_api.php" and req.method == "GET"
        assert req.params == (("coord", "11200204"), ("hasvariant", "0"))
        if status == "timeout":
            raise TimeoutError()
        data = (
            {"coord": "11200204", "word_count": 1, "words": [{"word_num": 0, "error": "unknown"}]}
            if status == 200
            else {"error": "bad"}
        )
        return CalResponse(
            status,
            "https://cal.huc.edu/getlex_line_api.php?coord=11200204&hasvariant=0",
            json.dumps(data).encode(),
            "application/json",
            datetime.now(UTC),
            units_remaining=12,
        )

    async with CalHttpClient(transport=transport, api_key=setting.key) as client:
        if status in (200, 404):
            out = await line_api(client, setting, "11200204")
            assert out["status"] == ("found" if status == 200 else "not_found")
            assert out["quota"]["units_remaining"] == 12 and key not in str(out)
        else:
            expected = (
                CalSearchInterruptedError
                if status == "timeout"
                else CalInputError
                if status == 400
                else CalUpstreamError
            )
            with pytest.raises(expected) as info:
                await line_api(client, setting, "11200204")
            error = classify_public_tool_error("cal_line_analysis_api", info.value)
            assert error is not None and key not in str(error)
            kind, retryable, fragment = {
                400: ("invalid_input", False, "line coordinate"),
                401: ("upstream_http", False, "Check the CAL_API_KEY setting"),
                403: ("upstream_http", False, "Ask the CAL project about the key"),
                429: ("upstream_http", False, "daily quota"),
                500: ("upstream_http", False, "one unit per word"),
                "timeout": ("network", False, "one unit per word"),
            }[status]
            assert (error.kind.value, error.retryable) == (kind, retryable)
            assert fragment in error.message
        assert len(calls) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("environment", "kind"),
    [({}, "api_key_required"), ({"CAL_API_KEY": "two words"}, "api_key_invalid")],
)
async def test_line_without_a_usable_key_makes_no_request(environment, kind):
    from cal_mcp.api_key import ApiKeySetting, CalApiKeyInvalidError, CalApiKeyRequiredError
    from cal_mcp.errors import classify_public_tool_error
    from cal_mcp.extensions import line_api

    with pytest.raises((CalApiKeyRequiredError, CalApiKeyInvalidError)) as info:
        # Without a client, any request would fail with another error.
        await line_api(None, ApiKeySetting.from_environment(environment), "11200204")
    error = classify_public_tool_error("cal_line_analysis_api", info.value)
    assert error is not None and error.kind.value == kind


def test_server_instructions_name_the_new_tools():
    from cal_mcp.server import mcp

    for name in ("cal_line_analysis_api", "cal_jla", "cal_bibliography_tags"):
        assert name in mcp.instructions


@pytest.mark.anyio
async def test_jla_needs_part_of_speech():
    from cal_mcp.extensions import jla

    with pytest.raises(CalInputError):
        await jla(None, None, "mlkw", False)
