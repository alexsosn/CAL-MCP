from __future__ import annotations

import re
import string
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit

from cal_mcp.client import CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError, CalParseError
from cal_mcp.identifiers import is_cal_subtext_id
from cal_mcp.lexicon import _parse_lines
from cal_mcp.normalization import _CAL_CODE_LETTERS, InputRepresentation, normalize_query
from cal_mcp.texts import _RAW_TEXT_LT_RE, TextLine, TextToken

_ID_RE = re.compile(r"^[0-9]+$")
# KWIC and full-context selectors only (R-074): CAL also uses ASCII letters in subtext ids
# (AR, C01, 9A) and in target/line coordinates (2235212A1, 23350AR201). Such a coordinate is
# opaque and must start with its own file id plus subtext id; it is never split.
_KWIC_SUBTEXT_RE = re.compile(r"^[0-9A-Za-z]{1,8}$")
_ALPHANUMERIC_COORDINATE_RE = re.compile(r"^[0-9]+[0-9A-Za-z]*$")
_MAX_COORDINATE_LENGTH = 32
_SUFFIX_RE = re.compile(r"^[A-Za-z][A-Za-z0-9.]{0,7}$")
_NO_DATA_GLOSS_PREFIX = "no data found for "
_UNDOCUMENTED_KEY_CAPITALS = frozenset(string.ascii_uppercase) - _CAL_CODE_LETTERS
# Only the capitals observed in CAL's own concordance keys (R-045, R-072, R-095).
_OBSERVED_CAL_KEY_CAPITALS = frozenset("CKMN")
# CAL consonants in lemma keys: the documented browser letters, plus "+" for ṭ (R-091).
_CAL_KEY_CONSONANTS = frozenset(")bgdhwzxTyklmns(pPcqr$&t+")
_FREQUENCY_MARKER_RE = re.compile(r"^Frequencies of lemmas in text ([0-9]+)$", re.IGNORECASE)
_TEXT_NO_DATA_RE = re.compile(r"^no data found for ([0-9]+)$")
_FREQUENCY_RE = re.compile(r"^([0-9]+)\s*:")
_INLINE_FREQUENCY_PREFIX_RE = re.compile(r"^([0-9]+)\s*:\s*\.*$")
_TOTAL_RE = re.compile(r"^total examples:\s*([0-9]+)$", re.IGNORECASE)
_DIALECT_TOTAL_RE = re.compile(
    r"^([0-9]+)\s+examples?\s+found for\s+(.+?)\s+in dialect\s+([0-9]+(?: [0-9]+)*)$",
    re.IGNORECASE,
)
_EMPTY_SCOPE_RE = re.compile(r"^no examples found in ([0-9]+)$", re.IGNORECASE)
_DIALECT_FORM_NONE_RE = re.compile(
    r"^no examples found for\s+(.+?)\s+in dialect\s+([0-9]+(?: [0-9]+)*)$",
    re.IGNORECASE,
)
_DIALECT_GRAND_TOTAL_RE = re.compile(
    r"^grand total:\s*([0-9]+)\s+examples?\s+across all forms$",
    re.IGNORECASE,
)
_DIALECT_SUMMARY_HINT_RE = re.compile(r"\bfound for\b|^grand total\b", re.IGNORECASE)
_DIALECT_UNRENDERED_RE = re.compile(r"^error: line not found for ([0-9]+[0-9A-Za-z]*)$")
_FULL_CONTEXT_NOT_FOUND_RE = re.compile(r"^Target coordinate ([0-9]+[0-9A-Za-z]*) not found\.$")

# Script names map to CAL's cset/charset letters (R-108, D-032). ``cal_code``,
# ``unicode_transliteration``, ``hebrew`` and ``syriac`` are the shared names of
# cal_text_page. ``semitic`` and ``roman`` are the original names; ``transliteration`` is
# a deprecated older name for ``cal_code`` that keeps requesting R and is never
# repurposed to T. On newconcord.php the script only sets the KWIC links' charset.
_TEXT_SCRIPTS = {
    "semitic": "S",
    "transliteration": "R",
    "cal_code": "R",
    "unicode_transliteration": "T",
    "hebrew": "H",
    "syriac": "S",
}
_KWIC_SCRIPTS = {
    "roman": "R",
    "cal_code": "R",
    "unicode_transliteration": "T",
    "hebrew": "H",
    "syriac": "S",
}
_KWIC_CHARSETS = frozenset({"R", "H", "S", "U", "T", "M"})
_MAX_TEXT_IDS = 8


class ConcordanceParseError(CalParseError):
    """Raised when a CAL concordance page no longer exposes required semantics."""


class KwicScopeKind(StrEnum):
    TEXTS = "texts"
    DIALECT = "dialect"


class TextConcordanceStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True)
class ConcordanceLemma:
    frequency: int
    lemma_key: str | None
    label: str
    gloss: str
    kwic_url: str
    cal_reports_no_data: bool = False


@dataclass(frozen=True, slots=True)
class TextConcordancePage:
    lemmas: tuple[ConcordanceLemma, ...]
    status: TextConcordanceStatus = TextConcordanceStatus.FOUND


@dataclass(frozen=True, slots=True)
class KwicDialectRef:
    dialect_id: str
    label: str


@dataclass(frozen=True, slots=True)
class KwicDialectOptionsPage:
    dialects: tuple[KwicDialectRef, ...]


@dataclass(frozen=True, slots=True)
class KwicHit:
    file_id: str
    subtext_id: str | None
    target_coordinate: str
    context: str
    full_context_url: str
    charset: str
    form_lemma_key: str | None = None
    target_text: str | None = None


@dataclass(frozen=True, slots=True)
class KwicForm:
    lemma_key: str
    total: int


@dataclass(frozen=True, slots=True)
class KwicUnrenderedHit:
    coordinate: str
    message: str
    form_lemma_key: str


@dataclass(frozen=True, slots=True)
class KwicPage:
    total: int
    hits: tuple[KwicHit, ...]
    empty_scope_ids: tuple[str, ...]
    forms: tuple[KwicForm, ...] = ()
    unrendered_hits: tuple[KwicUnrenderedHit, ...] = ()


@dataclass(frozen=True, slots=True)
class ConcordanceProvenance:
    source: str
    source_url: str
    retrieved_at: datetime
    operation: str
    lemma_key: str | None = None
    text_id: str | None = None
    scope_ids: tuple[str, ...] = ()
    script: str | None = None


@dataclass(frozen=True, slots=True)
class TextConcordanceResult:
    text_id: str
    script: str
    lemmas: tuple[ConcordanceLemma, ...]
    provenance: ConcordanceProvenance
    status: TextConcordanceStatus = TextConcordanceStatus.FOUND

    def to_dict(self) -> dict[str, object]:
        return {
            "text_id": self.text_id,
            "script": self.script,
            "status": self.status.value,
            "lemmas": [_concordance_lemma_to_dict(item) for item in self.lemmas],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class KwicDialectOptionsResult:
    lemma_key: str
    dialects: tuple[KwicDialectRef, ...]
    provenance: ConcordanceProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "lemma_key": self.lemma_key,
            "dialects": [_dialect_to_dict(item) for item in self.dialects],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class KwicResult:
    lemma_key: str
    scope_kind: KwicScopeKind
    scope_ids: tuple[str, ...]
    total: int
    hits: tuple[KwicHit, ...]
    empty_scope_ids: tuple[str, ...]
    provenance: ConcordanceProvenance
    forms: tuple[KwicForm, ...] = ()
    unrendered_hits: tuple[KwicUnrenderedHit, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "lemma_key": self.lemma_key,
            "scope_kind": self.scope_kind.value,
            "scope_ids": list(self.scope_ids),
            "total": self.total,
            "hits": [_hit_to_dict(item) for item in self.hits],
            "empty_scope_ids": list(self.empty_scope_ids),
            "forms": [_form_to_dict(item) for item in self.forms],
            "unrendered_hits": [
                {
                    "coordinate": item.coordinate,
                    "message": item.message,
                    "form_lemma_key": item.form_lemma_key,
                }
                for item in self.unrendered_hits
            ],
            "requested_form_listed": self.requested_form_listed,
            "provenance": _provenance_to_dict(self.provenance),
        }

    @property
    def requested_form_listed(self) -> bool | None:
        """Whether CAL lists the requested form; None when CAL reports no per-form summaries."""

        if not self.forms:
            return None
        return any(form.lemma_key == self.lemma_key for form in self.forms)


class KwicFullContextStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True)
class KwicFullContextPage:
    status: KwicFullContextStatus
    lines: tuple[TextLine, ...]


@dataclass(frozen=True, slots=True)
class KwicFullContextResult:
    status: KwicFullContextStatus
    file_id: str
    subtext_id: str | None
    target_coordinate: str
    charset: str
    lines: tuple[TextLine, ...]
    provenance: ConcordanceProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "file_id": self.file_id,
            "subtext_id": self.subtext_id,
            "target_coordinate": self.target_coordinate,
            "charset": self.charset,
            "lines": [_text_line_to_dict(line) for line in self.lines],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class _TableLink:
    href: str
    text: str


@dataclass(frozen=True, slots=True)
class _TableCell:
    text: str
    links: tuple[_TableLink, ...]
    loose_text: str = ""
    unexpected_tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _TableRow:
    cells: tuple[_TableCell, ...]
    marks_target: bool = False

    @property
    def text(self) -> str:
        return _clean_text(" ".join(cell.text for cell in self.cells))


@dataclass(slots=True)
class _OpenTableLink:
    href: str
    parts: list[str] = field(default_factory=list)


