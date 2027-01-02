from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import CallToolResult, InputRequiredResult, TextContent
from pydantic import Field, ValidationError

from cal_mcp import __version__, extensions
from cal_mcp.api_key import ApiKeySetting, CalApiKey
from cal_mcp.biblical import BIBLICAL_BOOK_LABELS
from cal_mcp.bibliography import BibliographyService
from cal_mcp.client import CalClientConfig, CalHttpClient
from cal_mcp.colloc_api import CollocApiService
from cal_mcp.compare_api import compare
from cal_mcp.concordance import ConcordanceService
from cal_mcp.dictionary_collation import DictionaryCollationService, DictionarySource
from cal_mcp.errors import PublicErrorKind, PublicToolError, classify_public_tool_error
from cal_mcp.external_citations import ExternalCitationService
from cal_mcp.greek_text_api import GREEK_BOOK_LABELS, GreekTextApiService
from cal_mcp.kwic_api import KwicApiService
from cal_mcp.lexicon import LexiconLookupService
from cal_mcp.lexicon_browse import LexiconBrowseService
from cal_mcp.lexicon_citation_context import LexiconCitationContextService
from cal_mcp.normalization import InputRepresentation, convert_to_cal_code
from cal_mcp.script_conversion import ConversionScript, TransliterationStyle, convert_script
from cal_mcp.search import EnglishSearchService, GlossField
from cal_mcp.smoke_budget import SmokeAttemptBudget
from cal_mcp.syriac import (
    SyriacMissingWordCategory,
    SyriacService,
    syriac_missing_word_category_slugs,
)
from cal_mcp.targum import TargumService
from cal_mcp.targum_concordance_examples import TargumConcordanceExamplesService
from cal_mcp.targum_examples import TargumReflexExamplesService
from cal_mcp.texts import TextService
from cal_mcp.token_analysis import TokenAnalysisService
from cal_mcp.token_analysis_api import TokenAnalysisApiService


class _ApiKeyArgument(TypedDict, total=False):
    api_key: CalApiKey


@dataclass(frozen=True, slots=True)
class AppContext:
    client: CalHttpClient
    # The user's optional CAL API key (CAL_API_KEY); renders as <redacted>.
    api_key: ApiKeySetting = ApiKeySetting.from_environment({})


# Runtime validation stays in cal_biblical_book_id; the schema enum makes the labels discoverable.
BiblicalBookLabel = Annotated[str, Field(json_schema_extra={"enum": list(BIBLICAL_BOOK_LABELS)})]
GreekBookLabel = Annotated[str, Field(json_schema_extra={"enum": list(GREEK_BOOK_LABELS)})]
# In the schema, because Claude Code cuts a tool's description at 2,000 characters.
ApiDialectCode = Annotated[
    str | None,
    Field(
        description=(
            "6 (all Syriac), 7 (all Jewish Babylonian Aramaic) or a two-digit CAL code. "
            "Old Aramaic: 10 Eretz-Israel, 11 Halaf, 12 Samal, 13 Syria, 14 Eastern. "
            "Imperial: 21 General, 22 Mesopotamia, 23 Egypt, 24 Persian administration and "
            "Samaria, 27 Iran, Afghanistan and Pakistan, 28 western. "
            "Biblical: 31 Ezra, 32 Daniel. "
            "Middle: 41 Palmyrene, 42 Nabatean, 43 Hatran, 44 Qumran, 45 other Eastern. "
            "Palestinian: 50 manuscripts and archives, 51 Jewish literary, 52 epigraphic, "
            "53 Galilean, 54 Targumic, 55 Christian Palestinian, 56 Samaritan. "
            "Babylonian: 70 magic bowls, 71 Jewish Babylonian, 72 Gaonic, 74 Mandaic. "
            "81 late Jewish literary. Source: https://cal.huc.edu/Cal_dialect_codes.html. "
            "Never guess a code."
        )
    ),
]


def _public_tool_error_result(error: PublicToolError) -> CallToolResult:
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=f"{error.operation}: {error.kind.value}: {error.message}",
            )
        ],
        structured_content=error.to_dict(),
        is_error=True,
    )


def _sdk_validation_message(error: ValidationError, *, operation: str | None = None) -> str:
    fields = sorted(
        {".".join(str(part) for part in item["loc"]) for item in error.errors() if item.get("loc")}
    )
    if not fields:
        return "Invalid tool arguments"
    message = f"Invalid tool arguments: {', '.join(fields)}"
    if operation == "cal_syriac_missing_words" and "category" in fields:
        choices = ", ".join(syriac_missing_word_category_slugs())
        message = f"{message}; allowed category values: {choices}"
    return message


def _unknown_arguments_message(unknown: list[str], accepted: list[str]) -> str:
    # Names only: a value may be private. The caller controls the names, so their size is capped.
    shown = ", ".join(name if len(name) <= 40 else f"{name[:40]}..." for name in unknown[:5])
    if len(unknown) > 5:
        shown = f"{shown} and {len(unknown) - 5} more"
    options = ", ".join(accepted) if accepted else "none"
    return f"Unknown arguments: {shown}. This tool accepts: {options}"[:500]


def _compact_text(result: CallToolResult) -> CallToolResult:
    """Write the text copy of a structured result without the SDK's indentation (D-045)."""

    if result.structured_content is None or len(result.content) != 1:
        return result
    block = result.content[0]
    if not isinstance(block, TextContent):
        return result
    text = json.dumps(result.structured_content, ensure_ascii=False, separators=(",", ":"))
    return result.model_copy(update={"content": [block.model_copy(update={"text": text})]})


class CalMCPServer(MCPServer[AppContext]):
    def add_tool(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().add_tool(fn, *args, **kwargs)
        # The SDK ignores unknown arguments and has no setting to refuse them (#456).
        for tool in self._tool_manager.list_tools():
            tool.parameters["additionalProperties"] = False

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: Context[AppContext, Any] | None = None,
    ) -> CallToolResult | InputRequiredResult:
        tool = self._tool_manager.get_tool(name)
        if tool is not None:
            accepted = list(tool.parameters.get("properties", {}))
            unknown = [argument for argument in arguments if argument not in accepted]
            if unknown:
                return _public_tool_error_result(
                    PublicToolError(
                        kind=PublicErrorKind.INVALID_INPUT,
                        operation=name,
                        upstream_reached=False,
                        retryable=False,
                        message=_unknown_arguments_message(unknown, accepted),
                    )
                )
        try:
            result = await super().call_tool(name, arguments, context)
            return _compact_text(result) if isinstance(result, CallToolResult) else result
        except UnexpectedToolError as exc:
            cause = exc.__cause__
            public_error = classify_public_tool_error(name, cause) if cause is not None else None
            if public_error is None:
                raise
            return _public_tool_error_result(public_error)
        except ToolError as exc:
            cause = exc.__cause__
            if not isinstance(cause, ValidationError):
                raise
            return _public_tool_error_result(
                PublicToolError(
                    kind=PublicErrorKind.INVALID_INPUT,
                    operation=name,
                    upstream_reached=False,
                    retryable=False,
                    message=_sdk_validation_message(cause, operation=name),
                )
            )


