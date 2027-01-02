# Changelog

## 0.10.0 — 2027-01-02 (compare parallel passages)

- `cal_compare_api` compares the same passages in two to four texts, morpheme by morpheme, through CAL's JSON API (#497): parallel Targums, for example, or the Peshitta and the Old Syriac Gospels. The texts may be numbered differently. CAL does the alignment, and CAL's JSON is returned unchanged.
- It needs your own CAL API key, and a call costs one unit. `cal_targum_parallel` and `cal_syriac_peshitta_parallel` are unchanged and need no key.
- CAL-MCP now has 46 tools.

## 0.9.0 — 2027-01-01 (line analysis, Greek Bible, Jewish Literary Aramaic and bibliography tags)

- CAL-MCP now has 45 tools.

- `cal_line_analysis_api` analyses a whole line in one call (#474). It needs your own CAL API key with CAL's `getlex_line` endpoint, and CAL charges one unit per word.
- `cal_jla` browses and reads CAL's Dictionary of the Jewish Literary Aramaic Tradition (#475).
- `cal_bibliography_tags` finds the text and subject tags of CAL's bibliography (#476).
- Dividers in Mandaic texts are marked `is_lexical: false`, so they can be left out of word counts. They keep their word index (#483).
- `cal_greek_text_api` returns the Greek Bible text of a verse or chapter, with the Peshitta beside it, through CAL's JSON API (#491). It covers the Old and New Testaments and most of the deuterocanonical books that CAL has in Syriac. It needs your own CAL API key, with CAL's `kwic` endpoint opened for it.
- `cal_text_page` opens texts of several pages, such as Ahiqar (`23600`), in a chosen `script`. It took CAL's links to the other scripts for a sign that CAL had ignored the choice, and failed with `parser_drift` (#493).

## 0.8.0 — 2026-12-30 (texts with letters in their numbers, texts CAL could not search)

- `cal_kwic_api` and `cal_colloc_api` have a new `status`, `not_searched`: CAL could search none of the texts you named, so 0 says nothing about the word (#478). Before, this was `no_hits`. `text_status` gives the state of each text.
- Both tools explain CAL's new `variant_only`, which marks a word found only in a variant reading.
- **Changed argument:** `include_variants` is now `include_xrefs` in both tools. It concerns lemmas cross-referenced in CAL's lexicon, not textual variants. A call with the old name is refused.
- CAL now refuses an unknown dialect or text instead of counting 0, and the tools and guide say so.
- `cal_text_search` works again when a result has a letter in its number. "Giants" lists all nine manuscripts of the Book of Giants, and 6QGiants (`6Q8`) opens with `cal_text_page` (#480).
- `cal_text_catalogue` opens three lists that failed: the Yerushalmi Targum (`54`), the eastern inscriptions (`27`) and the informal Egyptian texts (`22`). The marginalia of Targum Neofiti, the Aramaic documents from ancient Bactria, the Clermont-Ganneau ostraca and the Samaria papyri open in `cal_text_page`, and their words can be analysed (#484).
- `cal_text_search("papyrus")` keeps results with identifiers such as `XX2335303` in their original order. These entries have `follow_up_tool: null` because CAL-MCP cannot open them (#486).
- A number in a form CAL-MCP does not know no longer hides the rest of a list.
- There are still 41 tools.

## 0.7.1 — 2026-12-26 (other words for an English search)

- `cal_gloss_search` now tells the assistant to try other English words when CAL may use an older or broader one: `octopus` finds nothing, `polyp` finds it (#470). An answer with five matches or fewer has a new field, `search_hint`, that says so. CAL-MCP still sends one unchanged search per call and adds no synonyms itself.
- There are still 41 tools.

## 0.7.0 — 2026-12-26 (shorter text pages, no ignored options)

- A tool refuses an argument it does not have and lists the accepted ones, instead of ignoring it (#456). Calls with stray arguments now fail.
- `cal_text_page` is much shorter. A word has its text and `word_index`; its coordinate is that of its line. Pass `include_token_links: true` for the earlier form, with a `coordinate` and `lexical_url` on every word (#460).
- The text copy of every successful result is written without indentation. The data are the same.
- `cal_kwic_api` and `cal_colloc_api` list CAL's dialect codes, explain the marks in a line, such as `[ ]` for broken text, and say how to find the name of a hit's text (#459).
- There are still 41 tools.

## 0.6.1 — 2026-12-26 (Qumran lists and Old Aramaic inscriptions)

- `cal_text_catalogue` opens the Qumran lists again. Two texts there, 6QGiants (`6Q8`) and column 7A of the Job Targum (`7A`), have a capital letter in their identifiers, and one of them made the whole list fail (#458). Their pages and word analyses open too.
- When CAL lists a text under an identifier CAL-MCP does not know, the error now names it.
- Old Aramaic inscriptions whose lines are numbered by face, such as Zakkur (`13200202a11`) and Sefire, open in `cal_text_page` and `cal_kwic_full_context` (#462). Empty word slots in full context are listed in `empty_word_indexes`, also after the last word in Hebrew and Mandaic script.
- `cal_text_line_comments` reads romanized lines with no uncertain reading or with several; before, it read only lines with exactly one (#463).
- `cal_text_page` answers `not_found` for a listed text that CAL holds no lines for, such as Panamuwa (#464).
- `cal_text_concordance` and `cal_kwic_texts` explain that CAL answers for the whole file when you ask for one of its texts (`13200202`), and name the number to use (#465).
- There are still 41 tools. Lines in `cal_kwic_full_context` have the new field `empty_word_indexes`; all other inputs and outputs keep their form.

## 0.6.0 — 2026-12-25 (searching all forms of a word, and words near one another)

- `cal_kwic_api` searches a lemma, together with the lexicon entries that cross-refer to it, through CAL's JSON API: in one dialect, all Syriac, all Jewish Babylonian Aramaic, or one to eight texts (#448). It returns totals only, or 100 occurrences per page. It needs your own CAL API key, with CAL's `kwic` endpoint opened for it.
- `cal_colloc_api` finds the places where two or three lemmas stand within 1 to 50 words of one another, through CAL's JSON API (#454). Each position takes up to eight alternative lemmas. It needs your own CAL API key, with CAL's `colloc` endpoint opened for it.
- The email for requesting a key now also asks for the `kwic` and `colloc` endpoints.
- The rules on crediting CAL and not crawling it now open the server's instructions, because some assistants cut long instructions.
- The installation guide explains how to install on a Mac with an Intel processor.
- There are now 41 tools. The other 39 keep their inputs and outputs.

## 0.5.3 — 2026-12-25 (browsing fix)

- Browsing works again for pages where CAL writes a part of speech in an unusual way, such as `adj,` or `n.m./f.(?)`. One such entry made the whole page fail, for example for headwords beginning with `mrx` or `rwm` (#449).
- All 39 tools keep their inputs and outputs.

## 0.5.2 — 2026-12-25 (lexical keys and concordances)

- `cal_kwic_texts` and `cal_kwic_dialect` recognize CAL’s parsing codes while retaining the submitted lexical key. Gloss and lexicon results flag an attested variant for `hd) R` (#439, #440).
- `cal_text_concordance` preserves the spaced keys in Targum Neofiti (#441).
- CAL JSON API calls have a separate 30-start rolling minute limit. A call waits about two seconds for the next slot instead of failing. HTML limits remain unchanged (#442).
- Added configuration help, periodic update instructions and CAL guidance links (#443, #444). All 39 tools remain available.

## 0.5.1 — 2026-12-24 (Syriac, Mandaic and Christian Palestinian Aramaic line comments)

- `cal_text_line_comments` now reads Syriac, Mandaic and Christian Palestinian Aramaic citations followed by Roman-script translations, including IshGen 3:9 and 3:11. The structural diagnostic recognizes the same source spans (#436).
- Line comments reject misplaced translations and ambiguous links. Targum and Peshitta parallels keep inline formatting inside the reading and reject conflicting script labels.
- All 39 tools retain their existing inputs and outputs.

## 0.5.0 — 2026-12-23 (exact entries and West Syriac pointing)

All 39 tools remain available. No additional key or dependency is required.

- Open an entry with `cal_lexicon_lookup(lemma_key="mn@(lm X")` in one request. Matching query and key pairs take the same path. A direct 404 returns `not_found` (#428).
- Continue native Hebrew and Syriac searches using the returned prefix and cursor (#429). Check `matches_complete` before treating a discovery result as exhaustive (#431).
- Targum reflex examples retain the selected key and expose the linked `entry_lemma_key` (#430).
- `cal_convert_script` reads West Syriac vowels, hard and soft points and syame locally. Use `syriac_cal_code` for vocalized CAL input (#422).

## 0.4.0 — 2026-12-11 (script conversion)

Adds `cal_convert_script`, which rewrites Aramaic words or running text from one script or transliteration into another without contacting CAL, so there are now 39 tools. `cal_text_page` can now return a CAL text in any other script CAL offers for it. The Python requirement (`>=3.11`), runtime dependencies and the `cal-mcp` stdio entry point are unchanged, and only `cal_token_analysis_api` needs a CAL API key. Published on [PyPI](https://pypi.org/project/cal-mcp/0.4.0/) and as a [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.4.0) after the release pipeline's live gate passed.

### Added

- `cal_convert_script` converts words or running text between any two of the scripts and transliterations CAL uses (#413): CAL code, Unicode transliteration, Hebrew, Syriac (Estrangela, Serto, East Syriac and CPA share its letters), Paleo-Hebrew (Phoenician block), Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan and Mandaic, plus CAL's Mandaic code and Mandaic transliteration as sources. It runs locally and makes no CAL request, and every result is labelled as CAL-MCP's conversion, not CAL's rendering. Every possible spelling is listed: readings the source allows, final forms a script may use, and readings the target cannot write, each with its reason. A letter a script lacks, such as sin in Syriac, is never approximated: its word is not converted. See [Script conversion](docs/tools/script-conversion.md).
- Vowels and dagesh convert between CAL code and Hebrew (#414, #418). The eleven Jewish Aramaic vowel codes on CAL's coding page (`a A e E i u o : :a :e :o`) map one-to-one to the Hebrew points of the same names; dagesh (`.`), šureq (`U`) and plene holem (`O`) follow CAL's own pointed text pages, as do CAL's word-final `K`, `M`, `N` and Hebrew presentation forms such as U+FB2A. A bare `:` or `.` may also be a Syriac sign, so such a word is read both ways. Other targets keep the letters and report the vowels as left out.
- Text can be converted as it stands in an edition, with accents, quotation marks and brackets (#420, #421). Signs that CAL has a code for are converted: maqaf (`+`), sof pasuq and the Syriac final punctuation (`%`, `,`, `;`), and syame (`:`) to and from Syriac. A sign without a form in the target is left out and reported: `omitted_signs` gives each kind with the reason and the count, and each word's `omitted` the places. So are points that CAL's pages do not settle or that would make the output read back as another word. A letter is never left out: a word with a letter that cannot be read or written gets an `error`, and the other words are converted. `complete` says whether anything is missing; with `strict=True` the call fails instead.
- The ASCII codes of ETCBC's corpora and of SEDRA 3 are read as named sources: `etcbc_hebrew` (`MAL:K.@63>`), `etcbc_syriac` (`MLK">`) and `sedra_ascii` (`MLCA`) (#423). They are never detected and never written. Accents and the markers of ETCBC's lexemes are left out and reported. Text in capitals only without a `source` is refused with a message that names the three values. See [ETCBC and SEDRA codes](docs/tools/script-conversion.md#etcbc-and-sedra-codes).
- `cal_text_page` takes an optional `script` (#409): `cal_code`, `unicode_transliteration`, `hebrew` or `syriac` for ordinary texts, and `cal_code`, `unicode_transliteration` or `mandaic` for Mandaic texts. The page is CAL's own rendering, with the same coordinates and word indexes in every script; CAL-MCP converts nothing. Christian Palestinian Aramaic texts take no `script`, because CAL shows them in its CPA script whatever is asked, and `hebrew` is not offered for Mandaic texts, because CAL's Hebrew rendering of them is incomplete. A page that names another script than the one asked for fails as `parser_drift`. Without `script`, requests and results are as before, apart from a new `script: null`. See [Texts](docs/tools/texts.md).

### Changed

- `cal_text_concordance` and `cal_kwic_texts` accept the same script names (#409): `cal_code` and `unicode_transliteration`, and also `hebrew` and `syriac` for the concordance. `cal_text_concordance(script="transliteration")` still means CAL code, as in every earlier release; it is now documented as a deprecated name for `cal_code` and will not come to mean CAL's transliteration.
- Transliteration input accepts aleph and ayin in all three common forms (#412): `ˀ ˁ` from CAL's lexicon browser, `ʾ ʿ` from CAL's text pages (also Unicode's recommended letters), and IPA `ʔ ʕ`. `cal_convert_to_code` reads each as `)` or `(`. `cal_lexicon_lookup` sends CAL the `ˀ ˁ` its browser documents, so `mrʾ` finds what `mrˀ` finds, and reports the rewrite with the new `normalization_strategy` value `unicode_transliteration_canonical`. Decomposed (NFD) input, such as `s` followed by U+030C, is read like its composed form. A vowel with an aleph or ayin mark (`ả`, `a͑` and the like) is refused with a message naming the character, because no source says whether the consonant comes before or after the vowel.
- A refused word names the character that could not be read, its code point and the word (#413). This applies to `cal_convert_to_code` and the lexicon's input as well as the new tool. Before, a Syriac word with syame, a NO-BREAK SPACE or attached punctuation gave only "not valid … input". For Syriac marks the message also gives the word without them.
- The documentation no longer calls CAL code "transliteration" (#407): CAL code writes shin as `$`, and CAL's transliteration writes `š`.

### Release

- The release gate also checks `cal_convert_script` on the installed package, without contacting CAL.

## 0.3.0 — 2026-12-08 (CAL JSON API word analysis)

Adds `cal_token_analysis_api`, CAL's structured word analysis through CAL's [JSON API](https://cal.huc.edu/cal-api-guide.html) with the user's own CAL API key, so the public tool count becomes 38. The other 37 tools still need no key, and the Python requirement (`>=3.11`), runtime dependencies and the `cal-mcp` stdio entry point are unchanged. Published on [PyPI](https://pypi.org/project/cal-mcp/0.3.0/) and as a [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.3.0) after the release pipeline's live gate passed.

### Added

- `cal_token_analysis_api` returns CAL's structured JSON analysis of one text word from CAL's [JSON API](https://cal.huc.edu/cal-api-guide.html), using the user's own CAL API key (#403). It takes the same `coordinate` and `word_index` as `cal_token_analysis` and passes on CAL's JSON as CAL sends it, including fields CAL adds later: manuscript variants, typed morphemes (including proper nouns), every sense and sub-sense with its dialects, and each entry's `senses_status`. It adds plain-text `gloss_text` and `dialect_text` beside CAL's markup, CAL's remaining daily quota from live responses, and provenance with both the human-readable `getlex.php` page and the API URL. CAL's guide added `pos_description` to lemma morphemes on 2026-12-07, before CAL sends it; when CAL makes that change, `binyan_label` holds only the stem tag (such as `G`) instead of the decoded parse (such as `verb G`), and the tool passes both on without a new CAL-MCP release. `cal_token_analysis` is unchanged and needs no key.
- The key is read once at start-up from the `CAL_API_KEY` environment variable of the server and sent only in the `X-API-Key` header of requests to CAL's API; it never appears in a URL, result, error, log or cache key (#403). Without a key the tool makes no CAL request and returns an `api_key_required` error with a `key_request` object: CAL's API guide, a contact address and a request email to fill in, and how to configure the key (#402). An unusable value gives `api_key_invalid`.

### Changed

- CAL API requests (`getlex_api.php`) share the 10-second word-analysis queue until CAL says which limit applies to them. API 401, 403 and 429 are never retried and do not fall back to the HTML page; 403 and 429 also start the 60-second pause, and an API 429 is reported as `retryable: false` because it may be the daily quota (#403, D-031).

### Release

- The tagged release gate checks all 38 tools on the installed wheel: the 47 live scenarios cover the other 37, and a keyless check confirms that `cal_token_analysis_api` without a key answers `api_key_required` with its `key_request` and makes no CAL request. No CAL API key is stored in CI; the keyed live check runs locally before tagging.

## 0.2.2 — 2026-12-05 (CAL Automated Access Policy)

Follows CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html) and adds Mandaic KWIC and Jerusalem Talmud pages. The 37 public tools, the Python requirement (`>=3.11`), runtime dependencies and the `cal-mcp` stdio entry point are unchanged. Two additive interface changes: `cal_text_concordance` results gain a `status` field, and `cal_kwic_full_context` accepts the Mandaic charset `M`. Published on [PyPI](https://pypi.org/project/cal-mcp/0.2.2/) and as a [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2) after the release pipeline's live gate passed.

### Changed

- Follow CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html) (#394). Word-analysis requests (`getlex.php`, and CAL's Babylonian Talmud page `bablex.php`) are sent one at a time, each strictly more than 10 seconds after the previous one returned, including retries and with any configuration. This also keeps the agreed six-per-minute `getlex.php` ceiling and replaces its separate window. At most six word analyses may wait or be in flight per client; more fail locally.
- CAL HTTP 403 and 429 are never retried, and either one pauses new CAL requests for at least 60 seconds. A 429 with a `Retry-After` of one or two seconds is no longer retried once. Calls suppressed during a pause report the status that started it; a pause started by a 403 is not retryable. The release smoke runners stop on a 403 as they do on a 429 (#394).
- The MCP server and plain `CalHttpClient()` send one CAL request at a time (`max_concurrency=1`) (#394).
- CAL's KWIC and concordance pages now share the word-analysis queue, until CAL says which pages need what (#396). `cal_text_concordance`, `cal_kwic_texts`, `cal_kwic_dialects`, `cal_kwic_dialect`, `cal_kwic_full_context`, `cal_targum_concordance`, `cal_targum_concordance_examples` and `cal_targum_reflex_examples` send their request one at a time, including retries and with any configuration or injected transport, each strictly more than 10 seconds after the previous KWIC, concordance or word-analysis request returned (15 seconds by default after a failed request). A KWIC search followed by its full context, for example, waits that long before the second request. Offline code that drives these tools through a fake transport can inject `clock` and `sleep` into `CalHttpClient` to avoid real waits. The limit of six waiting or in-flight requests per client now counts word-analysis, KWIC and concordance requests together. Other tools keep the ordinary pacing.

### Added

- `cal_kwic_dialect` reads CAL's Mandaic KWIC results (dialect 74), with CAL's per-form counts and duplicate hits, and `cal_kwic_full_context` opens a returned Mandaic hit with charset `M`. Some Mandaic context lines are plain text with no tokens (`tokens: []`); other than the target line, such a line has a `coordinate` only when CAL links a comment for it, and otherwise `null` (#380).
- `cal_text_page` reads the Jerusalem Talmud (file `53300`), whose line and token coordinates include a folio-side letter, such as the `b` in `533001202b0802`, and the returned coordinates can be passed to `cal_token_analysis` (#382).
- `cal_text_concordance` results carry `status`: `found`, or `not_found` with no lemmas (#392).

### Fixed

- `cal_text_concordance` reports a text CAL has not lemmatized, such as Mandaic `74420`, as `not_found` instead of failing as `parser_drift`. CAL shows the same "no data found" page for arbitrary IDs, so `not_found` does not show whether a text exists (#392).
- `cal_text_concordance` keeps rows whose CAL gloss is empty, as `""`, instead of failing the whole text (#388). It still fails as `parser_drift` when a page has two or more ordinary rows and none of them has a gloss (#390).

### Tool descriptions and documentation

- The KWIC tools explain that `total` is not an exact-form count, and how to read `requested_form_listed` when it is `true`, `false` or `null`. `cal_kwic_texts` says that its `total` is the returned KWIC total, its `forms` is empty and its `requested_form_listed` is `null` (#381).
- `cal_text_search` is described as a search of CAL's index of text names and descriptions, and the standalone guide shows how to compare a connected client's tool list with the server's (#383).

## 0.2.1 — 2026-12-03 (CAL access-policy patch)

- Enforce CAL's fixed six-request word-analysis ceiling, restore the strict token-analysis release gate, and instruct AI clients to credit CAL explicitly (#374).
- Count each `getlex.php` request from when it returned, keep a slot for requests still in flight, and free a slot only strictly after 60 seconds, so for requests that complete normally, network delay cannot put a seventh request into any minute at CAL. A failed or abandoned request keeps its slot for an extra connect timeout. Requests to any path with a `getlex.php` segment in any letter case count (#374).
- The `getlex.php` ceiling cannot be configured, and also applies to programmatic clients with an explicit `CalClientConfig` or an injected transport (#374).
- A CAL HTTP 403 for `getlex.php` no longer asserts CAL's robots policy as the reason; it reports the refusal and the page's link, and the cause is not established from the response alone (#374).

## 0.2.0 — 2026-12-03

Adds CAL's recent-bibliography listing to the frozen 36-tool v0.1.0 surface, for **37 public tools**, and fixes parsing and configuration edge cases found since v0.1.0. The Python requirement (`>=3.11`), runtime dependencies, `cal-mcp` stdio entry point and CAL request policy are unchanged. This version is published only after the tagged release pipeline below passes; check [PyPI](https://pypi.org/project/cal-mcp/) for the versions actually available.

### Added

- `cal_bibliography_recent()` returns CAL's current ordered, duplicate-preserving recent-bibliography listing with the existing record/link metadata and provenance (#39). It makes one fixed bounded GET, with no year filter, pagination or traversal. CAL chooses the years shown; in 2026 it returns 2021–2025. The tool is not in the v0.1.0 distribution.
- The source registry of current public tools (37) is kept separate from the immutable v0.1.0 manifest (36). Published `cal-mcp==0.1.0` distributions and their tagged tests are unchanged.

### Fixed

- `cal_text_concordance` works for texts whose proper-noun keys contain a capital `N`, such as `)hrN PN` (Aaron) in TgJob (`81004`). The whole text previously failed as `parser_drift`. The key is kept verbatim; as with CAL's other capitals, the KWIC tools reject it as input and point to the row's `kwic_url`. A key made only of these capitals and CAL vowel codes, such as `NAME PN`, still fails closed (#369).
- `cal_targum_concordance`, `cal_targum_concordance_examples` and `cal_bibliography_lemma` accept CAL's `T` echo of a lemma key with `+`, such as `q+l V`. For a `+` key, the examples tool also accepts CAL's zero-hit summaries for related forms alongside the requested form's hits; for other keys it requires CAL to list only the requested form (#366).
- `cal_kwic_dialect` and `cal_kwic_texts` work for lemma keys that write ṭ as `+`, such as `)s+l N` ("stole"). They previously failed as `parser_drift`: CAL echoes such a key with its documented letter `T` (`)sTl N`), and its text form drops `+`. Text KWIC now submits `T`, and results keep the `+` key (#360).
- `cal_targum_reflex_examples` works for reflex keys that end in a two-digit number, such as `hpk V04` and `qTl V01`. It previously failed as `parser_drift` because CAL links the lexicon entry without the number (`hpk V`). The full reflex key is kept in the result (#362).
- `cal_text_line_comments` accepts the current CAL Tel Dan record, whose romanized source contains one nested `span.uncertain`. Reading order is preserved and each record exposes `has_uncertain_reading`; other nested markup is still rejected and canonical CAL identity checks are unchanged (#343).
- Legacy lexicon citations are no longer split at a semicolon inside the citation text; only a semicolon with whitespace on both sides separates legacy citations (#337).
- Bibliography typed follow-up links that are not in CAL's canonical form (extra or duplicate query fields, aliases, fragments, invalid percent or UTF-8 query decoding, raw whitespace or control characters) now fail closed. Exact CAL link values and the public record model are unchanged (#328).
- A programmatic `CalClientConfig` with an oversized integer setting now raises that field's validation error instead of an `OverflowError` (#321).

### Known limitation

- Historical access issue (#372): CAL initially refused `getlex.php` to CAL-MCP. On 2026-12-03 the CAL maintainer confirmed access within agreed limits. A 403 remains a typed failure.

### Release validation

- Historical release behavior: the v0.2.0 code permitted a specific CAL 403 to be reported as not verified live. In the actual tagged release run 47001268962, token analysis succeeded and all 47 scenarios passed; the exception was not used. Subsequent candidates require a positive token-analysis result.
- The tag-triggered release pipeline now checks all 37 tools on the exact built wheel before PyPI publication: 47 MCP scenarios in three sequential processes (21 dependent, 13 independent, 13 representative). Each process keeps its own cap of 25 actual CAL transport attempts, concurrency 1 and zero retries, and stops on HTTP 429 or parser drift; cases and batches are at least 60 seconds apart, within a 90-minute job (#351). The representative suite grew from 12 to 13 cases with `cal_bibliography_recent()` (#330). Normal CI stays offline.
- Before tagging, a development wheel of this release candidate, built before the #360 and #362 fixes, passed **37/37 tools** in **47/47 scenarios** with **49 actual CAL HTTP attempts** in three serial admission-limited batches (#340). The tagged wheel subsequently passed all 47 scenarios with 49 actual CAL starts in run 47001268962. PyPI publishing and GitHub release creation succeeded.

### Documentation

- README and researcher documentation distinguish the published 36-tool v0.1.0 from the 37-tool v0.2.0 source, document the Targum example follow-ups, and describe the merged Agora registry entry, whose candidate v1.1 marketplace release is separate. A maintainer release checklist and offline documentation-parity tests guard these claims (#334, #351).

## 0.1.0 — 2026-10-12

First standalone release of CAL-MCP, a read-only MCP adapter over the Comprehensive Aramaic Lexicon (CAL).

### Public MCP surface

v0.1.0 freezes **36 public tools** across these research families:

- deterministic conversion from supported Aramaic-script/Unicode inputs to CAL code (a rejected Hebrew mark or sign is named by code point, and pointed words get an unpointed suggestion);
- lexicon exact/root/full-form lookup (verbs, whose roots CAL shows in uppercase on browse rows, are matched by their lowercase form), bounded prefix browsing via `cal_lexicon_browse` (ordered typed rows distinguish genuine entries from CAL arrow cross-references; `entries` contains only genuine entries; cross-reference source text and target lemma keys are preserved without fetching the target), and explicit linked-citation full context via `cal_lexicon_citation_context` (exact-entry headers are read from CAL's marked `lemma-header` fields; current verb stem headings and the stem summary are read from their own markup, so every sense keeps its stem `heading` and multi-stem verbs such as `)mr V` and `ktb V` parse; with `part_of_speech: null` where CAL gives none and no fallback to later prose; including preservation of CAL's literal uncertain POS marker such as `n.f.?`, and Babylonian Talmud texts whose tokens use CAL's `bablex.php` family);
- English gloss search and structured gloss-field extraction (CAL's repeated rows behind a `⟹` redirect are kept, with the redirecting key in `cross_reference_from`; parenthesized secondary-gender POS such as `n.m.(f.)` is preserved; row POS is CAL's marked `<pos>`, so verbs keep their vowel class such as `vb. a/u`, as in lexicon browse rows, and CAL's explicitly empty `<pos>` gives `part_of_speech: null`), and citation-text search (CAL's explicit rejection of a query, such as `god`, is reported as `invalid_input`; current result rows, with a citation CAL renders without its own header returned with `lemma: null`; header `part_of_speech` is CAL's marked `<pos>`, which for verbs includes the vowel class that an earlier parser misreported as `gloss`);
- text catalogue/topic discovery (search matches name the tool that follows them (`follow_up_tool`): `cal_text_page`, or `cal_text_catalogue` with `category_id` for catalogue nodes such as Targum Neofiti and the Peshitta books; including CAL's current Mandaic catalogue composition (subdivided files are followable catalogue nodes whose exact subtext identity is separate from pagination, including current `74421/col`) and Christian Palestinian Aramaic direct/decimal/suffix-bearing routes), one-page retrieval (subtext IDs preserve leading zeroes and CAL's current optional single lowercase suffix; current CPA file routes retain CAL's `cset=C` selector; current two-cell plain/unlemmatized rows are returned with rendered text, empty tokens and nullable line/comment coordinates; CAL's current explicit no-lines state for direct CPA `55002` maps to `not_found` rather than parser drift; paginated texts such as the Babylonian Talmud report page page count and line total; a page beyond the last is an `invalid_input` error; each line keeps CAL's display coordinate and comment link; explicit empty Syriac lexical slots are preserved as `empty_word_indexes` alongside rendered tokens; current Mandaic `74421/col` plus direct `74425` / `74429` preserve their evidence-backed special token coordinates as opaque follow-up handles; six-digit Syriac ids such as `634081`, which CAL splits into file plus subtext, are read under the listed id), explicit text-information metadata, and explicit line comments/translations via `cal_text_line_comments`;
- token-at-coordinate lexical analysis, including exact follow-up of the current Mandaic `74421/col`, `74425`, and `74429` special coordinate families, current linked Syriac redirects (explicit analysed source key in `analyzed_lemma_key`, linked target in `lemma.lemma_key`), and current linkless Peshitta/CPA success pages preserved as ordered opaque `unlinked_summaries` without invented lemma entries;
- one-text concordance (with CAL's displayed lemma labels, and CAL's own "no data found" rows flagged instead of failing the page), explicit text/dialect KWIC (including Hebrew- and Syriac-script results, whose coordinates CAL renders reversed for right-to-left display; hits keep CAL's highlight as `target_text`, `null` where CAL highlights nothing; one-dialect results report CAL's per-form grouping, including related-form hits and whether CAL lists the requested form at all), and explicit typed KWIC full-context follow-up via `cal_kwic_full_context` (scholarly rows reject loose text/unknown elements and require exact root lexical/comment routes; including hits in subdivided texts under CAL's current file-information coordinate and Babylonian Talmud rows with `bablex.php` token links);
- bibliography author, text/subject-tag, and lemma search (one record per CAL bibliography entry on CAL's current result layout);
- dictionary spelling collation;
- citations from sources that CAL cites but does not expose as full online texts;
- Targum parallel verse (CAL's per-line verse labels are removed from `mt_text`, as in the MT/Peshitta comparison), Targum concordance (current-layout label rows reported as `section_labels` rather than applied to rows), and MT-Hebrew reflex workflows;
- Syriac text-category discovery, explicit grouped-text follow-up (`cal_syriac_group`, including CAL's current card layout, whose children carry `subtext_id`), CAL's missing-from-*A Syriac Lexicon* lists, and MT/Peshitta verse comparison.

The executable MCP schemas remain the technical source of truth. CAL endpoint names and private form fields are not part of the public contract.

### Request and data policy

- CAL data stay remote and live; no CAL corpus or lexicon is bundled in the package.
- Operations are caller-initiated and bounded. Most public calls perform one CAL request; successful exact lexicon lookup uses a bounded two-request browser + selected-entry flow.
- `cal_lexicon_browse` fetches exactly one CAL browse page per call. If CAL exposes a validated NEXT PAGE continuation, the tool returns it as `next_continuation`; following it requires another explicit caller action.
- No background crawl, mirror, cache warming, hidden pagination, link traversal, or automatic source expansion. Lexicon citation context, KWIC full-context, and text-line comments/translations retrieval are separate explicit caller actions over typed selectors/coordinates returned by prior calls.
- `cal_lexicon_citation_context` accepts only the typed positive-decimal `full_coordinate` exposed for canonical linked lexicon citations; it does not accept arbitrary URLs or locally decode the opaque coordinate.
- `cal_text_line_comments` distinguishes `found` from CAL's explicit `no_citations` state; `no_citations` does not claim that the requested coordinate exists as a text line.
- Line-comment parsing excludes non-rendered script/style content from semantic markers, rejects nested semantic result cards, and fails closed on truncated records or unfinished semantic containers instead of returning partial success.
- The shared client enforces finite timeouts, low concurrency, bounded retries for selected transient failures, redirect/origin boundaries, response-size limits, single-flight suppression, and a bounded process-local cache. The normal live client spaces transport starts by at least three seconds and admits at most eight starts per rolling 60 seconds. These are adapter precautions, not a published CAL quota. A terminal CAL HTTP 429 starts a local cooldown of at least 60 seconds; only a validated positive Retry-After of at most two seconds permits one guarded automatic retry within the retry budget.
- Parsers fail closed on material upstream drift rather than returning plausible partial results.

### Standalone runtime

- Python `>=3.11`.
- Primary v0.1 transport: local stdio.
- Installed command: `cal-mcp`.
- Equivalent module entry point: `python -m cal_mcp`.
- `cal-mcp --version` and `cal-mcp --help` print and exit without starting the server; any other argument is rejected with the usage.
- Agora is not a runtime dependency; optional Agora registration remains the downstream issue #16 after publication.

### Release and drift validation

- Structured `parser_drift` and `content` errors name the CAL page that failed in `source_url` (CAL origin only). Citation-context drift is reported as `parser_drift` rather than as unsafe content.
- The release pipeline builds wheel and sdist once, validates both distributions in fresh virtual environments, launches each installed `cal-mcp` entry point over stdio, and checks version + the frozen 36-tool schema without contacting CAL.
- Deterministic CI and release validation use committed Python 3.11 target/build constraints with exact-environment verification; a separate latest-compatible job checks the broad dependency ranges declared for downstream users.
- Those deterministic constraints are validation inputs only; downstream package metadata retains the reviewed broad runtime dependency ranges.
- The standalone live drift smoke is manual-only. It has **12 fixed cases**, including **11 CAL-backed cases**, and a hard cap of **25 actual CAL transport attempts**, concurrency 1, retries 0, and bounded caching enabled. It waits at least 60 seconds after each completed CAL-backed case before starting the next; scheduling is disabled.
- The release-tag pipeline separately gates publication on this installed-wheel smoke. Both runners stop on the first rate-limit or harness failure; every nonpassing outcome blocks publication. They distinguish parser drift from network/upstream and other content/policy failures.

### Known limitations

- CAL is a live scholarly database and its public HTML/form surfaces are not a versioned machine API; upstream drift can temporarily fail a tool closed until the adapter is updated.
- v0.1 does not bundle CAL data or provide an offline research mode.
- v0.1 is stdio-only; there is no hosted CAL-MCP service.
- CAL's recent-five-years bibliography snapshot is intentionally deferred to #39 and is not part of the frozen v0.1 surface.
- Pseudo-Jonathan Hebrew-reflex research is not exposed because CAL currently marks that upstream workflow under development.

### Upstream and attribution

CAL remains the authority for the returned lexical, textual, citation, bibliography, Targum, Syriac, and dictionary-collation content. CAL-MCP is not affiliated with or endorsed by the Comprehensive Aramaic Lexicon Project or Hebrew Union College.