class _TableHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[_TableRow] = []
        self._row: list[_TableCell] | None = None
        self._row_marks_target = False
        self._cell_parts: list[str] | None = None
        self._cell_links: list[_TableLink] = []
        self._cell_loose_parts: list[str] = []
        self._cell_unexpected_tags: list[str] = []
        self._open_link: _OpenTableLink | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
            self._row_marks_target = dict(attrs).get("style") == "font-weight:bold;"
            return
        if tag in {"td", "th"} and self._row is not None:
            self._cell_parts = []
            self._cell_links = []
            self._cell_loose_parts = []
            self._cell_unexpected_tags = []
            return
        if self._cell_parts is not None and tag not in {"a", "span", "cal-variant"}:
            self._cell_unexpected_tags.append(tag)
        if tag == "a" and self._cell_parts is not None:
            href = next((value for key, value in attrs if key == "href" and value), "")
            self._open_link = _OpenTableLink(href=href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._open_link is not None:
            self._cell_links.append(
                _TableLink(
                    href=self._open_link.href,
                    text=_clean_text("".join(self._open_link.parts)),
                )
            )
            self._open_link = None
            return
        if tag in {"td", "th"} and self._row is not None and self._cell_parts is not None:
            self._row.append(
                _TableCell(
                    text=_clean_text("".join(self._cell_parts)),
                    links=tuple(self._cell_links),
                    loose_text=_clean_text("".join(self._cell_loose_parts)),
                    unexpected_tags=tuple(self._cell_unexpected_tags),
                )
            )
            self._cell_parts = None
            self._cell_links = []
            self._cell_loose_parts = []
            self._cell_unexpected_tags = []
            return
        if tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(_TableRow(tuple(self._row), self._row_marks_target))
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)
            if self._open_link is None:
                self._cell_loose_parts.append(data)
        if self._open_link is not None:
            self._open_link.parts.append(data)


@dataclass(slots=True)
class _DialectOptionBuilder:
    value: str
    parts: list[str] = field(default_factory=list)


