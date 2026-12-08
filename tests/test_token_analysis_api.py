"""cal_token_analysis_api: CAL's JSON word analysis with the user's own key (#402, #403)."""

from __future__ import annotations

import copy
import json
import logging
import socket
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from cal_api_documented_shape import documented_shape_differences
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from mcp import Client

import cal_mcp.client as client_module
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKey,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import (
    CalClientConfig,
    CalContentError,
    CalHttpClient,
    CalRateLimitCooldownError,
    CalRequest,
    CalResponse,
    CalUpstreamError,
    _is_heavy_page_path,
)
from cal_mcp.errors import PublicErrorKind, classify_public_tool_error
from cal_mcp.token_analysis_api import (
    TokenAnalysisApiParseError,
    TokenAnalysisApiService,
    parse_token_analysis_api_response,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal_api"
# CAL sent this line and seven newlines before every body in the morning of 2026-12-07 and
# had stopped by 19:07 UTC (R-105). It is still tolerated, exactly.
PREFIX = b'<meta http-equiv="Content-Type" content="text/html; charset=utf-8">' + b"\n" * 7
RETRIEVED_AT = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
SECRET = "cal_TESTONLYSECRETVALUE0123"
CONFIGURED = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})
OPERATION = "cal_token_analysis_api"


def _fixture(name: str) -> dict[str, Any]:
    loaded = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _api_url(coordinate: str, word: int) -> str:
    return f"https://cal.huc.edu/getlex_api.php?coord={coordinate}&word={word}&hasvariant=0"


