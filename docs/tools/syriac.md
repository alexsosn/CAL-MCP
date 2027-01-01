# CAL Syriac Studies

CAL-MCP exposes four bounded task-level operations over CAL's current Syriac Studies interfaces, and one, [`cal_greek_text_api`](#cal_greek_text_api), over CAL's JSON API with your own key. Each valid explicit operation submits at most one new logical CAL request to the shared client. Returned text/group/catalogue navigation, lexicon-entry links, and Peshitta chapter links are metadata for explicit follow-up calls; CAL-MCP never walks categories, opens every text, expands every lexical entry, advances through verses, or builds a local Syriac corpus.

## Which tool to use

| Goal | Tool |
| --- | --- |
| Browse one CAL Syriac text category | `cal_syriac_texts(category)` |
| Follow one returned Syriac grouped-text selector | `cal_syriac_group(group_id)` |
| List one CAL-curated class of Syriac headwords absent from *A Syriac Lexicon* | `cal_syriac_missing_words(category)` |
| Compare one biblical verse in MT and CAL's Peshitta view | `cal_syriac_peshitta_parallel(book, chapter, verse)` |
| Read a verse or chapter of the Greek Bible beside the Peshitta (needs your CAL API key; not yet released) | `cal_greek_text_api(book, chapter, verse=None, include_peshitta=True)` |

The CAL Syriac Studies page also links to citations from texts that are not in the online text database. That is the same generic external-citation family exposed by `cal_external_citation_dialects`, `cal_external_citation_sources`, and `cal_external_citations`, so CAL-MCP deliberately does **not** duplicate it as a Syriac-only tool.

Ordinary Syriac lexicon lookup, text retrieval, token analysis, concordance, and KWIC likewise stay on the existing general CAL-MCP tools rather than being reimplemented behind specialist names.

## Discover Syriac from the root text catalogue

Root `cal_text_catalogue()` preserves CAL's current `Syriac -> AvailSyr.html` branch as an operation-aware item in `specialized_collections` rather than inventing a decimal CAL category identifier. The item names `follow_up_tool="cal_syriac_texts"`, `selector_name="category"`, and returns the ordered `supported_selectors` accepted by this CAL-MCP build. Those selector strings come from the same local category configuration used by `cal_syriac_texts`; they are CAL-MCP routing metadata, not synthetic CAL IDs.

A machine-actionable discovery sequence is therefore:

```text
root = cal_text_catalogue()
syriac = root.specialized_collections[collection_key="syriac"]
cal_syriac_texts(category=<one syriac.supported_selectors value>)
```

The root call remains one logical `newtextmenu.html` request on a cache miss and does **not** prefetch `AvailSyr.html` or enumerate Syriac classifications. Selecting a category is a separate explicit request.

## `cal_syriac_texts`

```text
cal_syriac_texts(category: string)
```

`category` is a stable CAL-MCP descriptive slug. The current supported values are:

```text
ot-peshitta
old-syriac-gospels
nt-peshitta
apocryphal-pseudepigraphal
commentaries
metrical-homilies-hymns
dispute-poems
religion
archival
canonical
documents
syro-roman-law-book
canon-law
magic
science-philosophy
history
novels-histories
martyrologies
various
inscriptions
```

Some CAL Syriac categories are static pages; others use CAL's numeric category selector internally. Numeric CAL category values are private adapter details and are never public MCP parameters.

Each item preserves:

- CAL's upstream text/group identifier;
- CAL's rendered label;
- `navigation_kind`, one of `text`, `group`, or `catalogue`;
- an absolute same-origin CAL navigation URL;
- an optional same-origin file-information URL.

The navigation kinds describe the next explicit CAL-MCP operation rather than exposing CAL's private form fields:

- `text` points directly into CAL's ordinary text browser. Use `cal_text_page` in a later explicit call when the returned item identifies a text.
- `group` represents CAL's Syriac `keyword=` grouped navigation. Pass the returned `upstream_id` to `cal_syriac_group`; a group selector remains distinct from a generic text `file_id` or catalogue `subtext` identifier.
- `catalogue` represents CAL's shallow `showsubtexts.php?subtext=<id>` text/book catalogue. Use the returned `upstream_id` with `cal_text_catalogue`.

Current Peshitta book rows use `catalogue` navigation. For example, the OT Peshitta Genesis row returns `upstream_id="62001"`; an explicit caller-controlled sequence is:

```text
cal_syriac_texts(category="ot-peshitta")
cal_text_catalogue(category_id="62001")
cal_text_page(file_id="62001", subtext_id="01")
```

The NT Peshitta uses the same composition; for example Matthew is exposed under catalogue identifier `62040`. `cal_syriac_texts` does **not** prefetch a chapter, and `cal_text_catalogue` does not fetch chapter contents. Each follow-up remains a separate user-initiated operation.