class _DialectSelectorParser(HTMLParser):
    def __init__(self, source_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self._source_url = source_url
        self.target_forms = 0
        self.inputs: dict[str, list[str]] = {}
        self.options: list[KwicDialectRef] = []
        self._in_target_form = False
        self._in_texts_select = False
        self._option: _DialectOptionBuilder | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "form":
            action = attr_map.get("action", "") or ""
            self._in_target_form = _is_path(action, "show1dialectKWIC.php")
            if self._in_target_form:
                _cal_navigation_url(self._source_url, action, "show1dialectKWIC.php")
                self.target_forms += 1
            return
        if not self._in_target_form:
            return
        if tag == "input":
            name = attr_map.get("name")
            if name:
                self.inputs.setdefault(name, []).append(attr_map.get("value", "") or "")
            return
        if tag == "select":
            self._in_texts_select = attr_map.get("name") == "texts"
            return
        if tag == "option" and self._in_texts_select:
            self._option = _DialectOptionBuilder(value=attr_map.get("value", "") or "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self._option is not None:
            self.options.append(
                KwicDialectRef(
                    dialect_id=self._option.value,
                    label=_clean_text("".join(self._option.parts)),
                )
            )
            self._option = None
            return
        if tag == "select":
            self._in_texts_select = False
            return
        if tag == "form" and self._in_target_form:
            self._in_target_form = False

    def handle_data(self, data: str) -> None:
        if self._option is not None:
            self._option.parts.append(data)


def parse_text_concordance_page(
    response: CalResponse,
    *,
    requested_text_id: str,
    requested_charset: str,
) -> TextConcordancePage:
    lines = _parse_lines(response)
    markers = [
        match for line in lines if (match := _FREQUENCY_MARKER_RE.fullmatch(line.text)) is not None
    ]
    if len(markers) != 1 or markers[0].group(1) != requested_text_id:
        raise ConcordanceParseError("CAL text concordance marker does not match the request")

    # CAL renders "no data found for <text id>" instead of rows both for a text it has not
    # lemmatized (74420) and for the arbitrary ID 99999, so this is CAL's explicit no-data
    # state, not a claim about whether the text exists (R-102).
    page_no_data = [
        (index, match.group(1))
        for index, line in enumerate(lines)
        if (match := _TEXT_NO_DATA_RE.fullmatch(line.text)) is not None
    ]
    if page_no_data:
        if len(page_no_data) != 1 or page_no_data[0][1] != requested_text_id:
            raise ConcordanceParseError(
                "CAL text concordance no-data marker does not match the request"
            )
        heading_index = next(
            index
            for index, line in enumerate(lines)
            if _FREQUENCY_MARKER_RE.fullmatch(line.text) is not None
        )
        marker_index = page_no_data[0][0]
        between = lines[heading_index + 1 : marker_index]
        # The unlinked marker follows the heading, after at most CAL's unlinked instruction
        # line, and only linked page chrome (CAL's footer) follows it. The raw-body check also
        # sees KWIC links with empty text, which _parse_lines drops.
        if (
            marker_index <= heading_index
            or len(between) > 1
            or any(line.links for line in (*between, lines[marker_index]))
            or any(not line.links for line in lines[marker_index + 1 :])
            or b"showkwic" in response.body.lower()
            or any(_FREQUENCY_RE.match(line.text) is not None for line in lines)
        ):
            raise ConcordanceParseError(
                "CAL text concordance mixes its no-data marker with other content"
            )
        return TextConcordancePage(lemmas=(), status=TextConcordanceStatus.NOT_FOUND)

    inline_lemmas = _parse_inline_text_concordance_rows(
        lines,
        base_url=response.url,
        requested_text_id=requested_text_id,
        requested_charset=requested_charset,
    )
    if inline_lemmas is not None:
        return TextConcordancePage(lemmas=inline_lemmas)

    parser = _TableHTMLParser()
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    lemmas: list[ConcordanceLemma] = []
    for row in parser.rows:
        links = [
            (cell_index, link)
            for cell_index, cell in enumerate(row.cells)
            for link in cell.links
            if _is_path(link.href, "showKWIC.php")
        ]
        if not links:
            continue
        if len(links) != 1:
            raise ConcordanceParseError("CAL concordance row has multiple KWIC links")
        cell_index, link = links[0]
        if cell_index == 0 or cell_index + 1 >= len(row.cells):
            raise ConcordanceParseError("CAL concordance row is missing frequency or gloss")

        frequency_match = _FREQUENCY_RE.match(row.cells[cell_index - 1].text)
        gloss = row.cells[cell_index + 1].text.removeprefix(":").strip()
        if frequency_match is None or not gloss:
            raise ConcordanceParseError("CAL concordance row lacks frequency or gloss")
        lemma_key, kwic_url, label, no_data = _parse_text_concordance_link(
            base_url=response.url,
            href=link.href,
            link_text=link.text,
            gloss=gloss,
            requested_text_id=requested_text_id,
            requested_charset=requested_charset,
        )
        lemmas.append(
            ConcordanceLemma(
                frequency=int(frequency_match.group(1)),
                lemma_key=lemma_key,
                label=label,
                gloss=gloss,
                kwic_url=kwic_url,
                cal_reports_no_data=no_data,
            )
        )

    if not lemmas:
        raise ConcordanceParseError("CAL text concordance contains no recognizable lemma rows")
    return TextConcordancePage(lemmas=tuple(lemmas))


def _parse_inline_text_concordance_rows(
    lines: Sequence[object],
    *,
    base_url: str,
    requested_text_id: str,
    requested_charset: str,
) -> tuple[ConcordanceLemma, ...] | None:
    kwic_row_indexes: list[int] = []
    linked_frequency_indexes: list[int] = []
    for index, line in enumerate(lines):
        text = getattr(line, "text", "")
        links = getattr(line, "links", ())
        has_kwic_link = any(_is_path(getattr(link, "href", ""), "showKWIC.php") for link in links)
        if has_kwic_link:
            kwic_row_indexes.append(index)
        if has_kwic_link and _FREQUENCY_RE.match(text) is not None:
            linked_frequency_indexes.append(index)

    if not linked_frequency_indexes:
        return None

    def is_candidate_row(index: int) -> bool:
        line = lines[index]
        text = getattr(line, "text", "")
        return _FREQUENCY_RE.match(text) is not None or index in kwic_row_indexes

    start = linked_frequency_indexes[0]
    while start > 0 and is_candidate_row(start - 1):
        start -= 1
    end = linked_frequency_indexes[0]
    while end + 1 < len(lines) and is_candidate_row(end + 1):
        end += 1
    if any(index < start or index > end for index in kwic_row_indexes):
        raise ConcordanceParseError("CAL inline concordance lemma rows are not contiguous")

    lemmas: list[ConcordanceLemma] = []
    for line in lines[start : end + 1]:
        text = getattr(line, "text", "")
        links = tuple(getattr(line, "links", ()))
        if len(links) != 1 or not _is_path(getattr(links[0], "href", ""), "showKWIC.php"):
            raise ConcordanceParseError("CAL inline concordance row lacks one unique KWIC link")
        link = links[0]
        link_text = getattr(link, "text", "")
        link_start = text.find(link_text)
        if not link_text or link_start < 0:
            raise ConcordanceParseError(
                "CAL inline concordance lemma link is missing from its rendered row"
            )

        frequency_match = _INLINE_FREQUENCY_PREFIX_RE.fullmatch(text[:link_start].strip())
        remainder = text[link_start + len(link_text) :].strip()
        if frequency_match is None or not remainder.startswith(":"):
            raise ConcordanceParseError(
                "CAL inline concordance row lacks frequency or gloss delimiter"
            )
        gloss = remainder[1:].strip()

        lemma_key, kwic_url, label, no_data = _parse_text_concordance_link(
            base_url=base_url,
            href=getattr(link, "href", ""),
            link_text=link_text,
            gloss=gloss,
            requested_text_id=requested_text_id,
            requested_charset=requested_charset,
        )
        lemmas.append(
            ConcordanceLemma(
                frequency=int(frequency_match.group(1)),
                lemma_key=lemma_key,
                label=label,
                gloss=gloss,
                kwic_url=kwic_url,
                cal_reports_no_data=no_data,
            )
        )
    # CAL may leave a gloss blank (R-101). But if two or more ordinary rows (rows without CAL's
    # no-data marker) all have blank glosses, the glosses have probably moved out of the row
    # markup (#390). The no-data marker is fixed CAL text, so it does not count as a gloss here.
    # A page with only one ordinary row cannot show this, so its blank gloss is still accepted.
    ordinary = [item for item in lemmas if not item.cal_reports_no_data]
    if len(ordinary) > 1 and not any(item.gloss for item in ordinary):
        raise ConcordanceParseError(
            "CAL inline concordance page: no row has a gloss apart from no-data markers"
        )
    return tuple(lemmas)


def _parse_text_concordance_link(
    *,
    base_url: str,
    href: str,
    link_text: str,
    gloss: str,
    requested_text_id: str,
    requested_charset: str,
) -> tuple[str | None, str, str, bool]:
    kwic_url = _cal_navigation_url(base_url, href, "showKWIC.php")
    query = parse_qs(urlsplit(kwic_url).query, keep_blank_values=True)
    raw_key = _single_query_value(query, "lemma", "KWIC lemma")
    text_id = _single_query_value(query, "texts", "KWIC text")
    charset = _single_query_value(query, "charset", "KWIC charset")
    if text_id != requested_text_id or charset != requested_charset:
        raise ConcordanceParseError("CAL concordance row link contradicts the request")
    # CAL now displays a presentation label (e.g. "ˀb, ˀbˀ n.m.") rather than the key;
    # the key is taken only from the validated link (R-028).
    label = _clean_text(link_text)
    if not label:
        raise ConcordanceParseError("CAL concordance lemma link has no label")
    # CAL marks some rows "no data found for <label>"; their link keys can be malformed
    # (" snqlyTws N", "qrb "), so such a row keeps CAL's row with a null key (R-045).
    no_data = _clean_text(gloss) == f"{_NO_DATA_GLOSS_PREFIX}{label}"
    if no_data:
        try:
            return (
                _parse_returned_lemma_key(raw_key, allow_cal_capitals=True),
                kwic_url,
                label,
                True,
            )
        except ConcordanceParseError:
            return None, kwic_url, label, True
    return (
        _parse_returned_lemma_key(raw_key, allow_cal_capitals=True),
        kwic_url,
        label,
        False,
    )


def parse_kwic_dialect_options(
    response: CalResponse,
    *,
    lemma_key: str,
) -> KwicDialectOptionsPage:
    lemma, suffix, canonical_key = _validate_lemma_key(lemma_key)
    parser = _DialectSelectorParser(response.url)
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    if parser.target_forms != 1:
        raise ConcordanceParseError("CAL KWIC dialect selector lacks one unique target form")
    if _single_form_value(parser.inputs, "lemma") != lemma:
        raise ConcordanceParseError("CAL dialect selector lemma differs from the request")
    if _single_form_value(parser.inputs, "pos") != suffix:
        raise ConcordanceParseError("CAL dialect selector POS differs from the request")

    seen: set[str] = set()
    dialects: list[KwicDialectRef] = []
    for option in parser.options:
        dialect_id = _parse_decimal_id(option.dialect_id, "dialect_id")
        if not option.label:
            raise ConcordanceParseError("CAL dialect selector option has no label")
        if dialect_id in seen:
            raise ConcordanceParseError("CAL dialect selector repeats a dialect identifier")
        seen.add(dialect_id)
        dialects.append(KwicDialectRef(dialect_id=dialect_id, label=option.label))
    if not dialects:
        raise ConcordanceParseError("CAL dialect selector contains no dialect options")

    del canonical_key
    return KwicDialectOptionsPage(dialects=tuple(dialects))


def parse_kwic_result(
    response: CalResponse,
    *,
    lemma_key: str,
    scope_kind: KwicScopeKind,
    scope_ids: tuple[str, ...],
) -> KwicPage:
    _, _, canonical_key = _validate_lemma_key(lemma_key)
    if not scope_ids:
        raise ConcordanceParseError("KWIC parser requires at least one requested scope")
    lines = _parse_lines(response)
    expected_headings = {
        _expected_kwic_heading(key, scope_kind, scope_ids)
        for key in (canonical_key, _cal_code_tet_spelling(canonical_key))
    }
    if sum(line.text in expected_headings for line in lines) != 1:
        raise ConcordanceParseError("CAL KWIC heading does not match the requested scope")

    table_hits = _parse_kwic_hits(response)
    positioned_hits = (
        None
        if table_hits
        else _apply_kwic_target_structure(
            response,
            _parse_kwic_hit_lines(lines, response.url),
            scope_kind=scope_kind,
        )
    )
    hits = table_hits if positioned_hits is None else tuple(hit for _, hit in positioned_hits)

    if scope_kind is KwicScopeKind.DIALECT:
        if len(scope_ids) != 1:
            raise ConcordanceParseError("CAL dialect KWIC must have exactly one requested dialect")
        positioned_unrendered = _parse_unrendered_dialect_lines(lines)
        summaries = _parse_dialect_form_summaries(lines, scope_selector=scope_ids[0])
        if summaries:
            if any(_TOTAL_RE.fullmatch(getattr(line, "text", "")) for line in lines):
                raise ConcordanceParseError("CAL dialect KWIC mixes form summaries and a total")
            if _parse_empty_scopes(lines, scope_ids):
                raise ConcordanceParseError("CAL dialect KWIC mixes form and scope markers")
            assigned, unrendered = _assign_dialect_forms(
                summaries, positioned_hits, table_hits, positioned_unrendered
            )
            form_total = sum(summary.total for summary in summaries)
            return KwicPage(
                total=form_total,
                hits=assigned,
                empty_scope_ids=(scope_ids[0],) if form_total == 0 else (),
                forms=tuple(
                    KwicForm(lemma_key=summary.lemma_key, total=summary.total)
                    for summary in summaries
                ),
                unrendered_hits=unrendered,
            )
        if positioned_unrendered:
            raise ConcordanceParseError(
                "CAL dialect KWIC cannot assign unrendered hits without form summaries"
            )
    elif any(_DIALECT_SUMMARY_HINT_RE.search(getattr(line, "text", "")) for line in lines):
        raise ConcordanceParseError("CAL text-scoped KWIC contains dialect form summaries")

    total = _parse_kwic_total(lines, scope_kind)
    empty_scope_ids = _parse_empty_scopes(lines, scope_ids)
    if total != len(hits):
        raise ConcordanceParseError("CAL KWIC total does not match parsed target hits")
    if total == 0 and not empty_scope_ids:
        raise ConcordanceParseError("CAL zero-hit KWIC lacks an explicit no-examples marker")

    if scope_kind is KwicScopeKind.TEXTS:
        hit_files = {hit.file_id for hit in hits}
        requested = set(scope_ids)
        if not hit_files.issubset(requested):
            raise ConcordanceParseError("CAL text-scoped KWIC returned an unrequested text")
        if hit_files.intersection(empty_scope_ids):
            raise ConcordanceParseError("CAL KWIC marks a text both empty and non-empty")
        if hit_files.union(empty_scope_ids) != requested:
            raise ConcordanceParseError("CAL KWIC omits a requested text scope")

    return KwicPage(total=total, hits=hits, empty_scope_ids=empty_scope_ids)


class ConcordanceService:
    def __init__(self, client: CalHttpClient) -> None:
        self._client = client

    async def text_concordance(
        self,
        text_id: str,
        *,
        script: str = "semitic",
    ) -> TextConcordanceResult:
        normalized_text_id = _validate_decimal_id(text_id, "text_id")
        charset = _script_charset(script, _TEXT_SCRIPTS, "text concordance")

        def parse_requested(response: CalResponse) -> TextConcordancePage:
            return parse_text_concordance_page(
                response,
                requested_text_id=normalized_text_id,
                requested_charset=charset,
            )

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path="newconcord.php",
                params=(("text", normalized_text_id), ("cset", charset)),
            ),
            parser=parse_requested,
            cache_namespace="text-concordance-v1",
        )
        provenance = ConcordanceProvenance(
            source="CAL",
            source_url=result.source_url,
            retrieved_at=result.retrieved_at,
            operation="text_concordance",
            text_id=normalized_text_id,
            scope_ids=(normalized_text_id,),
            script=script,
        )
        return TextConcordanceResult(
            text_id=normalized_text_id,
            script=script,
            lemmas=result.value.lemmas,
            provenance=provenance,
            status=result.value.status,
        )

    async def kwic_texts(
        self,
        lemma_key: str,
        text_ids: Sequence[str],
        *,
        script: str = "roman",
    ) -> KwicResult:
        lemma, suffix, canonical_key = _validate_kwic_lemma_key(lemma_key)
        normalized_ids = _validate_text_ids(text_ids)
        charset = _script_charset(script, _KWIC_SCRIPTS, "KWIC")

        def parse_requested(response: CalResponse) -> KwicPage:
            return parse_kwic_result(
                response,
                lemma_key=canonical_key,
                scope_kind=KwicScopeKind.TEXTS,
                scope_ids=normalized_ids,
            )

        result = await self._client.fetch(
            CalRequest(
                method="POST",
                path="showdialectKWIC.php",
                data=(
                    # This form drops "+" (ṭ) and searches another key; it finds "T" (R-091).
                    ("lemma", _cal_code_tet_spelling(lemma)),
                    ("pos", suffix),
                    ("texts", " ".join(normalized_ids)),
                    ("charset", charset),
                ),
            ),
            parser=parse_requested,
            cache_namespace="kwic-texts-v1",
        )
        provenance = ConcordanceProvenance(
            source="CAL",
            source_url=result.source_url,
            retrieved_at=result.retrieved_at,
            operation="kwic_texts",
            lemma_key=canonical_key,
            scope_ids=normalized_ids,
            script=script,
        )
        return _kwic_result(canonical_key, KwicScopeKind.TEXTS, result.value, provenance)

    async def kwic_dialects(self, lemma_key: str) -> KwicDialectOptionsResult:
        _, _, canonical_key = _validate_kwic_lemma_key(lemma_key)

        def parse_requested(response: CalResponse) -> KwicDialectOptionsPage:
            return parse_kwic_dialect_options(response, lemma_key=canonical_key)

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path="dKWIC.php",
                params=(("lemma", canonical_key),),
            ),
            parser=parse_requested,
            cache_namespace="kwic-dialects-v1",
        )
        return KwicDialectOptionsResult(
            lemma_key=canonical_key,
            dialects=result.value.dialects,
            provenance=ConcordanceProvenance(
                source="CAL",
                source_url=result.source_url,
                retrieved_at=result.retrieved_at,
                operation="kwic_dialects",
                lemma_key=canonical_key,
            ),
        )

    async def kwic_dialect(self, lemma_key: str, dialect_id: str) -> KwicResult:
        lemma, suffix, canonical_key = _validate_kwic_lemma_key(lemma_key)
        normalized_dialect = _validate_decimal_id(dialect_id, "dialect_id")

        def parse_requested(response: CalResponse) -> KwicPage:
            return parse_kwic_result(
                response,
                lemma_key=canonical_key,
                scope_kind=KwicScopeKind.DIALECT,
                scope_ids=(normalized_dialect,),
            )

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path="show1dialectKWIC.php",
                params=(
                    ("lemma", lemma),
                    ("pos", suffix),
                    ("texts", normalized_dialect),
                ),
            ),
            parser=parse_requested,
            cache_namespace="kwic-dialect-v1",
        )
        provenance = ConcordanceProvenance(
            source="CAL",
            source_url=result.source_url,
            retrieved_at=result.retrieved_at,
            operation="kwic_dialect",
            lemma_key=canonical_key,
            scope_ids=(normalized_dialect,),
        )
        return _kwic_result(canonical_key, KwicScopeKind.DIALECT, result.value, provenance)

    async def kwic_full_context(
        self,
        file_id: str,
        target_coordinate: str,
        charset: str,
        *,
        subtext_id: str | None = None,
    ) -> KwicFullContextResult:
        normalized_file = _validate_decimal_id(file_id, "file_id")
        normalized_sub = None if subtext_id is None else _validate_subtext_id(subtext_id)
        normalized_target = _validate_kwic_target(
            target_coordinate, file_id=normalized_file, subtext_id=normalized_sub
        )
        if not isinstance(charset, str) or charset not in _KWIC_CHARSETS:
            choices = ", ".join(sorted(_KWIC_CHARSETS))
            raise CalInputError(f"charset must be one of: {choices}")

        def parse_requested(response: CalResponse) -> KwicFullContextPage:
            return parse_kwic_full_context_page(
                response,
                requested_file_id=normalized_file,
                requested_subtext_id=normalized_sub,
                requested_target_coordinate=normalized_target,
                requested_charset=charset,
            )

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path="get_a_kwicchapter.php",
                params=(
                    ("file", normalized_file),
                    ("sub", normalized_sub or ""),
                    ("cset", charset),
                    ("target", normalized_target),
                ),
            ),
            parser=parse_requested,
            cache_namespace="kwic-full-context-v1",
        )
        return KwicFullContextResult(
            status=result.value.status,
            file_id=normalized_file,
            subtext_id=normalized_sub,
            target_coordinate=normalized_target,
            charset=charset,
            lines=result.value.lines,
            provenance=ConcordanceProvenance(
                source="CAL",
                source_url=result.source_url,
                retrieved_at=result.retrieved_at,
                operation="kwic_full_context",
                text_id=normalized_file,
            ),
        )


