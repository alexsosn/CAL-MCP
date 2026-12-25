from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from html.parser import HTMLParser
from itertools import product
from urllib.parse import parse_qs, urljoin, urlsplit

from cal_mcp.client import CalFetchResult, CalHttpClient, CalRequest, CalResponse, CalUpstreamError
from cal_mcp.errors import CalInputError, CalParseError, CalRejectedInputError
from cal_mcp.lemma_key import validate_entry_key
from cal_mcp.normalization import (
    CalCodeConversion,
    ConversionExpansionError,
    InputRepresentation,
    NormalizationError,
    NormalizationStrategy,
    NormalizedQuery,
    UnsupportedQueryError,
    convert_to_cal_code,
    normalize_query,
)


class LexiconParseError(CalParseError):
    """Raised when CAL lexicon markup no longer contains required semantics."""


class LexiconLookupStatus(StrEnum):
    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    TRUNCATED = "truncated"


@dataclass(frozen=True, slots=True)
class Citation:
    reference: str | None
    url: str | None
    text: str
    full_coordinate: str | None = None


@dataclass(frozen=True, slots=True)
class Sense:
    label_path: tuple[int, ...]
    definition: str
    dialects: tuple[str, ...] = ()
    citations: tuple[Citation, ...] = ()
    heading: str | None = None


@dataclass(frozen=True, slots=True)
class Derivative:
    headword: str
    lemma_key: str | None
    part_of_speech: str | None
    gloss: str | None
    depth: int = 0


@dataclass(frozen=True, slots=True)
class LemmaRef:
    lemma_key: str
    headwords: tuple[str, ...]
    pronunciation: str | None
    part_of_speech: str | None
    gloss: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LexiconEntry:
    lemma: LemmaRef
    senses: tuple[Sense, ...]
    root: str | None = None
    grammar: tuple[str, ...] = ()
    form_usage: tuple[str, ...] = ()
    derivatives: tuple[Derivative, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Provenance:
    source: str
    source_url: str
    retrieved_at: datetime
    upstream_id: str | None
    original_query: str
    normalized_query: str
    representation: str
    normalization_strategy: str
    cal_code_word_candidates: tuple[tuple[str, ...], ...] = ()
    cal_code_query_candidates: tuple[str, ...] = ()
    browse_prefixes: tuple[str, ...] = ()
    selected_cal_code_candidates: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BrowsePage:
    entries: tuple[LemmaRef, ...]
    next_continuation: str | None = None


@dataclass(frozen=True, slots=True)
class LexiconLookupResult:
    status: LexiconLookupStatus
    matches: tuple[LemmaRef, ...] = ()
    entry: LexiconEntry | None = None
    provenance: Provenance | None = None
    browse_truncated: bool = False
    browse_continuations: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "browse_truncated": self.browse_truncated,
            "matches_complete": not self.browse_truncated,
            "browse_continuations": [
                {"prefix": prefix, "continuation": continuation}
                for prefix, continuation in self.browse_continuations
            ],
            "matches": [
                {**_lemma_to_dict(item), **_kwic_hints(item.lemma_key)} for item in self.matches
            ],
            "entry": _entry_to_dict(self.entry) if self.entry is not None else None,
            "provenance": (
                _provenance_to_dict(self.provenance) if self.provenance is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class _Link:
    href: str
    text: str
    # Text of CAL's <pos> element inside the link, if any, and how many there were.
    marked_pos: str | None = None
    marked_pos_count: int = 0
    marked_pos_closed: bool = True
    # Rendered link text before and after the <pos> element, when there is exactly one.
    before_marked_pos: str | None = None
    after_marked_pos: str | None = None


@dataclass(frozen=True, slots=True)
class _Line:
    text: str
    links: tuple[_Link, ...]
    list_depth: int
    # True for the line rendered from CAL's current ``div.lemma-header`` block (R-064).
    lemma_header: bool = False
    # The ordered (class, text) field spans of a current ``div.stem-header`` line (R-068).
    stem_fields: tuple[tuple[str, str], ...] | None = None


@dataclass(slots=True)
class _OpenLink:
    tag: str
    href: str
    depth: int = 1
    parts: list[str] = field(default_factory=list)
    pos_parts: list[str] = field(default_factory=list)
    before_pos_parts: list[str] = field(default_factory=list)
    after_pos_parts: list[str] = field(default_factory=list)
    pos_count: int = 0
    in_pos: bool = False


_IGNORED_CONTENT_TAGS = frozenset({"script", "style"})
_HTML_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_CITATION_BOUNDARY = "\ue000"
_DISPLAY_NONE_RE = re.compile(r"(?:^|;)\s*display\s*:\s*none\s*(?:;|$)", re.IGNORECASE)


_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "div",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "li",
        "p",
        "section",
        "td",
        "th",
        "tr",
    }
)


