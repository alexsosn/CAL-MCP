"""CAL's JSON word analysis, with the user's own CAL API key (#402, #403, D-031).

``getlex_api.php`` returns "the same data as getlex.php's lexicon display, as JSON" (CAL JSON
API guide, https://cal.huc.edu/cal-api-guide.html). The parser accepts exactly the shapes the
guide documents and CAL returned on 2026-12-07 (R-105), plus the lemma morphemes'
``pos_description`` that the guide added later that day (R-106). It keeps CAL's field names and
values and adds plain-text versions of the two HTML fields. Anything else fails closed.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import CAL_BASE_URL, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalParseError
from cal_mcp.token_analysis import (
    TokenAnalysisStatus,
    _validate_coordinate,
    _validate_word_index,
)

API_PATH = "getlex_api.php"
_CACHE_NAMESPACE = "token-analysis-api-v1"
# CAL sent this line, then blank lines, before every JSON body in the morning of 2026-12-07
# and had stopped by 19:07 UTC (R-105). Exactly this prefix is still tolerated; any other
# content before the JSON fails closed.
_RESPONSE_PREFIX = '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">'
_MAX_SENSE_DEPTH = 8
# Markup in gloss_html and dialect_html: the guide documents <i>, <dial> and <sup>; CAL also
# sent <b> and <small> (R-105). <br> becomes a space. Any other tag, a comment or an
# unterminated tag fails closed, so gloss_text never silently loses words.
_TEXT_TAGS = frozenset({"i", "b", "small", "sup", "dial"})
_BREAK_TAGS = frozenset({"br"})
_UNTERMINATED_TAG = re.compile(r"<[A-Za-z!/?][^>]*\Z")

_PARSE_KEYS = frozenset(
    {"coord", "word_num", "type", "has_variant_note", "speculative_reading", "variants"}
)
_PROSE_KEYS = frozenset({"coord", "word_num", "type", "form", "comment"})
_VARIANT_KEYS = frozenset({"variant_number", "variant_count", "omitted", "morphemes"})
_LEMMA_KEYS = frozenset(
    {"type", "lemma", "pos_code", "binyan_label", "lookup_key", "no_match", "entries"}
)
# The guide (updated 2026-12-07, R-106) documents pos_description on lemma morphemes, with the
# decoded parse binyan_label carried until then; CAL did not send it yet on 2026-12-08.
_LEMMA_OPTIONAL_KEYS = frozenset({"pos_description"})
_PROPER_NOUN_KEYS = frozenset(
    {
        "type",
        "lemma",
        "code",
        "category",
        "lookup_key",
        "description",
        "xref",
        "xref_description",
    }
)
# Documented by the guide but not yet observed: they carry no data, or only "raw".
_BARE_MORPHEME_KEYS = {
    "non_aramaic": frozenset({"type"}),
    "part_of_previous_word": frozenset({"type"}),
    "incomplete": frozenset({"type", "raw"}),
}
_ENTRY_KEYS = frozenset(
    {
        "redirect_from",
        "redirect_to",
        "meanings_found",
        "header",
        "senses_status",
        "senses_excluded_reason",
        "senses",
    }
)
# The guide's values for senses_status (updated 2026-12-07, R-105).
_SENSES_AVAILABLE = "available"
_SENSES_EXCLUDED = "excluded"
_NO_LEXICON_ENTRY = "no_lexicon_entry"
_SENSES_STATUSES = frozenset(
    {_SENSES_AVAILABLE, _SENSES_EXCLUDED, "none_on_file", _NO_LEXICON_ENTRY}
)
_HEADER_STRING_KEYS = ("cal_lemma", "formal_shape", "pos", "vocalized_shape", "primary_gloss")
_HEADER_KEYS = frozenset({*_HEADER_STRING_KEYS, "is_verb", "homonym_number"})
_SENSE_KEYS = frozenset({"binyan_label", "top", "subs"})
_LINE_KEYS = frozenset({"hier", "hlevel", "gloss_html", "dialect_html"})


class TokenAnalysisApiParseError(CalParseError):
    """Raised when CAL's JSON word analysis no longer has the documented shape."""