@asynccontextmanager
async def app_lifespan(_server: MCPServer[AppContext]) -> AsyncIterator[AppContext]:
    smoke_budget = os.environ.get("CAL_MCP_LIVE_SMOKE_MAX_ATTEMPTS")
    api_key = ApiKeySetting.from_environment(os.environ)
    # Without a key the client is built exactly as before the API tool existed.
    key_argument: _ApiKeyArgument = {} if api_key.key is None else {"api_key": api_key.key}
    budget: SmokeAttemptBudget | None = None
    if smoke_budget is None:
        client = CalHttpClient(**key_argument)
    else:
        # Never silently accept an expanded cap or apply this policy to ordinary users.
        if smoke_budget != "25":
            raise ValueError("CAL live smoke requires the reviewed 25-attempt cap")
        budget = SmokeAttemptBudget(max_attempts=25)
        client = CalHttpClient(
            config=CalClientConfig(
                max_concurrency=1,
                max_retries=0,
                cache_enabled=True,
                min_request_interval_seconds=3.0,
                max_cal_attempts_per_60s=8,
            ),
            before_transport_attempt=budget.before_attempt,
            **key_argument,
        )
    try:
        yield AppContext(client=client, api_key=api_key)
    finally:
        await client.aclose()
        if budget is not None:
            report_path = os.environ.get("CAL_MCP_LIVE_SMOKE_REPORT_PATH")
            if report_path is not None:
                # The runner supplies an exclusive file in its private temporary
                # directory. Never put machine-readable counts on MCP stdout.
                with Path(report_path).open("x", encoding="utf-8") as report:
                    json.dump(
                        {
                            "actual_cal_transport_attempts": budget.attempts,
                            "max_cal_transport_attempts": budget.max_attempts,
                        },
                        report,
                    )
            print(
                f"CAL-MCP smoke actual transport attempts: {budget.attempts}/25",
                file=sys.stderr,
            )


mcp = CalMCPServer(
    "cal-mcp",
    description="Read-only MCP adapter for the Comprehensive Aramaic Lexicon.",
    instructions=(
        # First, because some clients cut long instructions (Claude Code at 4096 characters).
        "Results include CAL provenance and retrieval "
        "time. In user-facing answers, explicitly credit the Comprehensive Aramaic Lexicon "
        "(CAL), cite the actual source_url and retrieved_at for CAL evidence, and distinguish "
        "CAL results from your own interpretations. Do not retry refusals or work around CAL "
        "rate limits. Do not crawl, prefetch, or mirror CAL. "
        "Use cal_convert_to_code for local-only conversion of supported Aramaic Unicode or "
        "transliteration input into explicit bounded CAL-code candidates; this tool performs "
        "no CAL request. Use cal_convert_script to convert words or running text locally between "
        "CAL code, transliteration and the Hebrew, Syriac, Paleo-Hebrew, Imperial Aramaic, "
        "Palmyrene, Nabataean, Hatran, Samaritan and Mandaic scripts (consonants, plus CAL's "
        "Jewish Aramaic vowel codes and dagesh to and from Hebrew points; ordered candidates; no "
        "CAL request). Name syriac_cal_code for pointed Syriac CAL input. "
        "For the ASCII codes of ETCBC's corpora and SEDRA, name the source. "
        "Signs the target has no form for, such as accents, are left out and "
        "listed, and words that cannot be read have an error: if complete is false, tell the "
        "user what is missing. Its output is CAL-MCP's own conversion, never CAL's rendering, "
        "so say so when you quote it. Use cal_lexicon_lookup for bounded live CAL "
        "lexicon lookup. Open a known entry with lemma_key alone. If matches_complete is "
        "false, warn that additional matches may exist. For discovery, finite "
        "orthographic ambiguity is searched across all bounded CAL-code variants rather than "
        "guessed. Use cal_lexicon_browse for one CAL lexicon browse page from a one-letter "
        "jump or a two- or three-character prefix; continue only by passing the returned "
        "next_continuation or a prefix and continuation from lookup's browse_continuations "
        "in a separate explicit call. Use cal_jla for CAL's separate Dictionary of the Jewish "
        "Literary Aramaic Tradition. Use cal_lexicon_citation_context with "
        "a Citation.full_coordinate returned by cal_lexicon_lookup to retrieve that citation's "
        "bounded CAL context explicitly. Use cal_gloss_search for ordinary CAL English-gloss "
        "search, cal_gloss_field for CAL indexed specialized gloss fields, and "
        "cal_citation_text_search for English words inside CAL citations. Use "
        "cal_text_catalogue to discover CAL text/category identifiers, cal_text_search to find "
        "texts by topic, cal_text_page to retrieve one bounded CAL text page (optionally in a "
        "chosen script such as Hebrew, Syriac or transliteration), and "
        "cal_text_information to retrieve CAL's explicit source, edition, editorial, and "
        "other free-form Text Information metadata for one returned file/subtext identifier. "
        "Use cal_text_line_comments with one returned TextLine.coordinate for CAL line "
        "comments/translations. Use cal_token_analysis for every CAL lexical analysis attached "
        "to one explicit text coordinate and zero-based token index; it needs no key. "
        "cal_token_analysis_api returns CAL's structured JSON analysis of the same token "
        "(manuscript variants, typed word parts, every sense with its dialects) and works only "
        "when the user has configured their own CAL API key as the CAL_API_KEY environment "
        "variable of this server; without one it makes no CAL request and returns how to "
        "request a key from the CAL project. Never ask the user to paste a key into the chat. "
        "cal_line_analysis_api, with the same key, analyses a whole line and costs one unit per "
        "word. "
        "Use cal_text_concordance "
        "for one text's ordered lemma-frequency index, cal_kwic_texts for one lemma in 1-8 "
        "explicit texts, cal_kwic_dialects to discover CAL's current dialect identifiers, "
        "cal_kwic_dialect for one explicit dialect (CAL may group hits by related lemma forms; "
        "each hit's form_lemma_key and the result's forms report CAL's grouping), and "
        "cal_kwic_full_context to follow one "
        "returned KWIC hit using its typed file/target/charset selectors. With the user's CAL "
        "API key, cal_kwic_api searches a lemma together with the entries that cross-refer to "
        "it, in one dialect, all Syriac, all Jewish Babylonian Aramaic or 1-8 texts; start with "
        "count_only, and ask the user before reading many pages, since each costs quota. "
        "cal_colloc_api, with the same key, finds where two or three lemmas stand near one "
        "another; to search by English meaning, find the lemmas with cal_gloss_search first. "
        "cal_compare_api, with the same key, compares the same passages in two to four texts, "
        "morpheme by morpheme. "
        "cal_greek_text_api, with the same key, returns the Greek Bible text of a verse or "
        "chapter beside the Peshitta. Use "
        "cal_bibliography_authors to discover exact author choices, then "
        "cal_bibliography_author for one selected author. Use cal_bibliography_tags to find "
        "a text or subject tag, then cal_bibliography_keyword for that exact tag, and "
        "cal_bibliography_lemma for one exact CAL lemma key. Use cal_bibliography_recent for "
        "the current ordered CAL recent-bibliography snapshot, without a year selector. Use "
        "cal_dictionary_collation for CAL's stored lemma correspondences "
        "for one explicit dictionary page reference. Use cal_targum_parallel for one biblical "
        "verse across current CAL Targum readings, cal_targum_concordance for Targum-specific "
        "lemma counts; follow one returned row with cal_targum_concordance_examples using its "
        "text_ids and the same lemma_key (not its example_url). Use "
        "cal_targum_hebrew_lemmas to discover one MT Hebrew lemma, "
        "and cal_targum_hebrew_reflexes to retrieve its ordered CAL reflexes. Follow "
        "one chosen reflex with cal_targum_reflex_examples using the returned targum, "
        "mt_lemma_id and lemma_key, not its example_url. Use cal_syriac_texts for one "
        "explicit CAL Syriac text "
        "category and cal_syriac_group for one GROUP selector returned by that tool. Use "
        "cal_syriac_missing_words for one CAL-curated missing-from-A-Syriac-Lexicon list, and "
        "cal_syriac_peshitta_parallel for one MT/Peshitta verse. Syriac direct-text, "
        "catalogue, and lexicon follow-ups compose through cal_text_page, cal_text_catalogue, "
        "and cal_lexicon_lookup. Use cal_external_citation_dialects to discover CAL dialect "
        "identifiers for citations from texts not in the online corpus, "
        "cal_external_citation_sources for one returned dialect, and "
        "cal_external_citations for one exact returned source abbreviation. The "
        "external/non-online-text citations workflow is distinct from cal_citation_text_search. "
        "Follow-ups are always explicit tool calls; there is no hidden text, dialect, "
        "lexicon-page, bibliography-tag, dictionary-page, Targum-version, or full-context "
        "traversal. Ambiguous analyses and author prefixes remain ordered CAL alternatives "
        "rather than guessed preferred readings."
    ),
    version=__version__,
    lifespan=app_lifespan,
)