class _SemanticHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[_Line] = []
        self._parts: list[str] = []
        self._links: list[_Link] = []
        self._open_link: _OpenLink | None = None
        self._list_depth = -1
        self._line_depth = 0
        self._ignored_depth = 0
        self._semantic_skip_tags: list[str] = []
        # Depth of nested <div>s inside CAL's current div.lemma-header block (0 = outside).
        self._lemma_header_depth = 0
        # A current div.stem-header: its depth, collected field spans, and the open field.
        self._stem_header_depth = 0
        self._stem_fields: list[tuple[str, str]] = []
        self._stem_field: str | None = None
        self._stem_field_depth = 0
        self._stem_field_tags: list[str] = []
        self._stem_field_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORED_CONTENT_TAGS:
            self._ignored_depth += 1
            return
        if self._ignored_depth:
            return
        if self._semantic_skip_tags:
            if tag not in _HTML_VOID_TAGS:
                self._semantic_skip_tags.append(tag)
            return

        attributes = {key: value or "" for key, value in attrs}
        classes = frozenset(attributes.get("class", "").split())
        if tag == "span" and "cit-sep" in classes:
            self._parts.append(f" {_CITATION_BOUNDARY} ")
            self._semantic_skip_tags.append(tag)
            return
        if (
            tag == "span"
            and "cit-script" in classes
            and _DISPLAY_NONE_RE.search(attributes.get("style", "")) is not None
        ):
            self._semantic_skip_tags.append(tag)
            return

        if self._open_link is not None and tag == self._open_link.tag:
            self._open_link.depth += 1
        if tag == "pos" and self._open_link is not None:
            self._open_link.pos_count += 1
            self._open_link.in_pos = True
        if tag in {"ul", "ol"}:
            self._flush()
            self._list_depth += 1
            return
        if tag in _BLOCK_TAGS:
            self._flush()
            self._line_depth = max(self._list_depth, 0)
        if tag == "span" and "stem-tag" in classes:
            # CAL's stem summary renders its stem tags without separators (R-068).
            self._parts.append(" ")
        if tag == "div":
            if self._lemma_header_depth:
                self._lemma_header_depth += 1
            elif "lemma-header" in classes:
                self._lemma_header_depth = 1
        if self._stem_header_depth and tag not in _HTML_VOID_TAGS:
            if self._stem_field is not None:
                self._stem_field_tags.append(tag)
                self._stem_field_depth += 1
            elif tag == "span" and len(classes) == 1:
                self._stem_field = next(iter(classes))
                self._stem_field_depth = 1
                self._stem_field_tags = [tag]
                self._stem_field_parts = []
            else:
                # Anything but a single-class field span directly in the header is unexpected.
                self._stem_fields.append(("", tag))
                if tag == "div":
                    self._stem_header_depth += 1
        elif tag == "div" and "stem-header" in classes:
            self._stem_header_depth = 1
            self._stem_fields = []
        if tag == "br":
            self._flush()
        if tag == "a" and self._open_link is None:
            href = attributes.get("href", "")
            self._open_link = _OpenLink(tag="a", href=href)
        elif tag == "span" and "cit-ref-plain" in classes and self._open_link is None:
            self._open_link = _OpenLink(tag="span", href="")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._semantic_skip_tags and tag in _HTML_VOID_TAGS:
            self.handle_starttag(tag, attrs)
            return
        super().handle_startendtag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_depth:
            if tag in _IGNORED_CONTENT_TAGS:
                self._ignored_depth -= 1
            return
        if self._semantic_skip_tags:
            if tag != self._semantic_skip_tags[-1]:
                raise LexiconParseError("CAL lexicon has malformed excluded citation content")
            self._semantic_skip_tags.pop()
            return
        if tag == "pos" and self._open_link is not None:
            self._open_link.in_pos = False
        if tag in {"td", "th"} and self._open_link is not None and self._open_link.tag == "a":
            self._finish_open_link()
        elif self._open_link is not None and tag == self._open_link.tag:
            self._open_link.depth -= 1
            if self._open_link.depth == 0:
                self._finish_open_link()
        if self._stem_header_depth and tag not in _HTML_VOID_TAGS and self._stem_field is not None:
            if not self._stem_field_tags or self._stem_field_tags[-1] != tag:
                raise LexiconParseError("CAL lexicon stem header has mismatched nested tags")
            self._stem_field_tags.pop()
            self._stem_field_depth -= 1
            if self._stem_field_depth == 0:
                text = _clean_text("".join(self._stem_field_parts))
                self._stem_fields.append((self._stem_field, text))
                self._stem_field = None
            return
        if tag in _BLOCK_TAGS or tag == "br":
            self._flush()
        if tag == "div" and self._stem_header_depth:
            self._stem_header_depth -= 1
        if tag == "div" and self._lemma_header_depth:
            self._lemma_header_depth -= 1
        if tag in {"ul", "ol"}:
            self._flush()
            self._list_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored_depth or self._semantic_skip_tags:
            return
        self._parts.append(data)
        if self._stem_header_depth:
            if self._stem_field is not None:
                self._stem_field_parts.append(data)
            elif data.strip():
                self._stem_fields.append(("", "text"))
        if self._open_link is not None:
            self._open_link.parts.append(data)
            if self._open_link.in_pos:
                self._open_link.pos_parts.append(data)
            elif self._open_link.pos_count:
                self._open_link.after_pos_parts.append(data)
            else:
                self._open_link.before_pos_parts.append(data)

    def close(self) -> None:
        super().close()
        if self._ignored_depth:
            raise LexiconParseError("CAL lexicon has an unclosed ignored content subtree")
        if self._semantic_skip_tags:
            raise LexiconParseError("CAL lexicon has an unclosed excluded citation subtree")
        if (
            self._stem_header_depth
            or self._stem_field is not None
            or self._stem_field_depth
            or self._stem_field_tags
        ):
            raise LexiconParseError("CAL lexicon has an unclosed stem-header subtree")
        self._flush()

    def _finish_open_link(self) -> None:
        if self._open_link is None:
            return
        text = _clean_text("".join(self._open_link.parts))
        raw_pos = "".join(self._open_link.pos_parts)
        # Only a literally empty element means "no POS"; whitespace-only stays non-empty so it
        # fails closed rather than becoming null.
        marked_pos = (_clean_text(raw_pos) or raw_pos) if self._open_link.pos_count else None
        single = self._open_link.pos_count == 1
        self._links.append(
            _Link(
                href=self._open_link.href,
                text=text,
                marked_pos=marked_pos,
                marked_pos_count=self._open_link.pos_count,
                marked_pos_closed=not self._open_link.in_pos,
                before_marked_pos=(
                    _clean_text("".join(self._open_link.before_pos_parts)) if single else None
                ),
                after_marked_pos=(
                    _clean_text("".join(self._open_link.after_pos_parts)) if single else None
                ),
            )
        )
        self._open_link = None

    def _flush(self) -> None:
        text = _clean_text("".join(self._parts))
        if text:
            self.lines.append(
                _Line(
                    text=text,
                    links=tuple(self._links),
                    list_depth=self._line_depth,
                    lemma_header=self._lemma_header_depth > 0,
                    stem_fields=tuple(self._stem_fields) if self._stem_header_depth else None,
                )
            )
        self._parts.clear()
        self._links.clear()
        self._line_depth = max(self._list_depth, 0)


_TOKEN_RE = re.compile(r"\S+")
_HOMOGRAPH_MARKER_RE = re.compile(r"#\d+")
_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LEMMA_HEADER_BLOCK_RE = re.compile(
    r"<div\b[^>]*\bclass\s*=\s*[\"'][^\"']*(?<![\w-])lemma-header(?![\w-])", re.IGNORECASE
)
_HOMOGRAPH_MARKER_TOKEN_RE = re.compile(r"(?:^|\s)#\s*\d+(?:\s|$)")
_POS_SECONDARY_GENDER_RE = re.compile(r"/?\([a-z]+\.\)$")
_NUMBER_RE = re.compile(r"^(\d+)$")
_SUBNUMBER_RE = re.compile(r"^\((\d+)\)$")
_STEM_HEADING_RE = re.compile(r"^(?P<heading>.+?)\s+\d+\s+senses?▶$")
_CITATION_MARKER_RE = re.compile(r"^▶\s*(?P<count>\d+)\s+citations?$", re.IGNORECASE)
# Legacy separators have whitespace on both sides; preserve internal punctuation
# such as "mˀlhˀ; snynˀ lkw". Current structural boundaries take precedence below.
_CITATION_SEPARATOR_RE = re.compile(r"\s+;\s+")
_SECTION_FORM = "§Form & Usage▶"
_SECTION_DERIVATIVES = "☛Derivatives▶"
_SECTION_NOTES = "✎Notes & Bibliography▶"
_SECTION_CONCORDANCE = "🔍Concordance▶"
_FULL_BIBLIOGRAPHY = "📖 Full Bibliography"
_NOT_FOUND_PHRASES = (
    "no matching lexical entries were found",
    "no matching entries were found",
    "no matches were found",
)
_NO_HEADWORDS_MARKER = re.compile(
    r"there are no headwords beginning with: (?P<prefix>\S+)", re.IGNORECASE
)


def _browse_has_explicit_no_match(lines: list[_Line], *, source_url: str) -> bool:
    marker_prefixes = [
        match.group("prefix")
        for line in lines
        if (match := _NO_HEADWORDS_MARKER.fullmatch(line.text)) is not None
    ]
    if marker_prefixes:
        expected = parse_qs(urlsplit(source_url).query, keep_blank_values=True).get("first3")
        if (
            len(marker_prefixes) != 1
            or expected is None
            or len(expected) != 1
            or marker_prefixes[0] not in _no_headwords_echoes(expected[0])
        ):
            raise LexiconParseError(
                "CAL lexicon no-headwords marker does not match the requested prefix"
            )
        if any(_is_lemma_entry_href(link.href) for line in lines for link in line.links):
            raise LexiconParseError(
                "CAL lexicon no-headwords marker contradicts returned lemma entries"
            )
        return True
    page_text = " ".join(line.text.lower() for line in lines)
    return any(phrase in page_text for phrase in _NOT_FOUND_PHRASES)