@dataclass(frozen=True, slots=True)
class TokenAnalysisApiPage:
    status: TokenAnalysisStatus
    # Validated JSON-ready data; never mutated after parsing (results copy it).
    analysis: dict[str, Any] | None


@dataclass(frozen=True, slots=True)
class TokenAnalysisApiQuota:
    units_remaining: int | None
    units_limit: int | None


@dataclass(frozen=True, slots=True)
class TokenAnalysisApiProvenance:
    source: str
    source_url: str
    api_url: str
    retrieved_at: datetime
    coordinate: str
    word_index: int


@dataclass(frozen=True, slots=True)
class TokenAnalysisApiResult:
    status: TokenAnalysisStatus
    coordinate: str
    word_index: int
    analysis: dict[str, Any] | None
    quota: TokenAnalysisApiQuota | None
    provenance: TokenAnalysisApiProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "coordinate": self.coordinate,
            "word_index": self.word_index,
            "analysis": copy.deepcopy(self.analysis),
            "quota": (
                None
                if self.quota is None
                else {
                    "units_remaining": self.quota.units_remaining,
                    "units_limit": self.quota.units_limit,
                }
            ),
            "provenance": {
                "source": self.provenance.source,
                "source_url": self.provenance.source_url,
                "api_url": self.provenance.api_url,
                "retrieved_via": "cal_json_api",
                "retrieved_at": self.provenance.retrieved_at.isoformat(),
                "coordinate": self.provenance.coordinate,
                "word_index": self.provenance.word_index,
            },
        }


class TokenAnalysisApiService:
    def __init__(self, client: CalHttpClient, api_key: ApiKeySetting) -> None:
        self._client = client
        self._api_key = api_key

    async def analyze(self, coordinate: str, word_index: int) -> TokenAnalysisApiResult:
        normalized_coordinate = _validate_coordinate(coordinate)
        normalized_word_index = _validate_word_index(word_index)
        if self._api_key.status is ApiKeyStatus.INVALID:
            raise CalApiKeyInvalidError()
        if self._api_key.status is not ApiKeyStatus.CONFIGURED:
            raise CalApiKeyRequiredError()

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path=API_PATH,
                params=(
                    ("coord", normalized_coordinate),
                    ("word", str(normalized_word_index)),
                    # As in the word links of CAL's text pages (R-024) and the guide's
                    # examples; has_variant_note is therefore false.
                    ("hasvariant", "0"),
                ),
            ),
            parser=parse_token_analysis_api_response,
            cache_namespace=_CACHE_NAMESPACE,
        )
        quota = (
            None
            if result.cache_hit or (result.units_remaining is None and result.units_limit is None)
            else TokenAnalysisApiQuota(result.units_remaining, result.units_limit)
        )
        # The API returns getlex.php's data; that page is the one a person can open.
        source_url = (
            CAL_BASE_URL
            + "getlex.php?"
            + urlencode((("coord", normalized_coordinate), ("word", str(normalized_word_index))))
        )
        return TokenAnalysisApiResult(
            status=result.value.status,
            coordinate=normalized_coordinate,
            word_index=normalized_word_index,
            # A copy: the cached value must not change if a caller edits the result.
            analysis=copy.deepcopy(result.value.analysis),
            quota=quota,
            provenance=TokenAnalysisApiProvenance(
                source="CAL",
                source_url=source_url,
                api_url=result.source_url,
                retrieved_at=result.retrieved_at,
                coordinate=normalized_coordinate,
                word_index=normalized_word_index,
            ),
        )