def _response(
    payload: dict[str, Any] | bytes,
    *,
    coordinate: str,
    word: int,
    status_code: int = 200,
    content_type: str | None = "application/json; charset=utf-8",
    prefix: bytes = b"",
    units: tuple[int | None, int | None] = (4999, 5000),
) -> CalResponse:
    body = (
        payload
        if isinstance(payload, bytes)
        else prefix + json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    return CalResponse(
        status_code=status_code,
        url=_api_url(coordinate, word),
        body=body,
        content_type=content_type,
        retrieved_at=RETRIEVED_AT,
        units_remaining=units[0],
        units_limit=units[1],
    )


def _simple() -> CalResponse:
    return _response(_fixture("getlex_api_simple_noun.json"), coordinate="11200204", word=6)


def _first_entry(analysis: dict[str, Any], morpheme: int = 0) -> dict[str, Any]:
    entry = analysis["variants"][0]["morphemes"][morpheme]["entries"][0]
    assert isinstance(entry, dict)
    return entry


# --- parsing ---------------------------------------------------------------------------


def test_simple_noun_is_returned_with_plain_text_beside_cal_markup() -> None:
    page = parse_token_analysis_api_response(_simple())

    assert page.status.value == "found"
    assert page.analysis == {
        "type": "parse",
        "has_variant_note": False,
        "speculative_reading": False,
        "variants": [
            {
                "variant_number": 1,
                "variant_count": 1,
                "omitted": False,
                "morphemes": [
                    {
                        "type": "lemma",
                        "lemma": "gwgl",
                        "pos_code": "N01",
                        "binyan_label": "noun sg. abs. or construct",
                        "lookup_key": "gwgl N",
                        "no_match": False,
                        "entries": [
                            {
                                "redirect_from": None,
                                "redirect_to": None,
                                "meanings_found": True,
                                "header": {
                                    "cal_lemma": "gwgl N",
                                    "formal_shape": "gwgl",
                                    "pos": "n.m.",
                                    "vocalized_shape": "",
                                    "is_verb": False,
                                    "homonym_number": None,
                                    "primary_gloss": "canal inspector",
                                },
                                "senses_status": "available",
                                "senses_excluded_reason": None,
                                "senses": [
                                    {
                                        "binyan_label": None,
                                        "top": {
                                            "hier": "",
                                            "hlevel": 1,
                                            "gloss_html": (
                                                "canal inspector, supervisor of water-works"
                                            ),
                                            "gloss_text": (
                                                "canal inspector, supervisor of water-works"
                                            ),
                                            "dialect_html": '<dial dnumber="11">OA-Mesop</dial>',
                                            "dialect_text": "OA-Mesop",
                                        },
                                        "subs": [],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_body_with_the_earlier_meta_prefix_is_still_accepted() -> None:
    response = _response(
        _fixture("getlex_api_simple_noun.json"), coordinate="11200204", word=6, prefix=PREFIX
    )
    assert parse_token_analysis_api_response(response).status.value == "found"


@pytest.mark.parametrize(
    "prefix",
    [
        b"<br />\n<b>Warning</b>: something<br />\n",
        b'<meta http-equiv="Content-Type" content="text/html; charset=latin-1">\n',
        b"\n" + PREFIX,
        PREFIX + b"x",
    ],
)
def test_any_other_content_before_the_json_fails_closed(prefix: bytes) -> None:
    response = _response(
        _fixture("getlex_api_simple_noun.json"), coordinate="11200204", word=6, prefix=prefix
    )
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(response)


def test_invalid_utf8_fails_closed() -> None:
    body = PREFIX + json.dumps(_fixture("getlex_api_simple_noun.json")).encode() + b"\xff"
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(_response(body, coordinate="11200204", word=6))


def test_character_references_become_unicode_only_in_the_text_fields() -> None:
    page = parse_token_analysis_api_response(
        _response(_fixture("getlex_api_redirect_entities.json"), coordinate="620570101", word=1)
    )
    assert page.analysis is not None
    entry = _first_entry(page.analysis)
    assert entry["redirect_from"] == ")syr N"
    assert entry["redirect_to"] == ")syr A"
    assert entry["header"]["cal_lemma"] == ")syr A"
    sense = entry["senses"][0]
    assert sense["top"]["dialect_text"] == "Com, -OA -BA"
    assert "<sup>" in sense["top"]["dialect_html"]
    sub = sense["subs"][0]
    assert sub["gloss_html"].startswith("ܒܝܬ ܐܣܝܪ&#776;ܐ : prison : <small>")
    assert sub["gloss_text"] == "ܒܝܬ ܐܣܝܪ̈ܐ : prison : see s.v. byt ˀsyryn, byt ˀsyrˀ"
    assert sub["dialect_text"] == "JLAtg, Syr, JBA, LJLA"


def test_redirect_to_an_excluded_lemma_and_typed_proper_noun_are_kept() -> None:
    page = parse_token_analysis_api_response(
        _response(
            _fixture("getlex_api_redirect_excluded_proper_noun.json"),
            coordinate="620570101",
            word=2,
        )
    )
    assert page.analysis is not None
    morphemes = page.analysis["variants"][0]["morphemes"]
    assert morphemes[0]["entries"] == [
        {
            "redirect_from": "d_ p",
            "redirect_to": "dy p",
            "meanings_found": True,
            "header": {
                "cal_lemma": "dy p",
                "formal_shape": "dy",
                "pos": "prep.",
                "vocalized_shape": "",
                "is_verb": False,
                "homonym_number": None,
                "primary_gloss": "of, genitive particle",
            },
            "senses_status": "excluded",
            "senses_excluded_reason": (
                "too frequent, with too many meanings: its senses are deliberately not "
                "returned, so that they do not obscure the semantics of the content words"
            ),
            "senses": [],
        }
    ]
    assert morphemes[1] == {
        "type": "proper_noun",
        "lemma": "y$w(",
        "code": "PN",
        "category": "Personal name",
        "lookup_key": "y$w( PN",
        "description": None,
        "xref": None,
        "xref_description": None,
    }


def test_verb_stems_and_a_particle_without_senses_are_reported_as_cal_gives_them() -> None:
    page = parse_token_analysis_api_response(
        _response(_fixture("getlex_api_verb_and_particle.json"), coordinate="56000112010", word=0)
    )
    assert page.analysis is not None
    particle = _first_entry(page.analysis, 0)
    assert particle["header"]["cal_lemma"] == "w_ c"
    assert particle["senses_status"] == "excluded"
    assert particle["senses_excluded_reason"]
    assert particle["senses"] == []
    verb_morpheme = page.analysis["variants"][0]["morphemes"][1]
    assert verb_morpheme["binyan_label"] == "verb G"
    verb = verb_morpheme["entries"][0]
    assert verb["senses_status"] == "available"
    assert verb["senses_excluded_reason"] is None
    assert verb["header"]["is_verb"] is True
    assert verb["header"]["vocalized_shape"] == "a/a"
    assert [sense["binyan_label"] for sense in verb["senses"]] == ["G", "Gt"]


@pytest.mark.parametrize(
    ("binyan_label", "pos_description"),
    [("G", "verb G"), (None, "noun sg. emphatic"), (None, None)],
)
def test_lemma_pos_description_documented_by_the_guide_is_passed_on(
    binyan_label: str | None, pos_description: str | None
) -> None:
    # CAL's guide (updated 2026-12-07, R-106) adds pos_description to lemma morphemes, with the
    # decoded parse that binyan_label carried, and makes binyan_label a short stem tag. CAL did
    # not send it yet on 2026-12-08; both shapes are passed on exactly as CAL sends them.
    payload = copy.deepcopy(_fixture("getlex_api_verb_and_particle.json"))
    morpheme = payload["variants"][0]["morphemes"][1]
    morpheme["binyan_label"] = binyan_label
    morpheme["pos_description"] = pos_description
    page = parse_token_analysis_api_response(_response(payload, coordinate="56000112010", word=0))
    assert page.analysis is not None
    parsed = page.analysis["variants"][0]["morphemes"][1]
    assert parsed["binyan_label"] == binyan_label
    assert parsed["pos_description"] == pos_description
    # CAL's key order is kept.
    assert list(parsed) == list(morpheme)


def test_lemma_without_pos_description_does_not_gain_one() -> None:
    # The field is passed on only when CAL sends it: null would claim CAL has no decoding.
    page = parse_token_analysis_api_response(_simple())
    assert page.analysis is not None
    assert "pos_description" not in page.analysis["variants"][0]["morphemes"][0]


def test_comma_joined_headwords_are_not_split() -> None:
    page = parse_token_analysis_api_response(
        _response(
            _fixture("getlex_api_comma_headwords_subsense.json"), coordinate="5101801011", word=0
        )
    )
    assert page.analysis is not None
    entry = _first_entry(page.analysis)
    assert entry["header"]["formal_shape"] == "nbwˀh, nbwˀtˀ"
    assert entry["senses"][0]["subs"][0]["gloss_text"] == "prophetic book"


def test_nested_sub_senses_are_kept_when_cal_sends_them() -> None:
    payload = _fixture("getlex_api_comma_headwords_subsense.json")
    sub = payload["variants"][0]["morphemes"][0]["entries"][0]["senses"][0]["subs"][0]
    sub["subs"] = [{"hier": "a.1", "hlevel": 3, "gloss_html": "<i>x</i>", "dialect_html": ""}]
    page = parse_token_analysis_api_response(_response(payload, coordinate="5101801011", word=0))
    assert page.analysis is not None
    nested = _first_entry(page.analysis)["senses"][0]["subs"][0]["subs"]
    assert nested == [
        {
            "hier": "a.1",
            "hlevel": 3,
            "gloss_html": "<i>x</i>",
            "gloss_text": "x",
            "dialect_html": "",
            "dialect_text": "",
        }
    ]


def test_prose_comment_shape_is_returned() -> None:
    payload = {
        "coord": "11200204",
        "word_num": 6,
        "type": "prose_comment",
        "form": "gwgl",
        "comment": "a note",
    }
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.status.value == "found"
    assert page.analysis == {"type": "prose_comment", "form": "gwgl", "comment": "a note"}


def _set(path: tuple[object, ...], value: object) -> Callable[[dict[str, Any]], None]:
    def mutate(payload: dict[str, Any]) -> None:
        target: Any = payload
        for step in path[:-1]:
            target = target[step]
        target[path[-1]] = value

    return mutate


def _delete(path: tuple[object, ...]) -> Callable[[dict[str, Any]], None]:
    def mutate(payload: dict[str, Any]) -> None:
        target: Any = payload
        for step in path[:-1]:
            target = target[step]
        del target[path[-1]]

    return mutate


_MORPHEME = ("variants", 0, "morphemes", 0)
_ENTRY = (*_MORPHEME, "entries", 0)
_SENSE = (*_ENTRY, "senses", 0)


@pytest.mark.parametrize(
    "mutate",
    [
        _set(("coord",), "11200205"),
        _set(("coord",), 11200204),
        _delete(("coord",)),
        _set(("word_num",), 7),
        _set(("word_num",), "6"),
        _set(("word_num",), True),
        _delete(("word_num",)),
    ],
)
def test_an_answer_for_another_word_fails_closed(
    mutate: Callable[[dict[str, Any]], None],
) -> None:
    # The one check kept on CAL's answer: it is about the word that was asked for.
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    mutate(payload)
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))


_DELETED = object()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("type",), "lexicon"),
        (("extra",), 1),
        (("variants",), _DELETED),
        (("variants",), []),
        (("has_variant_note",), "no"),
        (("variants", 0, "omitted"), True),
        (("variants", 0, "variant_number"), 0),
        (("variants", 0, "variant_count"), True),
        ((*_MORPHEME, "type"), "affix"),
        ((*_MORPHEME, "extra"), None),
        ((*_MORPHEME, "no_match"), True),
        ((*_MORPHEME, "entries"), []),
        ((*_MORPHEME, "binyan_label"), 3),
        ((*_MORPHEME, "pos_description"), ["noun"]),
        ((*_ENTRY, "header", "is_verb"), "false"),
        ((*_ENTRY, "header", "new_field"), "x"),
        ((*_ENTRY, "header", "primary_gloss"), _DELETED),
        ((*_ENTRY, "header"), None),
        ((*_ENTRY, "meanings_found"), None),
        ((*_ENTRY, "senses_status"), _DELETED),
        ((*_ENTRY, "senses_status"), "withheld"),
        ((*_ENTRY, "senses_status"), "excluded"),
        ((*_ENTRY, "senses_excluded_reason"), 1),
        ((*_SENSE, "top", "hlevel"), "1"),
        ((*_SENSE, "top", "hlevel"), 0),
        ((*_SENSE, "subs"), {}),
        ((*_SENSE, "extra"), []),
    ],
)
def test_changes_to_the_documented_shape_are_passed_on_as_cal_sends_them(
    path: tuple[object, ...], value: object
) -> None:
    # CAL's API is young and changes; the agent reads whatever CAL sends (D-031, R-106).
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    mutate = _delete(path) if value is _DELETED else _set(path, value)
    mutate(payload)
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.status.value == "found"
    assert page.analysis is not None
    target: Any = page.analysis
    for step in path[:-1]:
        target = target[step]
    if value is _DELETED:
        assert path[-1] not in target
    else:
        assert target[path[-1]] == value


def test_the_analysis_is_cal_json_without_the_echoed_word_plus_text_fields() -> None:
    payload = _fixture("getlex_api_redirect_entities.json")
    page = parse_token_analysis_api_response(_response(payload, coordinate="620570101", word=1))
    assert page.analysis is not None

    def without_text(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: without_text(item)
                for key, item in value.items()
                if key not in ("gloss_text", "dialect_text")
            }
        if isinstance(value, list):
            return [without_text(item) for item in value]
        return value

    expected = {key: item for key, item in payload.items() if key not in ("coord", "word_num")}
    assert without_text(page.analysis) == expected
    assert list(page.analysis) == list(expected)


@pytest.mark.parametrize(
    ("name", "coordinate", "word"),
    [
        ("getlex_api_simple_noun.json", "11200204", 6),
        ("getlex_api_redirect_entities.json", "620570101", 1),
        ("getlex_api_redirect_excluded_proper_noun.json", "620570101", 2),
        ("getlex_api_verb_and_particle.json", "56000112010", 0),
        ("getlex_api_comma_headwords_subsense.json", "5101801011", 0),
    ],
)
def test_fixtures_have_the_documented_shape(name: str, coordinate: str, word: int) -> None:
    page = parse_token_analysis_api_response(
        _response(_fixture(name), coordinate=coordinate, word=word)
    )
    assert documented_shape_differences(page.analysis) == []


@pytest.mark.parametrize(
    ("path", "value", "difference"),
    [
        (("extra",), 1, "analysis: undocumented field extra"),
        (("type",), "lexicon", "analysis: undocumented type 'lexicon'"),
        ((*_MORPHEME, "type"), "affix", "morphemes[0]: undocumented morpheme type 'affix'"),
        ((*_MORPHEME, "flag"), True, "morphemes[0]: undocumented field flag"),
        ((*_MORPHEME, "lookup_key"), _DELETED, "morphemes[0]: missing field lookup_key"),
        ((*_ENTRY, "senses_status"), "withheld", "undocumented senses_status 'withheld'"),
        ((*_ENTRY, "header", "new_field"), "x", "header: undocumented field new_field"),
        ((*_SENSE, "top", "note"), "x", "top: undocumented field note"),
        ((*_SENSE, "subs"), {}, "senses[0].subs: 'dict', documented as list"),
        ((*_SENSE, "top", "hlevel"), "1", "top.hlevel: 'str', documented as int"),
        ((*_ENTRY, "header", "is_verb"), "false", "header.is_verb: 'str', documented as bool"),
        (("variants", 0, "omitted"), "no", "variants[0].omitted: 'str', documented as bool"),
        ((*_SENSE, "top"), "x", "top: 'str', documented as object"),
        ((*_ENTRY, "header"), None, "header is null only for no_lexicon_entry"),
        ((*_MORPHEME, "no_match"), True, "no_match disagrees with entries"),
        (("variants",), [], "variants: empty"),
        ((*_ENTRY, "senses_status"), "none_on_file", "senses although senses_status is none"),
        ((*_SENSE, "top", "gloss_html"), "<u>x</u>", "top.gloss_text: null"),
    ],
)
def test_the_documented_shape_check_reports_what_cal_changed(
    path: tuple[object, ...], value: object, difference: str
) -> None:
    # The keyed live test uses this check to tell maintainers that CAL's API changed.
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    (_delete(path) if value is _DELETED else _set(path, value))(payload)
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    differences = documented_shape_differences(page.analysis)
    assert len(differences) == 1
    assert difference in differences[0]


@pytest.mark.parametrize(
    ("path", "value"),
    [((*_MORPHEME, "type"), ["lemma"]), ((*_ENTRY, "senses_status"), {"x": 1})],
)
def test_the_documented_shape_check_reports_odd_values_without_crashing(
    path: tuple[object, ...], value: object
) -> None:
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    _set(path, value)(payload)
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert documented_shape_differences(page.analysis)


def test_the_documented_shape_check_accepts_pos_description_on_lemmas_only() -> None:
    payload = copy.deepcopy(_fixture("getlex_api_redirect_excluded_proper_noun.json"))
    morphemes = payload["variants"][0]["morphemes"]
    for morpheme in morphemes:
        morpheme["pos_description"] = None
    page = parse_token_analysis_api_response(_response(payload, coordinate="620570101", word=2))
    assert documented_shape_differences(page.analysis) == [
        "variants[0].morphemes[1]: undocumented field pos_description"
    ]


def test_unknown_response_type_is_passed_on() -> None:
    payload = {"coord": "11200204", "word_num": 6, "type": "lexicon", "items": [{"x": "<i>y</i>"}]}
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.status.value == "found"
    assert page.analysis == {"type": "lexicon", "items": [{"x": "<i>y</i>"}]}


def test_text_is_added_wherever_cal_sends_markup_and_never_replaces_cal_fields() -> None:
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    morpheme = payload["variants"][0]["morphemes"][0]
    morpheme["gloss_html"] = "<i>new</i> place"
    top = morpheme["entries"][0]["senses"][0]["top"]
    top["dialect_html"] = None
    top["gloss_text"] = "CAL's own text"
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.analysis is not None
    parsed = page.analysis["variants"][0]["morphemes"][0]
    assert parsed["gloss_text"] == "new place"
    assert list(parsed).index("gloss_text") == list(parsed).index("gloss_html") + 1
    parsed_top = parsed["entries"][0]["senses"][0]["top"]
    assert parsed_top["gloss_text"] == "CAL's own text"
    assert parsed_top["dialect_html"] is None
    assert "dialect_text" not in parsed_top


def test_absurdly_deep_json_fails_closed() -> None:
    payload = copy.deepcopy(_fixture("getlex_api_simple_noun.json"))
    deep: dict[str, Any] = {}
    payload["extra"] = deep
    for _ in range(200):
        deep["x"] = {}
        deep = deep["x"]
    with pytest.raises(TokenAnalysisApiParseError, match="nests too deeply"):
        parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))


@pytest.mark.parametrize(
    "body",
    [b"", PREFIX, PREFIX + b"[]", PREFIX + b"{", PREFIX + b'"text"', PREFIX + b"null"],
)
def test_non_object_json_fails_closed(body: bytes) -> None:
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(_response(body, coordinate="11200204", word=6))


@pytest.mark.parametrize(
    "changes",
    [
        {"senses_status": "none_on_file", "senses_excluded_reason": None},
        {"senses_status": "no_lexicon_entry", "senses_excluded_reason": None, "header": None},
        # Combinations the guide rules out are CAL's to explain, not CAL-MCP's to reject.
        {"senses_status": "no_lexicon_entry", "senses_excluded_reason": None},
        {"senses_excluded_reason": None},
        {"header": None},
    ],
)
def test_senses_status_is_passed_on(changes: dict[str, Any]) -> None:
    payload = _fixture("getlex_api_redirect_excluded_proper_noun.json")
    entry = payload["variants"][0]["morphemes"][0]["entries"][0]
    entry.update(changes)
    page = parse_token_analysis_api_response(_response(payload, coordinate="620570101", word=2))
    assert page.analysis is not None
    parsed = _first_entry(page.analysis)
    assert {key: parsed[key] for key in changes} == changes


def _with_gloss(gloss_html: str) -> CalResponse:
    payload = _fixture("getlex_api_simple_noun.json")
    payload["variants"][0]["morphemes"][0]["entries"][0]["senses"][0]["top"]["gloss_html"] = (
        gloss_html
    )
    return _response(payload, coordinate="11200204", word=6)


@pytest.mark.parametrize(
    ("gloss_html", "gloss_text"),
    [
        ("a<br>b", "a b"),
        ("a<br/>b", "a b"),
        ("<b>x</b> <small>see <i>y</i></small>", "x see y"),
        ("< Akk. x", "< Akk. x"),
        ("x &lt; y &amp; z", "x < y & z"),
        # Adjacent dialect tags are separate abbreviations, even with nothing between them.
        ("<dial>A</dial><dial>B</dial>", "A B"),
        ("<sup><dial>-OA</dial></sup><sup><dial>-BA</dial></sup>", "-OA -BA"),
        ("<dial>Com</dial>, <sup><dial>-OA</dial></sup>", "Com, -OA"),
        ('<dial dnumber="-1" title="Old Aramaic">OA</dial>', "OA"),
    ],
)
def test_plain_text_keeps_every_word(gloss_html: str, gloss_text: str) -> None:
    page = parse_token_analysis_api_response(_with_gloss(gloss_html))
    assert page.analysis is not None
    top = _first_entry(page.analysis)["senses"][0]["top"]
    assert (top["gloss_html"], top["gloss_text"]) == (gloss_html, gloss_text)


@pytest.mark.parametrize(
    "gloss_html",
    [
        "x <y",  # unterminated: Python versions disagree on what becomes text
        "a <b c < d",  # an unterminated tag before a later bare "<"
        "x <i and z> w",  # a known tag name, but "and z" would be lost as attributes
        "a <b c d> e",
        '<i class="x">a</i>',  # attributes CAL has not used
        '<dial dnumber="11" lang="x">A</dial>',
        "x <y and z> w",  # would hide "and z" as attributes of an unknown tag
        "a</",
        "<p>one</p><p>two</p>",
        "<script>z</script>t",
        "a <!-- c --> b",
        "<span>x</span>",
    ],
)
def test_markup_cal_does_not_use_gives_no_text_rather_than_a_partial_one(gloss_html: str) -> None:
    # gloss_text must never silently lose words; gloss_html still has everything.
    page = parse_token_analysis_api_response(_with_gloss(gloss_html))
    assert page.analysis is not None
    top = _first_entry(page.analysis)["senses"][0]["top"]
    assert top["gloss_html"] == gloss_html
    assert top["gloss_text"] is None


@pytest.mark.parametrize("value", [b"NaN", b"Infinity", b"-Infinity", b"1e400", b'"\\ud800"'])
def test_values_json_cannot_carry_fail_closed(value: bytes) -> None:
    # NaN and infinities are not JSON, and a lone surrogate cannot be sent on as UTF-8.
    body = json.dumps(_fixture("getlex_api_simple_noun.json")).encode("utf-8")
    body = body[:-1] + b', "extra": ' + value + b"}"
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(_response(body, coordinate="11200204", word=6))


def test_long_markup_without_closing_brackets_is_quick() -> None:
    started = time.perf_counter()
    page = parse_token_analysis_api_response(_with_gloss("<a" * 32000 + ">"))
    assert time.perf_counter() - started < 1.5
    assert page.analysis is not None


def test_duplicate_json_keys_fail_closed() -> None:
    body = json.dumps(_fixture("getlex_api_simple_noun.json")).encode("utf-8")
    body = body.replace(b'"type": "parse"', b'"type": "parse", "type": "parse"', 1)
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(_response(body, coordinate="11200204", word=6))


def test_unobserved_morpheme_types_are_passed_on() -> None:
    base = _fixture("getlex_api_simple_noun.json")
    for morpheme, ok in [
        ({"type": "non_aramaic"}, True),
        ({"type": "part_of_previous_word"}, True),
        ({"type": "incomplete", "raw": "xyz"}, True),
        ({"type": "incomplete"}, True),
        ({"type": "non_aramaic", "lemma": "x"}, True),
    ]:
        payload = copy.deepcopy(base)
        payload["variants"][0]["morphemes"] = [morpheme]
        response = _response(payload, coordinate="11200204", word=6)
        if ok:
            page = parse_token_analysis_api_response(response)
            assert page.analysis is not None
            assert page.analysis["variants"][0]["morphemes"] == [morpheme]
        else:
            with pytest.raises(TokenAnalysisApiParseError):
                parse_token_analysis_api_response(response)


def test_several_manuscript_variants_are_kept_in_cal_order() -> None:
    payload = _fixture("getlex_api_simple_noun.json")
    first = payload["variants"][0]
    second = copy.deepcopy(first)
    first["variant_count"] = second["variant_count"] = 2
    second["variant_number"] = 2
    second["omitted"] = True
    second["morphemes"] = []
    payload["variants"].append(second)
    payload["has_variant_note"] = True
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.analysis is not None
    assert page.analysis["has_variant_note"] is True
    variants = page.analysis["variants"]
    assert [(item["variant_number"], item["variant_count"]) for item in variants] == [
        (1, 2),
        (2, 2),
    ]
    assert variants[1] == {
        "variant_number": 2,
        "variant_count": 2,
        "omitted": True,
        "morphemes": [],
    }


def test_omitted_variant_has_no_morphemes() -> None:
    payload = _fixture("getlex_api_simple_noun.json")
    payload["variants"][0]["omitted"] = True
    payload["variants"][0]["morphemes"] = []
    page = parse_token_analysis_api_response(_response(payload, coordinate="11200204", word=6))
    assert page.analysis is not None
    assert page.analysis["variants"][0]["omitted"] is True


def test_documented_no_data_404_is_not_found() -> None:
    body = {
        "error": "there is no data for this word — it may be undecipherable or simply not Aramaic"
    }
    page = parse_token_analysis_api_response(
        _response(body, coordinate="620570101", word=99, status_code=404)
    )
    assert page.status.value == "not_found"
    # CAL's own answer is passed on, so the assistant can read CAL's reason.
    assert page.analysis == body
    # A 404 with more detail is still CAL's no-data answer, and nothing in it is dropped.
    detailed = {"error": "no data", "detail": "<i>y</i>"}
    page = parse_token_analysis_api_response(
        _response(detailed, coordinate="620570101", word=99, status_code=404)
    )
    assert page.status.value == "not_found"
    assert page.analysis == detailed


@pytest.mark.parametrize(
    "body",
    [
        PREFIX + b"<html>404 Not Found</html>",
        PREFIX + b'{"error": 3}',
        PREFIX + b'{"coord": "620570101"}',
    ],
)
def test_other_404_bodies_fail_closed(body: bytes) -> None:
    with pytest.raises(TokenAnalysisApiParseError):
        parse_token_analysis_api_response(
            _response(body, coordinate="620570101", word=99, status_code=404)
        )


# --- service -----------------------------------------------------------------------------


class RecordingTransport:
    def __init__(self, *responses: CalResponse) -> None:
        self.responses = list(responses)
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return self.responses.pop(0)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("setting", "error"),
    [
        (ApiKeySetting.from_environment({}), CalApiKeyRequiredError),
        (ApiKeySetting.from_environment({"CAL_API_KEY": "has space"}), CalApiKeyInvalidError),
    ],
)
async def test_without_a_usable_key_no_request_is_made(
    setting: ApiKeySetting, error: type[Exception]
) -> None:
    transport = RecordingTransport(_simple())
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), setting)
    with pytest.raises(error):
        await service.analyze("11200204", 6)
    assert transport.requests == []


