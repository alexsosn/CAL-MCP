from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit

from cal_mcp.client import CalHttpClient, CalRequest, CalResponse
from cal_mcp.concordance import _cal_code_tet_spelling
from cal_mcp.errors import CalInputError, CalParseError
from cal_mcp.lemma_key import validate_lemma_key as _validate_lemma_key


class BibliographyParseError(CalParseError):
    """Raised when CAL bibliography markup no longer exposes required semantics."""


class BibliographyQueryKind(StrEnum):
    AUTHOR = "author"
    KEYWORD = "keyword"
    LEMMA = "lemma"


@dataclass(frozen=True, slots=True)
class BibliographyAuthorCandidate:
    value: str
    label: str


@dataclass(frozen=True, slots=True)
class BibliographyLink:
    label: str
    url: str
    query_kind: BibliographyQueryKind | None = None
    query_value: str | None = None


@dataclass(frozen=True, slots=True)
class BibliographyRecord:
    citation: str
    links: tuple[BibliographyLink, ...] = ()


@dataclass(frozen=True, slots=True)
class BibliographyAuthorOptionsPage:
    candidates: tuple[BibliographyAuthorCandidate, ...]
    empty_query: str | None = None


@dataclass(frozen=True, slots=True)
class BibliographyPage:
    heading: str
    records: tuple[BibliographyRecord, ...]


@dataclass(frozen=True, slots=True)
class BibliographyProvenance:
    source: str
    source_url: str
    retrieved_at: datetime
    operation: str
    original_query: str
    submitted_query: str


@dataclass(frozen=True, slots=True)
class BibliographyAuthorOptionsResult:
    prefix: str
    candidates: tuple[BibliographyAuthorCandidate, ...]
    provenance: BibliographyProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "prefix": self.prefix,
            "candidates": [_candidate_to_dict(item) for item in self.candidates],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class BibliographyResult:
    query_kind: BibliographyQueryKind
    query: str
    heading: str
    records: tuple[BibliographyRecord, ...]
    provenance: BibliographyProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "query_kind": self.query_kind.value,
            "query": self.query,
            "heading": self.heading,
            "records": [_record_to_dict(item) for item in self.records],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class BibliographyRecentResult:
    heading: str
    records: tuple[BibliographyRecord, ...]
    provenance: BibliographyProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "heading": self.heading,
            "records": [_record_to_dict(item) for item in self.records],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(slots=True)
class _OpenOption:
    value: str
    parts: list[str] = field(default_factory=list)