def parse_kwic_full_context_page(
    response: CalResponse,
    *,
    requested_file_id: str,
    requested_subtext_id: str | None,
    requested_target_coordinate: str,
    requested_charset: str,
) -> KwicFullContextPage:
    _validate_full_context_response_url(
        response.url,
        requested_file_id=requested_file_id,
        requested_subtext_id=requested_subtext_id,
        requested_target_coordinate=requested_target_coordinate,
        requested_charset=requested_charset,
    )
    semantic_lines = _parse_lines(response)
    _validate_full_context_file_identity(
        semantic_lines,
        response.url,
        requested_file_id,
        requested_subtext_id,
    )
    markers = [
        match
        for line in semantic_lines
        if (match := _FULL_CONTEXT_NOT_FOUND_RE.fullmatch(line.text)) is not None
    ]
    if len(markers) > 1:
        raise ConcordanceParseError("CAL full-context page repeats target-not-found markers")
    if markers and markers[0].group(1) != requested_target_coordinate:
        raise ConcordanceParseError("CAL full-context not-found target differs from request")

    parser = _TableHTMLParser()
    # CAL full-context rows can contain the same raw scholarly leading "<" observed on
    # text pages. Escape only syntactically impossible tag openings before HTML parsing;
    # genuine unknown elements still reach the strict row allow-list and fail closed.
    body = _RAW_TEXT_LT_RE.sub("&lt;", response.body.decode("utf-8", errors="replace"))
    parser.feed(body)
    parser.close()
    lines = tuple(
        line
        for row in parser.rows
        if (
            line := _parse_full_context_row(
                row,
                source_url=response.url,
                requested_charset=requested_charset,
                requested_target=requested_target_coordinate,
            )
        )
        is not None
    )
    if markers:
        if lines:
            raise ConcordanceParseError(
                "CAL full-context page contradicts target-not-found with text rows"
            )
        return KwicFullContextPage(
            status=KwicFullContextStatus.NOT_FOUND,
            lines=(),
        )
    if not lines:
        raise ConcordanceParseError(
            "CAL full-context page has neither text rows nor target-not-found marker"
        )
    if sum(line.coordinate == requested_target_coordinate for line in lines) != 1:
        raise ConcordanceParseError(
            "CAL full-context page does not contain exactly one requested target row"
        )
    # The file-info coordinate only echoes the submitted sub, so the target row itself must
    # carry the file and submitted subtext as its coordinate prefix (R-047).
    if not requested_target_coordinate.startswith(requested_file_id + (requested_subtext_id or "")):
        raise ConcordanceParseError(
            "CAL full-context target row does not belong to the requested subtext"
        )
    return KwicFullContextPage(status=KwicFullContextStatus.FOUND, lines=lines)


def _validate_full_context_response_url(
    url: str,
    *,
    requested_file_id: str,
    requested_subtext_id: str | None,
    requested_target_coordinate: str,
    requested_charset: str,
) -> None:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "cal.huc.edu"
        or parsed.path != "/get_a_kwicchapter.php"
        or parsed.fragment
    ):
        raise ConcordanceParseError("CAL full-context response has an unexpected route")
    query = parse_qs(parsed.query, keep_blank_values=True)
    if set(query) != {"file", "sub", "cset", "target"}:
        raise ConcordanceParseError("CAL full-context response has unexpected or missing selectors")
    file_id = _single_query_value(query, "file", "full-context file")
    target = _single_query_value(query, "target", "full-context target")
    charset = _single_query_value(query, "cset", "full-context charset")
    sub_values = query.get("sub")
    if sub_values is None or len(sub_values) != 1:
        raise ConcordanceParseError("CAL full-context subtext parameter is missing or repeated")
    subtext_id = sub_values[0] or None
    if subtext_id is not None:
        subtext_id = _parse_subtext_id(subtext_id)
    if charset not in _KWIC_CHARSETS:
        raise ConcordanceParseError("CAL full-context response has an unknown charset")
    if (
        file_id != requested_file_id
        or target != requested_target_coordinate
        or charset != requested_charset
        or subtext_id != requested_subtext_id
    ):
        raise ConcordanceParseError("CAL full-context response selectors contradict request")


def _validate_full_context_file_identity(
    lines: Sequence[object],
    source_url: str,
    requested_file_id: str,
    requested_subtext_id: str | None,
) -> None:
    # As on text pages (R-039), current CAL renders the coordinate as the file id followed by
    # the submitted sub, or as the bare file id; the label always names the file (R-047).
    accepted_coords = {requested_file_id}
    if requested_subtext_id is not None:
        accepted_coords.add(requested_file_id + requested_subtext_id)
    identities: list[str] = []
    for line in lines:
        for link in getattr(line, "links", ()):
            href = getattr(link, "href", "")
            if not _is_path(href, "get_file_info.php"):
                continue
            info_url = _cal_navigation_url(source_url, href, "get_file_info.php")
            query = parse_qs(urlsplit(info_url).query, keep_blank_values=True)
            if set(query) != {"coord"}:
                raise ConcordanceParseError(
                    "CAL full-context file-information link has unexpected selectors"
                )
            coord = _single_query_value(query, "coord", "full-context file information")
            label = getattr(link, "text", "")
            if coord not in accepted_coords or not label.startswith(f"{requested_file_id}:"):
                raise ConcordanceParseError(
                    "CAL full-context file-information link differs from the requested text"
                )
            identities.append(coord)
    if len(identities) != 1:
        raise ConcordanceParseError(
            "CAL full-context file identity does not uniquely match request"
        )