@pytest.mark.anyio
async def test_invalid_input_is_rejected_before_the_key_check_and_request() -> None:
    transport = RecordingTransport(_simple())
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), CONFIGURED)
    with pytest.raises(ValueError):
        await service.analyze("not a coordinate", 6)
    with pytest.raises(ValueError):
        await service.analyze("11200204", -1)
    assert transport.requests == []


@pytest.mark.anyio
async def test_service_requests_the_api_and_links_the_human_readable_page() -> None:
    transport = RecordingTransport(_simple())
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), CONFIGURED)

    result = (await service.analyze("11200204", 6)).to_dict()

    assert transport.requests == [
        CalRequest(
            method="GET",
            path="getlex_api.php",
            params=(("coord", "11200204"), ("word", "6"), ("hasvariant", "0")),
        )
    ]
    assert result["status"] == "found"
    assert result["coordinate"] == "11200204"
    assert result["word_index"] == 6
    assert result["quota"] == {"units_remaining": 4999, "units_limit": 5000}
    assert result["provenance"] == {
        "source": "CAL",
        "source_url": "https://cal.huc.edu/getlex.php?coord=11200204&word=6",
        "api_url": _api_url("11200204", 6),
        "retrieved_via": "cal_json_api",
        "retrieved_at": RETRIEVED_AT.isoformat(),
        "coordinate": "11200204",
        "word_index": 6,
    }
    assert isinstance(result["analysis"], dict)
    assert SECRET not in json.dumps(result)


