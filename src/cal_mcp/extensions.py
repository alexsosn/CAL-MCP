"""One-request CAL line, bibliography and JLA operations (D-048)."""

from __future__ import annotations

import copy
import html
import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from cal_mcp.api_json import CalApiParseError, json_object, mentions
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import (
    CAL_BASE_URL,
    CalFetchResult,
    CalHttpClient,
    CalRequest,
    CalResponse,
)
from cal_mcp.errors import CalInputError, CalParseError, CalRejectedInputError
from cal_mcp.lemma_key import validate_entry_key
from cal_mcp.lexicon import _parse_lines
from cal_mcp.lexicon_browse import (
    _continuation_from_link,
    _prepare_prefix,
    _validate_continuation,
)
from cal_mcp.token_analysis import _validate_coordinate
from cal_mcp.token_analysis_api import _with_text

_JLA_BROWSE_PATH = "browseJLAKEYheaders.php"
# CAL's answer to a prefix without headwords (R-148), as in its full lexicon (R-071).
_JLA_NO_HEADWORDS = "There are no headwords beginning with:"
_TAG_PATHS = ("getbibsigla.php", "browsegclass.php", "browsesigla.php")
_FOOTER = "© The Comprehensive Aramaic Lexicon"
_DIRECTION_MARKS = dict.fromkeys(map(ord, "\u200e\u200f"))


def provenance(result: CalFetchResult[Any]) -> dict[str, str]:
    return dict(
        source="CAL", source_url=result.source_url, retrieved_at=result.retrieved_at.isoformat()
    )


def parse_line(response: CalResponse, coord: str, key: str) -> tuple[str, dict[str, Any]]:
    """CAL's answer about one line, passed on whole (D-031).

    Only what ties it to the question is checked: the line, and any position that a word
    states. A word may be of any type, or an error, and CAL has charged for it either way.
    """

    payload = json_object(response.body)
    if mentions(payload, key):
        raise CalApiParseError("CAL API answer contains the API key")
    try:
        # A lone surrogate parses but cannot be sent on as UTF-8.
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CalApiParseError("CAL API response has text that is not Unicode") from exc
    if response.status_code in (400, 404):
        error = payload.get("error")
        if type(error) is not str or not error.strip():
            raise CalApiParseError(f"CAL API {response.status_code} has no error text")
        if response.status_code == 400:
            raise CalRejectedInputError(f"CAL rejected the line: {error}")
        return "not_found", payload
    if response.status_code != 200:
        raise CalApiParseError(f"unexpected CAL API status {response.status_code}")
    words = payload.get("words")
    if payload.get("coord") != coord:
        raise CalApiParseError("CAL API answered for a different line")
    if type(words) is not list or not all(type(word) is dict for word in words):
        raise CalApiParseError("CAL API answer has no list of words")
    if payload.get("word_count") not in (None, len(words)):
        raise CalApiParseError("CAL API answer does not have as many words as it says")
    last = -1
    for word in words:
        if word.get("coord") not in (None, coord):
            raise CalApiParseError("CAL API answer has a word of another line")
        number = word.get("word_num")
        if type(number) is int:
            # A gap is harmless, since each word states its own position.
            if number <= last:
                raise CalApiParseError("CAL API answer has its words out of order")
            last = number
    answer = _with_text(payload, depth=1)
    assert isinstance(answer, dict)
    return "found", answer


async def line_api(
    client: CalHttpClient, setting: ApiKeySetting, coordinate: str
) -> dict[str, object]:
    coord = _validate_coordinate(coordinate)
    if setting.status is ApiKeyStatus.INVALID:
        raise CalApiKeyInvalidError()
    key = setting.key
    if key is None:
        raise CalApiKeyRequiredError()
    if key.header_value() in coord:
        raise CalInputError("Invalid line coordinate")
    result = await client.fetch(
        CalRequest(
            method="GET", path="getlex_line_api.php", params=(("coord", coord), ("hasvariant", "0"))
        ),
        parser=lambda r: parse_line(r, coord, key.header_value()),
        cache_namespace="line-api-v1",
    )
    status, analysis = result.value
    quota = (
        None
        if result.cache_hit or (result.units_remaining is None and result.units_limit is None)
        else dict(units_remaining=result.units_remaining, units_limit=result.units_limit)
    )
    # The API has no page of its own. A person can open the line's first word on this one.
    source_url = CAL_BASE_URL + "getlex.php?" + urlencode((("coord", coord), ("word", "0")))
    return dict(
        status=status,
        coordinate=coord,
        analysis=copy.deepcopy(analysis),
        quota=quota,
        provenance=provenance(result)
        | dict(source_url=source_url, api_url=result.source_url, retrieved_via="cal_json_api"),
    )