def _no_headwords_echoes(first3: str) -> frozenset[str]:
    """Return the prefixes CAL may echo for one submitted ``first3`` value (R-071).

    CAL echoes the submitted prefix, but a Hebrew or Syriac prefix comes back in CAL code
    (``"קקק"`` and ``"ܩܩܩ"`` both echo ``qqq``), so its single deterministic CAL-code
    conversion is accepted too. An ambiguous conversion (bare ``ש``) adds nothing.
    """

    if len(first3) < 2 or not (first3.startswith('"') and first3.endswith('"')):
        return frozenset()
    prefix = first3[1:-1]
    echoes = {prefix}
    try:
        conversion = convert_to_cal_code(prefix)
    except NormalizationError:
        return frozenset(echoes)
    if len(conversion.words) == 1 and len(conversion.words[0].candidates) == 1:
        echoes.add(conversion.words[0].candidates[0])
    return frozenset(echoes)


_DIALECT_EXACT = frozenset(
    {
        "BA",
        "BA-Da",
        "BA-Ez",
        "CPA",
        "Com",
        "Com.",
        "Common Aramaic",
        "Gal",
        "Hat",
        "Hatran",
        "JBA",
        "JBAg",
        "JLAtg",
        "JPA",
        "Jud",
        "LJLA",
        "Man",
        "Mandaic",
        "Nab",
        "Nabatean",
        "OA",
        "OfA",
        "OfAGen",
        "PTA",
        "Palm",
        "Palmyrene",
        "Qum",
        "Qumran",
        "Sam",
        "Samaritan",
        "Syr",
        "Syriac",
        "Targum",
    }
)
_DIALECT_PREFIXES = ("BA-", "JBA", "JPA", "OA-", "OfA-", "Qum", "Syr")
_NOUN_POS_QUALIFIERS = frozenset({"c.", "coll.", "du.", "f.", "m.", "pl.", "sg.", "t."})
_STEM_TOKENS = frozenset({"G", "D", "C", "N", "Gt", "Dt", "Ct", "Et", "It", "Š", "Št"})
_MAX_BROWSE_PREFIX_CODEPOINTS = 32
_MAX_AMBIGUOUS_BROWSE_PREFIXES = 8
_MAX_AMBIGUOUS_QUERY_CANDIDATES = 64
_DEDICATED_CAL_CODE_SEARCH_REPRESENTATIONS = frozenset(
    {
        InputRepresentation.IMPERIAL_ARAMAIC,
        InputRepresentation.PALMYRENE,
        InputRepresentation.NABATAEAN,
        InputRepresentation.HATRAN,
        InputRepresentation.SAMARITAN,
        InputRepresentation.MANDAIC,
    }
)


@dataclass(slots=True)
class _SenseBuilder:
    label_path: tuple[int, ...]
    heading: str | None = None
    definition: str = ""
    dialects: tuple[str, ...] = ()
    citations: list[Citation] = field(default_factory=list)
    expected_citations: int | None = None
    citation_mode: bool = False

    def freeze(self) -> Sense:
        if not self.definition:
            raise LexiconParseError("CAL lexicon sense is missing its definition")
        if self.expected_citations is not None and len(self.citations) != self.expected_citations:
            raise LexiconParseError(
                "CAL lexicon citation count does not match the rendered citation marker"
            )
        return Sense(
            label_path=self.label_path,
            definition=self.definition,
            dialects=self.dialects,
            citations=tuple(self.citations),
            heading=self.heading,
        )


def parse_browse_page(response: CalResponse) -> BrowsePage:
    lines = _parse_lines(response)
    explicit_no_match = _browse_has_explicit_no_match(lines, source_url=response.url)
    entries: list[LemmaRef] = []

    for index, line in enumerate(lines):
        for link in line.links:
            if not _is_lemma_entry_href(link.href):
                continue
            lemma_key = _lemma_key_from_href(link.href)
            if lemma_key is None:
                raise LexiconParseError(
                    "CAL lexicon browse candidate is missing a usable lemma key"
                )
            parsed = _parse_row_lemma_header(link, lemma_key=lemma_key)
            if parsed is None:
                raise LexiconParseError(
                    "CAL lexicon browse candidate is missing a recognizable lemma header"
                )

            aliases: tuple[str, ...] = ()
            before_link = line.text.split(link.text, 1)[0]
            if "→" in before_link:
                alias_text = before_link.split("→", 1)[0].strip()
                aliases = tuple(part.strip() for part in alias_text.split(",") if part.strip())

            gloss = parsed.gloss
            for next_line in lines[index + 1 :]:
                if any(_lemma_key_from_href(item.href) is not None for item in next_line.links):
                    break
                if next_line.text:
                    gloss = next_line.text
                    break

            entries.append(
                LemmaRef(
                    lemma_key=parsed.lemma_key,
                    headwords=parsed.headwords,
                    pronunciation=parsed.pronunciation,
                    part_of_speech=parsed.part_of_speech,
                    gloss=gloss,
                    aliases=aliases,
                )
            )

    # Reuse the already-audited public browser cursor validator verbatim.
    # The import is local to avoid the startup cycle: the public browse module
    # imports the shared lemma parser from this module.
    next_links = [
        link
        for line in lines
        for link in line.links
        if " ".join(link.text.split()).casefold() == "next page"
    ]
    if len(next_links) > 1:
        raise LexiconParseError("CAL lexicon browse page exposes multiple NEXT PAGE links")
    next_continuation: str | None = None
    if next_links:
        from cal_mcp.lexicon_browse import _continuation_from_link

        next_continuation = _continuation_from_link(response.url, next_links[0].href)
        if explicit_no_match:
            raise LexiconParseError("CAL lexicon no-match page unexpectedly exposes NEXT PAGE")

    if entries:
        return BrowsePage(entries=tuple(entries), next_continuation=next_continuation)

    if explicit_no_match:
        return BrowsePage(entries=())
    raise LexiconParseError(
        "CAL lexicon browse page contains neither entries nor explicit no-match"
    )