def parse_token_analysis_api_response(response: CalResponse) -> TokenAnalysisApiPage:
    payload = _json_object(response.body)
    if response.status_code == 404:
        # The documented "no data for this word" answer: exactly {"error": "..."}.
        _exact(payload, frozenset({"error"}), "404 body")
        _string(payload["error"], "404 error")
        return TokenAnalysisApiPage(TokenAnalysisStatus.NOT_FOUND, None)
    if response.status_code != 200:
        raise TokenAnalysisApiParseError(f"unexpected CAL API status {response.status_code}")

    coordinate, word_index = _requested_word(response.url)
    kind = payload.get("type")
    if kind == "parse":
        _exact(payload, _PARSE_KEYS, "parse response")
        _check_echo(payload, coordinate, word_index)
        variants = _list(payload["variants"], "variants")
        if not variants:
            raise TokenAnalysisApiParseError("CAL API parse has no variants")
        analysis: dict[str, Any] = {
            "type": "parse",
            "has_variant_note": _bool(payload["has_variant_note"], "has_variant_note"),
            "speculative_reading": _bool(payload["speculative_reading"], "speculative_reading"),
            "variants": [_variant(item) for item in variants],
        }
    elif kind == "prose_comment":
        _exact(payload, _PROSE_KEYS, "prose comment")
        _check_echo(payload, coordinate, word_index)
        analysis = {
            "type": "prose_comment",
            "form": _optional_string(payload["form"], "form"),
            "comment": _optional_string(payload["comment"], "comment"),
        }
    else:
        raise TokenAnalysisApiParseError("unknown CAL API response type")
    return TokenAnalysisApiPage(TokenAnalysisStatus.FOUND, analysis)


def _json_object(body: bytes) -> dict[str, Any]:
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TokenAnalysisApiParseError("CAL API response is not UTF-8") from exc
    text = text.removeprefix(_RESPONSE_PREFIX)
    try:
        payload = json.loads(text, object_pairs_hook=_unique_keys)
    except ValueError as exc:
        raise TokenAnalysisApiParseError("CAL API response is not the expected JSON") from exc
    if type(payload) is not dict:
        raise TokenAnalysisApiParseError("CAL API response is not a JSON object")
    return payload


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        # json.loads would otherwise keep the last value and hide the first.
        raise TokenAnalysisApiParseError("CAL API response repeats a JSON key")
    return result


def _requested_word(url: str) -> tuple[str, int]:
    query = parse_qs(urlsplit(url).query, keep_blank_values=True)
    coordinates = query.get("coord", [])
    words = query.get("word", [])
    if len(coordinates) != 1 or len(words) != 1 or not words[0].isdecimal():
        raise TokenAnalysisApiParseError("CAL API response URL lacks its word selector")
    return coordinates[0], int(words[0])


def _check_echo(payload: Mapping[str, Any], coordinate: str, word_index: int) -> None:
    if payload["coord"] != coordinate or type(payload["word_num"]) is not int:
        raise TokenAnalysisApiParseError("CAL API answered for a different coordinate")
    if payload["word_num"] != word_index:
        raise TokenAnalysisApiParseError("CAL API answered for a different word")


def _variant(value: object) -> dict[str, Any]:
    variant = _exact(value, _VARIANT_KEYS, "variant")
    number = _integer(variant["variant_number"], "variant_number", minimum=1)
    count = _integer(variant["variant_count"], "variant_count", minimum=1)
    if number > count:
        raise TokenAnalysisApiParseError("CAL API variant number exceeds its count")
    omitted = _bool(variant["omitted"], "omitted")
    morphemes = _list(variant["morphemes"], "morphemes")
    if omitted and morphemes:
        raise TokenAnalysisApiParseError("CAL API omitted variant has morphemes")
    return {
        "variant_number": number,
        "variant_count": count,
        "omitted": omitted,
        "morphemes": [_morpheme(item) for item in morphemes],
    }