@mcp.tool(
    name="cal_convert_to_code",
    title="Convert Aramaic input to CAL code candidates",
    structured_output=True,
)
async def cal_convert_to_code(
    value: str,
    representation: InputRepresentation | None = None,
) -> dict[str, object]:
    """Convert supported Aramaic input locally without any CAL network request.

    Finite orthographic ambiguity is returned as ordered CAL-code candidates per word.
    Unsupported or unverified marks fail explicitly rather than being stripped or guessed.
    """

    return convert_to_cal_code(value, representation=representation).to_dict()


@mcp.tool(
    name="cal_convert_script",
    title="Convert words or running text between Aramaic scripts and transliterations locally",
    structured_output=True,
)
async def cal_convert_script(
    value: str,
    target: ConversionScript,
    source: ConversionScript | None = None,
    transliteration_style: TransliterationStyle | None = None,
    strict: bool = False,
) -> dict[str, object]:
    """Convert words or running text between CAL's scripts locally, without any CAL request.

    Every input is read into CAL-code letters and written into `target`. `source` is
    detected when omitted, except vocalized Syriac CAL code (use `syriac_cal_code`),
    CAL's Mandaic code and Mandaic transliteration
    (`mandaic_cal_code`, `mandaic_transliteration`) and the ASCII codes of ETCBC's corpora
    (`etcbc_hebrew` for BHSA and the Targum, `etcbc_syriac` for the Peshitta and SyrNT) and
    of SEDRA (`sedra_ascii`), which must be named and are never written. The `glypho` text of
    the Dead Sea Scrolls corpus looks like CAL code but is not: pass its `glyph` text.
    Ambiguity on either side is returned as ordered candidates per word; a reading the
    target cannot write is listed under `unconvertible`.

    `transliteration_style` applies to the `unicode_transliteration` target only: it sets how
    aleph and ayin are written, as in CAL's browser (the default), CAL's texts or the IPA.

    Signs without a form in the target are left out: accents, quotation marks and most other
    punctuation, and unsupported vowels. `omitted_signs` lists each kind once
    with the reason and the count; a word's `omitted` gives their places, with `sign` as the
    position in that list. A letter is never left out: a word with a letter that cannot be
    read or written has no candidates and an `error`. `complete` is true if nothing was left
    out and every word was converted; tell the user when it is false. With `strict` the call
    fails instead. The result is a local conversion, not CAL's rendering: it carries
    `local_conversion: true` and a notice saying so.
    """

    return convert_script(
        value,
        target=target,
        source=source,
        transliteration_style=transliteration_style,
        strict=strict,
    ).to_dict()


@mcp.tool(
    name="cal_lexicon_lookup",
    title="Look up a CAL lexicon entry",
    structured_output=True,
)
async def cal_lexicon_lookup(
    ctx: Context[AppContext],
    query: str | None = None,
    lemma_key: str | None = None,
) -> dict[str, object]:
    """Look up a CAL root, headword, or full form without guessing between homographs.

    Optional kwic_variant_hints give attested alternate keys for separate searches.
    Supply a query to discover entries or a CAL lemma_key to open an exact entry directly.
    With both, an alias may need a browse check. If matches_complete is false, more
    matches may exist even for found. Never infer uniqueness from an exact selection.
    CAL endpoint/form parameters remain internal to this adapter.
    """

    client = ctx.request_context.lifespan_context.client
    result = await LexiconLookupService(client).lookup(query, lemma_key=lemma_key)
    return result.to_dict()