def parse_lexicon_entry(response: CalResponse, *, lemma_key: str) -> LexiconEntry:
    lines = _parse_lines(response)
    header_index = -1
    lemma: LemmaRef | None = None
    marked_headers = [index for index, line in enumerate(lines) if line.lemma_header]
    header_blocks = len(
        _LEMMA_HEADER_BLOCK_RE.findall(response.body.decode("utf-8", errors="replace"))
    )
    if header_blocks or marked_headers:
        # CAL's current page marks its header structurally; never substitute a later line (R-064).
        if header_blocks != 1:
            raise LexiconParseError(
                "CAL lexicon entry does not have exactly one lemma-header block"
            )
        if len(marked_headers) != 1:
            raise LexiconParseError(
                "CAL lexicon entry lemma-header block does not render exactly one header line"
            )
        header_index = marked_headers[0]
        lemma = _structural_lemma_header(response, lemma_key=lemma_key)
    else:
        # Older layout without the block: the header must be the first rendered line. Never scan
        # on to later prose that merely looks like a header (#224).
        # The document <title> may render as a leading line (for example "CAL: b"); skip only that.
        title_match = _TITLE_RE.search(response.body.decode("utf-8", errors="replace"))
        title = _clean_text(html.unescape(title_match.group(1))) if title_match else None
        header_index = 1 if lines and title and lines[0].text == title else 0
        lemma = (
            _parse_lemma_header(lines[header_index].text, lemma_key=lemma_key, require_gloss=True)
            if header_index < len(lines)
            else None
        )
    if lemma is None:
        raise LexiconParseError("CAL lexicon entry is missing a recognizable lemma header")

    senses: list[Sense] = []
    current: _SenseBuilder | None = None
    previous_path: tuple[int, ...] | None = None
    root: str | None = None
    grammar: list[str] = []
    form_usage: list[str] = []
    derivatives: list[Derivative] = []
    notes: list[str] = []
    mode = "senses"
    # The current-layout stem whose senses are being read (R-068): heading, declared and seen
    # top-level sense counts.
    stem_heading: str | None = None
    stem_declared: int | None = None
    stem_seen = 0

    def finish_current() -> None:
        nonlocal current, previous_path, stem_seen
        if current is not None:
            frozen = current.freeze()
            senses.append(frozen)
            previous_path = frozen.label_path
            current = None
            if stem_declared is not None and len(frozen.label_path) <= 1:
                stem_seen += 1

    def close_stem() -> None:
        if stem_declared is not None and stem_seen != stem_declared:
            raise LexiconParseError(
                "CAL lexicon stem sense count does not match the rendered stem header"
            )

    for line in lines[header_index + 1 :]:
        text = line.text

        if text == _SECTION_FORM:
            finish_current()
            mode = "form"
            continue
        if text == _SECTION_DERIVATIVES:
            finish_current()
            mode = "derivatives"
            continue
        if text == _SECTION_NOTES:
            finish_current()
            mode = "notes"
            continue
        if text == _SECTION_CONCORDANCE:
            finish_current()
            mode = "ignore"
            continue
        if text.startswith(_FULL_BIBLIOGRAPHY):
            finish_current()
            mode = "ignore"
            continue

        if mode == "form":
            form_usage.append(text)
            continue
        if mode == "derivatives":
            derivative = _parse_derivative(line)
            if derivative is not None:
                derivatives.append(derivative)
            continue
        if mode == "notes":
            notes.append(text)
            continue
        if mode == "ignore":
            continue

        if text.startswith("√"):
            root = text[1:].strip()
            continue
        if current is None and not senses and _looks_like_grammar(text):
            grammar.append(text)
            continue

        if line.stem_fields is not None:
            finish_current()
            close_stem()
            stem_heading, stem_declared = _stem_heading(line.stem_fields)
            stem_seen = 0
            previous_path = None
            continue

        stem_match = _STEM_HEADING_RE.match(text)
        if stem_match:
            finish_current()
            current = _SenseBuilder(label_path=(), heading=stem_match.group("heading"))
            continue

        number_match = _NUMBER_RE.match(text)
        subnumber_match = _SUBNUMBER_RE.match(text)
        label_match = number_match or subnumber_match
        if label_match is not None:
            finish_current()
            value = int(label_match.group(1))
            path = (value,) if number_match else _subsense_path(previous_path, value)
            current = _SenseBuilder(label_path=path, heading=stem_heading)
            continue

        if current is None:
            current = _SenseBuilder(label_path=(), heading=stem_heading)

        citation_marker = _CITATION_MARKER_RE.match(text)
        if citation_marker is not None:
            current.expected_citations = int(citation_marker.group("count"))
            current.citation_mode = True
            continue
        if current.citation_mode:
            current.citations.extend(_parse_citations(line, response.url))
            continue
        if not current.definition:
            current.definition = text
            continue
        if _looks_like_dialect(text):
            current.dialects = tuple(part.strip() for part in text.split(",") if part.strip())
            continue
        current.definition = f"{current.definition} {text}"

    finish_current()
    close_stem()
    if not senses:
        raise LexiconParseError("CAL lexicon entry contains no complete sense definitions")

    return LexiconEntry(
        lemma=lemma,
        senses=tuple(senses),
        root=root,
        grammar=tuple(grammar),
        form_usage=tuple(form_usage),
        derivatives=tuple(derivatives),
        notes=tuple(notes),
    )


def _lookup_conversion(query: str, normalized: NormalizedQuery) -> CalCodeConversion | None:
    conversion: CalCodeConversion | None
    try:
        conversion = convert_to_cal_code(query)
    except UnsupportedQueryError as conversion_error:
        if normalized.representation not in {
            InputRepresentation.HEBREW,
            InputRepresentation.SYRIAC,
        }:
            raise
        fallback_supported = True
        mark_anchor = False
        for char in normalized.normalized:
            if char in {" ", "_"}:
                mark_anchor = False
                continue
            category = unicodedata.category(char)
            if category.startswith("M"):
                if not mark_anchor:
                    fallback_supported = False
                    break
                continue
            if not category.startswith("L"):
                fallback_supported = False
                break
            try:
                convert_to_cal_code(char, representation=normalized.representation)
            except UnsupportedQueryError:
                fallback_supported = False
                break
            mark_anchor = True
        if not fallback_supported:
            raise conversion_error from None
        conversion = None

    return conversion