class _AuthorOptionsParser(HTMLParser):
    def __init__(self, source_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.source_url = source_url
        self.candidates: list[BibliographyAuthorCandidate] = []
        self.all_parts: list[str] = []
        self.target_forms = 0
        self.target_selects = 0
        self._in_target_form = False
        self._in_target_select = False
        self._open_option: _OpenOption | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            if self._in_target_form:
                raise BibliographyParseError("CAL bibliography contains nested author forms")
            action = attributes.get("action")
            if action and _is_expected_cal_target(self.source_url, action, "getbibauthor.php"):
                self.target_forms += 1
                self._in_target_form = True
            return
        if tag == "select" and self._in_target_form:
            if attributes.get("name") == "myauthor":
                self.target_selects += 1
                self._in_target_select = True
            return
        if tag == "option" and self._in_target_select:
            if self._open_option is not None:
                raise BibliographyParseError("CAL bibliography contains nested author options")
            value = attributes.get("value")
            if value is None:
                raise BibliographyParseError("CAL bibliography author option has no value")
            self._open_option = _OpenOption(value=value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self._open_option is not None:
            value = _returned_single_line(self._open_option.value, "author option value")
            label = _clean_text("".join(self._open_option.parts))
            if not label:
                raise BibliographyParseError("CAL bibliography author option has no label")
            self.candidates.append(BibliographyAuthorCandidate(value=value, label=label))
            self._open_option = None
            return
        if tag == "select" and self._in_target_select:
            if self._open_option is not None:
                raise BibliographyParseError("CAL bibliography author option is incomplete")
            self._in_target_select = False
            return
        if tag == "form" and self._in_target_form:
            if self._in_target_select or self._open_option is not None:
                raise BibliographyParseError("CAL bibliography author selector is incomplete")
            self._in_target_form = False

    def handle_data(self, data: str) -> None:
        self.all_parts.append(data)
        if self._open_option is not None:
            self._open_option.parts.append(data)


@dataclass(slots=True)
class _OpenRecordLink:
    href: str
    parts: list[str] = field(default_factory=list)


@dataclass(slots=True)
class _RecordBuilder:
    citation_parts: list[str] = field(default_factory=list)
    links: list[BibliographyLink] = field(default_factory=list)
    open_link: _OpenRecordLink | None = None


@dataclass(slots=True)
class _CardBuilder:
    """One result ``div.card``.

    Current CAL pages put every record in one card as ``<p>`` elements (R-029); the
    earlier layout used one card per record. ``loose`` collects content outside ``<p>``.
    """

    div_depth: int = 1
    loose: _RecordBuilder = field(default_factory=_RecordBuilder)
    paragraph: _RecordBuilder | None = None
    has_paragraphs: bool = False
    has_legacy_document: bool = False


class _BibliographyHTMLParser(HTMLParser):
    def __init__(self, source_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.source_url = source_url
        self.headings: list[str] = []
        self.records: list[BibliographyRecord] = []
        self.all_parts: list[str] = []
        self._heading_parts: list[str] | None = None
        self._card: _CardBuilder | None = None
        self._title_depth = 0
        self.has_pagination_control = False

    @property
    def incomplete(self) -> bool:
        return self._card is not None or self._heading_parts is not None

    def _current_record(self) -> _RecordBuilder | None:
        if self._card is None:
            return None
        return self._card.paragraph if self._card.paragraph is not None else self._card.loose

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            self.has_pagination_control = True
        if tag in {"a", "link"}:
            rel = (attributes.get("rel") or "").lower().split()
            href = attributes.get("href") or ""
            query = parse_qs(urlsplit(href).query, keep_blank_values=True)
            if (
                "next" in rel
                or "prev" in rel
                or (set(query) & {"page", "offset", "cursor", "start", "limit"})
            ):
                self.has_pagination_control = True
        if self._card is not None and tag in _LEGACY_DOCUMENT_TAGS:
            self._card.has_legacy_document = True
        if tag == "title":
            # Document metadata (the page <title> and CAL's embedded legacy <TITLE>); it is
            # never record content, so a title inside a record is drift.
            if self._card is not None and self._card.paragraph is not None:
                raise BibliographyParseError("CAL bibliography record contains title metadata")
            self._title_depth += 1
            return
        if tag == "h1":
            if self._heading_parts is not None:
                raise BibliographyParseError("CAL bibliography contains nested headings")
            self._heading_parts = []
            return

        if tag == "div":
            classes = set((attributes.get("class") or "").split())
            if self._card is None and "card" in classes:
                self._card = _CardBuilder()
            elif self._card is not None:
                self._card.div_depth += 1
            return

        if tag == "p" and self._card is not None:
            if self._card.paragraph is not None:
                raise BibliographyParseError("CAL bibliography contains nested records")
            if self._card.loose.open_link is not None:
                raise BibliographyParseError("CAL bibliography record link is incomplete")
            self._card.paragraph = _RecordBuilder()
            self._card.has_paragraphs = True
            return

        record = self._current_record()
        if tag == "a" and record is not None:
            if record.open_link is not None:
                raise BibliographyParseError("CAL bibliography contains nested record links")
            link_href = attributes.get("href")
            if link_href is None or not link_href.strip():
                raise BibliographyParseError("CAL bibliography record link has no target")
            record.open_link = _OpenRecordLink(href=link_href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            if self._title_depth:
                self._title_depth -= 1
            return
        if tag == "h1" and self._heading_parts is not None:
            heading = _clean_text("".join(self._heading_parts))
            if heading:
                self.headings.append(heading)
            self._heading_parts = None
            return

        record = self._current_record()
        if tag == "a" and record is not None and record.open_link is not None:
            label = _clean_text("".join(record.open_link.parts))
            href = record.open_link.href
            record.open_link = None
            if not label and _is_empty_placeholder_link(self.source_url, href):
                # CAL renders an empty lemma/keyword list entry as a link whose label and
                # query value are empty or whitespace-only; it carries no data (R-029).
                return
            record.links.append(_parse_bibliography_link(self.source_url, href, label))
            return

        if tag == "p" and self._card is not None:
            if self._card.paragraph is None:
                raise BibliographyParseError("CAL bibliography record markup is unbalanced")
            self.records.append(_finish_record(self._card.paragraph))
            self._card.paragraph = None
            return

        if tag == "div" and self._card is not None:
            self._card.div_depth -= 1
            if self._card.div_depth == 0:
                self._finish_card(self._card)
                self._card = None

    def handle_data(self, data: str) -> None:
        self.all_parts.append(data)
        if self._title_depth:
            return
        if self._heading_parts is not None:
            self._heading_parts.append(data)
        record = self._current_record()
        if record is None:
            return
        if record.open_link is not None:
            record.open_link.parts.append(data)
        else:
            record.citation_parts.append(data)

    def _finish_card(self, card: _CardBuilder) -> None:
        if card.paragraph is not None:
            raise BibliographyParseError("CAL bibliography record is incomplete")
        loose_text = _clean_text("".join(card.loose.citation_parts))
        if card.has_paragraphs:
            if loose_text or card.loose.links or card.loose.open_link is not None:
                raise BibliographyParseError(
                    "CAL bibliography card has content outside its records"
                )
            return
        if (
            not card.loose.links
            and card.loose.open_link is None
            and _EMPTY_RESULT_RE.fullmatch(loose_text) is not None
        ):
            # Current layout: the explicit no-data marker sits alone inside the card.
            return
        if card.has_legacy_document:
            # CAL's embedded legacy result document delimits records only with <p>; without
            # them, record boundaries are lost and must not be merged into one record.
            raise BibliographyParseError(
                "CAL bibliography legacy result document has no record boundaries"
            )
        # Earlier layout: one card per record.
        self.records.append(_finish_record(card.loose))


def _finish_record(record: _RecordBuilder) -> BibliographyRecord:
    if record.open_link is not None:
        raise BibliographyParseError("CAL bibliography record link is incomplete")
    citation = _clean_text("".join(record.citation_parts))
    if not citation:
        raise BibliographyParseError("CAL bibliography record has no citation text")
    return BibliographyRecord(citation=citation, links=tuple(record.links))


def _is_empty_placeholder_link(source_url: str, href: str) -> bool:
    target = urlsplit(urljoin(source_url, href))
    source = urlsplit(source_url)
    if (target.scheme, target.netloc) != (source.scheme, source.netloc) or target.fragment:
        return False
    if target.path.lstrip("/") not in _QUERY_ENDPOINTS:
        return False
    query = parse_qs(target.query, keep_blank_values=True)
    values = query.get("myauthor")
    # Observed placeholders: ``myauthor=`` and ``myauthor=%0A`` (a lone newline).
    return (
        set(query) == {"myauthor"}
        and values is not None
        and len(values) == 1
        and (not values[0].strip())
    )


_LEGACY_DOCUMENT_TAGS = frozenset({"html", "body", "title", "font", "hr"})
_EMPTY_RESULT_RE = re.compile(
    r"\bNO\s+data\s+FOR\s+(.+?)\s+ARE\s+CURRENTLY\s+STORED\b",
    re.I,
)
_AUTHOR_EMPTY_RE = re.compile(r"\bNo\s+authors\s+found\s+matching\s+(.+?)\s*\.", re.I)
_QUERY_ENDPOINTS = {
    "getbibauthor.php": BibliographyQueryKind.AUTHOR,
    "getbibsigla.php": BibliographyQueryKind.KEYWORD,
    "getbiblemma.php": BibliographyQueryKind.LEMMA,
}
_AUTHOR_MAX_LENGTH = 160
_KEYWORD_MAX_LENGTH = 128
_LEMMA_MAX_LENGTH = 128
_RESULT_HEADING_PREFIX = "CAL Bibliography for "
# getbiblemma.php echoes "$" and "(" in the submitted key backslash-escaped (R-075).
_LEMMA_ECHO_ESCAPES = str.maketrans({"$": "\\$", "(": "\\("})


def parse_author_options_page(response: CalResponse) -> BibliographyAuthorOptionsPage:
    parser = _AuthorOptionsParser(response.url)
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()

    if parser._open_option is not None or parser._in_target_select or parser._in_target_form:
        raise BibliographyParseError("CAL bibliography author selector is incomplete")

    page_text = _clean_text(" ".join(parser.all_parts))
    empty_match = _AUTHOR_EMPTY_RE.search(page_text)
    if empty_match is not None:
        if parser.candidates or parser.target_forms or parser.target_selects:
            raise BibliographyParseError(
                "CAL bibliography author page contradicts its no-match marker"
            )
        empty_query = _returned_single_line(empty_match.group(1), "author no-match query")
        return BibliographyAuthorOptionsPage(candidates=(), empty_query=empty_query)

    if parser.target_forms != 1 or parser.target_selects != 1 or not parser.candidates:
        raise BibliographyParseError(
            "CAL bibliography author page lacks one recognizable result selector"
        )
    values = [candidate.value for candidate in parser.candidates]
    if len(set(values)) != len(values):
        raise BibliographyParseError("CAL bibliography author selector repeats a candidate value")
    return BibliographyAuthorOptionsPage(candidates=tuple(parser.candidates))


def parse_bibliography_page(response: CalResponse) -> BibliographyPage:
    parser = _BibliographyHTMLParser(response.url)
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()

    if parser.incomplete:
        raise BibliographyParseError("CAL bibliography page contains incomplete semantic markup")

    headings = [
        heading for heading in parser.headings if heading.startswith(_RESULT_HEADING_PREFIX)
    ]
    if len(headings) != 1:
        raise BibliographyParseError("CAL bibliography page lacks one recognizable result heading")

    heading = headings[0]
    heading_query = heading.removeprefix(_RESULT_HEADING_PREFIX)
    page_text = _clean_text(" ".join(parser.all_parts))
    empty_match = _EMPTY_RESULT_RE.search(page_text)
    explicit_empty = empty_match is not None
    if empty_match is not None:
        empty_query = _clean_text(empty_match.group(1))
        if empty_query != heading_query:
            raise BibliographyParseError(
                "CAL bibliography no-data marker contradicts its result heading"
            )
    if explicit_empty and parser.records:
        raise BibliographyParseError("CAL bibliography page contradicts its no-data marker")
    if not explicit_empty and not parser.records:
        raise BibliographyParseError(
            "CAL bibliography page contains neither records nor explicit no-data"
        )
    return BibliographyPage(heading=heading, records=tuple(parser.records))


def parse_recent_bibliography_page(response: CalResponse) -> BibliographyPage:
    """Read CAL's complete recent-bibliography snapshot without inferring year groups."""
    parser = _BibliographyHTMLParser(response.url)
    parser.feed(response.body.decode("utf-8", errors="replace"))
    parser.close()

    if parser.incomplete:
        raise BibliographyParseError("CAL recent bibliography contains incomplete semantic markup")
    if parser.headings != ["CAL Recent Bibliography"]:
        raise BibliographyParseError("CAL recent bibliography lacks one recognizable heading")
    if parser.has_pagination_control:
        raise BibliographyParseError("CAL recent bibliography exposes unsupported pagination")
    if _EMPTY_RESULT_RE.search(_clean_text(" ".join(parser.all_parts))) is not None:
        raise BibliographyParseError("CAL recent bibliography has no researched empty state")
    if not parser.records:
        raise BibliographyParseError("CAL recent bibliography contains no recognizable records")
    return BibliographyPage(heading=parser.headings[0], records=tuple(parser.records))


class BibliographyService:
    def __init__(self, client: CalHttpClient) -> None:
        self._client = client

    async def recent(self) -> BibliographyRecentResult:
        result = await self._client.fetch(
            CalRequest(method="GET", path="getrecentbib.php"),
            parser=parse_recent_bibliography_page,
            cache_namespace="bibliography-recent-v1",
        )
        return BibliographyRecentResult(
            heading=result.value.heading,
            records=result.value.records,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                operation="bibliography_recent",
                original_query="",
                submitted_query="",
            ),
        )

    async def authors(self, prefix: str) -> BibliographyAuthorOptionsResult:
        submitted = _prepare_single_line(prefix, "prefix", max_length=6)

        def parse(response: CalResponse) -> BibliographyAuthorOptionsPage:
            # Checked inside the parser so the error names the CAL page and is never cached.
            page = parse_author_options_page(response)
            if page.empty_query is not None and page.empty_query != submitted:
                raise BibliographyParseError(
                    "CAL bibliography author no-match marker does not match the submitted prefix"
                )
            return page

        result = await self._client.fetch(
            CalRequest(
                method="POST",
                path="browsenames.php",
                data=(("first3", submitted),),
            ),
            parser=parse,
            cache_namespace="bibliography-authors-v1",
        )
        return BibliographyAuthorOptionsResult(
            prefix=submitted,
            candidates=result.value.candidates,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                operation="bibliography_authors",
                original_query=prefix,
                submitted_query=submitted,
            ),
        )

    async def author(self, author: str) -> BibliographyResult:
        submitted = _prepare_single_line(author, "author", max_length=_AUTHOR_MAX_LENGTH)
        return await self._result(
            query_kind=BibliographyQueryKind.AUTHOR,
            submitted=submitted,
            original=author,
            path="getbibauthor.php",
            operation="bibliography_author",
            cache_namespace="bibliography-author-v1",
        )

    async def keyword(self, keyword: str) -> BibliographyResult:
        submitted = _prepare_single_line(keyword, "keyword", max_length=_KEYWORD_MAX_LENGTH)
        return await self._result(
            query_kind=BibliographyQueryKind.KEYWORD,
            submitted=submitted,
            original=keyword,
            path="getbibsigla.php",
            operation="bibliography_keyword",
            cache_namespace="bibliography-keyword-v1",
        )

    async def lemma(self, lemma_key: str) -> BibliographyResult:
        submitted = _prepare_single_line(lemma_key, "lemma_key", max_length=_LEMMA_MAX_LENGTH)
        _, _, canonical_key = _validate_lemma_key(submitted)
        return await self._result(
            query_kind=BibliographyQueryKind.LEMMA,
            submitted=canonical_key,
            original=lemma_key,
            path="getbiblemma.php",
            operation="bibliography_lemma",
            cache_namespace="bibliography-lemma-v1",
        )

    async def _result(
        self,
        *,
        query_kind: BibliographyQueryKind,
        submitted: str,
        original: str,
        path: str,
        operation: str,
        cache_namespace: str,
    ) -> BibliographyResult:
        echoes = {submitted}
        if query_kind is BibliographyQueryKind.LEMMA:
            echoes.add(_cal_code_tet_spelling(submitted))
            echoes |= {echo.translate(_LEMMA_ECHO_ESCAPES) for echo in echoes}
        expected_headings = {f"{_RESULT_HEADING_PREFIX}{echo}" for echo in echoes}

        def parse(response: CalResponse) -> BibliographyPage:
            page = parse_bibliography_page(response)
            if page.heading not in expected_headings:
                raise BibliographyParseError(
                    "CAL bibliography result heading does not match the submitted query"
                )
            return page

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path=path,
                params=(("myauthor", submitted),),
            ),
            parser=parse,
            cache_namespace=cache_namespace,
        )
        return BibliographyResult(
            query_kind=query_kind,
            query=submitted,
            heading=result.value.heading,
            records=result.value.records,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                operation=operation,
                original_query=original,
                submitted_query=submitted,
            ),
        )