def _morpheme(value: object) -> dict[str, Any]:
    if type(value) is not dict:
        raise TokenAnalysisApiParseError("CAL API morpheme is not an object")
    kind = value.get("type")
    if kind == "lemma":
        _exact(value, _LEMMA_KEYS, "lemma morpheme", optional=_LEMMA_OPTIONAL_KEYS)
        entries = _list(value["entries"], "entries")
        no_match = _bool(value["no_match"], "no_match")
        if no_match != (not entries):
            raise TokenAnalysisApiParseError("CAL API no_match disagrees with its entries")
        lemma: dict[str, Any] = {
            "type": "lemma",
            "lemma": _string(value["lemma"], "lemma"),
            "pos_code": _string(value["pos_code"], "pos_code"),
            "binyan_label": _optional_string(value["binyan_label"], "binyan_label"),
        }
        # Passed on only when CAL sends it, so a null in a result always comes from CAL.
        if "pos_description" in value:
            lemma["pos_description"] = _optional_string(value["pos_description"], "pos_description")
        lemma.update(
            lookup_key=_string(value["lookup_key"], "lookup_key"),
            no_match=no_match,
            entries=[_entry(item) for item in entries],
        )
        return lemma
    if kind == "proper_noun":
        _exact(value, _PROPER_NOUN_KEYS, "proper noun")
        return {
            "type": "proper_noun",
            **{
                key: _string(value[key], key) for key in ("lemma", "code", "category", "lookup_key")
            },
            **{
                key: _optional_string(value[key], key)
                for key in ("description", "xref", "xref_description")
            },
        }
    if isinstance(kind, str) and kind in _BARE_MORPHEME_KEYS:
        _exact(value, _BARE_MORPHEME_KEYS[kind], f"{kind} morpheme")
        bare: dict[str, Any] = {"type": kind}
        if "raw" in value:
            bare["raw"] = _string(value["raw"], "raw")
        return bare
    raise TokenAnalysisApiParseError("unknown CAL API morpheme type")


def _entry(value: object) -> dict[str, Any]:
    entry = _exact(value, _ENTRY_KEYS, "entry")
    redirect_from = _optional_string(entry["redirect_from"], "redirect_from")
    redirect_to = _optional_string(entry["redirect_to"], "redirect_to")
    if (redirect_from is None) != (redirect_to is None):
        raise TokenAnalysisApiParseError("CAL API redirect is incomplete")
    header = entry["header"]
    status = entry["senses_status"]
    if status not in _SENSES_STATUSES:
        raise TokenAnalysisApiParseError("unknown CAL API senses_status")
    reason = _optional_string(entry["senses_excluded_reason"], "senses_excluded_reason")
    senses = [_sense(item) for item in _list(entry["senses"], "senses")]
    # The guide: senses are empty unless available; an exclusion states its reason; header
    # is null exactly when the lemma has no lexicon row.
    if senses and status != _SENSES_AVAILABLE:
        raise TokenAnalysisApiParseError("CAL API returned senses it says are not available")
    if status == _SENSES_EXCLUDED and not reason:
        raise TokenAnalysisApiParseError("CAL API excluded senses without a reason")
    if (header is None) != (status == _NO_LEXICON_ENTRY):
        raise TokenAnalysisApiParseError("CAL API header does not match senses_status")
    return {
        "redirect_from": redirect_from,
        "redirect_to": redirect_to,
        "meanings_found": _bool(entry["meanings_found"], "meanings_found"),
        "header": None if header is None else _header(header),
        "senses_status": status,
        "senses_excluded_reason": reason,
        "senses": senses,
    }


def _header(value: object) -> dict[str, Any]:
    header = _exact(value, _HEADER_KEYS, "header")
    result: dict[str, Any] = {key: _string(header[key], key) for key in _HEADER_STRING_KEYS}
    result["is_verb"] = _bool(header["is_verb"], "is_verb")
    result["homonym_number"] = _optional_string(header["homonym_number"], "homonym_number")
    return result


def _sense(value: object) -> dict[str, Any]:
    sense = _exact(value, _SENSE_KEYS, "sense")
    return {
        "binyan_label": _optional_string(sense["binyan_label"], "binyan_label"),
        "top": _line(sense["top"], depth=1),
        "subs": [_line(item, depth=2) for item in _list(sense["subs"], "subs")],
    }


