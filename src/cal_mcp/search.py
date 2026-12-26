from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from html.parser import HTMLParser
from types import MappingProxyType

from cal_mcp.client import CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError, CalParseError, CalRejectedInputError
from cal_mcp.lexicon import (
    LemmaRef,
    _is_lemma_entry_href,
    _kwic_hints,
    _lemma_key_from_href,
    _lemma_to_dict,
    _parse_lemma_header,
    _parse_lines,
    _parse_row_lemma_header,
    _split_trailing_parenthetical,
)

_GLOSS_EMPTY_MARKER = "there are no glosses with the word:"
# Modern words can match a few unrelated or doubtful glosses (R-138), so short lists get it too.
_GLOSS_SEARCH_HINT_MAX_MATCHES = 5
# Gloss-search rows may start with "<CAL key> ⟹" when CAL repeats a lemma behind a redirect
# (R-062). The legacy "<alias> →" form keeps its earlier alias meaning.
_GLOSS_REDIRECT_ARROW = "\u27f9"
_GLOSS_ALIAS_ARROW = "\u2192"
_GLOSS_SPAN_RE = re.compile(r"<span\s+class=\"gloss\"", re.IGNORECASE)
_CITATION_EMPTY_MARKER = "there are no citations with the word:"
_CITATION_REJECTED_RE = re.compile(r'"(.*?)" is not a valid search string')
_CITATION_PARTS_RE = re.compile(r"\s+:\s*")
_CITATION_ROW_MARKER_RE = re.compile(
    r"<div\s+class=\"[^\"]*(?<![\w-])citation-row(?![\w-])", re.IGNORECASE
)


class SearchParseError(CalParseError):
    """Raised when a CAL English-search page no longer exposes required semantics."""


class GlossField(StrEnum):
    ALCHEMY = "alchemy"
    ANATOMY = "anatomy"
    ARCHITECTURE = "architecture"
    ASTRONOMY = "astronomy"
    BOTANY = "botany"
    CANTILLATION = "cantillation"
    CHEMISTRY = "chemistry"
    GEOGRAPHY = "geography"
    GEOLOGY = "geology"
    GEOMETRY = "geometry"
    GRAMMAR = "grammar"
    LITURGY = "liturgy"
    LOGIC = "logic"
    MAGIC = "magic"
    MATHEMATICS = "mathematics"
    MEDICINE = "medicine"
    MUSIC = "music"
    PHILOSOPHY = "philosophy"
    TOPOGRAPHY = "topography"
    ZOOLOGY = "zoology"


@dataclass(frozen=True, slots=True)
class _GlossFieldConfig:
    label: str
    token: str


_GLOSS_FIELD_CONFIG = MappingProxyType(
    {
        GlossField.ALCHEMY: _GlossFieldConfig("alchemy", "(alchem"),
        GlossField.ANATOMY: _GlossFieldConfig("anatomy", "(anat"),
        GlossField.ARCHITECTURE: _GlossFieldConfig("architecture", "(arch"),
        GlossField.ASTRONOMY: _GlossFieldConfig("astronomy", "(astron"),
        GlossField.BOTANY: _GlossFieldConfig("botany, flora", "(bot"),
        GlossField.CANTILLATION: _GlossFieldConfig("cantillation", "(cantill"),
        GlossField.CHEMISTRY: _GlossFieldConfig("chemistry", "(chem"),
        GlossField.GEOGRAPHY: _GlossFieldConfig("geography", "(geog"),
        GlossField.GEOLOGY: _GlossFieldConfig("geology, gemology", "(geol"),
        GlossField.GEOMETRY: _GlossFieldConfig("geometry", "(geom"),
        GlossField.GRAMMAR: _GlossFieldConfig("grammar", "(gram"),
        GlossField.LITURGY: _GlossFieldConfig("liturgy", "(liturg"),
        GlossField.LOGIC: _GlossFieldConfig("logic", "(logic"),
        GlossField.MAGIC: _GlossFieldConfig("magic", "(magic"),
        GlossField.MATHEMATICS: _GlossFieldConfig("mathematics", "(math"),
        GlossField.MEDICINE: _GlossFieldConfig("medicine", "(med"),
        GlossField.MUSIC: _GlossFieldConfig("music", "(music"),
        GlossField.PHILOSOPHY: _GlossFieldConfig("philosophy", "(philos"),
        GlossField.TOPOGRAPHY: _GlossFieldConfig("topography", "(topog"),
        GlossField.ZOOLOGY: _GlossFieldConfig("zoology, fauna", "(zool"),
    }
)