def _parse_full_context_row(
    row: _TableRow,
    *,
    source_url: str,
    requested_charset: str,
    requested_target: str,
) -> TextLine | None:
    lexical = [link for cell in row.cells for link in cell.links if _is_full_context_lexical(link)]
    comment_links = [
        link for cell in row.cells for link in cell.links if _is_path(link.href, "comment.php")
    ]
    if not lexical:
        if requested_charset == "M" and len(row.cells) == 2:
            return _parse_mandaic_plain_context_row(row, source_url, requested_target)
        if comment_links:
            raise ConcordanceParseError(
                "CAL full-context context row has no recognized lexical links"
            )
        return None
    if len(row.cells) != 2:
        raise ConcordanceParseError("CAL full-context text row must contain two cells")
    if any(cell.unexpected_tags for cell in row.cells):
        raise ConcordanceParseError("CAL full-context text row has an unexpected element")
    if any(_is_full_context_lexical(link) for link in row.cells[0].links):
        raise ConcordanceParseError("CAL full-context lexical link is in coordinate cell")
    if any(not _is_full_context_lexical(link) for link in row.cells[1].links):
        raise ConcordanceParseError("CAL full-context text cell has an unexpected link")
    if len({_full_context_lexical_endpoint(link) for link in row.cells[1].links}) != 1:
        raise ConcordanceParseError("CAL full-context row mixes lexical endpoint families")

    parsed_tokens = [
        _parse_full_context_lexical_link(source_url, link) for link in row.cells[1].links
    ]
    coordinates = {item[0] for item in parsed_tokens}
    if len(coordinates) != 1:
        raise ConcordanceParseError("CAL full-context row mixes lexical coordinates")
    coordinate = next(iter(coordinates))
    empty_positions = [index for index, item in enumerate(parsed_tokens) if not item[2]]
    if empty_positions:
        if requested_charset not in {"H", "M"} or empty_positions != [len(parsed_tokens) - 1]:
            raise ConcordanceParseError(
                "CAL full-context row has an unsupported empty lexical anchor"
            )
        if len(parsed_tokens) < 2:
            raise ConcordanceParseError("CAL full-context empty anchor lacks a preceding token")
        if parsed_tokens[-1][1] != parsed_tokens[-2][1] + 1:
            raise ConcordanceParseError("CAL full-context empty anchor is not the next word index")
        parsed_tokens = parsed_tokens[:-1]
    if not parsed_tokens or any(not item[2] for item in parsed_tokens):
        raise ConcordanceParseError("CAL full-context row has no visible lexical tokens")

    coordinate_cell, text_cell = row.cells
    comment_links = [link for link in coordinate_cell.links if _is_path(link.href, "comment.php")]
    if len(comment_links) > 1 or len(comment_links) != len(coordinate_cell.links):
        raise ConcordanceParseError("CAL full-context coordinate cell has conflicting links")
    display_coordinate = coordinate_cell.text or None
    comment_url: str | None = None
    if comment_links:
        comment = comment_links[0]
        comment_url = _full_context_root_url(source_url, comment.href, "comment.php")
        query = parse_qs(urlsplit(comment_url).query, keep_blank_values=True)
        if set(query) != {"coord"}:
            raise ConcordanceParseError("CAL full-context comment link has unexpected selectors")
        comment_coordinate = _parse_kwic_coordinate(
            _single_query_value(query, "coord", "full-context comment"),
            "coordinate",
            file_id=_full_context_file_id(source_url),
        )
        if comment_coordinate != coordinate or comment.text != display_coordinate:
            raise ConcordanceParseError("CAL full-context comment coordinate contradicts its row")

    if text_cell.loose_text:
        raise ConcordanceParseError(
            "CAL full-context text row has loose text between lexical links"
        )
    rendered_text = text_cell.text
    if not rendered_text:
        raise ConcordanceParseError("CAL full-context text row has no rendered text")
    tokens = tuple(
        TextToken(
            coordinate=item[0],
            word_index=item[1],
            text=item[2],
            lexical_url=item[3],
        )
        for item in parsed_tokens
    )
    return TextLine(
        coordinate=coordinate,
        display_coordinate=display_coordinate,
        text=rendered_text,
        tokens=tokens,
        comment_url=comment_url,
    )


def _parse_mandaic_plain_context_row(
    row: _TableRow, source_url: str, requested_target: str
) -> TextLine:
    coordinate_cell, text_cell = row.cells
    if text_cell.links or any(cell.unexpected_tags for cell in row.cells):
        raise ConcordanceParseError("CAL Mandaic plain context row has unexpected markup")
    display = coordinate_cell.text
    if _ID_RE.fullmatch(display) is None or not text_cell.text:
        raise ConcordanceParseError(
            "CAL Mandaic plain context row lacks a display coordinate or text"
        )

    # On observed unlinked Mandaic pages the display number is the full file-relative
    # suffix, even when the requested subtext selects part of that number (R-099).
    file_id = _full_context_file_id(source_url)
    displayed_identity = file_id + display
    coordinate: str | None = None
    comment_url: str | None = None
    if coordinate_cell.links:
        if len(coordinate_cell.links) != 1 or coordinate_cell.loose_text:
            raise ConcordanceParseError("CAL Mandaic plain context row has conflicting coordinates")
        comment = coordinate_cell.links[0]
        comment_url = _full_context_root_url(source_url, comment.href, "comment.php")
        params = parse_qs(urlsplit(comment_url).query, keep_blank_values=True)
        coordinate = _parse_kwic_coordinate(
            _single_query_value(params, "coord", "full-context comment"),
            "coordinate",
            file_id=file_id,
        )
        if set(params) != {"coord"} or coordinate != displayed_identity:
            raise ConcordanceParseError("CAL Mandaic plain context comment differs from its row")
    if row.marks_target:
        if displayed_identity != requested_target:
            raise ConcordanceParseError("CAL Mandaic plain context marks a different target")
        coordinate = requested_target
    return TextLine(
        coordinate=coordinate,
        display_coordinate=display,
        text=text_cell.text,
        tokens=(),
        comment_url=comment_url,
    )


# CAL links tokens through getlex.php, or through bablex.php for the Babylonian Talmud
# (R-049); each family has its own exact selector set.
_FULL_CONTEXT_LEXICAL_SELECTORS = {
    "getlex.php": frozenset({"coord", "word", "hasvariant"}),
    "bablex.php": frozenset({"coord", "word"}),
}


def _full_context_lexical_endpoint(link: _TableLink) -> str | None:
    return next(
        (name for name in _FULL_CONTEXT_LEXICAL_SELECTORS if _is_path(link.href, name)),
        None,
    )


def _is_full_context_lexical(link: _TableLink) -> bool:
    return _full_context_lexical_endpoint(link) is not None


def _parse_full_context_lexical_link(
    source_url: str,
    link: _TableLink,
) -> tuple[str, int, str, str]:
    endpoint = _full_context_lexical_endpoint(link)
    if endpoint is None:
        raise ConcordanceParseError("CAL full-context text cell has an unexpected link")
    lexical_url = _full_context_root_url(source_url, link.href, endpoint)
    query = parse_qs(urlsplit(lexical_url).query, keep_blank_values=True)
    if set(query) != _FULL_CONTEXT_LEXICAL_SELECTORS[endpoint]:
        raise ConcordanceParseError(
            "CAL full-context lexical link has unexpected or missing selectors"
        )
    coordinate = _parse_kwic_coordinate(
        _single_query_value(query, "coord", "full-context lexical coordinate"),
        "coordinate",
        file_id=_full_context_file_id(source_url),
    )
    word = _single_query_value(query, "word", "full-context lexical word")
    if not word.isascii() or not word.isdecimal():
        raise ConcordanceParseError("CAL full-context lexical word index is not decimal")
    if "hasvariant" in query:
        hasvariant = _single_query_value(query, "hasvariant", "full-context lexical hasvariant")
        if not hasvariant.isascii() or not hasvariant.isdecimal():
            raise ConcordanceParseError(
                "CAL full-context lexical hasvariant selector is not decimal"
            )
    return coordinate, int(word), link.text, lexical_url


def _parse_kwic_hits(response: CalResponse) -> tuple[KwicHit, ...]:
    """Parse the earlier table-row KWIC layout (strict compatibility fallback)."""

    parser = _TableHTMLParser()
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    hits: list[KwicHit] = []
    for row in parser.rows:
        links = [
            link
            for cell in row.cells
            for link in cell.links
            if _is_path(link.href, "get_a_kwicchapter.php")
        ]
        if not links:
            continue
        if len(links) != 1:
            raise ConcordanceParseError("CAL KWIC target row has multiple full-context links")
        link = links[0]
        context_parts = [
            cell.text
            for cell in row.cells
            if not any(candidate is link for candidate in cell.links) and cell.text
        ]
        if not context_parts:
            raise ConcordanceParseError("CAL KWIC target row has no rendered context")
        hits.append(
            _kwic_hit_from_link(
                response.url,
                href=link.href,
                link_text=link.text,
                context=_clean_text(" ".join(context_parts)),
            )
        )
    return tuple(hits)


_KWIC_SECTION_HEADER_RE = re.compile(r"^([0-9]+):$")
_KWIC_LINE_BREAK_TAGS = frozenset({"br", "hr", "p", "div", "tr", "table", "li"})