def _line(value: object, *, depth: int) -> dict[str, Any]:
    if depth > _MAX_SENSE_DEPTH:
        raise TokenAnalysisApiParseError("CAL API senses nest too deeply")
    line = _exact(value, _LINE_KEYS, "sense line", optional=frozenset({"subs"}))
    gloss_html = _string(line["gloss_html"], "gloss_html")
    dialect_html = _string(line["dialect_html"], "dialect_html")
    result: dict[str, Any] = {
        "hier": _string(line["hier"], "hier"),
        "hlevel": _integer(line["hlevel"], "hlevel", minimum=1),
        "gloss_html": gloss_html,
        "gloss_text": _html_text(gloss_html),
        "dialect_html": dialect_html,
        "dialect_text": _html_text(dialect_html),
    }
    if "subs" in line:
        result["subs"] = [_line(item, depth=depth + 1) for item in _list(line["subs"], "subs")]
    return result


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        # Each <dial> is one dialect abbreviation; keep two adjacent ones apart even when
        # CAL puts nothing between them (only tags such as </sup><sup>).
        self._after_dial = False

    def handle_data(self, data: str) -> None:
        self.parts.append(data)
        self._after_dial = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "dial" and self._after_dial:
            self.parts.append(" ")
        self._tag(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._tag(tag)

    def handle_endtag(self, tag: str) -> None:
        self._tag(tag)
        if tag == "dial":
            self._after_dial = True

    def _tag(self, tag: str) -> None:
        if tag in _BREAK_TAGS:
            self.parts.append(" ")
        elif tag not in _TEXT_TAGS:
            raise TokenAnalysisApiParseError("CAL API markup has an unexpected tag")

    def handle_comment(self, data: str) -> None:
        raise TokenAnalysisApiParseError("CAL API markup has a comment")

    def handle_decl(self, decl: str) -> None:
        raise TokenAnalysisApiParseError("CAL API markup has a declaration")

    def unknown_decl(self, data: str) -> None:
        raise TokenAnalysisApiParseError("CAL API markup has a declaration")

    def handle_pi(self, data: str) -> None:
        raise TokenAnalysisApiParseError("CAL API markup has a processing instruction")


def _html_text(value: str) -> str:
    """CAL's markup as plain text: known tags dropped, character references decoded."""
    # Python versions differ on what an unterminated tag becomes; refuse it.
    if _UNTERMINATED_TAG.search(value):
        raise TokenAnalysisApiParseError("CAL API markup has an unterminated tag")
    extractor = _TextExtractor()
    extractor.feed(value)
    extractor.close()
    return " ".join("".join(extractor.parts).split())


def _exact(
    value: object, keys: frozenset[str], where: str, *, optional: frozenset[str] = frozenset()
) -> dict[str, Any]:
    if type(value) is not dict:
        raise TokenAnalysisApiParseError(f"CAL API {where} is not an object")
    present = set(value)
    if not keys <= present or not present <= keys | optional:
        raise TokenAnalysisApiParseError(f"CAL API {where} fields changed")
    return value


def _list(value: object, where: str) -> list[Any]:
    if type(value) is not list:
        raise TokenAnalysisApiParseError(f"CAL API {where} is not a list")
    return value


def _string(value: object, where: str) -> str:
    if type(value) is not str:
        raise TokenAnalysisApiParseError(f"CAL API {where} is not a string")
    return value


def _optional_string(value: object, where: str) -> str | None:
    return None if value is None else _string(value, where)


def _bool(value: object, where: str) -> bool:
    if type(value) is not bool:
        raise TokenAnalysisApiParseError(f"CAL API {where} is not true or false")
    return value


def _integer(value: object, where: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise TokenAnalysisApiParseError(f"CAL API {where} is not a valid number")
    return value


__all__ = [
    "API_PATH",
    "TokenAnalysisApiPage",
    "TokenAnalysisApiParseError",
    "TokenAnalysisApiProvenance",
    "TokenAnalysisApiQuota",
    "TokenAnalysisApiResult",
    "TokenAnalysisApiService",
    "parse_token_analysis_api_response",
]