@pytest.mark.anyio
async def test_cached_result_uses_no_unit_and_reports_no_quota() -> None:
    transport = RecordingTransport(_simple())
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), CONFIGURED)

    first = (await service.analyze("11200204", 6)).to_dict()
    second = (await service.analyze("11200204", 6)).to_dict()

    assert len(transport.requests) == 1
    assert first["quota"] == {"units_remaining": 4999, "units_limit": 5000}
    assert second["quota"] is None
    assert second["analysis"] == first["analysis"]


@pytest.mark.anyio
async def test_returned_analysis_cannot_alter_the_cached_one() -> None:
    transport = RecordingTransport(_simple())
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), CONFIGURED)
    first = (await service.analyze("11200204", 6)).to_dict()
    analysis = first["analysis"]
    assert isinstance(analysis, dict)
    analysis["variants"].clear()
    # The result object itself must not share the cached analysis either.
    direct = await service.analyze("11200204", 6)
    assert direct.analysis is not None
    direct.analysis["variants"].clear()
    second = (await service.analyze("11200204", 6)).to_dict()
    assert isinstance(second["analysis"], dict)
    assert second["analysis"]["variants"]


@pytest.mark.anyio
async def test_live_response_without_quota_headers_reports_no_quota() -> None:
    response = _response(
        _fixture("getlex_api_simple_noun.json"), coordinate="11200204", word=6, units=(None, None)
    )
    service = TokenAnalysisApiService(
        CalHttpClient(transport=RecordingTransport(response)), CONFIGURED
    )
    assert (await service.analyze("11200204", 6)).to_dict()["quota"] is None