@mcp.tool(
    name="cal_lexicon_browse",
    title="Browse one CAL lexicon prefix page",
    structured_output=True,
)
async def cal_lexicon_browse(
    prefix: str,
    ctx: Context[AppContext],
    representation: InputRepresentation | None = None,
    continuation: str | None = None,
) -> dict[str, object]:
    """Browse one bounded CAL lexicon page without automatic pagination.

    One browse character follows CAL's JUMP TO workflow; two or three browse characters
    follow CAL's documented prefix browser. Ordered ``rows`` distinguish genuine entries from
    CAL arrow cross-references; ``entries`` projects only genuine entries. Cross-reference
    source text and target lemma keys are preserved without fetching the target. Use only a
    returned ``next_continuation`` or a prefix and continuation pair from lookup's
    ``browse_continuations`` for a later explicit continuation call.
    """

    client = ctx.request_context.lifespan_context.client
    result = await LexiconBrowseService(client).browse(
        prefix,
        representation=representation,
        continuation=continuation,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_lexicon_citation_context",
    title="Retrieve full context for one CAL lexicon citation",
    structured_output=True,
)
async def cal_lexicon_citation_context(
    full_coordinate: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Retrieve one citation context selected by a typed CAL full coordinate.

    Use ``full_coordinate`` only from a linked citation returned by ``cal_lexicon_lookup``.
    The adapter submits one bounded CAL request and never follows chapter, token, comment, or
    source-information links automatically.
    """

    client = ctx.request_context.lifespan_context.client
    result = await LexiconCitationContextService(client).context(full_coordinate)
    return result.to_dict()


@mcp.tool(
    name="cal_gloss_search",
    title="Search CAL English glosses",
    structured_output=True,
)
async def cal_gloss_search(
    query: str,
    ctx: Context[AppContext],
    all_glosses: bool = False,
) -> dict[str, object]:
    """Search CAL English glosses without reranking or expanding the query.

    For text examples, check kwic_variant_hints and cross_reference_from. Gloss matches
    can omit spellings used in texts. Search each evidenced key separately.
    CAL's glosses often use older or broader words: ``octopus`` finds nothing, ``polyp`` finds
    it. If a search finds nothing or not the meaning you want, search again with a synonym, an
    older or Latin name, or a broader word, two or three at most, and tell the user which words
    you chose. No match does not show that a meaning is unattested.
    Set ``all_glosses`` to include subsidiary CAL glosses as well as primary glosses.
    For English-to-lemma lookup prefer ``all_glosses=true``: CAL's primary index can omit a
    lemma whose displayed gloss starts with the word (``word#`` misses ``mlh N``, "word,
    speech; thing"). Rows are in CAL's order, not by relevance, so the wanted lemma can sit
    deep in a long list.

    CAL may list a lemma again behind a redirect row; such a match keeps CAL's redirecting
    key in ``cross_reference_from`` (``null`` for ordinary rows) and is not deduplicated.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await EnglishSearchService(client).search_gloss(query, all_glosses=all_glosses)
    return result.to_dict()


@mcp.tool(
    name="cal_gloss_field",
    title="Search one CAL specialized gloss field",
    structured_output=True,
)
async def cal_gloss_field(
    field: GlossField,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Search one CAL indexed specialized gloss field.

    The readable enum is mapped to CAL's private current field selector. It does not expand or
    traverse other fields.

    Matches have the same shape as ``cal_gloss_search``, including ``cross_reference_from``.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await EnglishSearchService(client).search_gloss_field(field)
    return result.to_dict()


@mcp.tool(
    name="cal_citation_text_search",
    title="Search English words in CAL citations",
    structured_output=True,
)
async def cal_citation_text_search(
    query: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Search one to three English words in CAL lexicon citations.

    Results preserve CAL lemma references, lexical context, citation reference, source text,
    and English translation. A citation CAL renders without its own lemma header has
    ``lemma: null`` (and ``lexical_context: null`` when CAL renders no context for it); it
    is never attributed to another lemma.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await EnglishSearchService(client).search_citations(query)
    return result.to_dict()


@mcp.tool(
    name="cal_text_catalogue",
    title="Browse one CAL text catalogue level",
    structured_output=True,
)
async def cal_text_catalogue(
    ctx: Context[AppContext],
    category_id: str | None = None,
) -> dict[str, object]:
    """List one explicit CAL text catalogue level without recursive traversal.

    Omit ``category_id`` for the root catalogue or pass one CAL category identifier returned
    by a prior call or by ``cal_text_search`` (decimal, or a CPA node such as ``5500056125a``).
    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TextService(client).catalogue(category_id=category_id)
    return result.to_dict()


@mcp.tool(
    name="cal_text_search",
    title="Search CAL text names and descriptions",
    structured_output=True,
)
async def cal_text_search(
    query: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Search CAL's index of text names and descriptions.

    CAL indexes labels, abbreviations, and extended catalogue descriptions. Use the
    concordance tools for occurrences of a lemma in the texts.

    One explicit call submits at most one new logical CAL request. For XX catalogue nodes
    ``follow_up_tool`` is null (no supported reader). Otherwise ``follow_up_tool``
    names the tool that reads it: ``cal_text_page`` with its ``file_id`` (and any
    ``subtext_id``), or ``cal_text_catalogue`` with its ``category_id`` for a catalogue node
    such as Targum Neofiti ``54001``. A completed cache hit performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TextService(client).search(query)
    return result.to_dict()


@mcp.tool(
    name="cal_text_page",
    title="Retrieve one CAL text page",
    structured_output=True,
)
async def cal_text_page(
    file_id: str,
    ctx: Context[AppContext],
    subtext_id: str | None = None,
    page: int = 1,
    script: str | None = None,
    include_token_links: bool = False,
) -> dict[str, object]:
    """Retrieve one normal CAL text page with line/token coordinate metadata.

    Public page numbers are one-based. CAL's unbounded ``show all`` navigation is not
    exposed; moving to another page requires another explicit tool call. Pass
    ``subtext_id`` exactly as CAL returned it, including leading zeroes and an optional
    letter (for example ``01001a``, ``6Q8``, ``C01`` or ``M101``). Known current CPA direct files
    reject a subtext and known CPA subdivided files require one. Decimal subtext selectors can
    be prefix-matched by CAL, so a shortened value can return several subtexts under the first
    one's label.

    To analyze a word, pass its line's ``coordinate`` and the token's ``word_index`` to
    ``cal_token_analysis``. Plain, unlemmatized rows have no tokens and cannot be analyzed; their
    ``coordinate`` is null unless CAL exposes a validated comment coordinate. With
    ``include_token_links`` every token also has its own ``coordinate`` (always the line's) and
    ``lexical_url``; this usually makes the answer more than twice as long.

    Mandaic separators have is_lexical=false. CAL may retain D/H/S in transliteration.
    ``script`` picks the script CAL renders the text in. Omitted (``null`` in the result),
    CAL shows its default: CAL code for ordinary texts, CAL's Mandaic transliteration for
    Mandaic texts and CPA script for Christian Palestinian Aramaic texts. Ordinary texts accept
    ``cal_code`` (Roman letters, ``$`` for shin), ``unicode_transliteration`` (``š``),
    ``hebrew`` and ``syriac``; Mandaic texts accept ``cal_code``, ``unicode_transliteration``
    and ``mandaic``; CPA texts accept none. The text is always CAL's own rendering, and
    coordinates and word indexes are the same in every script. Hebrew script also shows word
    dividers (``*``) as tokens, and some scripts add empty word slots (``empty_word_indexes``).
    """

    client = ctx.request_context.lifespan_context.client
    result = await TextService(client).page(
        file_id, subtext_id=subtext_id, page=page, script=script
    )
    return result.to_dict(include_token_links=include_token_links)


@mcp.tool(
    name="cal_text_information",
    title="Retrieve CAL text information metadata",
    structured_output=True,
)
async def cal_text_information(
    file_id: str,
    ctx: Context[AppContext],
    subtext_id: str | None = None,
) -> dict[str, object]:
    """Retrieve CAL's explicit Text Information metadata for one text or subtext.

    Metadata is returned as CAL's ordered free-form text rather than inferred bibliographic
    fields. Optional ``subtext_id`` takes the identifier returned by the catalogue, such as
    ``530``, ``01001a`` or ``6Q8``, and is preserved exactly. One explicit call submits
    at most one new logical CAL request and follows no metadata links. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TextService(client).information(file_id, subtext_id=subtext_id)
    return result.to_dict()


@mcp.tool(
    name="cal_text_line_comments",
    title="Retrieve CAL line comments and translations",
    structured_output=True,
)
async def cal_text_line_comments(
    coordinate: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Retrieve CAL's citations/comments/translations for one explicit line coordinate.

    Pass a ``coordinate`` already returned by ``cal_text_page``. Arbitrary URLs are
    not accepted, returned lexicon-entry links are not followed, and one explicit call
    submits at most one new logical CAL request. A completed cache hit performs no new
    upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TextService(client).line_comments(coordinate)
    return result.to_dict()


@mcp.tool(name="cal_line_analysis_api", title="Analyze one CAL line", structured_output=True)
async def cal_line_analysis_api(coordinate: str, ctx: Context[AppContext]) -> dict[str, object]:
    """Analyze one cal_text_page line coordinate. Requires CAL_API_KEY with getlex_line scope.
    Each live line costs one unit per word. analysis.words preserves CAL's zero-based positions
    and per-word errors; a word can also be a prose_comment or a type not known here. CAL-MCP
    adds gloss_text and dialect_text beside CAL's markup. provenance.source_url opens the line's
    first word. No adjacent lines are fetched. Stop after a 403 or 429 and ask the user.
    """
    context = ctx.request_context.lifespan_context
    return await extensions.line_api(context.client, context.api_key, coordinate)


@mcp.tool(
    name="cal_bibliography_tags",
    title="Browse CAL bibliography by text and subject",
    structured_output=True,
)
async def cal_bibliography_tags(
    ctx: Context[AppContext], general_class: str | None = None, subclass: str | None = None
) -> dict[str, object]:
    """Browse one bibliography level per call. Start without arguments. Copy general_class
    and any subclass from one choice exactly. Pass keyword unchanged to cal_bibliography_keyword.
    """
    return await extensions.tags(
        ctx.request_context.lifespan_context.client, general_class, subclass
    )


@mcp.tool(
    name="cal_jla",
    title="Read the Dictionary of the Jewish Literary Aramaic Tradition",
    structured_output=True,
)
async def cal_jla(
    ctx: Context[AppContext],
    prefix: str | None = None,
    lemma_key: str | None = None,
    citations: bool = False,
    continuation: str | None = None,
) -> dict[str, object]:
    """Browse one page of headwords by a prefix of two or three consonants, or open one exact
    lemma_key, which includes the part of speech. Set citations=true on an entry to include
    its citations. If next_continuation is not null, CAL has a further page: pass it alone as
    continuation. Later pages run on through the alphabet, past the prefix. Use
    cal_lexicon_lookup separately for the full CAL dictionary.
    """
    return await extensions.jla(
        ctx.request_context.lifespan_context.client, prefix, lemma_key, citations, continuation
    )


@mcp.tool(
    name="cal_token_analysis_api",
    title="Analyze one CAL text token with the user's CAL API key",
    structured_output=True,
)
async def cal_token_analysis_api(
    coordinate: str,
    word_index: int,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's structured JSON analysis of one text token, using the user's CAL API key.

    Takes the same ``coordinate`` and zero-based ``word_index`` as ``cal_token_analysis``.
    Requires the user's own CAL API key in the ``CAL_API_KEY`` environment variable of this
    server. Without a key it returns an ``api_key_required`` error, with ``key_request``
    guidance for asking the CAL project for a key, and makes no CAL request.

    ``analysis`` is CAL's JSON as CAL sends it: manuscript ``variants``, each a list of
    ``morphemes`` (``lemma``, ``proper_noun``, ``non_aramaic``, ``part_of_previous_word`` or
    ``incomplete``); a lemma's dictionary ``entries`` with ``header``, ``senses_status`` and
    every sense, with sub-senses and dialects. CAL's API is new and may add fields or values
    not listed here; CAL's guide (https://cal.huc.edu/cal-api-guide.html) explains them.
    ``senses_status`` ``excluded`` means CAL deliberately withholds a very frequent lemma's
    senses (``senses_excluded_reason`` says why); it is not missing data. ``gloss_html`` and
    ``dialect_html`` are CAL's markup; ``gloss_text`` and ``dialect_text`` are the same text
    without markup, or null if the markup has a tag CAL-MCP does not know. ``quota`` is CAL's
    remaining daily allowance from a live response, or null when the result came from
    CAL-MCP's cache (no allowance used). ``provenance.source_url`` is CAL's word-analysis page
    for people; ``provenance.api_url`` is the API request, which carries no key.

    One explicit call submits one new logical CAL request, spaced like word-analysis pages; a
    transient HTTP 5xx is retried once, which may use a second unit. A rejected key, an
    exhausted quota or a refusal is an error that is not retried, and CAL-MCP does not switch
    to the public page; after a 403 or 429 ask the user before trying anything else. A
    completed cache hit performs no new upstream I/O.
    """

    context = ctx.request_context.lifespan_context
    result = await TokenAnalysisApiService(context.client, context.api_key).analyze(
        coordinate, word_index
    )
    return result.to_dict()


@mcp.tool(
    name="cal_token_analysis",
    title="Analyze one CAL text token",
    structured_output=True,
)
async def cal_token_analysis(
    coordinate: str,
    word_index: int,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return every CAL lexical analysis for one explicit text coordinate/token index.

    ``coordinate`` is CAL's opaque machine coordinate of a line and ``word_index`` the zero-based
    index of a token in it, both as returned by ``cal_text_page``. Most current coordinates are
    decimal. Jerusalem Talmud file 53300 includes a folio-side letter such as the b in
    533001202b0802. CPA can embed a lowercase subtext suffix between decimal segments, and
    some texts have capitals (444086Q80102, 27351C01R101). Current
    Mandaic 74421/col embeds the literal col selector in its returned coordinate, and direct
    Mandaic files 74425 and 74429 expose their own evidence-backed letter forms. CAL-MCP preserves
    those returned handles verbatim rather than decoding or normalizing them. When CAL
    explicitly redirects an analysed lemma to another linked entry, the candidate preserves the
    source as ``analyzed_lemma_key`` and the linked target as ``lemma.lemma_key``. When current
    CAL returns successful analysis text without a linked lemma identity, the ordered rendered
    lines are preserved separately as ``unlinked_summaries`` rather than converted into invented
    lemma candidates. Candidate lexicon entries are never expanded automatically.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TokenAnalysisService(client).analyze(coordinate, word_index)
    return result.to_dict()


@mcp.tool(
    name="cal_text_concordance",
    title="List one CAL text concordance",
    structured_output=True,
)
async def cal_text_concordance(
    text_id: str,
    ctx: Context[AppContext],
    script: str = "semitic",
) -> dict[str, object]:
    """Return CAL's ordered lemma-frequency index for one explicit text.

    ``text_id`` is a CAL text number such as ``13200``. CAL indexes a file that holds
    several texts as a whole; an ID that adds a subtext (``13200202``) is refused with that
    explanation.
    For spaced l_ keys use the returned kwic_url, not the two-part KWIC form.
    ``script`` only sets the script of each row's ``kwic_url``: ``semitic`` (default) and
    ``syriac`` request Syriac letters, ``hebrew`` Hebrew script, ``cal_code`` CAL code in Roman
    letters (``$`` for shin) and ``unicode_transliteration`` CAL's transliteration (``š``).
    The deprecated ``transliteration`` gives CAL code, as ``cal_code`` does, not CAL's
    transliteration. Following a lemma into KWIC requires another explicit tool call. Rows
    CAL itself marks "no data found" have ``cal_reports_no_data: true`` and may have a null
    ``lemma_key``. ``status`` is ``not_found`` with no lemmas when CAL reports no data for
    the whole text; CAL does this for texts it has not lemmatized and also for arbitrary
    IDs, so it does not show whether the text exists.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ConcordanceService(client).text_concordance(text_id, script=script)
    return result.to_dict()


@mcp.tool(
    name="cal_kwic_texts",
    title="Find CAL KWIC hits in explicit texts",
    structured_output=True,
)
async def cal_kwic_texts(
    lemma_key: str,
    text_ids: list[str],
    ctx: Context[AppContext],
    script: str = "roman",
) -> dict[str, object]:
    """Return ordered CAL KWIC hits for one lemma key in 1-8 explicit texts.

    ``text_ids`` are CAL text numbers such as ``13200``. CAL searches a file that holds
    several texts as a whole, and each hit names its ``subtext_id``; an ID that adds a subtext
    (``13200202``) is refused with that explanation. ``cal_kwic_api`` can search one.
    Submit lexical keys unchanged. CAL may display R as P or X as a. Zero hits do not
    prove absence. Check kwic_variant_hints and token analyzed_lemma_key separately.
    Duplicate CAL hits remain duplicated and ordered; each hit's ``target_text`` is the
    token CAL highlights, which distinguishes two occurrences on one line. It is CAL's
    highlight as rendered, not verified: in some texts CAL highlights a neighbouring word
    or nothing (``null``); the hit's order and coordinate identify it, and
    ``cal_kwic_full_context`` shows the line's own tokens. ``script`` is ``roman``
    (default), ``cal_code``, ``unicode_transliteration``, ``hebrew`` or ``syriac``;
    ``roman`` gives CAL code in Roman letters (``$`` for shin), as ``cal_code`` does, and
    ``unicode_transliteration`` gives CAL's transliteration (``š``). Full context is never
    fetched automatically.

    CAL provides no per-form summaries on this route: ``forms`` is empty and
    ``requested_form_listed`` is null. ``total`` is the returned KWIC total,
    not an exact-form count.
    For separate evidence, use one explicit ``cal_text_concordance`` lookup for the
    selected text or inspect a selected hit's full context.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ConcordanceService(client).kwic_texts(
        lemma_key,
        text_ids,
        script=script,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_kwic_dialects",
    title="List CAL KWIC dialect choices",
    structured_output=True,
)
async def cal_kwic_dialects(
    lemma_key: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's current ordered dialect ID/label choices for one lemma key.

    Use the original lexical key. A dialect choice does not establish a hit count.
    Dialect identifiers are read live from CAL rather than hard-coded. Use a returned
    ``dialect_id`` in a separate ``cal_kwic_dialect`` call.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ConcordanceService(client).kwic_dialects(lemma_key)
    return result.to_dict()


@mcp.tool(
    name="cal_kwic_dialect",
    title="Find CAL KWIC hits in one dialect",
    structured_output=True,
)
async def cal_kwic_dialect(
    lemma_key: str,
    dialect_id: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return ordered CAL KWIC hits for one lemma key and one explicit dialect.

    Submit lexical keys unchanged. Zero hits do not rule out other filing keys.
    Check kwic_variant_hints here and analyzed_lemma_key in token results. total already
    includes every key in forms: do not add a separate search for one of them.
    CAL reports this search per lemma form and may include related forms it groups with
    the requested key (for example ``nqh N`` hits for ``n)qh N``). Every hit is kept and
    carries CAL's ``form_lemma_key``; ``forms`` lists CAL's per-form counts, and ``total``
    is their sum when forms are supplied, not necessarily the requested lemma's count.
    In some dialects CAL lists only other forms (for example ``n)qt) N`` for ``n)qh N``
    in dialect 71).
    ``requested_form_listed`` false means no exact count for the submitted lemma, not zero.
    When true, use the summary for the exact submitted key (including an explicit zero).
    When null, CAL supplies no per-form summaries and the exact count is unavailable.
    A zero aggregate total alone does not establish an exact-form zero. Inspect CAL's source
    or use one explicit text concordance lookup in a selected text for separate evidence.
    CAL can return different form groups for keys with ``T`` and ``+``.
    Each hit's ``target_text`` is the token CAL
    highlights, as rendered and not verified: CAL sometimes highlights a neighbouring word
    or nothing (``null``).

    It never expands to other dialects or fetches full-context pages automatically.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ConcordanceService(client).kwic_dialect(lemma_key, dialect_id)
    return result.to_dict()


@mcp.tool(
    name="cal_kwic_api",
    title="Search a lemma's occurrences with the user's CAL API key",
    structured_output=True,
)
async def cal_kwic_api(
    lemma_key: str,
    ctx: Context[AppContext],
    dialect_id: ApiDialectCode = None,
    text_ids: list[str] | None = None,
    count_only: bool = False,
    include_xrefs: bool = True,
    page: int = 1,
) -> dict[str, object]:
    """Return CAL's occurrences of one lemma in a dialect or in selected texts, page by page.

    Requires the user's own CAL API key, with access to CAL's kwic endpoint, in this server's
    ``CAL_API_KEY`` environment variable. Without one it makes no CAL request and returns
    ``api_key_required`` with ``key_request`` guidance; ``cal_kwic_texts`` and
    ``cal_kwic_dialect`` need no key. After a 403 or 429 ask the user before trying anything else.

    ``lemma_key`` is a CAL lemma, one space and its part of speech (``mlk N``; a verb is ``V``
    for all its stems). Give either ``text_ids`` (1-8 CAL text numbers) or ``dialect_id``, whose
    schema lists the codes; the ids 1, 2 and 3 of ``cal_kwic_dialects`` do not work here.
    CAL also searches lemmas cross-referenced in its lexicon, unless ``include_xrefs`` is false.

    One call reads one page of up to 100 hits and costs one unit of the key's daily quota. Use
    ``count_only`` first for a common lemma, and ask the user before reading many pages.

    ``kwic`` is CAL's JSON. ``counts`` per key can add up to more than ``total``. A hit's ``coord``
    and ``word_num`` are the ``coordinate`` and ``word_index`` of ``cal_token_analysis``.
    ``variant_only`` true: the word is only in a variant reading; say so.
    ``status`` is ``found``, ``no_hits``, ``not_searched`` (CAL could search none of the texts) or
    ``not_found`` (no entry and no occurrence). ``text_status`` gives each text's state: 0 means
    absence only if ``searched``. A dialect search has none and omits restricted texts.

    To name a hit's text, pass the first five digits of ``coord`` to ``cal_text_catalogue`` as
    ``category_id``. If that lists subtexts, the next digits begin with a ``subtext_id``
    (4440320612103: 44403, 206); if several fit, do not guess.

    ``line`` keeps the edition's marks: ``[ ]`` broken text, ``?`` an unclear letter, ``*`` a very
    uncertain one. Tell the user when a word you quote has them.
    """

    context = ctx.request_context.lifespan_context
    result = await KwicApiService(context.client, context.api_key).search(
        lemma_key,
        dialect_id=dialect_id,
        text_ids=text_ids,
        count_only=count_only,
        include_xrefs=include_xrefs,
        page=page,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_colloc_api",
    title="Find CAL lemmas near one another (user's CAL API key)",
    structured_output=True,
)
async def cal_colloc_api(
    words: list[list[str]],
    ctx: Context[AppContext],
    within: int = 5,
    any_order: bool = True,
    dialect_id: ApiDialectCode = None,
    text_ids: list[str] | None = None,
    count_only: bool = False,
    include_xrefs: bool = True,
    page: int = 1,
) -> dict[str, object]:
    """Return the places where two or three lemmas occur near one another in CAL's texts.

    Requires the user's own CAL API key, with access to CAL's colloc endpoint, in this server's
    ``CAL_API_KEY`` environment variable. Without one it returns ``api_key_required``. After a 403
    or 429 ask the user before trying anything else.

    ``words`` has two or three positions, each a list of 1-8 alternative CAL lemma keys:
    ``[["mlk N"], ["swsy N", "rk$ N"]]`` is "king" near either word for "horse". To search by
    meaning, find the keys with ``cal_gloss_search`` and tell the user which you chose.
    ``within`` (1-50) is the largest distance between the outermost words; adjacent words are 1
    apart, two lemmas in one written word 0. With ``any_order`` false they must come in the given
    order. ``dialect_id``, ``text_ids``, ``count_only``, ``include_xrefs`` and ``page`` work
    as in ``cal_kwic_api``.

    One call reads one page of up to 100 matches and costs one unit of quota. Prefer ``text_ids``
    or one dialect: all Syriac can take 30 seconds. Ask the user before reading many pages.

    ``collocations`` is CAL's JSON: ``searched`` keys, ``scope``, ``total``, and ``hits`` with
    ``distance``, ``words`` (``coord`` and ``word_num`` fit ``cal_token_analysis``) and
    ``lines``, marked and coordinated as in ``cal_kwic_api``. Each occurrence of the first word
    gives at most one match. Matches can cross verses, so compare the ``coord`` values.
    ``variant_only`` true: it rests on a variant reading; perhaps no manuscript has all the
    words. Say so.
    ``status`` is ``found``, ``no_hits``, ``not_searched`` or ``not_found`` (CAL knows no lemma of
    one position); ``text_status`` is as in ``cal_kwic_api``.
    ``not_in_lexicon`` lists probable typos, but not in proper names. Before reporting ``no_hits``
    as absence, check that each key occurs there (``cal_kwic_api`` with ``count_only``): CAL may
    file the word under another key.
    """

    context = ctx.request_context.lifespan_context
    result = await CollocApiService(context.client, context.api_key).search(
        words,
        within=within,
        any_order=any_order,
        dialect_id=dialect_id,
        text_ids=text_ids,
        count_only=count_only,
        include_xrefs=include_xrefs,
        page=page,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_compare_api",
    title="Compare passages in two to four CAL texts (user's CAL API key)",
    structured_output=True,
)
async def cal_compare_api(
    witness1: str,
    witness2: str,
    passages: str,
    ctx: Context[AppContext],
    witness3: str | None = None,
    witness4: str | None = None,
) -> dict[str, object]:
    """Compare the same passages in two to four CAL texts, morpheme by morpheme, as CAL aligns them.

    Requires the user's own CAL API key, with access to CAL's comparison endpoint, in this
    server's ``CAL_API_KEY`` environment variable. After a 403 or 429 ask the user before trying
    anything else. For one biblical verse without a key use ``cal_targum_parallel``.

    A witness is the fixed beginning of a text's line coordinates: the five-digit file number and
    often more digits. Take it from a ``coordinate`` of ``cal_text_page``; do not guess. Every
    witness is compared with ``witness1``. ``passages`` is the rest of the coordinate: ``2201``, a
    range ``2201-2203``, or ``2201:0107`` with one part per witness where the numbers differ;
    separate several with commas. Neofiti and Onqelos, Genesis 22:1-3: ``540011``, ``51001``,
    ``2201-2203``. One call costs one unit and takes up to 50 passages, but each adds several
    kilobytes: ask for a few.

    ``comparison`` is CAL's JSON. ``pairs`` and ``gaps`` give positions in each line's
    ``morphemes``; ``gaps`` holds what has no partner. ``missing`` means that CAL has no line at
    that coordinate, often because the witness or number is wrong; never report it, or
    ``not_comparable``, as a difference or as absence from the text. ``status`` is
    ``not_compared`` if nothing could be compared. The pairs and ``closer`` are CAL's automatic
    aids: check them against the lines. ``source_url`` is the API request and opens only with a key.
    """
    context = ctx.request_context.lifespan_context
    return await compare(
        context.client, context.api_key, witness1, witness2, passages, witness3, witness4
    )


@mcp.tool(
    name="cal_greek_text_api",
    title="Read the Greek Bible beside the Peshitta (user's CAL API key)",
    structured_output=True,
)
async def cal_greek_text_api(
    book: GreekBookLabel,
    chapter: int,
    ctx: Context[AppContext],
    verse: int | None = None,
    include_peshitta: bool = True,
) -> dict[str, object]:
    """Return the Greek Bible text of one verse or chapter, with the Peshitta beside it.

    Requires the user's own CAL API key, with access to CAL's kwic endpoint, in this server's
    ``CAL_API_KEY`` environment variable. Without one it returns ``api_key_required``. After a 403
    or 429 ask the user before trying anything else.

    Omit ``verse`` for the whole chapter. Give Hebrew Bible (and Peshitta) numbers,
    not those of a printed Septuagint: for Greek Psalm 50 ask for Psalm 51. Bel, Dragon (verses from
    23), Susanna and Letter of Jeremiah (verse required) have chapter 1. One call costs one unit of
    quota. Ask the user before reading many chapters.

    ``text`` is CAL's JSON: ``greek`` and ``peshitta`` lists of ``coord`` and ``line``. The Syriac
    is in CAL code with CAL's variant marks; ``cal_text_page`` shows it in Syriac script. If
    ``truncated`` is true, lines are missing: say so and ask for single verses.

    Pair lines by ``coord`` without its first character; the lists can differ in length. Either
    may lack a verse or have several lines for it; in Daniel 3 an ``x`` marks a second verse with
    the same number. The same ``coord`` does not prove that the lines correspond: in Malachi
    3:22-24 they are different verses. Compare the contents before drawing conclusions, and do not
    report a missing verse as absent from the Greek Bible. CAL's text has gaps, such as Psalm
    64:3, and the SBL edition leaves out verses that other editions print: John 7:53-8:11 and the
    doxology of Romans 16:25-27 (CAL's Greek 16:27 is the closing grace). CAL gives no Greek
    parsing or lemmas, so any analysis of the Greek is yours, not CAL's.

    ``status`` is ``found`` or ``not_found`` (CAL has no lines at this number). Credit the
    edition in ``provenance.greek_source`` as well as CAL. CAL has no public page of the Greek;
    ``source_url`` is the API request and opens only with a key.
    """

    context = ctx.request_context.lifespan_context
    result = await GreekTextApiService(context.client, context.api_key).read(
        book, chapter, verse, include_peshitta=include_peshitta
    )
    return result.to_dict()


@mcp.tool(
    name="cal_kwic_full_context",
    title="Read full CAL context for one KWIC hit",
    structured_output=True,
)
async def cal_kwic_full_context(
    file_id: str,
    target_coordinate: str,
    charset: str,
    ctx: Context[AppContext],
    subtext_id: str | None = None,
) -> dict[str, object]:
    """Follow one returned CAL KWIC hit into its bounded full-context page.

    Pass the hit's ``file_id``, ``target_coordinate``, ``charset``, and optional
    ``subtext_id`` exactly as returned. CAL's KWIC selectors can contain ASCII letters (subtext
    ``AR`` with target ``23350AR201``); they are opaque and preserved exactly, and a
    letter-bearing target must start with the file id plus subtext id. Charset is one of
    ``R``, ``H``, ``M`` (Mandaic), ``S``, ``T`` or ``U``. Arbitrary URLs are not accepted and no
    returned links are followed. One explicit call submits at most one new logical CAL request;
    a completed cache hit performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ConcordanceService(client).kwic_full_context(
        file_id,
        target_coordinate,
        charset,
        subtext_id=subtext_id,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_bibliography_authors",
    title="Find exact CAL bibliography authors",
    structured_output=True,
)
async def cal_bibliography_authors(
    prefix: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's ordered exact author choices for a 1-6 character prefix.

    Ambiguous prefixes remain explicit choices. Use a returned author value in a separate
    ``cal_bibliography_author`` call.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await BibliographyService(client).authors(prefix)
    return result.to_dict()


@mcp.tool(
    name="cal_bibliography_author",
    title="Search CAL bibliography by exact author",
    structured_output=True,
)
async def cal_bibliography_author(
    author: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL bibliography records for one exact author value.

    Reuse an exact value returned by ``cal_bibliography_authors`` rather than guessing among
    prefix matches. Citation text, Unicode, and CAL record links are preserved.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await BibliographyService(client).author(author)
    return result.to_dict()


@mcp.tool(
    name="cal_bibliography_keyword",
    title="Search CAL bibliography by exact text or subject tag",
    structured_output=True,
)
async def cal_bibliography_keyword(
    keyword: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return records for one exact CAL text/subject bibliography tag.

    ``keyword`` follows CAL's bibliography tag vocabulary; it is not fuzzy or full-text
    search. Returned record tags can be reused in later explicit calls.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await BibliographyService(client).keyword(keyword)
    return result.to_dict()


@mcp.tool(
    name="cal_bibliography_lemma",
    title="Search CAL bibliography by exact lemma",
    structured_output=True,
)
async def cal_bibliography_lemma(
    lemma_key: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return bibliography records for one exact canonical CAL lemma key.

    Reuse canonical lemma keys returned by CAL-MCP where possible. Linked lemma keys and CAL
    tags are preserved for explicit follow-up calls.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await BibliographyService(client).lemma(lemma_key)
    return result.to_dict()


@mcp.tool(
    name="cal_bibliography_recent",
    title="Browse CAL's recent bibliography",
    structured_output=True,
)
async def cal_bibliography_recent(
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's ordered recent-bibliography snapshot with provenance.

    CAL, not the caller or local date, chooses which five years are shown. No year
    filter or pagination is available. Every source record and linked tag remains
    in CAL order, including repeated-looking records. One explicit call submits
    at most one new logical CAL request; a completed cache hit performs no new
    upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await BibliographyService(client).recent()
    return result.to_dict()


@mcp.tool(
    name="cal_targum_parallel",
    title="Compare one biblical verse across CAL Targum sources",
    structured_output=True,
)
async def cal_targum_parallel(
    book: BiblicalBookLabel,
    chapter: int,
    verse: int,
    ctx: Context[AppContext],
    include_peshitta: bool = False,
    include_samaritan: bool = False,
) -> dict[str, object]:
    """Return CAL's ordered MT/Targum readings for one explicit biblical verse.

    ``book`` is one of CAL's 36 selector labels listed in the input schema (CAL's own
    abbreviations, e.g. ``Gen``, ``1 Sam``, ``Psalms``; not ``Genesis``). Peshitta and
    Samaritan are optional upstream comparison sources and are never fabricated when CAL has
    no reading.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumService(client).parallel(
        book,
        chapter,
        verse,
        include_peshitta=include_peshitta,
        include_samaritan=include_samaritan,
    )
    return result.to_dict()


@mcp.tool(
    name="cal_targum_concordance",
    title="Count a CAL lemma across Targum sources",
    structured_output=True,
)
async def cal_targum_concordance(
    lemma_key: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's ordered Targum-specific occurrence counts for one lemma key.

    A complete all-zero CAL table is preserved as a valid zero-result concordance.
    A row's ``section`` is set only when CAL renders an explicit section header; label rows
    CAL renders without applying them as a grouping are listed in ``section_labels`` with
    their position (``row_index``) instead. Detailed source examples remain separate
    explicit follow-up requests.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumService(client).concordance(lemma_key)
    return result.to_dict()


@mcp.tool(
    name="cal_targum_concordance_examples",
    title="Read one selected CAL Targum concordance KWIC text group",
    structured_output=True,
)
async def cal_targum_concordance_examples(
    lemma_key: str,
    text_ids: list[str],
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Follow one Targum concordance row using its explicit ordered text_ids.

    Use ``lemma_key`` and a row's ``text_ids`` from
    ``cal_targum_concordance``. Never supply arbitrary CAL URLs or combine
    separate returned text groups. Exactly one GET on a cache miss.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumConcordanceExamplesService(client).examples(lemma_key, text_ids)
    return result.to_dict()


@mcp.tool(
    name="cal_targum_hebrew_lemmas",
    title="Discover MT Hebrew lemmas for CAL Targum reflex study",
    structured_output=True,
)
async def cal_targum_hebrew_lemmas(
    initial: str,
    targum: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return ordered CAL MT-lemma choices for one Hebrew initial and Targum source.

    ``targum`` is currently ``onqelos`` or ``neofiti``. Returned MT lemma IDs are opaque
    CAL selector identifiers for a later explicit ``cal_targum_hebrew_reflexes`` call.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumService(client).hebrew_lemmas(initial, targum)
    return result.to_dict()


@mcp.tool(
    name="cal_targum_hebrew_reflexes",
    title="Find Targumic reflexes of one selected MT Hebrew lemma",
    structured_output=True,
)
async def cal_targum_hebrew_reflexes(
    targum: str,
    mt_lemma_id: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL Aramaic lemma correspondences for one selected MT lemma.

    Use an opaque ID returned by ``cal_targum_hebrew_lemmas``. CAL currently supports the
    exposed workflow for Onqelos and Neofiti; no hidden example traversal is performed.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumService(client).hebrew_reflexes(targum, mt_lemma_id)
    return result.to_dict()


@mcp.tool(
    name="cal_targum_reflex_examples",
    title="Read one selected Onqelos or Neofiti Hebrew-reflex example page",
    structured_output=True,
)
async def cal_targum_reflex_examples(
    targum: str,
    mt_lemma_id: str,
    lemma_key: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Follow a returned reflex using exact CAL selectors, never an arbitrary URL.

    Use ``targum`` and ``mt_lemma_id`` from ``cal_targum_hebrew_reflexes`` and
    the chosen row's canonical ``lemma_key``. Exactly one GET is fetched on a
    cache miss; no other reflexes, chapter links or lexical entries are followed.
    Ordered MT/Targum text blocks are preserved, including repetitions.
    """

    client = ctx.request_context.lifespan_context.client
    result = await TargumReflexExamplesService(client).examples(targum, mt_lemma_id, lemma_key)
    return result.to_dict()


@mcp.tool(
    name="cal_syriac_texts",
    title="Browse one CAL Syriac text category",
    structured_output=True,
)
async def cal_syriac_texts(
    category: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return one bounded CAL Syriac text-category listing.

    ``category`` is a CAL-MCP descriptive slug, not CAL's private numeric category value.
    Direct text, grouped-navigation, and catalogue results remain distinct and are never
    followed automatically. Use ``cal_syriac_group`` for returned GROUP selectors and the
    generic text tools for explicit direct-text/catalogue follow-up.
    """

    client = ctx.request_context.lifespan_context.client
    result = await SyriacService(client).texts(category)
    return result.to_dict()


@mcp.tool(
    name="cal_syriac_group",
    title="Browse one returned CAL Syriac grouped-text selector",
    structured_output=True,
)
async def cal_syriac_group(
    group_id: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Follow one GROUP selector returned by ``cal_syriac_texts``.

    ``group_id`` is CAL's grouped-text selector, not a generic file or catalogue identifier.
    Returned child navigation remains ordered metadata and is never followed recursively.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await SyriacService(client).group(group_id)
    return result.to_dict()


@mcp.tool(
    name="cal_syriac_missing_words",
    title="List CAL Syriac headwords absent from A Syriac Lexicon",
    structured_output=True,
)
async def cal_syriac_missing_words(
    category: SyriacMissingWordCategory,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return one CAL-curated missing-from-A-Syriac-Lexicon category.

    This is CAL's published comparison surface against A Syriac Lexicon, not SEDRA and not
    an adapter-inferred equivalence. Full CAL lexicon entries require a separate explicit
    lookup.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await SyriacService(client).missing_words(category)
    return result.to_dict()


@mcp.tool(
    name="cal_syriac_peshitta_parallel",
    title="Compare one biblical verse in MT and CAL Peshitta",
    structured_output=True,
)
async def cal_syriac_peshitta_parallel(
    book: BiblicalBookLabel,
    chapter: int,
    verse: int,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's MT/Peshitta comparison for one explicit biblical verse.

    ``book`` is one of CAL's 36 Hebrew Bible selector labels listed in the input schema (e.g.
    ``Gen``, ``Isaiah``); New Testament books are not part of this CAL comparison.

    The result preserves CAL Hebrew/Syriac text and the Peshitta source link. Invalid
    coordinates are a typed not-found state; previous/next verse links are never followed.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await SyriacService(client).peshitta_parallel(book, chapter, verse)
    return result.to_dict()


@mcp.tool(
    name="cal_external_citation_dialects",
    title="Discover CAL dialects with external citations",
    structured_output=True,
)
async def cal_external_citation_dialects(
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's current dialect choices for citations from non-online texts.

    Use one returned ``dialect_id`` in a separate ``cal_external_citation_sources`` call.
    It does not enumerate sources.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ExternalCitationService(client).dialects()
    return result.to_dict()


@mcp.tool(
    name="cal_external_citation_sources",
    title="List cited non-online CAL sources in one dialect",
    structured_output=True,
)
async def cal_external_citation_sources(
    dialect_id: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL source abbreviations/descriptions for one explicit dialect.

    ``dialect_id`` must come from ``cal_external_citation_dialects``. The returned sources
    have citations in CAL but no full online text; no source or citation is followed
    automatically.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ExternalCitationService(client).sources(dialect_id)
    return result.to_dict()


@mcp.tool(
    name="cal_external_citations",
    title="Retrieve CAL citations for one non-online source",
    structured_output=True,
)
async def cal_external_citations(
    source_abbrev: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's ordered lexical citations for one exact external source abbreviation.

    ``source_abbrev`` should come from ``cal_external_citation_sources``. Lexical-entry links
    are preserved as metadata but are never followed automatically, and the source is not
    represented as an online CAL passage.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await ExternalCitationService(client).citations(source_abbrev)
    return result.to_dict()


@mcp.tool(
    name="cal_dictionary_collation",
    title="Collate one CAL dictionary page",
    structured_output=True,
)
async def cal_dictionary_collation(
    source: DictionarySource,
    page: str,
    ctx: Context[AppContext],
) -> dict[str, object]:
    """Return CAL's stored lemma correspondences for one dictionary page reference.

    ``source`` is a readable CAL-MCP dictionary identifier. ``page`` accepts CAL's documented
    decimal page syntax, including volume-qualified lists such as ``1:134, 2:212``. Returned
    lemma links are never followed automatically.

    One explicit call submits at most one new logical CAL request. A completed cache hit
    performs no new upstream I/O.
    """

    client = ctx.request_context.lifespan_context.client
    result = await DictionaryCollationService(client).collate(source, page)
    return result.to_dict()


_CLI_DESCRIPTION = (
    "Run the CAL-MCP server, a read-only MCP adapter over the Comprehensive Aramaic Lexicon "
    "(https://cal.huc.edu), over stdio. It is meant to be launched by an MCP client, which "
    "talks to it on stdin/stdout; run without arguments it waits for that client."
)
_CLI_EPILOG = "Documentation: https://github.com/alexsosn/CAL-MCP/tree/main/docs"
_CLI_ARGUMENTS = frozenset({"-h", "--help", "--version"})


def main(argv: Sequence[str] | None = None) -> None:
    """Run the CAL-MCP server over stdio, or print help or the version and exit."""

    parser = argparse.ArgumentParser(
        prog="cal-mcp", description=_CLI_DESCRIPTION, epilog=_CLI_EPILOG, allow_abbrev=False
    )
    parser.add_argument("--version", action="version", version=f"cal-mcp {__version__}")
    arguments = list(sys.argv[1:] if argv is None else argv)
    # Reject anything else before argparse acts on --help/--version, so a stray argument never
    # starts the server or exits 0 (argparse alone would honour --version first).
    unknown = [item for item in arguments if item not in _CLI_ARGUMENTS]
    if unknown:
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    parser.parse_args(arguments)
    mcp.run()