def _parse_bibliography_link(source_url: str, href: str, label: str) -> BibliographyLink:
    if not label:
        raise BibliographyParseError("CAL bibliography record link has no label")
    resolved = urljoin(source_url, href)
    source = urlsplit(source_url)
    target = urlsplit(resolved)
    if (target.scheme, target.netloc) != (source.scheme, source.netloc):
        raise BibliographyParseError("CAL bibliography record link points outside the CAL origin")

    filename = target.path.rsplit("/", 1)[-1]
    query_kind = _QUERY_ENDPOINTS.get(filename)
    if query_kind is None:
        return BibliographyLink(label=label, url=resolved)

    if href != href.strip() or any(ord(char) < 32 or ord(char) == 127 for char in href):
        raise BibliographyParseError("CAL bibliography navigation link has raw whitespace")

    # URL joining can silently erase dot segments or an unrecognized directory.
    # A typed follow-up is supported only for CAL's observed root-level handlers.
    raw_path = urlsplit(href).path
    if target.path != f"/{filename}" or raw_path not in (filename, f"/{filename}"):
        raise BibliographyParseError("CAL bibliography navigation link has a noncanonical path")
    if target.fragment:
        raise BibliographyParseError("CAL bibliography navigation link has an unsupported fragment")

    if re.search(r"%(?![0-9A-Fa-f]{2})", target.query):
        raise BibliographyParseError(
            "CAL bibliography navigation link has invalid percent encoding"
        )
    try:
        params = parse_qs(
            target.query,
            keep_blank_values=True,
            strict_parsing=True,
            errors="strict",
        )
    except ValueError as exc:
        raise BibliographyParseError(
            "CAL bibliography navigation link has invalid query encoding"
        ) from exc
    values = params.get("myauthor")
    if set(params) != {"myauthor"} or values is None or len(values) != 1:
        raise BibliographyParseError("CAL bibliography navigation link has invalid query semantics")
    query_value = _returned_single_line(values[0], "bibliography query value")
    return BibliographyLink(
        label=label,
        url=resolved,
        query_kind=query_kind,
        query_value=query_value,
    )