@pytest.mark.anyio
async def test_no_data_404_is_a_cached_not_found_result() -> None:
    body = {
        "error": "there is no data for this word — it may be undecipherable or simply not Aramaic"
    }
    transport = RecordingTransport(
        _response(body, coordinate="620570101", word=99, status_code=404, units=(4993, 5000))
    )
    service = TokenAnalysisApiService(CalHttpClient(transport=transport), CONFIGURED)

    first = (await service.analyze("620570101", 99)).to_dict()
    second = (await service.analyze("620570101", 99)).to_dict()

    assert len(transport.requests) == 1
    assert first["status"] == second["status"] == "not_found"
    assert first["analysis"] == body
    assert first["quota"] == {"units_remaining": 4993, "units_limit": 5000}


# --- HTTP client and transport --------------------------------------------------------------


def test_api_requests_join_the_heavy_page_queue() -> None:
    assert _is_heavy_page_path("getlex_api.php")


@pytest.mark.anyio
async def test_html_404_still_raises_while_api_404_reaches_the_parser() -> None:
    html_404 = CalResponse(
        status_code=404,
        url="https://cal.huc.edu/getlex.php?coord=1&word=0",
        body=b"",
        content_type="text/html",
        retrieved_at=RETRIEVED_AT,
    )
    client = CalHttpClient(transport=RecordingTransport(html_404))
    with pytest.raises(CalUpstreamError):
        await client.fetch(
            CalRequest(method="GET", path="getlex.php", params=(("coord", "1"),)),
            parser=lambda response: response,
            cache_namespace="test",
        )