@dataclass(frozen=True, slots=True)
class SearchProvenance:
    source: str
    source_url: str
    retrieved_at: datetime
    original_query: str
    submitted_query: str
    search_kind: str


@dataclass(frozen=True, slots=True)
class GlossSearchMatch:
    lemma: LemmaRef
    cross_reference_from: str | None = None


@dataclass(frozen=True, slots=True)
class GlossSearchPage:
    matches: tuple[GlossSearchMatch, ...]


@dataclass(frozen=True, slots=True)
class CitationSearchHit:
    lemma: LemmaRef | None
    lexical_context: str | None
    reference: str
    source_text: str
    translation: str | None


@dataclass(frozen=True, slots=True)
class CitationSearchPage:
    hits: tuple[CitationSearchHit, ...]


def _gloss_search_hint(*, found: bool, all_glosses: bool) -> str:
    opening = "Few CAL glosses matched" if found else "No CAL gloss matched"
    widen = (
        ""
        if all_glosses
        else "first repeat this search with all_glosses=true, because CAL's primary index omits "
        "some lemmas; then "
    )
    return (
        f"CAL-MCP note: {opening} this search. This is not evidence that the meaning is "
        "unattested or that the list is complete, because CAL may gloss it with another word. "
        f"If the meaning you want is missing, {widen}try a synonym, an older or Latin name, or a "
        "broader word, one search at a time and two or three in all, and tell the user which "
        "words you chose."
    )


@dataclass(frozen=True, slots=True)
class GlossSearchResult:
    matches: tuple[GlossSearchMatch, ...]
    all_glosses: bool
    provenance: SearchProvenance

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "matches": [_gloss_match_to_dict(item) for item in self.matches],
            "all_glosses": self.all_glosses,
            "provenance": _provenance_to_dict(self.provenance),
        }
        if len(self.matches) <= _GLOSS_SEARCH_HINT_MAX_MATCHES:
            payload["search_hint"] = _gloss_search_hint(
                found=bool(self.matches), all_glosses=self.all_glosses
            )
        return payload


@dataclass(frozen=True, slots=True)
class GlossFieldSearchResult:
    field: GlossField
    label: str
    matches: tuple[GlossSearchMatch, ...]
    provenance: SearchProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "field": self.field.value,
            "label": self.label,
            "matches": [_gloss_match_to_dict(item) for item in self.matches],
            "provenance": _provenance_to_dict(self.provenance),
        }


@dataclass(frozen=True, slots=True)
class CitationTextSearchResult:
    hits: tuple[CitationSearchHit, ...]
    provenance: SearchProvenance

    def to_dict(self) -> dict[str, object]:
        return {
            "hits": [_citation_hit_to_dict(item) for item in self.hits],
            "provenance": _provenance_to_dict(self.provenance),
        }


