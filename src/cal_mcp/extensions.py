"""One-request CAL line, bibliography and JLA operations."""

import copy
import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlsplit

from cal_mcp.api_json import json_object, mentions
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import CalFetchResult, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError, CalParseError, CalRejectedInputError
from cal_mcp.lemma_key import validate_lemma_key
from cal_mcp.lexicon import _parse_lines
from cal_mcp.token_analysis import _validate_coordinate


def provenance(result: CalFetchResult[Any]) -> dict[str, str]:
    return dict(
        source="CAL", source_url=result.source_url, retrieved_at=result.retrieved_at.isoformat()
    )


def parse_line(response: CalResponse, coord: str, key: str) -> dict[str, Any] | None:
    obj = json_object(response.body)
    if mentions(obj, key):
        raise CalParseError("CAL line contains a credential")
    if response.status_code in (400, 404) and isinstance(obj.get("error"), str):
        if response.status_code == 400:
            raise CalRejectedInputError("CAL rejected a bad or ambiguous line coordinate")
        return None
    words = obj.get("words")
    if (
        response.status_code != 200
        or obj.get("coord") != coord
        or not isinstance(words, list)
        or type(obj.get("word_count")) is not int
        or len(words) != obj["word_count"]
    ):
        raise CalParseError("Unexpected CAL line response")
    for i, w in enumerate(words):
        if (
            not isinstance(w, dict)
            or w.get("coord", coord) != coord
            or type(w.get("word_num", i)) is not int
            or w.get("word_num", i) != i
        ):
            raise CalParseError("Inconsistent CAL word position")
        # A word may be a prose_comment, without variants: its content is CAL's to shape.
        if not isinstance(w.get("error"), str) and not {"coord", "word_num"} < w.keys():
            raise CalParseError("Missing CAL word analysis")
    try:
        # A lone surrogate parses but cannot be sent on as UTF-8.
        json.dumps(obj, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CalParseError("CAL line has text that is not Unicode") from exc
    return obj


async def line_api(
    client: CalHttpClient, setting: ApiKeySetting, coordinate: str
) -> dict[str, object]:
    coord = _validate_coordinate(coordinate)
    if setting.status == ApiKeyStatus.INVALID:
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
    quota = (
        None
        if result.cache_hit or (result.units_remaining is None and result.units_limit is None)
        else dict(units_remaining=result.units_remaining, units_limit=result.units_limit)
    )
    return dict(
        status="found" if result.value is not None else "not_found",
        coordinate=coord,
        analysis=copy.deepcopy(result.value),
        quota=quota,
        provenance=provenance(result)
        | dict(api_url=result.source_url, retrieved_via="cal_json_api"),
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


def parse_tags(
    response: CalResponse, general_class: str | None, subclass: str | None
) -> list[dict[str, str]]:
    lines = _parse_lines(response)
    if any(
        line.text == f"NO CURRENT ENTRIES FOR: {subclass or general_class}" for line in lines
    ) and not any(line.links for line in lines):
        return []
    heading = (
        "CAL Subject Bibliography Selection"
        if general_class is None
        else "CAL BIBLIOGRAPHY SELECTIONS FOR "
        + general_class
        + (f": {subclass}" if subclass else "")
    )
    if not any(line.text == heading for line in lines):
        raise CalParseError("Missing CAL bibliography heading")
    rows = []
    section = ""
    for line in lines:
        if line.text in ("Texts by Dialect", "General Topics", "Babylonian", "Palestinian"):
            section = line.text
        for link in line.links:
            path, q = selectors(link.href)
            row = {"label": link.text}
            if section:
                row["section"] = section
            if subclass and path == "getbibsigla.php" and set(q) == {"myauthor"}:
                row["keyword"] = q["myauthor"]
            elif not general_class and path == "browsegclass.php" and set(q) == {"generalclass"}:
                row["general_class"] = q["generalclass"]
            elif (
                not subclass
                and path == "browsesigla.php"
                and set(q) == {"generalclass", "subclass"}
                and (not general_class or q["generalclass"] == general_class)
            ):
                row.update(general_class=q["generalclass"], subclass=q["subclass"])
            else:
                raise CalParseError("Unexpected bibliography navigation")
            rows.append(row)
    if not rows:
        raise CalParseError("Missing CAL bibliography choices")
    return rows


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
    return dict(choices=result.value, provenance=provenance(result))


class JlaHeaders(HTMLParser):
    """CAL's browse anchors sometimes omit their closing tag. Bound rows at tr."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[dict[str, str]] = []
        self.active = False
        self.field = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "tr":
            self.active = False
        href = a.get("href") or ""
        if tag == "a" and "JLAentry.php" in href:
            path, q = selectors(href)
            if path != "JLAentry.php" or set(q) != {"lemma", "cits"} or q["cits"] != "all":
                raise CalParseError("Unexpected JLA entry link")
            try:
                validate_lemma_key(q["lemma"], allow_cal_capitals=True)
            except CalInputError as exc:
                raise CalParseError("Invalid JLA browse key") from exc
            self.entries.append({"lemma_key": q["lemma"]})
            self.active = True
        if self.active:
            if tag == "br":
                self.handle_data(" ")
            elif tag == "pos":
                self.open_field("part_of_speech")
            elif tag == "span" and a.get("class") in ("heb", "gloss"):
                self.open_field("headword" if a["class"] == "heb" else "gloss")

    def open_field(self, field: str) -> None:
        self.field = field
        self.entries[-1].setdefault(field, "")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("pos", "span", "tr"):
            self.field = ""

    def handle_data(self, data: str) -> None:
        if self.active and self.field:
            self.entries[-1][self.field] += data


def parse_jla(
    response: CalResponse, key: str | None, citations: bool, prefix: str | None = None
) -> dict[str, object]:
    if key is None:
        parser = JlaHeaders()
        try:
            parser.feed(response.body.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise CalParseError("Invalid JLA browse encoding") from exc
        parser.close()
        entries = [{k: " ".join(v.split()) for k, v in row.items()} for row in parser.entries]
        if any(
            line.text == f"There are no headwords beginning with: {prefix}"
            for line in _parse_lines(response)
        ):
            if entries:
                raise CalParseError("JLA browse rows contradict CAL's no-headwords message")
            return dict(status="not_found", entries=[])
        # A gloss may be blank, as on CAL's concordance pages (R-101).
        if not entries or any(
            not r.get("headword") or not r.get("part_of_speech") or "gloss" not in r
            for r in entries
        ):
            raise CalParseError("Missing JLA browse rows")
        return dict(status="found", entries=entries)
    lines = _parse_lines(response)
    if any(line.text == f"NO MEANINGS RECORDED FOR {key}" for line in lines):
        return dict(status="not_found", lines=[])
    if not any(
        selectors(a.href) == ("JLAentry.php", {"lemma": key, "cits": "no" if citations else "all"})
        for line in lines
        for a in line.links
        if "JLAentry.php?" in a.href
    ):
        raise CalParseError("Missing matching JLA entry")
    texts = [line.text for line in lines]
    start = next((i + 1 for i, t in enumerate(texts) if t == "return to search page"), 0)
    end = next(
        (i for i, t in enumerate(texts) if t.startswith("© The Comprehensive Aramaic Lexicon")), 0
    )
    if not start or end <= start + 1:
        raise CalParseError("Incomplete JLA entry")
    return dict(status="found", lemma_key=key, citations=citations, lines=texts[start:end])


async def jla(
    client: CalHttpClient, prefix: str | None, key: str | None, citations: bool
) -> dict[str, object]:
    req: CalRequest
    if key is not None and prefix is None:
        validate_lemma_key(key, allow_cal_capitals=True)
        req = CalRequest(
            method="GET",
            path="JLAentry.php",
            params=(("lemma", key), ("cits", "all" if citations else "no")),
        )
    elif key is None and prefix and re.fullmatch(r"[a-zA-Z()+$&]{2,3}", prefix) and not citations:
        req = CalRequest(method="GET", path="browseJLAKEYheaders.php", params=(("first3", prefix),))
    else:
        raise CalInputError(
            "Supply a two- or three-letter CAL prefix or a lemma_key including part of speech."
            " Use citations only with a lemma_key."
        )
    result = await client.fetch(
        req, parser=lambda r: parse_jla(r, key, citations, prefix), cache_namespace="jla-v1"
    )
    return dict(
        dictionary="Dictionary of the Jewish Literary Aramaic Tradition",
        provenance=provenance(result),
        **result.value,
    )