class LexiconLookupService:
    def __init__(self, client: CalHttpClient) -> None:
        self._client = client

    async def lookup(
        self, query: str | None = None, *, lemma_key: str | None = None
    ) -> LexiconLookupResult:
        if lemma_key is not None:
            try:
                base, lemma_key = validate_entry_key(lemma_key)
            except NormalizationError as exc:
                raise CalInputError(f"Invalid lemma_key: {exc}") from exc
            if query is None:
                return await self._exact(
                    lemma_key,
                    NormalizedQuery(
                        lemma_key,
                        lemma_key,
                        InputRepresentation.CAL_CODE,
                        NormalizationStrategy.PASS_THROUGH,
                    ),
                )
        if query is None:
            raise CalInputError("Supply query or lemma_key")
        normalized = normalize_query(query)
        conversion = _lookup_conversion(query, normalized)
        if lemma_key is not None and conversion is not None:
            # Aliases still require CAL browse evidence. Exact spellings need no page.
            codes = _conversion_query_candidates(conversion)
            matching = tuple(
                code
                for code in codes
                if code.replace("@", " ").replace("+", "T")
                == base.replace("@", " ").replace("+", "T")
            )
            if matching:
                return await self._exact(lemma_key, normalized, conversion, codes, matching)

        requires_cal_code_search = conversion is not None and (
            any(word.ambiguities for word in conversion.words)
            or conversion.representation in _DEDICATED_CAL_CODE_SEARCH_REPRESENTATIONS
            or (
                conversion.representation is InputRepresentation.CAL_CODE
                and "@" in normalized.original
            )
        )

        if requires_cal_code_search:
            assert conversion is not None
            query_candidates = _conversion_query_candidates(conversion)
            cal_code_word_candidates = tuple(word.candidates for word in conversion.words)
            cal_code_query_candidates = query_candidates
            browse_prefixes = tuple(
                dict.fromkeys(_browse_prefix(candidate) for candidate in query_candidates)
            )
            if len(browse_prefixes) > _MAX_AMBIGUOUS_BROWSE_PREFIXES:
                raise ConversionExpansionError(
                    "CAL lexicon ambiguity fan-out exceeds 8 unique browse prefixes"
                )
            match_surfaces = _candidate_match_surfaces(query_candidates)
        else:
            query_candidates = (normalized.normalized,)
            cal_code_word_candidates = ()
            cal_code_query_candidates = ()
            browse_prefixes = (_browse_prefix(normalized.normalized),)
            match_surfaces = query_candidates

        browse_entries: list[LemmaRef] = []
        browse_continuations: list[tuple[str, str]] = []
        first_source_url: str | None = None
        first_retrieved_at: datetime | None = None
        reached_cal = False
        for prefix in browse_prefixes:
            browse_result = await self._client.fetch(
                CalRequest(
                    method="GET",
                    path="browseSKEYheaders.php",
                    params=(("first3", f'"{prefix}"'),),
                ),
                parser=parse_browse_page,
                cache_namespace="lexicon-browse-v1",
            )
            reached_cal |= not browse_result.cache_hit
            if first_source_url is None:
                first_source_url = browse_result.source_url
                first_retrieved_at = browse_result.retrieved_at
            browse_entries.extend(browse_result.value.entries)
            if browse_result.value.next_continuation is not None:
                browse_continuations.append((prefix, browse_result.value.next_continuation))

        if first_source_url is None or first_retrieved_at is None:
            raise AssertionError("CAL lexicon lookup produced no browse request")

        matching_by_key: dict[str, LemmaRef] = {}
        matching_candidates_by_key: dict[str, set[str]] = {}
        for item in browse_entries:
            if not any(_query_matches(surface, item) for surface in match_surfaces):
                continue
            matching_by_key.setdefault(item.lemma_key, item)
            if requires_cal_code_search:
                candidate_matches = matching_candidates_by_key.setdefault(item.lemma_key, set())
                for candidate in query_candidates:
                    if any(
                        _query_matches(surface, item)
                        for surface in _candidate_match_surfaces((candidate,))
                    ):
                        candidate_matches.add(candidate)
        matches = tuple(matching_by_key.values())

        browse_provenance = _make_provenance(
            normalized,
            source_url=first_source_url,
            retrieved_at=first_retrieved_at,
            upstream_id=None,
            cal_code_word_candidates=cal_code_word_candidates,
            cal_code_query_candidates=cal_code_query_candidates,
            browse_prefixes=browse_prefixes,
        )

        if lemma_key is not None:
            selected = matching_by_key.get(lemma_key)
            if selected is None:
                if not browse_continuations:
                    error = CalRejectedInputError if reached_cal else CalInputError
                    raise error("lemma_key must identify one of the matching CAL candidates")
                return LexiconLookupResult(
                    status=LexiconLookupStatus.TRUNCATED,
                    matches=matches,
                    provenance=browse_provenance,
                    browse_truncated=True,
                    browse_continuations=tuple(browse_continuations),
                )
        elif not matches:
            return LexiconLookupResult(
                status=(
                    LexiconLookupStatus.TRUNCATED
                    if browse_continuations
                    else LexiconLookupStatus.NOT_FOUND
                ),
                provenance=browse_provenance,
                browse_truncated=bool(browse_continuations),
                browse_continuations=tuple(browse_continuations),
            )
        elif len(matches) > 1:
            return LexiconLookupResult(
                status=LexiconLookupStatus.AMBIGUOUS,
                matches=matches,
                provenance=browse_provenance,
                browse_truncated=bool(browse_continuations),
                browse_continuations=tuple(browse_continuations),
            )
        else:
            selected = matches[0]

        selected_key = selected.lemma_key
        selected_cal_code_candidates = (
            tuple(
                candidate
                for candidate in query_candidates
                if candidate in matching_candidates_by_key.get(selected_key, set())
            )
            if requires_cal_code_search
            else ()
        )

        entry_result = await self._fetch_entry(selected_key)
        return LexiconLookupResult(
            status=LexiconLookupStatus.FOUND,
            matches=(selected,),
            entry=entry_result.value,
            browse_truncated=bool(browse_continuations),
            browse_continuations=tuple(browse_continuations),
            provenance=_make_provenance(
                normalized,
                source_url=entry_result.source_url,
                retrieved_at=entry_result.retrieved_at,
                upstream_id=selected_key,
                cal_code_word_candidates=cal_code_word_candidates,
                cal_code_query_candidates=cal_code_query_candidates,
                browse_prefixes=browse_prefixes,
                selected_cal_code_candidates=selected_cal_code_candidates,
            ),
        )

    async def _fetch_entry(self, selected_key: str) -> CalFetchResult[LexiconEntry]:
        def parse_selected(response: CalResponse) -> LexiconEntry:
            return parse_lexicon_entry(response, lemma_key=selected_key)

        return await self._client.fetch(
            CalRequest(
                method="GET",
                path="cal_entry_web.php",
                params=(("lemma", selected_key),),
            ),
            parser=parse_selected,
            cache_namespace="lexicon-entry-v1",
        )

    async def _exact(
        self,
        key: str,
        normalized: NormalizedQuery,
        conversion: CalCodeConversion | None = None,
        codes: tuple[str, ...] = (),
        matching: tuple[str, ...] = (),
    ) -> LexiconLookupResult:
        try:
            result = await self._fetch_entry(key)
        except CalUpstreamError as exc:
            if exc.status_code != 404 or exc.retrieved_at is None:
                raise
            entry = None
            url, stamp = exc.url, exc.retrieved_at
        else:
            entry = result.value
            url, stamp = result.source_url, result.retrieved_at
        return LexiconLookupResult(
            status=LexiconLookupStatus.FOUND if entry else LexiconLookupStatus.NOT_FOUND,
            entry=entry,
            matches=(entry.lemma,) if entry else (),
            provenance=_make_provenance(
                normalized,
                source_url=url,
                retrieved_at=stamp,
                upstream_id=key if entry else None,
                cal_code_word_candidates=tuple(word.candidates for word in conversion.words)
                if conversion
                else (),
                cal_code_query_candidates=codes,
                selected_cal_code_candidates=matching if entry else (),
            ),
        )


def _conversion_query_candidates(conversion: CalCodeConversion) -> tuple[str, ...]:
    candidate_count = 1
    for word in conversion.words:
        candidate_count *= len(word.candidates)
        if candidate_count > _MAX_AMBIGUOUS_QUERY_CANDIDATES:
            raise ConversionExpansionError(
                "CAL lexicon ambiguity expansion exceeds 64 complete-query candidates"
            )
    return tuple(
        " ".join(parts) for parts in product(*(word.candidates for word in conversion.words))
    )


def _candidate_match_surfaces(candidates: tuple[str, ...]) -> tuple[str, ...]:
    surfaces: dict[str, None] = {}
    for candidate in candidates:
        surfaces.setdefault(candidate, None)
        normalized = normalize_query(
            candidate,
            representation=InputRepresentation.CAL_CODE,
        ).normalized
        surfaces.setdefault(normalized, None)
    return tuple(surfaces)


def _parse_lines(response: CalResponse) -> list[_Line]:
    parser = _SemanticHTMLParser()
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    return parser.lines


def _parse_lemma_header(
    text: str,
    *,
    lemma_key: str,
    require_gloss: bool,
) -> LemmaRef | None:
    tokens = list(_TOKEN_RE.finditer(text))
    depths = _parenthesis_depths(text)
    # A POS never starts inside the parenthesized pronunciation, which can itself contain
    # POS-like gender labels such as "(m. ḥəḏaˁsar, f. ḥəḏaˁesrē)" (R-079). An unclosed
    # group leaves the rest of the header inside it, so no POS is found and the row fails.
    pos_index = next(
        (
            index
            for index, token in enumerate(tokens)
            if depths[token.start()] == 0 and _looks_like_pos_token(token.group(0))
        ),
        None,
    )
    if pos_index is None:
        return None

    pos_start = tokens[pos_index].start()
    pos_end = tokens[pos_index].end()
    first_pos_token = tokens[pos_index].group(0)
    if first_pos_token == "n.":
        qualifier_index = pos_index + 1
        while (
            qualifier_index < len(tokens)
            and tokens[qualifier_index].group(0) in _NOUN_POS_QUALIFIERS
        ):
            pos_end = tokens[qualifier_index].end()
            qualifier_index += 1

    label = text[:pos_start].strip()
    part_of_speech = text[pos_start:pos_end].strip()
    gloss = text[pos_end:].strip()
    if gloss.startswith("#") and gloss[1:].isdigit():
        gloss = ""
    if require_gloss and not gloss:
        return None
    if not label or not part_of_speech:
        return None

    pronunciation: str | None = None
    pronunciation_parts = _split_trailing_parenthetical(label)
    if pronunciation_parts is not None:
        headword_text, pronunciation = pronunciation_parts
    else:
        headword_text = label
    headwords = tuple(part.strip() for part in headword_text.split(",") if part.strip())
    if not headwords:
        return None
    return LemmaRef(
        lemma_key=lemma_key,
        headwords=headwords,
        pronunciation=pronunciation,
        part_of_speech=part_of_speech,
        gloss=gloss,
    )


_LEMMA_HEADER_FIELDS = frozenset({"lemma-formal", "lemma-vocalized", "lemma-pos", "lemma-gloss"})