The parser rejects duplicate identifiers, multiple navigation targets in one semantic row, ambiguous `showsubtexts.php` links that expose both group and catalogue selectors, detached or contradictory information links, malformed identifiers, cross-origin links, wrong category headings, and successful-looking pages whose current category-row semantics disappeared.

## `cal_syriac_group`

```text
cal_syriac_group(group_id: string)
```

`group_id` is the positive decimal `upstream_id` from a `cal_syriac_texts` item whose `navigation_kind` is `group`. It belongs to CAL's Syriac grouped-text `keyword` selector namespace. CAL-MCP does not reinterpret the same digits as a generic text `file_id` or a generic catalogue `subtext` identifier.

The adapter submits only the semantic selector represented by the returned GROUP row. It does **not** synthesize a `cset`, `script`, `file`, or `subtext` value. Private CAL presentation fields remain adapter details rather than public inputs.

The result contains:

- the selected `group_id`;
- ordered child `items` using the same `text` / `group` / `catalogue` navigation model as `cal_syriac_texts`;
- normal CAL provenance, including `operation: "syriac_group"` and `group_id`.

Returned children are navigation metadata only. A nested `group` requires another explicit `cal_syriac_group` call; a `catalogue` can be passed explicitly to `cal_text_catalogue`; and a direct `text` can be followed explicitly through the ordinary text tools. Every item has `subtext_id`. On CAL's current card layout (since 2026-09) a group's children are subtexts of one file, for example EphPar `60420` hymns `01`–`15` and Old Syriac inscriptions `61000` `001`–`081`. Each such child is a `text` item with the file as `upstream_id` and CAL's `sub` as `subtext_id`: open it with `cal_text_page(file_id=upstream_id, subtext_id=subtext_id)`. Items without a subtext have `subtext_id: null`. The group operation never recurses, opens child texts, or prefetches a catalogue.

The group response must come from CAL's `showsubtexts.php` family with exactly one `keyword` value matching the requested `group_id`. A repeated/mismatched selector, an extra response query control, an ambiguous or cross-origin child route, duplicate child identifier, contradictory information link, or successful-looking page with no recognized child rows fails closed as `SyriacParseError`. On the card layout, the page must hold exactly one group. CAL's script toggle and the group summary's information link must name the group, and the summary must be exactly one label plus that link. Every card must hold exactly one `book-link` (to the group's own file, with a decimal `sub` and script `S` or `R`) and at most one `info-link` naming the card's file or file + sub. Only CAL's banner navigation, the page title and the toggle label may surround the group: any other link, or any text outside the cards' links, fails closed instead of being dropped.

## `cal_syriac_missing_words`

```text
cal_syriac_missing_words(category: string)
```

This exposes CAL's own curated lists headed as words “not found in *A Syriac Lexicon*” that nevertheless have citations in CAL. The comparison target is therefore **CAL's published *A Syriac Lexicon* surface**. CAL-MCP does not reinterpret the lists as SEDRA coverage, a universal Syriac-dictionary comparison, or an automatically inferred lexical equivalence.

The MCP input schema exposes `category` as an enum containing exactly the supported values, so clients can enumerate valid choices before calling the tool. Invalid choices return a structured `invalid_input` error listing those choices without contacting CAL. Categories are exact slugs, not Syriac text-category selectors.

Supported categories are:

```text
adjectives
adverbs
miscellaneous
nomina-agentis
abstracts
verbal-nouns
verbs
masculine-nouns
feminine-nouns
```

Each result preserves:

- `dictionary_label` (`A Syriac Lexicon` from CAL's current interface);
- CAL's rendered heading;
- ordered items;
- canonical CAL `lemma_key`;
- CAL-rendered headword/POS label;
- optional rendered note/gloss text;
- absolute same-origin CAL entry URL;
- provenance.

Returned entry URLs are not followed. Use `cal_lexicon_lookup` in a separate explicit call if the full CAL entry is needed.

The parser fails closed on duplicate lemma keys, malformed or noncanonical lemma links, cross-origin entry targets, missing list semantics, or a page whose dictionary-comparison heading no longer matches the selected surface.

## `cal_syriac_peshitta_parallel`

```text
cal_syriac_peshitta_parallel(
    book: string,
    chapter: integer,
    verse: integer,
)
```

The tool submits one explicit verse to CAL's current MT/Peshitta comparison endpoint and preserves:

- `status`: `found` or `not_found`;
- CAL's exact public book label and current internal book identifier;
- chapter and verse;
- rendered MT Hebrew text when found;
- CAL's Peshitta label;
- rendered Syriac Peshitta text when found;
- CAL's same-origin Peshitta chapter URL when found;
- provenance.

The accepted book labels are CAL's current selector labels, covering the 36 Hebrew Bible books CAL compares (New Testament books such as `Matthew` are not part of this comparison). The MCP input schema publishes them as a JSON-schema `enum` in CAL's selector order, and an invalid `book` fails locally, with no CAL request, as `invalid_input` listing every accepted label:

```text
Gen, Exod, Levit, Numb, Deut, Joshua, Judges,
1 Sam, 2 Sam, 1 Kings, 2 Kings, Isaiah, Jeremiah, Ezekiel,
Hosea, Joel, Amos, Obadiah, Jonah, Micah, Nahum, Hab., Zeph.,
Haggai, Zechariah, Malachi, Psalms, Job, Proverbs, Ruth,
Song of Songs, Qoheleth, Lamentations, Esther,
1 Chronicles, 2 Chronicles
```

CAL heads the returned MT/Peshitta verse with its own book abbreviation (for example `Ps 23:1`, `Sam1 1:1`, `Chron1 1:1`). CAL-MCP accepts the page only when that heading names the requested chapter and verse with CAL's recorded label for the requested book (or the exact selector label), so a page for another book or verse fails closed. The result's `book` is always the selector label you passed.

CAL repeats the verse coordinate at the end of every displayed MT line, inside the Hebrew text (for example `… הַשָּׁמַיִם Gen 1:1` / `וְאֵת הָאָרֶץ Gen 1:1`). CAL-MCP removes only that exact, validated heading coordinate from each line and joins the lines with one space, so `mt_text` contains only CAL's MT text. CAL's `<br>` line breaks are the only line boundaries. A line that lacks the label while others carry it, a line that is only a label, a different coordinate, or any chapter:verse-shaped text left in the MT after that removal (glued to a word, bracketed, a verse range, a bare `1:1`, or joined by markup other than `<br>`) fails closed as `parser_drift` rather than being guessed at.

`chapter` and `verse` must be positive integers no greater than 999. Invalid public values fail before transport.

CAL currently reports a nonexistent coordinate through an HTTP-200 page containing an explicit `error in coord` / `error in coordinate` marker. CAL-MCP returns `status: "not_found"` only when that marker occurs without a contradictory valid comparison result. Wrong-reference headings, marker/result contradictions, missing Hebrew or Syriac result semantics, unexpected endpoint families, or cross-origin chapter links fail closed as `SyriacParseError`.

Conflicting script labels within a parallel reading cause `parser_drift`. Inline formatting preserves the order of the text.

The returned Peshitta chapter URL is navigation metadata only. CAL-MCP never follows previous/next verse links or prefetches the chapter.

## `cal_greek_text_api`

Not yet released. It answers questions such as "how does the Peshitta of 1 Chronicles 12 compare with the Greek?". It needs [your own CAL API key](../configuration.md#cal-api-key-optional), and CAL must have opened its `kwic` endpoint for that key. CAL has no public page of the Greek text.

```text
cal_greek_text_api(book="1 Chronicles", chapter=12)
cal_greek_text_api(book="Psalms", chapter=23, verse=1)
cal_greek_text_api(book="Matthew", chapter=5, include_peshitta=False)
```

**References.** `book` is one of the labels in the tool's schema. The Hebrew Bible has the same labels as in `cal_syriac_peshitta_parallel`. CAL-MCP builds CAL's coordinate, whose form differs from book to book. Give the numbers of the Hebrew Bible, which the Peshitta shares, and not those of a printed Septuagint: for Greek Psalm 50 ask for Psalm 51. `Bel`, `Dragon`, `Susanna` and `Letter of Jeremiah` have only chapter 1. The verses of `Dragon` start at 23. CAL-MCP reads the `Letter of Jeremiah` one verse at a time.

Some chapters of printed Bibles have other numbers in CAL. The tool refuses them without a request and says where the text is:

| Printed | In CAL |
| --- | --- |
| Daniel 13; 14 | `Susanna`; `Bel` and `Dragon` |
| Daniel 3:91–100 (Greek editions) | Daniel 3:24–33, in the lines marked `x` |
| Baruch 6 | `Letter of Jeremiah` |
| Malachi 4:1–6 | Malachi 3:19–24 |
| Esther 10:4–16:24 (the additions) | inside Esther 1:1, 3:13, 4:17, 5:1, 5:2, 8:12 and 10:3 |

Joel has four chapters, as in the Hebrew Bible. Joel 2:28–32 of English Bibles is 3:1–5, and Joel 3 is chapter 4. The Prayer of Manasseh, the Apocryphal Psalms and the second Syriac versions of Tobit and 1 Maccabees are not offered, because no Greek was found for them.

**Result.** `text` is CAL's JSON as CAL sends it:

- `greek` and `peshitta` are lists of lines with `coord` and `line`. The Syriac is in CAL code, with CAL's marks for variants. For Syriac script, open the chapter with `cal_text_page`; `cal_convert_script` does not read every variant mark.
- `truncated` is `true` if CAL cut either list at 400 lines.

`status` is `found`, or `not_found` if CAL has no lines at this number. One call costs one unit of quota, also when nothing is found.

**Comparing the two texts.** Match lines by `coord` without its first character (`G20010101` and `620010101`), because the lists can differ in length. Then compare the contents:

- Either text may lack a verse. A missing verse may be a gap in CAL's text: Psalm 64:3 is missing from the Greek. Or the edition leaves it out: the SBL Greek New Testament that CAL uses has no John 7:53–8:11 and no doxology in Romans 16:25–27, which other editions print. CAL's Greek Romans 16:27 is the closing grace, as in the Peshitta. Do not conclude that the Greek Bible lacks it.
- The same number can hold different verses. In Malachi 3, "Remember the law of Moses" is verse 24 in the Greek and verse 22 in the Peshitta.
- In Daniel 3 the additions and the rest of the chapter share the numbers 24 to 33. CAL marks the second group with `x`, and a request for verse 24 returns both.

CAL gives no parsing or lemmas for the Greek. Any analysis of it is the assistant's, not CAL's.

**Credit.** CAL took the New Testament from the [SBL Greek New Testament](https://github.com/LogosBible/SBLGNT) and the other books from a [digital edition of Swete](https://github.com/eliranwong/LXX-Swete-1930). Name the edition as well as CAL; `provenance.greek_source` gives it. `provenance.source_url` is the API request, which opens only with a key.

## Unicode and rendered-text fidelity

CAL's rendered Hebrew and Syriac text is preserved through ordinary HTML text extraction. Script/style content is excluded from semantic parsing and malformed unclosed ignored subtrees fail closed rather than contributing false markers.

CAL-MCP does not add vocalization, transliteration, morphology, emendation, or reconstructed readings to these specialist results.

## Request and traversal bounds

Each valid explicit operation submits at most one new logical CAL request to the shared client:

- one selected text-category request;
- one caller-selected Syriac group request;
- one selected missing-word-category request;
- one selected MT/Peshitta verse request.

There is no hidden category enumeration, group traversal, catalogue traversal, text fetch, dictionary-entry expansion, alphabet walk, verse walking, chapter prefetch, external-citation crawl, background indexing, or local mirror. The shared CAL HTTP client continues to enforce origin, redirect, timeout, concurrency, retry, cache/single-flight, and response-size policy.

Private upstream fields and values such as numeric `category`, `bookname`, `cset`, `file`, `keyword`, `subtext`, and `coord` are adapter implementation details and are not public MCP parameters.

### Shared cache, single-flight, and retry semantics

Each valid explicit operation in this family submits at most one new logical CAL request to the shared client. A completed cache hit performs zero new upstream I/O, and an identical simultaneous call can be a single-flight follower without duplicating the active request. Retryable failures may consume bounded retry transport attempts under the shared policy. These mechanisms do not create hidden traversal, prefetch, or background work.

## Provenance

Results include adapter provenance with:

- `source: "CAL"`;
- actual `source_url`;
- timezone-aware `retrieved_at`;
- operation name;
- selected public category, returned group selector, or book/chapter/verse;
- CAL's current internal category or book identifier when applicable.

Duplicate-request cache hits retain the original upstream retrieval timestamp and source URL under the shared request-layer provenance contract.

## Fixture-backed contracts

The normal test suite is offline. Reduced semantic fixtures were captured/rechecked during bounded Syriac audits and cover:

- root text-catalogue discovery of the exact dedicated Syriac branch as local follow-up metadata, including route-drift and no-prefetch regressions;
- dynamic Metrical Homilies and Hymns category rows with both direct text and grouped navigation plus file-information links;
- explicit grouped-text follow-up request identity, mixed child navigation, no recursion, selector contradictions, and malformed child-route failure using a reduced synthetic group page rather than an asserted current CAL group body;
- current OT and NT Peshitta category rows using shallow `catalogue` navigation;
- a current Peshitta Genesis chapter catalogue;
- a current missing-verbs page with canonical CAL lemma links and notes;
- Gen 1:1 MT/Peshitta Unicode output and CAL's Peshitta chapter link;
- CAL's explicit coordinate-not-found response;
- cross-origin, duplicate, contradictory, ambiguous, missing-semantic, noncanonical-link, wrong-heading, and ignored-script/style drift cases.

These fixtures are reduced parser contracts, not archived CAL pages. The original 2026-09-05 Syriac audit used 8 bounded CAL requests. The 2026-09-09 Peshitta routing correction was limited to the two Peshitta category pages and one representative immediate destination from each; it did not traverse chapter content, tokens, neighboring books, or returned navigation recursively. The 2026-09-09 grouped-text follow-up audit did not enumerate groups and did not establish a stable current group-page heading or charset requirement, so CAL-MCP does not invent either.