def parse_gloss_search_page(response: CalResponse) -> GlossSearchPage:
    text = response.body.decode("utf-8", errors="replace")
    if _GLOSS_EMPTY_MARKER in text.lower():
        return GlossSearchPage(matches=())
    lines = _parse_lines(response)
    matches: list[GlossSearchMatch] = []
    for index, line in enumerate(lines):
        lemma_links = [link for link in line.links if _is_lemma_entry_href(link.href)]
        if not lemma_links:
            continue
        if len(lemma_links) != 1:
            raise SearchParseError("CAL gloss search row has more than one lemma link")
        link = lemma_links[0]
        lemma_key = _lemma_key_from_href(link.href)
        if lemma_key is None:
            raise SearchParseError("CAL gloss search row is missing a usable lemma key")
        parsed = _parse_row_lemma_header(link, lemma_key=lemma_key)
        if parsed is None:
            raise SearchParseError("CAL gloss search row is missing a recognizable lemma header")
        link_start = line.text.find(link.text) if link.text else -1
        if link_start < 0:
            raise SearchParseError("CAL gloss search row does not render its lemma link text")
        if line.text[link_start + len(link.text) :].strip():
            raise SearchParseError("CAL gloss search row has unrecognized text after its lemma")
        cross_reference_from, aliases = _parse_gloss_row_prefix(line.text[:link_start].strip())

        gloss = parsed.gloss
        for next_line in lines[index + 1 :]:
            if any(_lemma_key_from_href(item.href) is not None for item in next_line.links):
                break
            if next_line.text:
                gloss = next_line.text
                break

        matches.append(
            GlossSearchMatch(
                lemma=LemmaRef(
                    lemma_key=parsed.lemma_key,
                    headwords=parsed.headwords,
                    pronunciation=parsed.pronunciation,
                    part_of_speech=parsed.part_of_speech,
                    gloss=gloss,
                    aliases=aliases,
                ),
                cross_reference_from=cross_reference_from,
            )
        )
    if not matches:
        raise SearchParseError("CAL gloss search page has no recognizable results")
    # Each CAL row renders its gloss in one span.gloss; a row without one must not borrow the
    # next rendered text (for example CAL's footer) as its gloss.
    if len(_GLOSS_SPAN_RE.findall(text)) != len(matches):
        raise SearchParseError("CAL gloss search rows and rendered glosses do not correspond")
    return GlossSearchPage(matches=tuple(matches))


def _parse_gloss_row_prefix(prefix: str) -> tuple[str | None, tuple[str, ...]]:
    if not prefix:
        return None, ()
    redirects = prefix.count(_GLOSS_REDIRECT_ARROW)
    alias_arrows = prefix.count(_GLOSS_ALIAS_ARROW)
    arrow = _GLOSS_REDIRECT_ARROW if redirects else _GLOSS_ALIAS_ARROW
    if redirects + alias_arrows != 1 or not prefix.endswith(arrow):
        raise SearchParseError("CAL gloss search row has unrecognized text before its lemma")
    source = prefix[: -len(arrow)].strip()
    if not source:
        raise SearchParseError("CAL gloss search row has an empty cross-reference source")
    if redirects:
        return source, ()
    return None, tuple(part.strip() for part in source.split(",") if part.strip())


def parse_citation_search_page(
    response: CalResponse,
    *,
    submitted_query: str | None = None,
) -> CitationSearchPage:
    text = response.body.decode("utf-8", errors="replace")
    if _CITATION_EMPTY_MARKER in text.lower():
        return CitationSearchPage(hits=())
    rejections = [html.unescape(echo) for echo in _CITATION_REJECTED_RE.findall(text)]
    if rejections:
        # CAL's explicit rejection of the query itself, e.g. very common words (R-052). CAL
        # echoes the query lowercased, so the echo is compared case-insensitively and quoted
        # as CAL rendered it.
        if (
            submitted_query is None
            or len(rejections) != 1
            or rejections[0].casefold() != submitted_query.casefold()
            or _CITATION_ROW_MARKER_RE.search(text) is not None
        ):
            raise SearchParseError("CAL citation search rejection does not match the request")
        raise CalRejectedInputError(
            f'CAL rejected the citation search: "{rejections[0]}" is not a valid search string'
        )

    if _CITATION_ROW_MARKER_RE.search(text) is not None:
        return CitationSearchPage(hits=_parse_citation_rows(text))

    lines = _parse_lines(response)
    hits: list[CitationSearchHit] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        lemma = _lemma_from_line(line)
        if lemma is None:
            index += 1
            continue

        next_lemma_index = index + 1
        while next_lemma_index < len(lines) and _lemma_from_line(lines[next_lemma_index]) is None:
            next_lemma_index += 1

        payload = lines[index + 1 : next_lemma_index]
        if len(payload) != 2:
            raise SearchParseError(
                "CAL citation search result must contain exactly context and citation text"
            )

        lexical_context = payload[0].text
        citation_text = payload[1].text
        reference, source_text, translation = _parse_citation_text(citation_text)
        hits.append(
            CitationSearchHit(
                lemma=lemma,
                lexical_context=lexical_context,
                reference=reference,
                source_text=source_text,
                translation=translation,
            )
        )
        index = next_lemma_index

    if not hits:
        raise SearchParseError("CAL citation search page has no recognizable results")
    return CitationSearchPage(hits=tuple(hits))