class _LemmaHeaderParser(HTMLParser):
    """Collect the field spans of CAL's single current ``div.lemma-header`` (R-067)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.fields: list[tuple[str, str]] = []
        self.unexpected = False
        self._div_depth = 0
        self._field: str | None = None
        self._field_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if self._div_depth == 0:
            if tag == "div" and "lemma-header" in classes:
                self._div_depth = 1
            return
        if tag in _HTML_VOID_TAGS:
            return
        if tag in _IGNORED_CONTENT_TAGS:
            # Scripts and styles have no place in CAL's header fields.
            self.unexpected = True
        if self._field is not None:
            nested_classes = {name.lower() for name in classes}
            if tag == "div" or nested_classes & (_LEMMA_HEADER_FIELDS | {"lemma-header"}):
                # A field nested inside another field must not be absorbed into its text.
                self.unexpected = True
            self._field_depth += 1
            return
        if tag == "div":
            self.unexpected = True
            self._div_depth += 1
            return
        field_classes = [name for name in classes if name in _LEMMA_HEADER_FIELDS]
        if tag != "span" or len(classes) != 1 or len(field_classes) != 1:
            self.unexpected = True
            self._field = ""
        else:
            self._field = field_classes[0]
        self._field_depth = 1
        self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if self._div_depth == 0 or tag in _HTML_VOID_TAGS:
            return
        if self._field is not None:
            self._field_depth -= 1
            if self._field_depth == 0:
                self.fields.append((self._field, _clean_text("".join(self._parts))))
                self._field = None
            return
        if tag == "div":
            self._div_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._div_depth == 0:
            return
        if self._field is not None:
            self._parts.append(data)
        elif data.strip():
            self.unexpected = True


_STEM_COUNT_RE = re.compile(r"(?P<count>[1-9][0-9]*) senses?")
_STEM_FIELDS = frozenset({"stem-label", "stem-name", "stem-gloss", "stem-count", "stem-chevron"})


def _stem_heading(fields: tuple[tuple[str, str], ...]) -> tuple[str, int]:
    """Return the heading and declared sense count of a current stem header (R-068)."""

    names = [name for name, _ in fields]
    values = dict(fields)
    if (
        any(name not in _STEM_FIELDS for name in names)
        or len(names) != len(set(names))
        or not values.get("stem-label")
        or "stem-count" not in values
        or values.get("stem-chevron", "▶") != "▶"
    ):
        raise LexiconParseError("CAL lexicon stem header has an unexpected field structure")
    count = _STEM_COUNT_RE.fullmatch(values["stem-count"])
    if count is None:
        raise LexiconParseError("CAL lexicon stem header has an unrecognized sense count")
    heading = " ".join(
        values[name] for name in ("stem-label", "stem-name", "stem-gloss") if values.get(name)
    )
    return heading, int(count.group("count"))


def _structural_lemma_header(response: CalResponse, *, lemma_key: str) -> LemmaRef:
    """Build the entry lemma from CAL's marked header fields; fail closed on any drift."""

    parser = _LemmaHeaderParser()
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    counts = {name: 0 for name in _LEMMA_HEADER_FIELDS}
    values: dict[str, str] = {}
    for name, text in parser.fields:
        if name in counts:
            counts[name] += 1
            values[name] = text
    if (
        parser.unexpected
        or counts["lemma-formal"] != 1
        or counts["lemma-gloss"] != 1
        or counts["lemma-vocalized"] > 1
        or counts["lemma-pos"] > 1
    ):
        raise LexiconParseError("CAL lexicon entry lemma-header has an unexpected field structure")

    headwords = tuple(part.strip() for part in values["lemma-formal"].split(",") if part.strip())
    gloss = values["lemma-gloss"]
    if not headwords or not gloss:
        raise LexiconParseError("CAL lexicon entry lemma-header lacks headwords or a gloss")

    pronunciation: str | None = None
    if "lemma-vocalized" in values:
        vocalized = values["lemma-vocalized"]
        inner = vocalized[1:-1].strip() if len(vocalized) > 2 else ""
        if not (vocalized.startswith("(") and vocalized.endswith(")")) or not inner:
            raise LexiconParseError(
                "CAL lexicon entry lemma-header vocalization is not one parenthesized form"
            )
        depth = 0
        for char in inner:
            depth += 1 if char == "(" else -1 if char == ")" else 0
            if depth < 0:
                break
        if depth != 0:
            # "(a) (b)" or "(a))": not one group enclosed by the outer parentheses.
            raise LexiconParseError(
                "CAL lexicon entry lemma-header vocalization is not one parenthesized form"
            )
        pronunciation = inner

    part_of_speech: str | None = None
    if "lemma-pos" in values:
        part_of_speech = values["lemma-pos"]
        if not part_of_speech:
            raise LexiconParseError("CAL lexicon entry lemma-header has an empty POS field")

    return LemmaRef(
        lemma_key=lemma_key,
        headwords=headwords,
        pronunciation=pronunciation,
        part_of_speech=part_of_speech,
        gloss=gloss,
    )


def _parse_row_lemma_header(link: _Link, *, lemma_key: str) -> LemmaRef | None:
    """Parse a result-row lemma link, honouring CAL's own <pos> element (R-063, R-064)."""

    parsed = _parse_lemma_header(link.text, lemma_key=lemma_key, require_gloss=False)
    if link.marked_pos_count == 1 and link.marked_pos == "":
        # CAL's explicitly empty <pos>: no POS, so nothing in the header may look like one, and
        # only a homograph marker may follow the element.
        label = link.before_marked_pos or ""
        after = link.after_marked_pos or ""
        if parsed is not None or not label or not link.marked_pos_closed:
            return None
        if after and _HOMOGRAPH_MARKER_RE.fullmatch(after) is None:
            return None
        pronunciation: str | None = None
        pronunciation_parts = _split_trailing_parenthetical(label)
        if pronunciation_parts is not None:
            label, pronunciation = pronunciation_parts
        headwords = tuple(part.strip() for part in label.split(",") if part.strip())
        if not headwords:
            return None
        return LemmaRef(
            lemma_key=lemma_key,
            headwords=headwords,
            pronunciation=pronunciation,
            part_of_speech=None,
            gloss="",
        )
    if parsed is None:
        return _parse_comma_marked_pos(link, lemma_key=lemma_key)
    return _apply_marked_pos(parsed, link)


def _parse_comma_marked_pos(link: _Link, *, lemma_key: str) -> LemmaRef | None:
    """Read ``<pos>adj,</pos>``, CAL's slip for ``adj.`` on ``mrxqny A`` (R-128).

    Only this one value is accepted. The rest of the header must still parse, and the part
    of speech keeps CAL's spelling.
    """

    marked = "adj,"
    if link.marked_pos != marked or link.marked_pos_count != 1 or not link.marked_pos_closed:
        return None
    dotted = "adj."
    text = f"{link.before_marked_pos or ''} {dotted} {link.after_marked_pos or ''}".strip()
    parsed = _parse_lemma_header(text, lemma_key=lemma_key, require_gloss=False)
    if parsed is None:
        return None
    applied = _apply_marked_pos(parsed, replace(link, marked_pos=dotted))
    return None if applied is None else replace(applied, part_of_speech=marked)