def _is_expected_cal_target(source_url: str, href: str, filename: str) -> bool:
    resolved = urljoin(source_url, href)
    source = urlsplit(source_url)
    target = urlsplit(resolved)
    return (target.scheme, target.netloc) == (source.scheme, source.netloc) and target.path.rsplit(
        "/", 1
    )[-1] == filename


def _prepare_single_line(value: str, name: str, *, max_length: int) -> str:
    if not isinstance(value, str):
        raise CalInputError(f"{name} must be a string")
    candidate = value.strip(" ")
    if not candidate:
        raise CalInputError(f"{name} must not be empty")
    if len(candidate) > max_length:
        raise CalInputError(f"{name} must not exceed {max_length} characters")
    if _contains_forbidden_control(candidate):
        raise CalInputError(f"{name} must be a single-line value")
    return candidate


def _returned_single_line(value: str, name: str) -> str:
    candidate = value.strip(" ")
    if not candidate or _contains_forbidden_control(candidate):
        raise BibliographyParseError(f"CAL returned an invalid {name}")
    return candidate


def _contains_forbidden_control(value: str) -> bool:
    return any(
        (char.isspace() and char != " ") or ord(char) < 32 or ord(char) == 127 for char in value
    )


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _make_provenance(
    source_url: str,
    retrieved_at: datetime,
    *,
    operation: str,
    original_query: str,
    submitted_query: str,
) -> BibliographyProvenance:
    return BibliographyProvenance(
        source="CAL",
        source_url=source_url,
        retrieved_at=retrieved_at,
        operation=operation,
        original_query=original_query,
        submitted_query=submitted_query,
    )


def _candidate_to_dict(candidate: BibliographyAuthorCandidate) -> dict[str, object]:
    return {"value": candidate.value, "label": candidate.label}


def _link_to_dict(link: BibliographyLink) -> dict[str, object]:
    return {
        "label": link.label,
        "url": link.url,
        "query_kind": link.query_kind.value if link.query_kind is not None else None,
        "query_value": link.query_value,
    }


def _record_to_dict(record: BibliographyRecord) -> dict[str, object]:
    return {
        "citation": record.citation,
        "links": [_link_to_dict(item) for item in record.links],
    }


def _provenance_to_dict(provenance: BibliographyProvenance) -> dict[str, object]:
    return {
        "source": provenance.source,
        "source_url": provenance.source_url,
        "retrieved_at": provenance.retrieved_at.isoformat(),
        "operation": provenance.operation,
        "original_query": provenance.original_query,
        "submitted_query": provenance.submitted_query,
    }