@dataclass(frozen=True, slots=True)
class _KwicTargetSegment:
    href: str
    section: str | None
    leading_text: str
    highlighted: tuple[str, ...]
    link_text_rtl: str = ""
    link_text_other: str = ""


@dataclass(slots=True)
class _OpenKwicTargetSegment:
    href: str
    section: str | None
    leading_text: str
    highlighted: list[str] = field(default_factory=list)
    link_text_rtl: list[str] = field(default_factory=list)
    link_text_other: list[str] = field(default_factory=list)


class _KwicTargetSegmentParser(HTMLParser):
    """Record structure the flattened line parser cannot see for BR-line KWIC targets.

    For each full-context link: the text before it on its line, the per-text section
    header (``<b>NNNN:</b>``) it appears under, and the ``<b>`` highlighted target
    token(s) on its line (R-028).
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.segments: list[_KwicTargetSegment] = []
        self._section: str | None = None
        self._line_text: list[str] = []
        self._open: _OpenKwicTargetSegment | None = None
        self._in_target_link = False
        self._bold_depth = 0
        self._bold_parts: list[str] = []
        self._bdo_dirs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _KWIC_LINE_BREAK_TAGS:
            self._end_line()
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            if _is_path(href, "get_a_kwicchapter.php"):
                if self._open is not None:
                    raise ConcordanceParseError("CAL KWIC target line has unexpected links")
                self._open = _OpenKwicTargetSegment(
                    href=href,
                    section=self._section,
                    leading_text="".join(self._line_text),
                )
                self._in_target_link = True
        elif tag == "bdo" and self._in_target_link:
            # The innermost BDO's direction applies; one without dir inherits it.
            inherited = self._bdo_dirs[-1] if self._bdo_dirs else "ltr"
            self._bdo_dirs.append((dict(attrs).get("dir") or inherited).lower())
        elif tag == "b":
            self._bold_depth += 1
            if self._bold_depth == 1:
                self._bold_parts = []
        elif (
            tag == "span"
            and self._open is not None
            and not self._in_target_link
            and "mono" in (dict(attrs).get("class") or "").split()
        ):
            # Dialect before/after lines start with a mono coordinate span; one after the
            # target link means a missing line break merged the next line into this one.
            raise ConcordanceParseError("CAL KWIC target line runs into another line")

    def handle_endtag(self, tag: str) -> None:
        if tag in _KWIC_LINE_BREAK_TAGS and tag not in {"br", "hr"}:
            self._end_line()
        elif tag == "bdo" and self._bdo_dirs:
            self._bdo_dirs.pop()
        elif tag == "a" and self._in_target_link:
            self._in_target_link = False
            self._bdo_dirs = []
        elif tag == "b" and self._bold_depth:
            self._bold_depth -= 1
            if self._bold_depth == 0:
                text = _clean_text("".join(self._bold_parts))
                if self._open is not None and not self._in_target_link:
                    self._open.highlighted.append(text)
                elif self._open is None and (header := _KWIC_SECTION_HEADER_RE.fullmatch(text)):
                    self._section = header.group(1)

    def handle_data(self, data: str) -> None:
        if self._bold_depth:
            self._bold_parts.append(data)
        if self._open is None:
            self._line_text.append(data)
        elif self._in_target_link:
            in_rtl = bool(self._bdo_dirs) and self._bdo_dirs[-1] == "rtl"
            target = self._open.link_text_rtl if in_rtl else self._open.link_text_other
            target.append(data)

    def close(self) -> None:
        super().close()
        self._end_line()

    def _end_line(self) -> None:
        if self._open is not None:
            self.segments.append(
                _KwicTargetSegment(
                    href=self._open.href,
                    section=self._open.section,
                    leading_text=self._open.leading_text,
                    highlighted=tuple(self._open.highlighted),
                    link_text_rtl=_clean_text("".join(self._open.link_text_rtl)),
                    link_text_other=_clean_text("".join(self._open.link_text_other)),
                )
            )
            self._open = None
        self._line_text = []


def _apply_kwic_target_structure(
    response: CalResponse,
    positioned_hits: tuple[tuple[int, KwicHit], ...],
    *,
    scope_kind: KwicScopeKind,
) -> tuple[tuple[int, KwicHit], ...]:
    """Cross-check BR-line hits against target-line structure and attach the target token."""

    parser = _KwicTargetSegmentParser()
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()
    if len(parser.segments) != len(positioned_hits):
        raise ConcordanceParseError("CAL KWIC target lines disagree with their links")
    checked: list[tuple[int, KwicHit]] = []
    for segment, (index, hit) in zip(parser.segments, positioned_hits, strict=True):
        url = _cal_navigation_url(response.url, segment.href, "get_a_kwicchapter.php")
        if url != hit.full_context_url:
            raise ConcordanceParseError("CAL KWIC target lines disagree with their links")
        if segment.leading_text.strip():
            raise ConcordanceParseError("CAL KWIC target line does not start with its coordinate")
        # Hebrew- and Syriac-script text KWIC writes the coordinate reversed inside
        # <BDO dir="rtl"> (R-051);
        # otherwise the link text is the coordinate itself.
        if segment.link_text_rtl:
            valid_link_text = (
                not segment.link_text_other and segment.link_text_rtl == hit.target_coordinate[::-1]
            )
        else:
            valid_link_text = segment.link_text_other == hit.target_coordinate
        if not valid_link_text:
            raise ConcordanceParseError("CAL KWIC target link text differs from its coordinate")
        if len(segment.highlighted) > 1:
            raise ConcordanceParseError("CAL KWIC target line has more than one highlight")
        if scope_kind is KwicScopeKind.TEXTS and segment.section != hit.file_id:
            raise ConcordanceParseError("CAL KWIC hit appears under another text's section")
        # CAL's highlight is kept as rendered. On some lines it marks a neighbouring word, is
        # empty, or is missing altogether (R-050); then there is no target text.
        target_text = segment.highlighted[0] if segment.highlighted else ""
        checked.append((index, replace(hit, target_text=target_text or None)))
    # CAL leaves a few lines unhighlighted, but pages with several hits have always
    # highlighted most of them; none at all means the markup changed (R-050).
    if len(checked) >= 2 and all(hit.target_text is None for _, hit in checked):
        raise ConcordanceParseError("CAL KWIC page highlights no target line")
    return tuple(checked)


def _parse_kwic_hit_lines(
    lines: Sequence[object],
    source_url: str,
) -> tuple[tuple[int, KwicHit], ...]:
    """Parse current BR-delimited KWIC target lines, keeping their line positions (R-028).

    A target line starts with its full-context link, whose text is the target coordinate;
    the per-hit context is CAL's rendered target line after that coordinate.
    """

    hits: list[tuple[int, KwicHit]] = []
    for index, line in enumerate(lines):
        links = tuple(getattr(line, "links", ()))
        if not any(_is_path(getattr(link, "href", ""), "get_a_kwicchapter.php") for link in links):
            continue
        if len(links) != 1:
            raise ConcordanceParseError("CAL KWIC target line has unexpected links")
        link = links[0]
        link_text = getattr(link, "text", "")
        text = getattr(line, "text", "")
        if not link_text or not text.startswith(link_text):
            raise ConcordanceParseError("CAL KWIC target line does not start with its coordinate")
        remainder = text[len(link_text) :]
        context = _clean_text(remainder)
        if not context:
            raise ConcordanceParseError("CAL KWIC target line has no rendered context")
        if not remainder[:1].isspace():
            raise ConcordanceParseError("CAL KWIC target line does not start with its coordinate")
        hits.append(
            (
                index,
                _kwic_hit_from_link(
                    source_url,
                    href=getattr(link, "href", ""),
                    link_text=link_text,
                    context=context,
                    # Checked against the <BDO dir="rtl"> markup in the target structure.
                    allow_reversed=True,
                ),
            )
        )
    return tuple(hits)


def _kwic_hit_from_link(
    source_url: str,
    *,
    href: str,
    link_text: str,
    context: str,
    allow_reversed: bool = False,
) -> KwicHit:
    full_context_url = _cal_navigation_url(source_url, href, "get_a_kwicchapter.php")
    query = parse_qs(urlsplit(full_context_url).query, keep_blank_values=True)
    file_id = _parse_decimal_id(_single_query_value(query, "file", "KWIC file"), "file_id")
    subtext_id = _optional_subtext_query_value(query, "sub")
    target = _parse_kwic_coordinate(
        _single_query_value(query, "target", "KWIC target"),
        "target_coordinate",
        file_id=file_id,
        subtext_id=subtext_id,
    )
    charset = _single_query_value(query, "cset", "KWIC charset")
    if charset not in _KWIC_CHARSETS:
        raise ConcordanceParseError("CAL KWIC target link has an unknown charset")
    if link_text != target and not (allow_reversed and link_text == target[::-1]):
        raise ConcordanceParseError("CAL KWIC target link text differs from its coordinate")
    return KwicHit(
        file_id=file_id,
        subtext_id=subtext_id,
        target_coordinate=target,
        context=context,
        full_context_url=full_context_url,
        charset=charset,
    )


@dataclass(frozen=True, slots=True)
class _DialectFormSummary:
    line_index: int
    lemma_key: str
    total: int


def _parse_unrendered_dialect_lines(
    lines: Sequence[object],
) -> tuple[tuple[int, str, str], ...]:
    """Preserve only CAL's exact bare unrenderable-hit diagnostic; no forged links."""

    found: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        message = getattr(line, "text", "")
        match = _DIALECT_UNRENDERED_RE.fullmatch(message)
        if match is None:
            continue
        coordinate = match.group(1)
        if len(coordinate) > _MAX_COORDINATE_LENGTH:
            raise ConcordanceParseError("CAL KWIC unrendered coordinate is too long")
        if getattr(line, "links", ()):
            raise ConcordanceParseError("CAL KWIC unrendered notice unexpectedly contains links")
        found.append((index, coordinate, message))
    return tuple(found)