class _CitationSegment:
    """One ``<br>``-delimited piece of a current citation row."""

    def __init__(self) -> None:
        self.parts: list[str] = []
        self.label_parts: list[str] = []
        self.pos_parts: list[str] = []
        self.after_pos_parts: list[str] = []
        self.link_parts: list[str] = []
        self.span_classes: set[str] = set()
        self.pos_count = 0
        self.hrefs: list[str] = []
        self.starts_with_citation = False
        self._seen_content = False

    @property
    def text(self) -> str:
        return _clean("".join(self.parts))

    @property
    def is_citation(self) -> bool:
        # Every observed citation starts with its <i> reference and carries CAL's
        # translation span; a context never has that span (R-048).
        return self.starts_with_citation and "rom" in self.span_classes

    def start_tag(self, tag: str) -> None:
        if not self._seen_content:
            self.starts_with_citation = tag == "i"
            self._seen_content = True

    def data(self, value: str) -> None:
        self.parts.append(value)
        if value.strip() and not self._seen_content:
            self._seen_content = True


class _CitationRowsParser(HTMLParser):
    """Split current ``citation-row`` containers into ``<br>``-delimited segments (R-048).

    Inside CAL's ``citation-results`` container, any text outside a row other than the
    results summary is recorded, so a row that is not recognised is never dropped silently.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[_CitationSegment]] = []
        self.rows_outside_results = 0
        self.stray_text: list[str] = []
        self._results_depth = 0
        self._depth = 0
        self._segment: _CitationSegment | None = None
        self._in_link = False
        self._in_pos = False
        self._in_summary = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if tag == "div":
            if self._results_depth:
                self._results_depth += 1
            elif "citation-results" in classes:
                self._results_depth = 1
            if self._depth:
                self._depth += 1
            elif "citation-row" in classes:
                if not self._results_depth:
                    self.rows_outside_results += 1
                self._depth = 1
                self._segment = _CitationSegment()
                self.rows.append([self._segment])
            return
        if tag == "p" and "results-summary" in classes:
            self._in_summary = True
        if not self._depth or self._segment is None:
            return
        if tag == "br":
            self._segment = _CitationSegment()
            self.rows[-1].append(self._segment)
            return
        self._segment.start_tag(tag)
        if tag == "span":
            self._segment.span_classes.update(classes)
        if tag == "pos":
            self._segment.pos_count += 1
            self._in_pos = True
        elif tag == "a":
            self._segment.hrefs.append(dict(attrs).get("href") or "")
            self._in_link = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "p":
            self._in_summary = False
        if tag == "div" and self._results_depth:
            self._results_depth -= 1
        if not self._depth:
            return
        if tag == "div":
            self._depth -= 1
            if not self._depth:
                self._segment = None
                self._in_link = self._in_pos = False
        elif tag == "pos":
            self._in_pos = False
        elif tag == "a":
            self._in_link = False

    def handle_data(self, data: str) -> None:
        if not self._depth or self._segment is None:
            if self._results_depth and not self._in_summary and data.strip():
                self.stray_text.append(data)
            return
        self._segment.data(data)
        if self._in_link:
            self._segment.link_parts.append(data)
        if self._in_pos:
            self._segment.pos_parts.append(data)
        elif self._in_link and self._segment.pos_count:
            self._segment.after_pos_parts.append(data)
        elif self._in_link:
            self._segment.label_parts.append(data)


def _parse_citation_rows(text: str) -> tuple[CitationSearchHit, ...]:
    parser = _CitationRowsParser()
    parser.feed(text)
    parser.close()
    if parser.rows_outside_results or parser.stray_text:
        raise SearchParseError("CAL citation search results contain content outside their rows")
    hits: list[CitationSearchHit] = []
    for row in parser.rows:
        segments = [segment for segment in row if segment.text]
        if not segments:
            raise SearchParseError("CAL citation search row is empty")
        header, rest = segments[0], segments[1:]
        lemma = _citation_row_lemma(header)
        if any(
            segment.pos_count or any(_lemma_key_from_href(href) for href in segment.hrefs)
            for segment in rest
        ):
            raise SearchParseError("CAL citation search row has more than one lemma header")
        if any(segment.starts_with_citation != segment.is_citation for segment in rest):
            raise SearchParseError("CAL citation search row has a malformed citation")
        if not rest or rest[0].is_citation or not rest[-1].is_citation:
            raise SearchParseError(
                "CAL citation search row must pair each context with one citation"
            )
        # CAL renders one header per cited sense. The row's first (context, citation) pair
        # belongs to that header. Any further citation, with or without a context of its own,
        # has no header in CAL and is returned with a null lemma, never attributed (R-048).
        pending_context: _CitationSegment | None = None
        for segment in rest:
            if not segment.is_citation:
                if pending_context is not None:
                    raise SearchParseError(
                        "CAL citation search row must pair each context with one citation"
                    )
                pending_context = segment
                continue
            reference, source_text, translation = _parse_citation_text(segment.text)
            hits.append(
                CitationSearchHit(
                    lemma=lemma if segment is rest[1] else None,
                    lexical_context=None if pending_context is None else pending_context.text,
                    reference=reference,
                    source_text=source_text,
                    translation=translation,
                )
            )
            pending_context = None
    if not hits:
        raise SearchParseError("CAL citation search page has no recognizable results")
    return tuple(hits)


def _citation_row_lemma(header: _CitationSegment) -> LemmaRef:
    keys = [_lemma_key_from_href(href) for href in header.hrefs]
    if len(keys) != 1 or keys[0] is None:
        raise SearchParseError("CAL citation search row lacks exactly one lemma header")
    if header.text != _clean("".join(header.link_parts)):
        raise SearchParseError("CAL citation search header has text outside its lemma link")
    label = _clean("".join(header.label_parts))
    part_of_speech = _clean("".join(header.pos_parts))
    if header.pos_count != 1 or not part_of_speech or not label:
        raise SearchParseError("CAL citation search header lacks one part of speech")
    # After the POS, CAL renders only the homograph number that the key already carries.
    after_pos = _clean("".join(header.after_pos_parts))
    if after_pos and not keys[0].split(" ", 1)[0].endswith(after_pos):
        raise SearchParseError("CAL citation search header has unexpected text after its POS")
    if after_pos and not (after_pos.startswith("#") and after_pos[1:].isdecimal()):
        raise SearchParseError("CAL citation search header has unexpected text after its POS")
    pronunciation: str | None = None
    parts = _split_trailing_parenthetical(label)
    headword_text = label
    if parts is not None:
        headword_text, pronunciation = parts
    headwords = tuple(part.strip() for part in headword_text.split(",") if part.strip())
    if not headwords:
        raise SearchParseError("CAL citation search header has no headword")
    return LemmaRef(
        lemma_key=keys[0],
        headwords=headwords,
        pronunciation=pronunciation,
        part_of_speech=part_of_speech,
        gloss="",
    )


def _clean(value: str) -> str:
    return " ".join(value.split())


class EnglishSearchService:
    def __init__(self, client: CalHttpClient) -> None:
        self._client = client

    async def search_gloss(
        self,
        query: str,
        *,
        all_glosses: bool = False,
    ) -> GlossSearchResult:
        submitted = _prepare_english_query(query)
        if sum(char.isalpha() for char in submitted) < 3:
            raise CalInputError("CAL gloss search requires at least three letters")

        result = await self._client.fetch(
            CalRequest(
                method="POST",
                path="newsearchmngs.php",
                data=(
                    ("English", submitted),
                    ("secondary", "true" if all_glosses else ""),
                ),
            ),
            parser=parse_gloss_search_page,
            cache_namespace="english-gloss-search-v1",
        )
        return GlossSearchResult(
            matches=result.value.matches,
            all_glosses=all_glosses,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                query,
                submitted,
                "gloss",
            ),
        )

    async def search_gloss_field(self, field: GlossField) -> GlossFieldSearchResult:
        try:
            normalized_field = GlossField(field)
        except (TypeError, ValueError) as exc:
            raise CalInputError("unsupported CAL specialized gloss field") from exc
        config = _GLOSS_FIELD_CONFIG[normalized_field]

        result = await self._client.fetch(
            CalRequest(
                method="GET",
                path="newsearchmngs.php",
                params=(("English", config.token), ("secondary", "true")),
            ),
            parser=parse_gloss_search_page,
            cache_namespace="english-gloss-field-v1",
        )
        return GlossFieldSearchResult(
            field=normalized_field,
            label=config.label,
            matches=result.value.matches,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                normalized_field.value,
                config.token,
                "gloss_field",
            ),
        )

    async def search_citations(self, query: str) -> CitationTextSearchResult:
        submitted = _prepare_english_query(query)
        if len(submitted.split(" ")) > 3:
            raise CalInputError("CAL citation-text search accepts at most three words")

        result = await self._client.fetch(
            CalRequest(
                method="POST",
                path="searchcits.php",
                data=(("English", submitted),),
            ),
            parser=lambda response: parse_citation_search_page(response, submitted_query=submitted),
            cache_namespace="english-citation-search-v1",
        )
        return CitationTextSearchResult(
            hits=result.value.hits,
            provenance=_make_provenance(
                result.source_url,
                result.retrieved_at,
                query,
                submitted,
                "citation_text",
            ),
        )


def _lemma_from_line(line: object) -> LemmaRef | None:
    links = getattr(line, "links", ())
    for link in links:
        href = getattr(link, "href", "")
        link_text = getattr(link, "text", "")
        lemma_key = _lemma_key_from_href(href)
        if lemma_key is None:
            continue
        parsed = _parse_lemma_header(link_text, lemma_key=lemma_key, require_gloss=False)
        if parsed is not None:
            return parsed
    return None


def _parse_citation_text(text: str) -> tuple[str, str, str | None]:
    parts = _CITATION_PARTS_RE.split(text, maxsplit=2)
    if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
        raise SearchParseError("CAL citation search row is missing reference or source text")
    reference = parts[0].strip()
    source_text = parts[1].strip()
    translation = parts[2].strip() if len(parts) == 3 and parts[2].strip() else None
    return reference, source_text, translation


def _prepare_english_query(value: str) -> str:
    trimmed = value.strip(" ")
    if not trimmed:
        raise CalInputError("CAL English search query must not be empty")
    if any(char.isspace() and char != " " for char in trimmed):
        raise CalInputError("CAL English search words must be separated by ASCII spaces")
    parts = [part for part in trimmed.split(" ") if part]
    if not parts:
        raise CalInputError("CAL English search query must not be empty")
    return " ".join(parts)


def _make_provenance(
    source_url: str,
    retrieved_at: datetime,
    original_query: str,
    submitted_query: str,
    search_kind: str,
) -> SearchProvenance:
    return SearchProvenance(
        source="CAL",
        source_url=source_url,
        retrieved_at=retrieved_at,
        original_query=original_query,
        submitted_query=submitted_query,
        search_kind=search_kind,
    )


def _gloss_match_to_dict(match: GlossSearchMatch) -> dict[str, object]:
    return {
        **_lemma_to_dict(match.lemma),
        **_kwic_hints(match.lemma.lemma_key),
        "cross_reference_from": match.cross_reference_from,
    }


def _citation_hit_to_dict(hit: CitationSearchHit) -> dict[str, object]:
    return {
        "lemma": None if hit.lemma is None else _lemma_to_dict(hit.lemma),
        "lexical_context": hit.lexical_context,
        "reference": hit.reference,
        "source_text": hit.source_text,
        "translation": hit.translation,
    }


def _provenance_to_dict(provenance: SearchProvenance) -> dict[str, object]:
    return {
        "source": provenance.source,
        "source_url": provenance.source_url,
        "retrieved_at": provenance.retrieved_at.isoformat(),
        "original_query": provenance.original_query,
        "submitted_query": provenance.submitted_query,
        "search_kind": provenance.search_kind,
    }


__all__ = [
    "CitationSearchHit",
    "CitationSearchPage",
    "CitationTextSearchResult",
    "EnglishSearchService",
    "GlossField",
    "GlossFieldSearchResult",
    "GlossSearchPage",
    "GlossSearchResult",
    "SearchParseError",
    "SearchProvenance",
    "parse_citation_search_page",
    "parse_gloss_search_page",
]