@pytest.mark.anyio
async def test_api_response_must_be_json() -> None:
    html = _response(
        _fixture("getlex_api_simple_noun.json"),
        coordinate="11200204",
        word=6,
        content_type="text/html; charset=utf-8",
    )
    service = TokenAnalysisApiService(CalHttpClient(transport=RecordingTransport(html)), CONFIGURED)
    with pytest.raises(CalContentError):
        await service.analyze("11200204", 6)


def _mock_client(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> None:
    original = httpx2.AsyncClient
    mock = httpx2.MockTransport(handler)

    def factory(**kwargs: object) -> httpx2.AsyncClient:
        return original(transport=mock, **kwargs)

    monkeypatch.setattr(client_module.httpx2, "AsyncClient", factory)


@pytest.mark.anyio
async def test_transport_sends_the_key_only_in_the_header_and_only_to_the_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            200,
            headers={"Content-Type": "text/html"},
            content=b"<html></html>",
            request=request,
        )

    _mock_client(monkeypatch, handler)
    config = CalClientConfig()
    transport = client_module._Httpx2Transport(config, api_key=CalApiKey(SECRET))
    try:
        await transport(
            CalRequest(method="GET", path="getlex_api.php", params=(("coord", "1"),)), config
        )
        await transport(
            CalRequest(method="GET", path="getlex.php", params=(("coord", "1"),)), config
        )
        await transport(
            CalRequest(method="POST", path="searchcits.php", data=(("a", "b"),)), config
        )
    finally:
        await transport.aclose()

    assert seen[0].headers.get("x-api-key") == SECRET
    assert all("x-api-key" not in request.headers for request in seen[1:])
    assert all(SECRET not in str(request.url) for request in seen)