def _parse_dialect_form_summaries(
    lines: Sequence[object],
    *,
    scope_selector: str,
) -> tuple[_DialectFormSummary, ...]:
    """Check per-form summaries and the grand total for a dialect or ordered Targum group."""

    summaries: list[_DialectFormSummary] = []
    grand_totals: list[int] = []
    for index, line in enumerate(lines):
        text = getattr(line, "text", "")
        if (found := _DIALECT_TOTAL_RE.fullmatch(text)) is not None:
            count, key, dialect = int(found.group(1)), found.group(2), found.group(3)
        elif (none := _DIALECT_FORM_NONE_RE.fullmatch(text)) is not None:
            count, key, dialect = 0, none.group(1), none.group(2)
        elif (grand := _DIALECT_GRAND_TOTAL_RE.fullmatch(text)) is not None:
            grand_totals.append(int(grand.group(1)))
            continue
        elif _DIALECT_UNRENDERED_RE.fullmatch(text) is not None:
            continue
        elif _DIALECT_SUMMARY_HINT_RE.search(text) is not None:
            raise ConcordanceParseError("CAL dialect KWIC has an unrecognized form summary")
        else:
            continue
        if dialect != scope_selector:
            raise ConcordanceParseError("CAL dialect KWIC total contradicts the request")
        summaries.append(
            _DialectFormSummary(
                line_index=index,
                lemma_key=_parse_form_lemma_key(key),
                total=count,
            )
        )

    keys = [summary.lemma_key for summary in summaries]
    if len(set(keys)) != len(keys):
        raise ConcordanceParseError("CAL dialect KWIC repeats a form summary")
    # CAL may omit the requested form and list only the forms it groups with it in this
    # dialect (D-014 amendment, #176); the result reports that as requested_form_listed.
    if len(grand_totals) > 1:
        raise ConcordanceParseError("CAL dialect KWIC repeats its grand total")
    if grand_totals and not summaries:
        raise ConcordanceParseError("CAL dialect KWIC grand total lacks form summaries")
    if grand_totals and grand_totals[0] != sum(summary.total for summary in summaries):
        raise ConcordanceParseError("CAL dialect KWIC grand total contradicts its forms")
    return tuple(summaries)


def _parse_form_lemma_key(value: str) -> str:
    try:
        return _parse_returned_lemma_key(value)
    except ConcordanceParseError as exc:
        raise ConcordanceParseError("CAL dialect KWIC summary has an invalid form key") from exc


def _assign_dialect_forms(
    summaries: tuple[_DialectFormSummary, ...],
    positioned_hits: tuple[tuple[int, KwicHit], ...] | None,
    table_hits: tuple[KwicHit, ...],
    positioned_unrendered: tuple[tuple[int, str, str], ...] = (),
) -> tuple[tuple[KwicHit, ...], tuple[KwicUnrenderedHit, ...]]:
    """Assign both rendered hits and CAL's unrendered diagnostics to their source forms."""

    if positioned_hits is None:
        # Old table pages have no source-line target positions to attribute diagnostics.
        if positioned_unrendered or len(summaries) != 1 or summaries[0].total != len(table_hits):
            raise ConcordanceParseError("CAL KWIC total does not match parsed target hits")
        return (
            tuple(replace(hit, form_lemma_key=summaries[0].lemma_key) for hit in table_hits),
            (),
        )

    assigned: list[KwicHit] = []
    unrendered: list[KwicUnrenderedHit] = []
    previous = -1
    for summary in summaries:
        owned = [hit for index, hit in positioned_hits if previous < index < summary.line_index]
        missing = [
            (coordinate, message)
            for index, coordinate, message in positioned_unrendered
            if previous < index < summary.line_index
        ]
        if len(owned) + len(missing) != summary.total:
            raise ConcordanceParseError(
                "CAL KWIC total does not match parsed target hits or CAL unrendered notices"
            )
        assigned.extend(replace(hit, form_lemma_key=summary.lemma_key) for hit in owned)
        unrendered.extend(
            KwicUnrenderedHit(
                coordinate=coordinate, message=message, form_lemma_key=summary.lemma_key
            )
            for coordinate, message in missing
        )
        previous = summary.line_index
    if any(index > previous for index, _ in positioned_hits) or any(
        index > previous for index, _, _ in positioned_unrendered
    ):
        raise ConcordanceParseError("CAL dialect KWIC hit follows the last form summary")
    return tuple(assigned), tuple(unrendered)


def _parse_kwic_total(lines: Sequence[object], scope_kind: KwicScopeKind) -> int:
    # Dialect pages with per-form summaries are handled before this point (R-028); what
    # remains is CAL's single "total examples: N" line for text scope or the earlier
    # dialect layout.
    totals = [
        match
        for line in lines
        if (match := _TOTAL_RE.fullmatch(getattr(line, "text", ""))) is not None
    ]
    if len(totals) != 1:
        if scope_kind is KwicScopeKind.TEXTS:
            raise ConcordanceParseError("CAL text-scoped KWIC lacks one unique total")
        raise ConcordanceParseError("CAL dialect KWIC lacks one unique total")
    return int(totals[0].group(1))


def _parse_empty_scopes(lines: Sequence[object], scope_ids: tuple[str, ...]) -> tuple[str, ...]:
    requested = set(scope_ids)
    empty: list[str] = []
    for line in lines:
        text = getattr(line, "text", "")
        match = _EMPTY_SCOPE_RE.fullmatch(text)
        if match is None:
            continue
        scope_id = match.group(1)
        if scope_id not in requested:
            raise ConcordanceParseError("CAL KWIC marks an unrequested scope as empty")
        if scope_id in empty:
            raise ConcordanceParseError("CAL KWIC repeats an empty-scope marker")
        empty.append(scope_id)
    return tuple(empty)


def _expected_kwic_heading(
    lemma_key: str,
    scope_kind: KwicScopeKind,
    scope_ids: tuple[str, ...],
) -> str:
    if scope_kind is KwicScopeKind.TEXTS:
        return f"Looking for {lemma_key} in dialect {' '.join(scope_ids)}"
    if len(scope_ids) != 1:
        raise ConcordanceParseError("CAL dialect KWIC requires one dialect scope")
    return f"Looking for {lemma_key} in {scope_ids[0]}"


def _cal_code_tet_spelling(lemma: str) -> str:
    """Write a lemma key's ṭ (``+``) as CAL's documented input-code letter ``T``.

    CAL echoes ``)s+l N`` as ``)sTl N`` in KWIC headings, and its text-scoped KWIC form
    drops ``+`` but finds ``T`` (R-091). Key suffixes never contain ``+``.
    """
    return lemma.replace("+", "T")


class _UndocumentedCapitalKeyError(CalInputError):
    pass


def _validate_kwic_lemma_key(value: str) -> tuple[str, str, str]:
    try:
        return _validate_lemma_key(value)
    except _UndocumentedCapitalKeyError as exc:
        raise CalInputError(
            f"{exc}; CAL's KWIC search forms drop such letters, so open the kwic_url of "
            "the cal_text_concordance row instead"
        ) from exc


def _validate_lemma_key(value: str, *, allow_cal_capitals: bool = False) -> tuple[str, str, str]:
    if not isinstance(value, str):
        raise CalInputError("lemma_key must be a string")
    candidate = value.strip(" ")
    if any(char.isspace() and char != " " for char in candidate):
        raise CalInputError("lemma_key may contain only ASCII spaces")
    if candidate.count(" ") != 1:
        raise CalInputError("lemma_key must contain one CAL lemma and one key suffix")
    lemma, suffix = candidate.rsplit(" ", 1)
    if not lemma or " " in lemma or _SUFFIX_RE.fullmatch(suffix) is None:
        raise CalInputError("lemma_key has an invalid CAL lemma/key-suffix structure")

    base_lemma = lemma
    if "#" in lemma:
        base_lemma, homograph = lemma.rsplit("#", 1)
        if (
            not base_lemma
            or "#" in base_lemma
            or not homograph.isascii()
            or not homograph.isdecimal()
            or homograph.startswith("0")
        ):
            raise CalInputError("lemma_key has an invalid CAL homograph suffix")
    if not allow_cal_capitals and any(char in _UNDOCUMENTED_KEY_CAPITALS for char in base_lemma):
        raise _UndocumentedCapitalKeyError(
            "lemma_key contains a capital letter outside CAL's documented cal_code letters"
        )
    if allow_cal_capitals:
        # Returned concordance rows only: CAL links some keys with capitals outside the
        # documented cal_code letters ("bwlbrK PN"). Only the observed C, K, M and N are
        # exempt; the rest of the key is still validated (R-045, R-072, R-095).
        stripped = "".join(char for char in base_lemma if char not in _OBSERVED_CAL_KEY_CAPITALS)
        if not stripped:
            raise CalInputError("lemma_key has no documented CAL letters")
        # A key using these capitals must keep a CAL consonant ("$M", ")hrN"); otherwise an
        # all-capital key such as "NAME" would pass as the vowel codes "AE" (R-095).
        if stripped != base_lemma and not any(char in _CAL_KEY_CONSONANTS for char in stripped):
            raise CalInputError("lemma_key has CAL capitals but no CAL consonant")
        base_lemma = stripped
    normalize_query(base_lemma, representation=InputRepresentation.CAL_CODE)
    return lemma, suffix, f"{lemma} {suffix}"