def _apply_marked_pos(parsed: LemmaRef, link: _Link) -> LemmaRef | None:
    """Use CAL's own <pos> element as the row POS when the link marks one (R-063).

    The header grammar stops at the first POS token, so CAL's marked remainder (for example a
    verb's vowel class in ``vb. a/u``) would otherwise be lost. The marked text must agree with
    the rendered header; any disagreement returns ``None`` so the caller fails closed.
    """

    if link.marked_pos_count == 0:
        return parsed
    marked = link.marked_pos
    if (
        link.marked_pos_count != 1
        or not link.marked_pos_closed
        or not marked
        or parsed.part_of_speech is None
        or _HOMOGRAPH_MARKER_TOKEN_RE.search(marked) is not None
    ):
        return None
    if not marked.startswith(parsed.part_of_speech):
        return None
    extra = marked[len(parsed.part_of_speech) :].strip()
    remainder = parsed.gloss
    if extra:
        if not remainder.startswith(extra):
            return None
        remainder = remainder[len(extra) :].strip()
    if remainder and _HOMOGRAPH_MARKER_RE.fullmatch(remainder) is None:
        return None
    return replace(parsed, part_of_speech=marked, gloss="")


def _parenthesis_depths(text: str) -> list[int]:
    """Return the parenthesis nesting depth before each character; unclosed groups stay open."""

    depths: list[int] = []
    depth = 0
    for char in text:
        depths.append(depth)
        if char == "(":
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
    return depths


def _split_trailing_parenthetical(value: str) -> tuple[str, str] | None:
    if not value.endswith(")"):
        return None
    depth = 0
    for index in range(len(value) - 1, -1, -1):
        char = value[index]
        if char == ")":
            depth += 1
        elif char == "(":
            depth -= 1
            if depth < 0:
                return None
            if depth == 0:
                if index == 0 or not value[index - 1].isspace():
                    return None
                return value[:index].rstrip(), value[index + 1 : -1].strip()
    return None


def _looks_like_pos_token(value: str) -> bool:
    # CAL marks doubt as ``n.f.?`` or as ``n.m./f.(?)`` (R-128).
    candidate = value.removesuffix("(?)").removesuffix("?")
    # CAL marks a secondary gender as one trailing parenthesized group, e.g. ``n.m.(f.)`` or
    # ``n.f./(m.)`` (R-062). The literal token is kept; only that single group is allowed.
    secondary = _POS_SECONDARY_GENDER_RE.search(candidate)
    if secondary is not None:
        candidate = candidate[: secondary.start()]
    if (
        not candidate
        or not candidate[0].isascii()
        or not candidate[0].isalpha()
        or "." not in candidate
    ):
        return False
    return all(char.isascii() and (char.isalnum() or char in "./-") for char in candidate)


def _is_lemma_entry_href(href: str) -> bool:
    if not href:
        return False
    path = urlsplit(href).path
    return path.endswith("oneentry.php") or path.endswith("cal_entry_web.php")


def _lemma_key_from_href(href: str) -> str | None:
    if not _is_lemma_entry_href(href):
        return None
    parsed = urlsplit(href)
    values = parse_qs(parsed.query, keep_blank_values=True).get("lemma")
    if not values or not values[0].strip():
        return None
    return values[0]


def _subsense_path(previous: tuple[int, ...] | None, value: int) -> tuple[int, ...]:
    if value < 1:
        raise LexiconParseError("CAL lexicon subsense labels must be positive integers")
    if not previous:
        return (value,)
    if value == 1:
        return (*previous, 1)

    for index in range(len(previous) - 1, -1, -1):
        if previous[index] == value - 1:
            return (*previous[:index], value)
    raise LexiconParseError("CAL lexicon subsense numbering cannot be placed safely")


def _looks_like_grammar(text: str) -> bool:
    tokens = text.split()
    return bool(tokens) and all(token in _STEM_TOKENS for token in tokens)


def _looks_like_dialect(text: str) -> bool:
    parts = tuple(part.strip() for part in text.split(",") if part.strip())
    if not parts:
        return False
    return all(_is_dialect_label(part) for part in parts)


def _is_dialect_label(value: str) -> bool:
    return value in _DIALECT_EXACT or value.startswith(_DIALECT_PREFIXES)


def _parse_citations(line: _Line, base_url: str) -> list[Citation]:
    structural_boundaries = _CITATION_BOUNDARY in line.text
    locations: list[tuple[_Link, int]] = []
    cursor = 0
    for link in line.links:
        start = line.text.find(link.text, cursor)
        if start < 0:
            raise LexiconParseError("CAL citation link text is missing from its rendered line")
        locations.append((link, start))
        cursor = start + len(link.text)

    if not locations:
        return [_raw_citation(part) for part in _split_citation_segments(line.text)]

    citations: list[Citation] = []
    prefix = line.text[: locations[0][1]]
    citations.extend(
        _raw_citation(part)
        for part in _split_citation_segments(prefix, structural_boundaries=structural_boundaries)
    )

    for index, (link, start) in enumerate(locations):
        text_start = start + len(link.text)
        text_end = locations[index + 1][1] if index + 1 < len(locations) else len(line.text)
        segments = _split_citation_segments(
            line.text[text_start:text_end], structural_boundaries=structural_boundaries
        )
        linked_text = segments[0] if segments else ""
        reference = link.text.removesuffix("↗").strip()
        resolved_url = urljoin(base_url, link.href) if link.href else None
        citations.append(
            Citation(
                reference=reference,
                url=resolved_url,
                text=linked_text,
                full_coordinate=_citation_full_coordinate(resolved_url),
            )
        )
        citations.extend(_raw_citation(part) for part in segments[1:])
    return citations


def _split_citation_segments(value: str, *, structural_boundaries: bool = False) -> list[str]:
    if structural_boundaries or _CITATION_BOUNDARY in value:
        return [part.strip() for part in value.split(_CITATION_BOUNDARY) if part.strip()]
    # A slice ending just before the next reference includes the separator's right-hand
    # space. Split before trimming so that separator does not remain in the prior text.
    return [part.strip() for part in _CITATION_SEPARATOR_RE.split(value) if part.strip()]


def _raw_citation(text: str) -> Citation:
    return Citation(reference=None, url=None, text=text)


def _citation_full_coordinate(url: str | None) -> str | None:
    if url is None:
        return None
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "cal.huc.edu"
        or parsed.path != "/showachapter.php"
        or parsed.fragment
    ):
        return None
    query = parse_qs(parsed.query, keep_blank_values=True)
    if set(query) != {"fullcoord"}:
        return None
    values = query.get("fullcoord")
    if values is None or len(values) != 1:
        return None
    value = values[0]
    if not value or not value.isascii() or not value.isdecimal() or int(value) < 1:
        return None
    return value


def _parse_derivative(line: _Line) -> Derivative | None:
    link = next((item for item in line.links if _lemma_key_from_href(item.href) is not None), None)
    if link is None:
        return None
    remainder = line.text.split(link.text, 1)[1].strip() if link.text in line.text else ""
    part_of_speech: str | None = None
    gloss: str | None = None
    if "—" in remainder:
        left, right = remainder.split("—", 1)
        part_of_speech = left.strip() or None
        gloss = right.strip() or None
    elif remainder:
        gloss = remainder
    return Derivative(
        headword=link.text,
        lemma_key=_lemma_key_from_href(link.href),
        part_of_speech=part_of_speech,
        gloss=gloss,
        depth=line.list_depth,
    )


def _browse_prefix(value: str) -> str:
    result: list[str] = []
    base_characters = 0
    for char in value:
        if len(result) > _MAX_BROWSE_PREFIX_CODEPOINTS:
            break
        if char in {"@", " "}:
            break
        if unicodedata.category(char).startswith("M"):
            if result:
                result.append(char)
            continue
        if base_characters >= 3:
            break
        result.append(char)
        base_characters += 1
    # Lookup and its explicit follow-up share the same prefix boundary.
    # Text transcriptions permit editorial punctuation that is not a selector.
    if (
        not result
        or len(result) > _MAX_BROWSE_PREFIX_CODEPOINTS
        or any(c.isascii() and not c.isalpha() and c not in ")($&+_.:" for c in result)
        or not any(c.isalpha() or c in ")($&+" for c in result)
    ):
        raise CalInputError("invalid CAL lookup prefix")
    return "".join(result)