def selectors(href: str) -> tuple[str, dict[str, str]]:
    u = urlsplit(href)
    q = parse_qs(u.query, keep_blank_values=True)
    if (
        u.scheme
        or u.netloc
        or u.fragment
        or any(len(v) != 1 or not v[0].strip() for v in q.values())
    ):
        raise CalParseError("Unexpected CAL selector link")
    return u.path.removeprefix("/"), {k: v[0] for k, v in q.items()}


def _html(response: CalResponse) -> str:
    try:
        return response.body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CalParseError("CAL page is not UTF-8") from exc


def _clean(chunks: list[str]) -> str:
    return " ".join("".join(chunks).translate(_DIRECTION_MARKS).split())


class _TagPage(HTMLParser):
    """A bibliography selector page as its headings, labels, links and any other text."""

    _BLOCKS = frozenset({"h1", "h2", "summary", "div", "a"})
    _SILENT = frozenset({"script", "style", "title"})

    def __init__(self) -> None:
        super().__init__()
        # (kind, text, href): kind is heading, section, group, choice, child or text.
        self.items: list[tuple[str, str, str]] = []
        self._kind = "text"
        self._href = ""
        self._chunks: list[str] = []
        self._silent = ""

    def _flush(self, kind: str = "text", href: str = "") -> None:
        text = _clean(self._chunks)
        if text or self._href.rpartition("/")[2].startswith(_TAG_PATHS):
            self.items.append((self._kind, text, self._href))
        self._kind, self._href, self._chunks = kind, href, []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag in self._SILENT:
            self._silent = tag
        elif tag in ("h1", "h2"):
            self._flush("heading")
        elif tag == "summary":
            self._flush("section")
        elif tag == "a":
            self._flush("child" if "child" in classes else "choice", a.get("href") or "")
        elif tag == "div":
            self._flush("group" if "group-label" in classes else "text")
        elif tag in ("p", "br", "td", "tr", "li"):
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag == self._silent:
            self._silent = ""
        elif tag in self._BLOCKS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._silent:
            self._chunks.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def parse_tags(
    response: CalResponse, general_class: str | None, subclass: str | None
) -> list[dict[str, str]]:
    page = _TagPage()
    page.feed(_html(response))
    page.close()
    empty = f"NO CURRENT ENTRIES FOR: {subclass or general_class}"
    if any(text == empty for _, text, _ in page.items):
        if any(href.rpartition("/")[2].startswith(_TAG_PATHS) for _, _, href in page.items):
            raise CalParseError("CAL bibliography page has both choices and no entries")
        return []
    heading = (
        "CAL Subject Bibliography Selection"
        if general_class is None
        else "CAL BIBLIOGRAPHY SELECTIONS FOR "
        + general_class
        + (f": {subclass}" if subclass else "")
    )
    if ("heading", heading, "") not in page.items:
        raise CalParseError("Missing CAL bibliography heading")
    rows = []
    section = group = ""
    for kind, text, href in page.items:
        if kind == "section":
            section, group = text, ""
        elif kind == "group":
            group = text
        elif kind in ("choice", "child"):
            selected = _choice(href, general_class, subclass)
            if selected is None or not text:
                raise CalParseError("Unexpected bibliography navigation")
            row = {"label": text}
            if section:
                row["section"] = section
            if kind == "child" and group:
                row["group"] = group
            elif kind == "choice":
                # CAL indents the choices below this one; a labelled group ends here.
                group = text
            rows.append(row | selected)
        elif (kind, text) != ("heading", heading) and not text.startswith("©"):
            raise CalParseError("CAL bibliography page has text that is not a choice")
    if not rows:
        raise CalParseError("Missing CAL bibliography choices")
    return rows


def _choice(href: str, general_class: str | None, subclass: str | None) -> dict[str, str] | None:
    path, q = selectors(href)
    if subclass:
        if path == "getbibsigla.php" and set(q) == {"myauthor"}:
            return {"keyword": q["myauthor"]}
    elif path == "browsegclass.php" and set(q) == {"generalclass"} and not general_class:
        return {"general_class": q["generalclass"]}
    elif (
        path == "browsesigla.php"
        and set(q) == {"generalclass", "subclass"}
        and general_class in (None, q["generalclass"])
    ):
        return {"general_class": q["generalclass"], "subclass": q["subclass"]}
    return None


