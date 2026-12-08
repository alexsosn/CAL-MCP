"""CAL's JSON word analysis, with the user's own CAL API key (#402, #403, D-031).

``getlex_api.php`` returns "the same data as getlex.php's lexicon display, as JSON" (CAL JSON
API guide, https://cal.huc.edu/cal-api-guide.html). CAL publishes this contract and still
changes it (R-105, R-106), so the analysis is CAL's JSON passed on as CAL sends it: unknown
fields, types and values included, for the agent to read with the guide. The answer must be a
JSON object about the requested word (``coord`` and ``word_num``); CAL-MCP only adds plain-text
``gloss_text`` and ``dialect_text`` beside CAL's markup. The documented shape is checked by the
opt-in keyed live test, not on the user's call (D-031).
"""

from __future__ import annotations

import copy
import json
import math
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
# Far deeper than CAL's analysis (about 12 levels); only a bound against pathological input.
_MAX_DEPTH = 64
# Markup in gloss_html and dialect_html: the guide documents <i>, <dial> and <sup>; CAL also
# sent <b> and <small> (R-105). <br> becomes a space. Any other tag, a comment or an
# unterminated tag gives a null text field instead, so the text never silently loses words;
# the HTML field is still there.
_TEXT_TAGS = frozenset({"i", "b", "small", "sup", "dial"})
_BREAK_TAGS = frozenset({"br"})
# The only attributes CAL was seen to send (R-105). Any other attribute could hold words that
# the text would lose (a literal "<i and z>" parses as <i> with two attributes): text null.
_TAG_ATTRIBUTES = {"dial": frozenset({"dnumber", "title"})}
# A tag start after the last ">" is unterminated (searched there only, so time stays linear).
_TAG_START = re.compile(r"<[A-Za-z!/?]")
# CAL's markup field, and the plain-text field CAL-MCP adds right after it.
_TEXT_FIELDS = {"gloss_html": "gloss_text", "dialect_html": "dialect_text"}
# CAL echoes the requested word; the result reports it as coordinate and word_index.
_ECHO_KEYS = ("coord", "word_num")


class TokenAnalysisApiParseError(CalParseError):
    """Raised when CAL's API answer is not a JSON object about the requested word."""


class _UnknownMarkup(Exception):
    """Markup that CAL-MCP cannot turn into text without the risk of losing words."""


@dataclass(frozen=True, slots=True)
class TokenAnalysisApiPage:
    status: TokenAnalysisStatus
    # CAL's JSON plus text fields (for not_found, CAL's 404 answer); never mutated after
    # parsing (results copy it).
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

        key = self._api_key.key
        if key is None:
            raise CalApiKeyRequiredError()

        def parse(response: CalResponse) -> TokenAnalysisApiPage:
            page = parse_token_analysis_api_response(response)
            # CAL's answer is passed on whole, so make sure it cannot carry the key along.
            if page.analysis is not None and _mentions(page.analysis, key.header_value()):
                raise TokenAnalysisApiParseError("CAL API answer contains the API key")
            return page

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
            parser=parse,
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
        # The documented "no data for this word" answer, {"error": "..."}, passed on whole.
        if type(payload.get("error")) is not str:
            raise TokenAnalysisApiParseError("CAL API 404 is not its no-data answer")
        status, answer = TokenAnalysisStatus.NOT_FOUND, payload
    elif response.status_code == 200:
        coordinate, word_index = _requested_word(response.url)
        _check_echo(payload, coordinate, word_index)
        status = TokenAnalysisStatus.FOUND
        answer = {key: value for key, value in payload.items() if key not in _ECHO_KEYS}
    else:
        raise TokenAnalysisApiParseError(f"unexpected CAL API status {response.status_code}")
    analysis = _with_text(answer, depth=1)
    try:
        # A lone surrogate parses but cannot be sent on as UTF-8.
        json.dumps(analysis, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise TokenAnalysisApiParseError("CAL API response has text that is not Unicode") from exc
    return TokenAnalysisApiPage(status, analysis)


def _json_object(body: bytes) -> dict[str, Any]:
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TokenAnalysisApiParseError("CAL API response is not UTF-8") from exc
    text = text.removeprefix(_RESPONSE_PREFIX)
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_unique_keys,
            parse_constant=_not_json,
            parse_float=_finite_float,
        )
    except (ValueError, RecursionError) as exc:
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