@pytest.mark.anyio
async def test_transport_without_a_key_sends_no_key_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(401, content=b'{"error":"no key"}', request=request)

    _mock_client(monkeypatch, handler)
    config = CalClientConfig()
    transport = client_module._Httpx2Transport(config)
    try:
        response = await transport(CalRequest(method="GET", path="getlex_api.php"), config)
    finally:
        await transport.aclose()
    assert "x-api-key" not in seen[0].headers
    assert response.status_code == 401
    assert response.body == b""


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"X-Units-Remaining": "4983", "X-Units-Limit": "5000"}, (4983, 5000)),
        ({"X-Units-Remaining": "0", "X-Units-Limit": "2000"}, (0, 2000)),
        ({"X-Units-Remaining": "abc", "X-Units-Limit": "-1"}, (None, None)),
        ({"X-Units-Remaining": "12345678901", "X-Units-Limit": "5,000"}, (None, None)),
        ({}, (None, None)),
    ],
)
async def test_transport_reads_quota_headers_and_the_api_404_body(
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
    expected: tuple[int | None, int | None],
) -> None:
    body = PREFIX + b'{"error":"there is no data for this word"}'

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            404,
            headers={"Content-Type": "application/json; charset=utf-8", **headers},
            content=body,
            request=request,
        )

    _mock_client(monkeypatch, handler)
    config = CalClientConfig()
    transport = client_module._Httpx2Transport(config, api_key=CalApiKey(SECRET))
    try:
        api = await transport(CalRequest(method="GET", path="getlex_api.php"), config)
        html = await transport(CalRequest(method="GET", path="getlex.php"), config)
    finally:
        await transport.aclose()

    assert (api.status_code, api.body) == (404, body)
    assert (api.units_remaining, api.units_limit) == expected
    assert (html.status_code, html.body) == (404, b"")
    assert (html.units_remaining, html.units_limit) == (None, None)


@pytest.mark.anyio
async def test_key_reaches_no_log_record_and_no_cache_entry(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    body = json.dumps(_fixture("getlex_api_simple_noun.json")).encode("utf-8")

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"Content-Type": "application/json; charset=utf-8"},
            content=body,
            request=request,
        )

    _mock_client(monkeypatch, handler)
    caplog.set_level(logging.DEBUG)
    client = CalHttpClient(api_key=CalApiKey(SECRET))
    try:
        result = await TokenAnalysisApiService(client, CONFIGURED).analyze("11200204", 6)
        cached = await TokenAnalysisApiService(client, CONFIGURED).analyze("11200204", 6)
        cache_keys = list(client._cache._entries)
    finally:
        await client.aclose()

    assert result.status.value == cached.status.value == "found"
    assert cached.quota is None
    assert len(cache_keys) == 1
    assert SECRET not in cache_keys[0]
    assert not any(SECRET in record.getMessage() for record in caplog.records)
    assert SECRET not in caplog.text


@pytest.mark.anyio
async def test_pause_after_an_api_429_is_not_advertised_as_retryable_for_the_api() -> None:
    now = [1000.0]
    quota = CalResponse(
        status_code=429,
        url=_api_url("11200204", 6),
        body=b"",
        content_type="application/json",
        retrieved_at=RETRIEVED_AT,
    )
    transport = RecordingTransport(quota)

    async def no_sleep(seconds: float) -> None:
        del seconds

    client = CalHttpClient(transport=transport, clock=lambda: now[0], sleep=no_sleep)
    service = TokenAnalysisApiService(client, CONFIGURED)
    with pytest.raises(CalUpstreamError):
        await service.analyze("11200204", 6)

    now[0] += 30
    with pytest.raises(CalRateLimitCooldownError) as api_pause:
        await service.analyze("620570101", 1)
    with pytest.raises(CalRateLimitCooldownError) as page_pause:
        await client.fetch(
            CalRequest(method="GET", path="entry.php", params=(("a", "b"),)),
            parser=lambda response: response,
            cache_namespace="test",
        )
    assert len(transport.requests) == 1

    api_error = classify_public_tool_error(OPERATION, api_pause.value)
    page_error = classify_public_tool_error("cal_lexicon_lookup", page_pause.value)
    assert api_error is not None and page_error is not None
    api_dict = api_error.to_dict()["error"]
    assert (api_dict["status_code"], api_dict["retryable"]) == (429, False)
    assert "00:00 UTC" in api_dict["message"]
    assert "ask the user" in api_dict["message"]
    assert "retry after" not in api_dict["message"]
    # Other pages have no daily quota: their ordinary 429 pause advice is unchanged.
    page_dict = page_error.to_dict()["error"]
    assert (page_dict["status_code"], page_dict["retryable"]) == (429, True)


# --- public errors -----------------------------------------------------------------------


def test_missing_key_error_offers_the_key_request() -> None:
    public = classify_public_tool_error(OPERATION, CalApiKeyRequiredError())
    assert public is not None
    error = public.to_dict()["error"]
    assert error["kind"] == PublicErrorKind.API_KEY_REQUIRED.value == "api_key_required"
    assert error["upstream_reached"] is False
    assert error["retryable"] is False
    assert "CAL_API_KEY" in error["message"]
    assert "cal_token_analysis" in error["message"]
    key_request = error["key_request"]
    assert key_request["email_to"] == "skaufman@huc.edu"
    assert key_request["guide_url"] == "https://cal.huc.edu/cal-api-guide.html"


def test_invalid_key_error_says_no_request_was_sent() -> None:
    public = classify_public_tool_error(OPERATION, CalApiKeyInvalidError())
    assert public is not None
    error = public.to_dict()["error"]
    assert error["kind"] == "api_key_invalid"
    assert error["upstream_reached"] is False
    assert "CAL_API_KEY" in error["message"]
    assert "key_request" not in error


def test_other_errors_keep_their_shape() -> None:
    public = classify_public_tool_error(
        "cal_token_analysis",
        CalUpstreamError(500, "https://cal.huc.edu/getlex.php?coord=1&word=0"),
    )
    assert public is not None
    assert set(public.to_dict()["error"]) == {
        "kind",
        "operation",
        "upstream_reached",
        "retryable",
        "message",
        "source_url",
        "status_code",
    }