async def tags(
    client: CalHttpClient, general_class: str | None, subclass: str | None
) -> dict[str, object]:
    if (subclass is not None and general_class is None) or any(
        x is not None and (not x or x.strip() != x or not x.isprintable() or len(x) > 120)
        for x in (general_class, subclass)
    ):
        raise CalInputError("Use exact general_class and subclass from the preceding level")
    path = (
        "browsesigla.php" if subclass else "browsegclass.php" if general_class else "allsigs.html"
    )
    params = tuple(
        (k, v) for k, v in (("subclass", subclass), ("generalclass", general_class)) if v
    )
    result = await client.fetch(
        CalRequest(method="GET", path=path, params=params),
        parser=lambda r: parse_tags(r, general_class, subclass),
        cache_namespace="tags-v1",
    )
    return dict(choices=copy.deepcopy(result.value), provenance=provenance(result))


class _JlaCell:
    def __init__(self, row: int, column: int) -> None:
        self.position = (column, row)
        self.links: list[str] = []
        self.fields: dict[str, list[str]] = {}
        self.other: list[str] = []


class _JlaHeaders(HTMLParser):
    """CAL's table of headwords. Its rows, cells and links often lack their closing tag."""

    _FIELDS = {"heb": "headword", "gloss": "gloss"}

    def __init__(self) -> None:
        super().__init__()
        self.cells: list[_JlaCell] = []
        self.outside: list[str] = []
        self.after: list[str] = []
        self.next_links: list[str] = []
        self.tables = 0
        self._in_table = False
        self._row = -1
        self._column = -1
        self._cell: _JlaCell | None = None
        # The open spans and pos elements, each with the field it starts, if any.
        self._open: list[tuple[str, str]] = []
        self._link: str | None = None
        self.unclosed = False
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "table" and a.get("class") == "smalltype":
            self._in_table = True
            self.tables += 1
        elif tag in ("tr", "td") and self._in_table:
            self._end_cell()
            if tag == "tr":
                self._row, self._column = self._row + 1, -1
            else:
                self._column += 1
                self._cell = _JlaCell(self._row, self._column)
                self.cells.append(self._cell)
        elif tag == "a":
            self._end_link()
            self._link = a.get("href") or ""
            if self._cell is not None:
                self._cell.links.append(self._link)
        elif tag in ("pos", "span") and self._cell is not None:
            field = "part_of_speech" if tag == "pos" else self._FIELDS.get(a.get("class") or "", "")
            if field == "headword" and not self._cell.links:
                # "← form", before the link: CAL lists the entry here under this form.
                field = "listed_under"
            if field and not any(name for _, name in self._open):
                # A field that starts again, as after a line break, is a new word.
                self._cell.fields.setdefault(field, []).append(" ")
            self._open.append((tag, field))
        elif tag in ("br", "p", "div", "hr", "li"):
            self.handle_data(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self._in_table:
            self._end_cell()
            self._in_table = False
        elif tag == "a":
            self._end_link()
        elif any(opened == tag for opened, _ in self._open):
            while self._open.pop()[0] != tag:
                pass

    def handle_data(self, data: str) -> None:
        if self._link is not None:
            self._link_text.append(data)
        if self._cell is not None:
            # Markup inside a field, even a Hebrew word in a gloss, belongs to that field.
            field = next((name for _, name in self._open if name), "")
            (self._cell.fields.setdefault(field, []) if field else self._cell.other).append(data)
        elif self._in_table:
            self.outside.append(data)
        elif self.tables and self._link is None:
            self.after.append(data)

    def _end_cell(self) -> None:
        # A field left open would have taken in the fields after it.
        self.unclosed |= any(name for _, name in self._open)
        # CAL leaves the link of a verb open at the end of its cell.
        self._end_link()
        self._cell, self._open = None, []

    def _end_link(self) -> None:
        # Below the table CAL links only to the next page.
        if self._link is not None and self.tables and not self._in_table:
            self.next_links.append(self._link)
        self._link, self._link_text = None, []

    def close(self) -> None:
        super().close()
        self._end_link()


def _echoes(text: str, expected: str) -> bool:
    """Whether CAL's text repeats ours, with "&" unescaped or T written as +."""

    spelling = text.replace("T", "+")
    return spelling in {e.replace("T", "+") for e in (expected, html.unescape(expected))}


def parse_jla_browse(response: CalResponse, prefix: str | None = None) -> dict[str, object]:
    page = _JlaHeaders()
    page.feed(_html(response))
    page.close()
    if page.tables != 1 or page.unclosed:
        raise CalParseError("Missing or malformed JLA browse table")
    if len(page.next_links) > 1:
        raise CalParseError("JLA browse page has several NEXT PAGE links")
    if not _clean(page.after).startswith("©"):
        raise CalParseError("JLA browse page has unexpected text below its table")
    outside = _clean(page.outside)
    empty = (
        outside.startswith(_JLA_NO_HEADWORDS)
        if prefix is None
        else _echoes(outside, f"{_JLA_NO_HEADWORDS} {prefix}")
    )
    if empty and not page.cells and not page.next_links:
        return dict(status="not_found", entries=[], next_continuation=None)
    if outside or not page.cells:
        raise CalParseError("Missing JLA browse rows")
    entries = []
    # CAL fills its columns from top to bottom, so this is its alphabetical order.
    for cell in sorted(page.cells, key=lambda item: item.position):
        fields = {name: _clean(chunks) for name, chunks in cell.fields.items()}
        listed_under = fields.get("listed_under")
        if len(cell.links) != 1 or _clean(cell.other) != ("←" if listed_under else ""):
            raise CalParseError("JLA browse cell is not one entry")
        path, q = selectors(cell.links[0])
        if path != "JLAentry.php" or set(q) != {"lemma", "cits"}:
            raise CalParseError("Unexpected JLA entry link")
        if not fields.get("headword"):
            raise CalParseError("JLA browse entry has no headword")
        entries.append(
            {
                "lemma_key": q["lemma"],
                "headword": fields["headword"],
                "part_of_speech": fields.get("part_of_speech") or None,
                "gloss": fields.get("gloss") or None,
            }
            | ({"listed_under": listed_under} if listed_under else {})
        )
    continuation = (
        _continuation_from_link(response.url, page.next_links[0], path=_JLA_BROWSE_PATH)
        if page.next_links
        else None
    )
    return dict(status="found", entries=entries, next_continuation=continuation)


def parse_jla_entry(response: CalResponse, key: str, citations: bool) -> dict[str, object]:
    _html(response)
    lines = _parse_lines(response)
    if any(line.text == f"NO MEANINGS RECORDED FOR {key}" for line in lines):
        return dict(status="not_found", lemma_key=key, citations=citations, lines=[])
    if not any(
        selectors(a.href) == ("JLAentry.php", {"lemma": key, "cits": "no" if citations else "all"})
        for line in lines
        for a in line.links
        if "JLAentry.php?" in a.href
    ):
        raise CalParseError("Missing matching JLA entry")
    texts = [line.text for line in lines]
    start = next((i + 1 for i, t in enumerate(texts) if t == "return to search page"), 0)
    end = next((i for i, t in enumerate(texts) if t.startswith(_FOOTER)), 0)
    entry = [text for text in texts[start:end] if text]
    if not start or not entry or any("\ue000" in text for text in entry):
        raise CalParseError("Incomplete JLA entry")
    return dict(status="found", lemma_key=key, citations=citations, lines=entry)


async def jla(
    client: CalHttpClient,
    prefix: str | None,
    key: str | None,
    citations: bool,
    continuation: str | None = None,
) -> dict[str, object]:
    params: tuple[tuple[str, str], ...]
    letters: str | None = None
    if sum(value is not None for value in (prefix, key, continuation)) != 1 or (
        citations and key is None
    ):
        raise CalInputError(
            "Give one of prefix, continuation or lemma_key. Use citations only with a lemma_key."
        )
    if key is not None:
        validate_entry_key(key)
        request = CalRequest(
            method="GET",
            path="JLAentry.php",
            params=(("lemma", key), ("cits", "all" if citations else "no")),
        )
    else:
        if continuation is not None:
            params = (("direction", "1"), ("sortkey", _validate_continuation(continuation)))
        else:
            assert prefix is not None
            _, letters = _prepare_prefix(prefix, None)
            if not re.fullmatch(r"[^_]{2,3}", letters):
                raise CalInputError("prefix must have two or three consonants")
            params = (("first3", letters),)
        request = CalRequest(method="GET", path=_JLA_BROWSE_PATH, params=params)
    result = await client.fetch(
        request,
        parser=lambda r: (
            parse_jla_browse(r, letters) if key is None else parse_jla_entry(r, key, citations)
        ),
        cache_namespace="jla-v1",
    )
    return dict(
        dictionary="Dictionary of the Jewish Literary Aramaic Tradition",
        provenance=provenance(result),
        **copy.deepcopy(result.value),
    )