def _query_matches(query: str, lemma: LemmaRef) -> bool:
    needle = _comparison_surface(query)
    # CAL uses @ inside exact machine lemma identities for multiword keys.
    # Match only a returned link's exact complete key, never an inferred stem.
    machine_key, separator, _pos = lemma.lemma_key.rpartition(" ")
    if (
        separator
        and ("@" in machine_key or "@" in query)
        and needle.replace("@", " ") == _comparison_surface(machine_key).replace("@", " ")
    ):
        return True
    candidates: tuple[str, ...] = (*lemma.headwords, *lemma.aliases)
    if lemma.lemma_key.endswith(" V"):
        # CAL shows a verb's root in uppercase on result rows (KTB, ˁHR); match its lowercase
        # form too. Other headwords keep their case-significant comparison (R-069).
        candidates += tuple(
            headword.lower()
            for headword in lemma.headwords
            if headword == headword.upper() and headword != headword.lower()
        )
    return any(_comparison_surface(candidate) == needle for candidate in candidates)


_HEBREW_TO_ROMAN = {
    "א": "ˀ",
    "ב": "b",
    "ג": "g",
    "ד": "d",
    "ה": "h",
    "ו": "w",
    "ז": "z",
    "ח": "ḥ",
    "ט": "ṭ",
    "י": "y",
    "כ": "k",
    "ך": "k",
    "ל": "l",
    "מ": "m",
    "ם": "m",
    "נ": "n",
    "ן": "n",
    "ס": "s",
    "ע": "ˁ",
    "פ": "p",
    "ף": "p",
    "צ": "ṣ",
    "ץ": "ṣ",
    "ק": "q",
    "ר": "r",
    "ש": "š",
    "ת": "t",
}
_SYRIAC_TO_ROMAN = {
    "ܐ": "ˀ",
    "ܒ": "b",
    "ܓ": "g",
    "ܕ": "d",
    "ܗ": "h",
    "ܘ": "w",
    "ܙ": "z",
    "ܚ": "ḥ",
    "ܛ": "ṭ",
    "ܝ": "y",
    "ܟ": "k",
    "ܠ": "l",
    "ܡ": "m",
    "ܢ": "n",
    "ܣ": "s",
    "ܥ": "ˁ",
    "ܦ": "p",
    "ܧ": "ṗ",
    "ܨ": "ṣ",
    "ܩ": "q",
    "ܪ": "r",
    "ܫ": "š",
    "ܬ": "t",
}
_HEBREW_SIN_DOT = "\u05c2"


def _comparison_surface(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value.strip(" "))
    output: list[str] = []
    index = 0
    while index < len(normalized):
        char = normalized[index]
        if unicodedata.category(char).startswith("M"):
            index += 1
            continue

        next_index = index + 1
        marks: list[str] = []
        while next_index < len(normalized) and unicodedata.category(
            normalized[next_index]
        ).startswith("M"):
            marks.append(normalized[next_index])
            next_index += 1

        if char == "ש" and _HEBREW_SIN_DOT in marks:
            output.append("ś")
        else:
            output.append(_HEBREW_TO_ROMAN.get(char, _SYRIAC_TO_ROMAN.get(char, char)))
        index = next_index
    return unicodedata.normalize("NFC", "".join(output))


def _make_provenance(
    normalized: NormalizedQuery,
    *,
    source_url: str,
    retrieved_at: datetime,
    upstream_id: str | None,
    cal_code_word_candidates: tuple[tuple[str, ...], ...] = (),
    cal_code_query_candidates: tuple[str, ...] = (),
    browse_prefixes: tuple[str, ...] = (),
    selected_cal_code_candidates: tuple[str, ...] = (),
) -> Provenance:
    return Provenance(
        source="CAL",
        source_url=source_url,
        retrieved_at=retrieved_at,
        upstream_id=upstream_id,
        original_query=normalized.original,
        normalized_query=normalized.normalized,
        representation=normalized.representation.value,
        normalization_strategy=normalized.strategy.value,
        cal_code_word_candidates=cal_code_word_candidates,
        cal_code_query_candidates=cal_code_query_candidates,
        browse_prefixes=browse_prefixes,
        selected_cal_code_candidates=selected_cal_code_candidates,
    )


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _lemma_to_dict(lemma: LemmaRef) -> dict[str, object]:
    return {
        "lemma_key": lemma.lemma_key,
        "headwords": list(lemma.headwords),
        "pronunciation": lemma.pronunciation,
        "part_of_speech": lemma.part_of_speech,
        "gloss": lemma.gloss,
        "aliases": list(lemma.aliases),
    }


def _kwic_hints(key: str, *, listed: Collection[str] = ()) -> dict[str, object]:
    """Local, attested token-to-entry redirects only. Never infer spellings (R-124).

    ``listed`` holds the forms a KWIC total already covers: a hint to search one of them
    again would invite double counting.
    """
    if key != "hd) R" or "hdh R" in listed:
        return {}
    return {
        "kwic_variant_hints": [
            {
                "lemma_key": "hdh R",
                "source_url": "https://cal.huc.edu/getlex.php?coord=5400113151&word=8",
                "observed_on": "2026-12-25",
            }
        ]
    }


def _citation_to_dict(citation: Citation) -> dict[str, object]:
    return {
        "reference": citation.reference,
        "url": citation.url,
        "text": citation.text,
        "full_coordinate": citation.full_coordinate,
    }


def _sense_to_dict(sense: Sense) -> dict[str, object]:
    return {
        "label_path": list(sense.label_path),
        "heading": sense.heading,
        "definition": sense.definition,
        "dialects": list(sense.dialects),
        "citations": [_citation_to_dict(item) for item in sense.citations],
    }


def _derivative_to_dict(derivative: Derivative) -> dict[str, object]:
    return {
        "headword": derivative.headword,
        "lemma_key": derivative.lemma_key,
        "part_of_speech": derivative.part_of_speech,
        "gloss": derivative.gloss,
        "depth": derivative.depth,
    }


def _entry_to_dict(entry: LexiconEntry) -> dict[str, object]:
    return {
        "lemma": {**_lemma_to_dict(entry.lemma), **_kwic_hints(entry.lemma.lemma_key)},
        "senses": [_sense_to_dict(item) for item in entry.senses],
        "root": entry.root,
        "grammar": list(entry.grammar),
        "form_usage": list(entry.form_usage),
        "derivatives": [_derivative_to_dict(item) for item in entry.derivatives],
        "notes": list(entry.notes),
    }


def _provenance_to_dict(provenance: Provenance) -> dict[str, object]:
    return {
        "source": provenance.source,
        "source_url": provenance.source_url,
        "retrieved_at": provenance.retrieved_at.isoformat(),
        "upstream_id": provenance.upstream_id,
        "original_query": provenance.original_query,
        "normalized_query": provenance.normalized_query,
        "representation": provenance.representation,
        "normalization_strategy": provenance.normalization_strategy,
        "cal_code_word_candidates": [list(items) for items in provenance.cal_code_word_candidates],
        "cal_code_query_candidates": list(provenance.cal_code_query_candidates),
        "browse_prefixes": list(provenance.browse_prefixes),
        "selected_cal_code_candidates": list(provenance.selected_cal_code_candidates),
    }


__all__ = [
    "BrowsePage",
    "Citation",
    "Derivative",
    "LemmaRef",
    "LexiconEntry",
    "LexiconLookupResult",
    "LexiconLookupService",
    "LexiconLookupStatus",
    "LexiconParseError",
    "Provenance",
    "Sense",
    "parse_browse_page",
    "parse_lexicon_entry",
]