def _not_json(name: str) -> Any:
    # json.loads accepts NaN, Infinity and -Infinity, which JSON does not allow.
    raise TokenAnalysisApiParseError("CAL API response is not the expected JSON")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise TokenAnalysisApiParseError("CAL API response has a number out of range")
    return value


def _mentions(value: Any, needle: str) -> bool:
    """Whether a JSON value has ``needle`` in any string or object key."""

    if isinstance(value, str):
        return needle in value
    if isinstance(value, list):
        return any(_mentions(item, needle) for item in value)
    if isinstance(value, dict):
        return any(needle in key or _mentions(item, needle) for key, item in value.items())
    return False


def _requested_word(url: str) -> tuple[str, int]:
    query = parse_qs(urlsplit(url).query, keep_blank_values=True)
    coordinates = query.get("coord", [])
    words = query.get("word", [])
    if len(coordinates) != 1 or len(words) != 1 or not words[0].isdecimal():
        raise TokenAnalysisApiParseError("CAL API response URL lacks its word selector")
    return coordinates[0], int(words[0])


def _check_echo(payload: Mapping[str, Any], coordinate: str, word_index: int) -> None:
    if payload.get("coord") != coordinate:
        raise TokenAnalysisApiParseError("CAL API answered for a different coordinate")
    word_num = payload.get("word_num")
    if type(word_num) is not int or word_num != word_index:
        raise TokenAnalysisApiParseError("CAL API answered for a different word")


def _with_text(value: Any, *, depth: int) -> Any:
    """CAL's JSON value, with a text field after each markup field that CAL did not send."""

    if depth > _MAX_DEPTH:
        raise TokenAnalysisApiParseError("CAL API response nests too deeply")
    if isinstance(value, list):
        return [_with_text(item, depth=depth + 1) for item in value]
    if not isinstance(value, dict):
        return value
    result: dict[str, Any] = {}
    for key, item in value.items():
        result[key] = _with_text(item, depth=depth + 1)
        text_key = _TEXT_FIELDS.get(key)
        if text_key is not None and text_key not in value and isinstance(item, str):
            result[text_key] = _html_text(item)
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
        self._tag(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._tag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        self._tag(tag)
        if tag == "dial":
            self._after_dial = True

    def _tag(self, tag: str, attrs: list[tuple[str, str | None]] | None = None) -> None:
        allowed = _TAG_ATTRIBUTES.get(tag, frozenset())
        if attrs and any(name not in allowed or value is None for name, value in attrs):
            raise _UnknownMarkup
        if tag in _BREAK_TAGS:
            self.parts.append(" ")
        elif tag not in _TEXT_TAGS:
            raise _UnknownMarkup

    def handle_comment(self, data: str) -> None:
        raise _UnknownMarkup

    def handle_decl(self, decl: str) -> None:
        raise _UnknownMarkup

    def unknown_decl(self, data: str) -> None:
        raise _UnknownMarkup

    def handle_pi(self, data: str) -> None:
        raise _UnknownMarkup


def _html_text(value: str) -> str | None:
    """CAL's markup as plain text, or None if any of it is markup CAL-MCP does not know.

    Known tags are dropped and character references decoded. An unknown tag could hide words
    (as attributes) or not be text at all, so the text field is null rather than partial.
    """
    # Python versions differ on what an unterminated tag becomes.
    if _TAG_START.search(value, value.rfind(">") + 1):
        return None
    extractor = _TextExtractor()
    try:
        extractor.feed(value)
        extractor.close()
    except _UnknownMarkup:
        return None
    return " ".join("".join(extractor.parts).split())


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