@pytest.mark.parametrize(
    ("status", "cooldown", "phrases", "absent"),
    [
        (
            401,
            None,
            (
                "rejected the configured CAL API key",
                "CAL_API_KEY",
                "does not switch",
                "cal_token_analysis works without a key",
            ),
            (),
        ),
        # CAL asks clients to stop on 403 and 429: no retry advice, and no other tool
        # suggested to get around the key's refusal or quota (D-031).
        (
            403,
            60,
            ("revoked, expired", "paused all new CAL requests", "Do not retry", "ask the user"),
            ("cal_token_analysis",),
        ),
        (
            429,
            60,
            (
                "quota",
                "00:00 UTC",
                "local cooldown at least 60 seconds",
                "Do not retry",
                "ask the user",
            ),
            ("cal_token_analysis",),
        ),
    ],
)
def test_api_refusals_explain_the_key_or_quota(
    status: int, cooldown: int | None, phrases: tuple[str, ...], absent: tuple[str, ...]
) -> None:
    url = _api_url("11200204", 6)
    public = classify_public_tool_error(
        OPERATION, CalUpstreamError(status, url, cooldown_seconds=cooldown)
    )
    assert public is not None
    error = public.to_dict()["error"]
    assert error["kind"] == "upstream_http"
    assert error["status_code"] == status
    assert error["source_url"] == url
    assert error["retryable"] is False
    assert len(error["message"]) <= 500
    for phrase in phrases:
        assert phrase in error["message"]
    for phrase in absent:
        assert phrase not in error["message"]


# --- MCP server ----------------------------------------------------------------------------


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    attempts: list[object] = []

    def deny_connect(*args: object, **kwargs: object) -> None:
        attempts.append(args)
        raise OSError("network disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", deny_connect)
    return attempts


@pytest.mark.anyio
async def test_lifespan_reads_the_key_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cal_mcp.server as server

    monkeypatch.delenv("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS", raising=False)
    monkeypatch.setenv("CAL_API_KEY", SECRET)
    async with server.app_lifespan(server.mcp) as context:
        assert context.api_key.status is ApiKeyStatus.CONFIGURED
        assert context.client.has_api_key
        assert SECRET not in repr(context)

    monkeypatch.delenv("CAL_API_KEY")
    async with server.app_lifespan(server.mcp) as context:
        assert context.api_key.status is ApiKeyStatus.MISSING
        assert not context.client.has_api_key


@pytest.mark.anyio
async def test_tool_without_a_key_returns_guidance_and_makes_no_request(
    monkeypatch: pytest.MonkeyPatch, no_network: list[object]
) -> None:
    import cal_mcp.server as server

    monkeypatch.delenv("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS", raising=False)
    monkeypatch.delenv("CAL_API_KEY", raising=False)
    async with Client(server.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert set(tools[OPERATION].input_schema["required"]) == {"coordinate", "word_index"}
        result = await client.call_tool(OPERATION, {"coordinate": "11200204", "word_index": 6})

    assert no_network == []
    assert result.is_error
    assert isinstance(result.structured_content, dict)
    error = result.structured_content["error"]
    assert error["kind"] == "api_key_required"
    assert error["key_request"]["email_subject"] == "CAL JSON API access request"


@pytest.mark.anyio
async def test_tool_sends_the_configured_key_and_never_reveals_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cal_mcp.server as server

    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            401,
            headers={"Content-Type": "application/json"},
            content=PREFIX + b'{"error":"unknown API key"}',
            request=request,
        )

    _mock_client(monkeypatch, handler)
    monkeypatch.delenv("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS", raising=False)
    monkeypatch.setenv("CAL_API_KEY", SECRET)
    async with Client(server.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, {"coordinate": "11200204", "word_index": 6})

    assert len(seen) == 1
    assert seen[0].headers["x-api-key"] == SECRET
    assert str(seen[0].url) == _api_url("11200204", 6)
    assert result.is_error
    assert isinstance(result.structured_content, dict)
    error = result.structured_content["error"]
    assert (error["kind"], error["status_code"]) == ("upstream_http", 401)
    assert SECRET not in json.dumps(result.structured_content)
    assert all(SECRET not in getattr(item, "text", "") for item in result.content)


@pytest.mark.anyio
async def test_tool_result_matches_its_output_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    import cal_mcp.server as server

    payload = _fixture("getlex_api_simple_noun.json")
    payload["added_by_cal_later"] = {"note": "<i>x</i>"}

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"Content-Type": "application/json", "X-Units-Remaining": "7"},
            content=json.dumps(payload).encode("utf-8"),
            request=request,
        )

    _mock_client(monkeypatch, handler)
    monkeypatch.delenv("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS", raising=False)
    monkeypatch.setenv("CAL_API_KEY", SECRET)
    async with Client(server.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        result = await client.call_tool(OPERATION, {"coordinate": "11200204", "word_index": 6})

    assert result.is_error is False
    assert isinstance(result.structured_content, dict)
    schema = tools[OPERATION].output_schema
    assert schema is not None
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(result.structured_content)
    assert result.structured_content["analysis"]["added_by_cal_later"] == {"note": "<i>x</i>"}


@pytest.mark.anyio
@pytest.mark.parametrize(
    "echo",
    [
        {"request": {"key": SECRET}},
        {"debug": f"X-API-Key: {SECRET};"},
        {SECRET: True},
    ],
)
async def test_tool_refuses_an_answer_that_contains_the_key(
    monkeypatch: pytest.MonkeyPatch, echo: dict[str, Any]
) -> None:
    import cal_mcp.server as server

    payload = _fixture("getlex_api_simple_noun.json")
    payload["variants"][0]["morphemes"][0].update(echo)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"Content-Type": "application/json"},
            content=json.dumps(payload).encode("utf-8"),
            request=request,
        )

    _mock_client(monkeypatch, handler)
    monkeypatch.delenv("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS", raising=False)
    monkeypatch.setenv("CAL_API_KEY", SECRET)
    async with Client(server.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, {"coordinate": "11200204", "word_index": 6})

    assert result.is_error
    assert isinstance(result.structured_content, dict)
    assert result.structured_content["error"]["kind"] == "parser_drift"
    assert SECRET not in json.dumps(result.structured_content)
    assert all(SECRET not in getattr(item, "text", "") for item in result.content)