def _parse_returned_lemma_key(value: str, *, allow_cal_capitals: bool = False) -> str:
    try:
        _, _, canonical_key = _validate_lemma_key(value, allow_cal_capitals=allow_cal_capitals)
    except ValueError as exc:
        raise ConcordanceParseError("CAL concordance row contains an invalid lemma key") from exc
    if canonical_key != value:
        raise ConcordanceParseError("CAL concordance row lemma key is not canonical")
    return canonical_key


def _full_context_root_url(source_url: str, href: str, filename: str) -> str:
    resolved = urljoin(source_url, href)
    source = urlsplit(source_url)
    target = urlsplit(resolved)
    if (target.scheme, target.netloc) != (source.scheme, source.netloc):
        raise ConcordanceParseError("CAL full-context link points outside the CAL origin")
    if target.path != f"/{filename}":
        raise ConcordanceParseError("CAL full-context link has an unexpected target path")
    if target.fragment:
        raise ConcordanceParseError("CAL full-context link has an unexpected fragment")
    return resolved


def _cal_navigation_url(source_url: str, href: str, filename: str) -> str:
    resolved = urljoin(source_url, href)
    source = urlsplit(source_url)
    target = urlsplit(resolved)
    if (target.scheme, target.netloc) != (source.scheme, source.netloc):
        raise ConcordanceParseError("CAL navigation link points outside the CAL origin")
    if not _is_path(resolved, filename):
        raise ConcordanceParseError("CAL navigation link has an unexpected target path")
    return resolved


def _validate_decimal_id(value: str, name: str) -> str:
    if not isinstance(value, str) or _ID_RE.fullmatch(value) is None:
        raise CalInputError(f"{name} must be a CAL decimal identifier")
    return value


def _parse_decimal_id(value: str, name: str) -> str:
    if _ID_RE.fullmatch(value) is None:
        raise ConcordanceParseError(f"CAL returned a non-decimal {name}")
    return value


def _validate_subtext_id(value: str) -> str:
    if not _is_kwic_subtext_id(value):
        raise CalInputError(
            "subtext_id must be a CAL subtext id returned by a KWIC hit "
            "(one to eight ASCII letters or digits)"
        )
    return value


def _parse_subtext_id(value: str) -> str:
    if not _is_kwic_subtext_id(value):
        raise ConcordanceParseError("CAL returned a subtext_id outside the KWIC subtext contract")
    return value


def _is_kwic_subtext_id(value: object) -> bool:
    return is_cal_subtext_id(value) or (
        isinstance(value, str) and _KWIC_SUBTEXT_RE.fullmatch(value) is not None
    )


def _validate_kwic_target(value: str, *, file_id: str, subtext_id: str | None) -> str:
    if not isinstance(value, str) or not _is_kwic_coordinate(
        value, file_id=file_id, subtext_id=subtext_id
    ):
        raise CalInputError(
            "target_coordinate must be a CAL decimal identifier or the letter-bearing "
            "coordinate a KWIC hit returned for this file_id and subtext_id"
        )
    return value


def _parse_kwic_coordinate(
    value: str, name: str, *, file_id: str, subtext_id: str | None = None
) -> str:
    if not _is_kwic_coordinate(value, file_id=file_id, subtext_id=subtext_id):
        raise ConcordanceParseError(f"CAL returned an unsupported {name}")
    return value


def _is_kwic_coordinate(value: str, *, file_id: str, subtext_id: str | None) -> bool:
    """Decimal, or a letter-bearing coordinate under its own file+subtext prefix (R-074)."""

    if len(value) > _MAX_COORDINATE_LENGTH:
        return False
    if _ID_RE.fullmatch(value) is not None:
        # D-016 subtexts keep their decimal targets; a D-023 letter subtext cannot have one.
        return subtext_id is None or is_cal_subtext_id(subtext_id)
    prefix = file_id + (subtext_id or "")
    return (
        _ALPHANUMERIC_COORDINATE_RE.fullmatch(value) is not None
        and len(value) > len(prefix)
        and value.startswith(prefix)
    )


def _full_context_file_id(source_url: str) -> str:
    # Rows around the target can belong to other CAL line groups of the same file
    # (2235201A1 beside target 2235212A1), so row coordinates bind to the file id only.
    query = parse_qs(urlsplit(source_url).query, keep_blank_values=True)
    return _parse_decimal_id(_single_query_value(query, "file", "full-context file"), "file_id")


def _validate_text_ids(values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise CalInputError("text_ids must be a sequence of CAL decimal identifiers")
    normalized = tuple(_validate_decimal_id(value, "text_id") for value in values)
    if not 1 <= len(normalized) <= _MAX_TEXT_IDS:
        raise CalInputError(f"text_ids must contain between 1 and {_MAX_TEXT_IDS} identifiers")
    if len(set(normalized)) != len(normalized):
        raise CalInputError("text_ids must not contain duplicates")
    return normalized


def _script_charset(script: str, mapping: dict[str, str], operation: str) -> str:
    if not isinstance(script, str) or script not in mapping:
        choices = ", ".join(sorted(mapping))
        raise CalInputError(f"{operation} script must be one of: {choices}")
    return mapping[script]


def _single_query_value(
    query: dict[str, list[str]],
    key: str,
    label: str,
) -> str:
    values = query.get(key)
    if values is None or len(values) != 1 or not values[0]:
        raise ConcordanceParseError(f"CAL {label} parameter is missing or repeated")
    return values[0]


def _optional_decimal_query_value(
    query: dict[str, list[str]],
    key: str,
    name: str,
) -> str | None:
    values = query.get(key)
    if values is None:
        return None
    if len(values) != 1:
        raise ConcordanceParseError(f"CAL returned repeated {name} parameters")
    if not values[0]:
        return None
    return _parse_decimal_id(values[0], name)


def _optional_subtext_query_value(
    query: dict[str, list[str]],
    key: str,
) -> str | None:
    values = query.get(key)
    if values is None:
        return None
    if len(values) != 1:
        raise ConcordanceParseError("CAL returned repeated subtext_id parameters")
    if not values[0]:
        return None
    return _parse_subtext_id(values[0])


def _single_form_value(inputs: dict[str, list[str]], name: str) -> str:
    values = inputs.get(name)
    if values is None or len(values) != 1 or not values[0]:
        raise ConcordanceParseError(f"CAL dialect selector lacks one {name} value")
    return values[0]


def _is_path(href: str, filename: str) -> bool:
    return urlsplit(href).path.rsplit("/", 1)[-1] == filename


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _kwic_result(
    lemma_key: str,
    scope_kind: KwicScopeKind,
    page: KwicPage,
    provenance: ConcordanceProvenance,
) -> KwicResult:
    return KwicResult(
        lemma_key=lemma_key,
        scope_kind=scope_kind,
        scope_ids=provenance.scope_ids,
        total=page.total,
        hits=page.hits,
        empty_scope_ids=page.empty_scope_ids,
        provenance=provenance,
        forms=page.forms,
        unrendered_hits=page.unrendered_hits,
    )


def _concordance_lemma_to_dict(item: ConcordanceLemma) -> dict[str, object]:
    return {
        "frequency": item.frequency,
        "lemma_key": item.lemma_key,
        "label": item.label,
        "gloss": item.gloss,
        "kwic_url": item.kwic_url,
        "cal_reports_no_data": item.cal_reports_no_data,
    }


def _dialect_to_dict(item: KwicDialectRef) -> dict[str, object]:
    return {"dialect_id": item.dialect_id, "label": item.label}


def _hit_to_dict(item: KwicHit) -> dict[str, object]:
    return {
        "file_id": item.file_id,
        "subtext_id": item.subtext_id,
        "target_coordinate": item.target_coordinate,
        "context": item.context,
        "full_context_url": item.full_context_url,
        "charset": item.charset,
        "form_lemma_key": item.form_lemma_key,
        "target_text": item.target_text,
    }


def _form_to_dict(item: KwicForm) -> dict[str, object]:
    return {"lemma_key": item.lemma_key, "total": item.total}


def _text_token_to_dict(item: TextToken) -> dict[str, object]:
    return {
        "coordinate": item.coordinate,
        "word_index": item.word_index,
        "text": item.text,
        "lexical_url": item.lexical_url,
    }


def _text_line_to_dict(item: TextLine) -> dict[str, object]:
    return {
        "coordinate": item.coordinate,
        "display_coordinate": item.display_coordinate,
        "text": item.text,
        "tokens": [_text_token_to_dict(token) for token in item.tokens],
        "comment_url": item.comment_url,
    }


def _provenance_to_dict(item: ConcordanceProvenance) -> dict[str, object]:
    return {
        "source": item.source,
        "source_url": item.source_url,
        "retrieved_at": item.retrieved_at.isoformat(),
        "operation": item.operation,
        "lemma_key": item.lemma_key,
        "text_id": item.text_id,
        "scope_ids": list(item.scope_ids),
        "script": item.script,
    }


__all__ = [
    "ConcordanceLemma",
    "ConcordanceParseError",
    "ConcordanceProvenance",
    "ConcordanceService",
    "KwicDialectOptionsPage",
    "KwicDialectOptionsResult",
    "KwicDialectRef",
    "KwicForm",
    "KwicFullContextPage",
    "KwicFullContextResult",
    "KwicFullContextStatus",
    "KwicHit",
    "KwicPage",
    "KwicResult",
    "KwicUnrenderedHit",
    "KwicScopeKind",
    "TextConcordancePage",
    "TextConcordanceResult",
    "TextConcordanceStatus",
    "parse_kwic_dialect_options",
    "parse_kwic_full_context_page",
    "parse_kwic_result",
    "parse_text_concordance_page",
]
