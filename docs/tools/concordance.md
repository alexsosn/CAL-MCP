# CAL concordance and KWIC

CAL-MCP exposes five bounded concordance/KWIC operations over CAL's current public research interfaces, and two, [`cal_kwic_api`](#cal_kwic_api) and [`cal_colloc_api`](#cal_colloc_api), over CAL's JSON API with your own key. Each valid explicit operation submits at most one new logical CAL request to the shared client. Moving from a concordance row or dialect selector to KWIC, or from one returned KWIC hit to full context, is always a separate explicit caller action; CAL-MCP does not crawl texts, expand dialects, or prefetch full-context pages.

## Which tool to use

| Goal | Tool |
| --- | --- |
| List the ordered lemma-frequency index for one CAL text | `cal_text_concordance(text_id, script="semitic")` |
| Find one CAL lemma in 1–8 explicit CAL texts | `cal_kwic_texts(lemma_key, text_ids, script="roman")` |
| Discover CAL's current dialect choices for one lemma | `cal_kwic_dialects(lemma_key)` |
| Find one CAL lemma in one explicit CAL dialect | `cal_kwic_dialect(lemma_key, dialect_id)` |
| Read CAL's target-centered full text context for one returned KWIC hit | `cal_kwic_full_context(file_id, target_coordinate, charset, subtext_id=None)` |
| Count or list a lemma and its cross-referenced entries in a dialect, in all Syriac or all Jewish Babylonian Aramaic, or in 1–8 texts (needs your CAL API key) | `cal_kwic_api(lemma_key, dialect_id=None, text_ids=None, count_only=False, include_xrefs=True, page=1)` |
| Find the places where two or three lemmas stand near one another (needs your CAL API key) | `cal_colloc_api(words, within=5, any_order=True, dialect_id=None, text_ids=None, count_only=False, include_xrefs=True, page=1)` |

CAL text/dialect identifiers and lemma keys are upstream CAL identifiers. CAL-MCP preserves them for explicit follow-up calls rather than replacing them with adapter-owned IDs.

## `cal_text_concordance`

```text
cal_text_concordance(
    text_id: string,
    script: string = "semitic",
)
```

This is CAL's **one-text lemma-frequency index**. It is not itself a KWIC hit list.

The result has a `status`:

- `found`: CAL returned the index rows described below;
- `not_found` with an empty `lemmas` array: CAL's index page says `no data found for <text_id>` instead of listing rows. CAL shows this for a text it has not lemmatized (for example Mandaic `74420`) and identically for an arbitrary ID such as `99999`. So `not_found` does not tell you whether the text exists. A listing in `cal_text_catalogue` or a `found` result from `cal_text_page` does; `cal_text_page`'s own `not_found` also covers catalogued texts with no stored lines. A text whose page shows plain, unlinked rows can still have an index: Christian Palestinian Aramaic `55430` does.

`not_found` is not parser drift. It is accepted only when all of these hold:

- the page has the heading for the requested text;
- exactly one unlinked `no data found for <text_id>` line names that same ID;
- that line follows the heading directly, or after one other unlinked line (currently CAL's instruction line);
- every line after it carries a link (currently only CAL's footer);
- no line starts with a frequency (`<number>:`), and the raw page contains the text `showKWIC` nowhere, in any letter case (this also catches KWIC links with no visible text).

Any other page-level `no data found for <number>` line, a repeated marker, a marker in another position, a marker followed by unlinked content, a marker next to lemma rows, or a heading with neither rows nor the marker fails closed as `parser_drift`.

For `found`, the result preserves CAL's ordered rows with:

- `frequency`;
- canonical `lemma_key`, taken from the validated CAL KWIC link, or `null` on a row CAL marks as having no data when CAL's link key is not a valid key;
- `label`, the lemma text CAL displays for the row (currently a headword/POS label such as `ˀb, ˀbˀ n.m.`, or the key itself for some rows such as proper nouns). It is presentation text, and CAL-MCP does not derive or check it against the key;
- rendered `gloss`. In CAL's current inline layout, it is an empty string when CAL leaves a row's gloss blank (for example one row of Bava Batra, text `71022`). If a page has two or more rows without CAL's no-data marker and none of them has a gloss, the result is `parser_drift`, because the glosses have probably moved out of the rows. The no-data marker does not count as a gloss for this check. A page with only one such row is still returned with its blank gloss. CAL's older table layout still requires a gloss on every row;
- the CAL `kwic_url` exposed by that row;
- `cal_reports_no_data`: `true` when CAL's gloss is its own `no data found for <label>` marker. CAL lists these rows (for example 6 rows in Palmyrene text 41201) but has no lexical data for them. CAL-MCP keeps them in CAL's order and does not repair their keys.

Some CAL keys use capital letters that are not documented CAL code letters (for example the Palmyrene proper noun `bwlbrK PN`). Concordance rows return them verbatim. CAL's KWIC-by-text form drops such letters and finds nothing, so the `cal_kwic_*` tools reject these keys as `invalid_input` without a CAL request. Open the row's `kwic_url`, which is CAL's own working link, instead. Only the observed capitals `C`, `K`, `M` and `N` are accepted inside keys CAL returns, and only alongside at least one CAL consonant (so a key made only of these capitals and CAL vowel codes, such as `NAME PN`, still fails) (for example `prC PN` in Peshitta Matthew, text `62040`, and `)hrN PN` in TgJob, text `81004`); any other undocumented capital in a returned key fails closed as `parser_drift`. Other tools that take a `lemma_key` (for example `cal_bibliography_lemma` and `cal_targum_concordance`) also reject such keys as `invalid_input`.

CAL writes ṭ as `+` or `T` on different surfaces. For example, the
Peshitta James concordance returns `)sTl N` for "stole, garment", and CAL
also uses the key `)s+l N`. `cal_kwic_dialect` and `cal_kwic_dialects`
submit either spelling as provided. `cal_kwic_texts` submits `+` as
`T` because CAL's text form drops `+`. The tool results and provenance
keep the supplied key. `cal_kwic_dialect` and `cal_kwic_texts` accept CAL's
heading with every `+` of the key written as `T`; a heading that drops the
`+` signs, converts only some of them, or names another key still fails as
`parser_drift`.

`script` picks the script of the KWIC page each row's `kwic_url` opens. CAL's index itself looks the same in every script: the labels, glosses and keys do not change, only the `charset` of each row's link (2026-12-09). `script` accepts:

- `semitic` — Syriac letters (CAL's `S` rendering, which CAL's own concordance links use; default);
- `syriac` — the same as `semitic`;
- `hebrew` — Hebrew script (CAL's `H` rendering);
- `cal_code` — CAL code in Roman letters (CAL's `R` rendering, `$` for shin);
- `unicode_transliteration` — CAL's transliteration (CAL's `T` rendering, `š` for shin);
- `transliteration` — CAL code in Roman letters, the same as `cal_code`. Despite the name, this is not CAL's transliteration (`š`); use `unicode_transliteration` for that. This older name is deprecated and kept so that existing callers get the same links: it will never be changed to mean `T`.

These are the script names `cal_text_page` uses, apart from the older `semitic` and `transliteration`.

`text_id` must be an explicit decimal CAL text identifier. CAL indexes a file that holds several texts, such as `13200`, as a whole. An identifier that adds a subtext (`13200202`) is refused with an explanation, because CAL would answer with the counts of the whole file; `cal_kwic_texts` treats it the same way. `cal_kwic_api` can search one text of a file. Each valid explicit operation submits at most one new logical CAL request to the shared client. To inspect a lemma in context, pass the row's `lemma_key` and explicit text IDs to `cal_kwic_texts` in another call.

## From English glosses to examples in a text

1. Ask `cal_gloss_search(query="this", all_glosses=true)` for candidates. Check the sense and dialect with `cal_lexicon_lookup`. A gloss index need not list every spelling in a text.
2. Submit the lexical key as returned, for example `cal_kwic_texts(lemma_key="hdyn R", text_ids=["54001"])`. CAL can echo a parsing suffix (`R` as `P`, `X` as `a`, `b` as `n`). The result retains your key. Scope, lemma identity and homograph checks still apply.
3. **Zero hits do not establish absence.** In Targum Neofiti, `hd) R` returned zero, but [CAL’s analysis of word 8](https://cal.huc.edu/getlex.php?coord=5400113151&word=8) links the analyzed form `hdh R` to that entry. Try `hdh R` separately. On 2026-12-25 this returned 127 hits in text 54001 and 254 in dialect 53. `hdyn R` returned 327 in 54001.
4. Check `analyzed_lemma_key` on token candidates and compare the text concordance. KWIC results for `hd) R` include optional `kwic_variant_hints` with a separate key, source URL and observation date. A dialect result whose `forms` already list that key omits the hint: its `total` includes those hits, so do not add a separate search to it. These local hints cover verified examples only. No additional queries run automatically. Compare coordinates before counting distinct lines. Different searches can overlap, and index frequencies can differ from KWIC totals.

For the spaced Neofiti selectors `l_ plwwT N`, `l_ plwy PN` and `l_ plywy A`, open the row’s `kwic_url`. These are exact CAL link values, outside the two-part search form. No row is discarded. Unknown malformed ordinary keys still produce `parser_drift`.

## `cal_kwic_texts`

```text
cal_kwic_texts(
    lemma_key: string,
    text_ids: array[string],
    script: string = "roman",
)
```

This operation asks CAL for one exact lemma key in **1–8 explicit text IDs**. The text list is never expanded automatically.

Caller-supplied text IDs must be decimal CAL identifiers and must not repeat. More than eight IDs, an empty list, duplicate IDs, invalid lemma keys, or unsupported rendering choices fail locally before transport.

`script` accepts:

- `roman` — CAL code in Roman letters (CAL's `R` rendering, `$` for shin; default);
- `cal_code` — the same as `roman`, under the name `cal_text_page` uses;
- `unicode_transliteration` — CAL's transliteration (CAL's `T` rendering, `š` for shin);
- `hebrew` — Hebrew-script rendering;
- `syriac` — Syriac-script rendering.

Each hit's `charset` and `full_context_url` follow the chosen script, so `cal_kwic_full_context` shows the hit's context in the same script.

For `hebrew`, `syriac` and `unicode_transliteration`, CAL writes each target coordinate reversed inside a right-to-left `<BDO>` element. CAL-MCP accepts exactly that reversed form, checked against the markup, and always returns the link's own `target` coordinate.

The result preserves:

- CAL's upstream `total` hit count;
- ordered `hits`;
- legitimate duplicate hits, including repeated target coordinates when CAL renders them as separate examples;
- `file_id` and optional `subtext_id`;
- `target_coordinate`;
- rendered `context`: CAL's rendered target line for the hit, without its leading target coordinate. CAL also renders a line before and after each target line, but the current layout does not delimit them unambiguously from neighbouring hits or text headers, so they are not attached to hits. Use `cal_kwic_full_context` for surrounding lines. (For CAL's earlier table layout, which remains supported as a compatibility fallback, `context` is that row's rendered non-link cells, including the preceding-line cell);
- `target_text`: the token CAL highlights as the hit on the target line. When one line holds two occurrences, CAL returns two hits with the same coordinate and line text, and `target_text` is what tells them apart. It is CAL's highlight as rendered, not verified against the lemma. In some texts CAL's highlight often drifts onto a neighbouring word or marks nothing: for `mlk N` in the Samaritan Targum (`56000`), 30 of 106 hits (2026-09-29) highlight a word that is not a form of `mlk` (for example `w)rywK`, `(wg`), and 5 highlight nothing. CAL-MCP does not correct it. The hit's order and `target_coordinate` identify it; use `cal_kwic_full_context` to see the line's own tokens. It is `null` when CAL's highlight is empty or missing, and for the earlier table layout, which did not highlight tokens;
- returned CAL `charset`;
- absolute `full_context_url`;
- `form_lemma_key`: always `null` for text-scoped KWIC, because CAL does not report forms there;
- `forms`: always empty for text-scoped KWIC;
- `requested_form_listed`: always `null` for text-scoped KWIC; CAL supplies no per-form summaries here, so `total` is not an exact-form count;
- `empty_scope_ids` for requested texts CAL explicitly reports as having no examples.

CAL-MCP does **not** deduplicate, rerank, or statistically summarize hits. It also does not follow `full_context_url` automatically. To inspect one selected hit, pass that hit's typed `file_id`, `target_coordinate`, `charset`, and optional `subtext_id` to `cal_kwic_full_context`. Arbitrary caller-supplied URLs are not accepted by that follow-up.

For a successful response with a positive total, CAL-MCP requires the rendered upstream total to equal the number of safely parsed target hits. It also requires the requested text scopes to be accounted for by hits or CAL's explicit no-example markers. Contradictory totals, malformed target links, missing context, foreign text IDs, or incomplete scope coverage fail closed as `ConcordanceParseError` rather than returning a plausible partial result.

## `cal_kwic_dialects`

```text
cal_kwic_dialects(lemma_key: string)
```

This operation reads the **current** ordered CAL dialect selector for one exact lemma key. It returns CAL-owned `dialect_id` / `label` pairs.

The dialect map is not hard-coded in CAL-MCP. A caller that wants KWIC examples for one returned dialect must explicitly call `cal_kwic_dialect` with that `dialect_id`.

## `cal_kwic_dialect`

```text
cal_kwic_dialect(
    lemma_key: string,
    dialect_id: string,
)
```

This operation requests one exact CAL lemma key in one explicit decimal dialect ID. It submits at most one new logical CAL request to the shared client and never expands to neighboring/all dialects.

The returned hit model is the same scholarly KWIC model used by text-scoped search: ordered hits, duplicates preserved, CAL file/subtext IDs, target coordinates, rendered context, the highlighted `target_text`, per-hit charset, and full-context URL. When CAL supplies per-form summaries, `total` here is their sum, as described under [Lemma forms](#lemma-forms). Otherwise it is CAL's reported aggregate total. It equals CAL's grand total when CAL renders one; on single-form and all-zero pages CAL renders no grand total, and CAL-MCP computes the sum. When CAL displays a literal `error: line not found for <coordinate>` inside a dialect form, the result keeps that notice in an additional ordered `unrendered_hits` array, each with `coordinate`, verbatim `message` and owning `form_lemma_key`. Such an item is **not** a rendered `hit`, has no fabricated text, target token, or full-context URL, and contributes one to CAL's declared form and overall `total`. The `hits` array contains only genuinely rendered linked targets, so its length may be smaller than `total` when CAL could not render some examples. Unrecognized notices and contradictory form counts remain parser drift; text-scoped KWIC does not accept this diagnostic without separate source research. Full context for one selected rendered hit remains a separate explicit `cal_kwic_full_context` call.

### Lemma forms

CAL currently reports one-dialect KWIC **per lemma form**, and a result may include related forms CAL associates with the requested key. For example, requesting `n)qh N` in dialect `6` currently returns "No examples found for n)qh N" and one example under the form `nqh N`. CAL-MCP keeps every hit CAL returns and labels it with CAL's form rather than attributing it to the requested key:

- `forms`: CAL's ordered per-form summaries as `{lemma_key, total}`, including forms with zero examples;
- each hit's `form_lemma_key`: the CAL form whose summary covers that hit;
- `total`: when summaries are present, the sum over forms, which is CAL's grand total when CAL renders one; otherwise CAL's reported aggregate total;
- `empty_scope_ids`: `[dialect_id]` when every form reports no examples;
- `requested_form_listed`: `true` when a CAL form summary carries the exact submitted key, `false` when summaries carry only other keys, and `null` when CAL reports no per-form summaries (always `null` for text-scoped KWIC).

**Interpreting the exact submitted key:** use the matching entry in `forms`, never the aggregate `total` as a substitute. The following abbreviated examples illustrate the three states (other response fields omitted):

| `requested_form_listed` | `forms` | `total` | What CAL reports for `n)qh N` |
| --- | --- | --- | --- |
| `false` | `[{"lemma_key":"n)qt) N","total":1},{"lemma_key":"nqh N","total":0}]` | 1 | No exact count supplied; not zero. |
| `true` | `[{"lemma_key":"n)qh N","total":0},{"lemma_key":"nqh N","total":1}]` | 1 | Explicit zero for the requested form; one for a related form. |
| `null` | `[]` | 0 | No per-form summaries; exact-form count unavailable (even if aggregate total is zero). |

The first two rows illustrate the dialect 71 and 6 examples; the third is an illustrative text-scoped empty result. An explicit CAL zero is a report from CAL, not proof that the form is absent from the underlying corpus. Use the original response's `provenance.source_url`, or an explicit `cal_text_concordance` for a selected text; inspect a selected line/token with the existing context or token-analysis tools when appropriate. Keep counts from different scopes and routes separate. See [the dated discrepancy evidence](../research/issue-381-kwic-exact-form-guidance.md).

On CAL's earlier table layout, a dialect page that renders only `total examples: N` and no per-form summaries returns `forms: []` and `form_lemma_key: null` on its hits, because CAL reported no forms.

In dialect 71 (Babylonian Talmud), requesting `n)qh N` returns summaries for
`n)qt) N` with 1 example and `nqh N` with 0. The result has
`requested_form_listed: false`. In dialect 6, CAL reports 45 hits with
`)sTl N` as the sole form when submitted with `T`. With `)s+l N`, CAL
reports 47 hits across the forms it lists, including 45 under `)s+l N`
(observed 2026-12-02). Both responses use the same `T` heading. The flag
comes from the form summaries.

CAL-MCP does not decide which forms are related. It only reports CAL's grouping. Each summary must name the requested dialect and a canonical CAL key, forms may not repeat, the requested form appears at most once, each form's count must equal its **rendered hits plus exact CAL-reported unrenderable-hit notices** preceding its summary, no hit or notice may follow the last summary, and an optional grand total must equal the sum. Any disagreement raises `ConcordanceParseError`.

Large lemma/dialect combinations can exceed the 2 MiB response ceiling (for example `br N` in dialect `6` on 2026-09-24). They fail with the shared response-size error rather than returning a partial result. Use `cal_kwic_texts` with explicit texts to narrow the scope.

## `cal_kwic_api`

Available in 0.6.0 and later. It needs [your own CAL API key](../configuration.md#cal-api-key-optional), and CAL must have opened its `kwic` endpoint for that key; a key issued only for word analysis is refused with HTTP 403.

```python
cal_kwic_api(lemma_key="hd) R", text_ids=["54001"], count_only=True)
cal_kwic_api(lemma_key="mlk N", dialect_id="6", page=2)
```

CAL also searches the lexicon entries that cross-refer to your lemma, so one call can find words filed under another key: a search for `hd) R` also finds words filed under `hdh R`.

| Argument | Meaning |
| --- | --- |
| `lemma_key` | CAL lemma, one space, part of speech: `mlk N`. A verb is `V`, for all its stems; proper names take `PN`, places `GN`. Teth may be `+` or `T`. Use the main lexicon headword for the fullest result. |
| `dialect_id` | `6` for all Syriac, `7` for all Jewish Babylonian Aramaic (70, 71 and 72), or a two-digit CAL dialect code. See below. |
| `text_ids` | One to eight CAL text numbers of five or more digits. Give either this or `dialect_id`. |
| `count_only` | `true` returns the totals without occurrences. |
| `include_xrefs` | `false` searches only the lemma as given, without the lemmas cross-referenced in CAL's lexicon. It does not concern textual variants: CAL always searches variant readings. Called `include_variants` up to 0.7.1. |
| `page` | Each page holds 100 occurrences. |

**Dialect codes.** CAL [lists its codes](https://cal.huc.edu/Cal_dialect_codes.html) (checked 2026-12-26):

| Group | Codes |
| --- | --- |
| Old Aramaic | `10` Eretz-Israel, `11` Halaf, `12` Samal, `13` Syria, `14` Eastern |
| Imperial Aramaic | `21` General, `22` Mesopotamia, `23` Egypt, `24` Persian administration, Samaria, `27` inscriptions from Iran, Afghanistan and Pakistan, `28` western |
| Biblical Aramaic | `31` Ezra, `32` Daniel |
| Middle Aramaic | `41` Palmyrene, `42` Nabatean, `43` Hatran, `44` Qumran, `45` other Eastern texts |
| Palestinian Aramaic | `50` manuscripts and archives, `51` canonical Jewish literary, `52` epigraphic, `53` Galilean, `54` Palestinian Targumic, `55` Christian Palestinian, `56` Samaritan |
| Syriac | `6` |
| Babylonian Aramaic | `7` for 70 to 72; `70` magic bowls, `71` Jewish Babylonian, `72` Gaonic, `74` Mandaic |
| Late | `81` late Jewish literary |

The one-digit ids `1`, `2` and `3` that `cal_kwic_dialects` lists for Old, Imperial and Biblical Aramaic do not work here; CAL's API refuses them. Do not guess a code: CAL refuses one it does not know.

`kwic` in the result is CAL's JSON as CAL sends it, including any fields CAL adds later:

| Field | Meaning |
| --- | --- |
| `searched` | the lemma keys CAL searched |
| `scope` | the dialect codes or text numbers searched |
| `total` | the number of matching words |
| `text_status` | only for `text_ids`: whether CAL could search each text; see below |
| `counts` | matching words for each key; a word can match several keys, so these can add up to more than `total` |
| `page`, `pages` | this page and the number of pages |
| `hits` | for each occurrence: `coord` (the line), `word_num` (the word's position), `lemma` (the keys that matched), `parsing`, `variant_only` and `line` (the text of the line) |

**Which text is a hit in?** Pass the first five digits of `coord` to `cal_text_catalogue` as `category_id`. For a file with one text, such as `13250`, it returns that text. Otherwise it lists the texts of the file, and the rest of the coordinate begins with the `subtext_id` of one of them: `4440320612103` is in file `44403`, subtext `206`, which CAL calls 4Q206. If more than one subtext fits, the coordinate alone does not decide.

**Marks in the text.** A line is in CAL code and keeps the marks of the edition. CAL counts a marked word like any other, so look at the marks before you quote a word as attested. From [CAL's key](https://cal.huc.edu/cal_encoding.html):

| Mark | Meaning |
| --- | --- |
| `[ ]` | broken text |
| `?` | an unclear but quite certain letter |
| `*` | a very uncertain letter |
| `{ }`, `{{ }}` | deleted by the editor; deleted in the manuscript |
| `< >`, `<< >>` | added by the editor; added in the manuscript |
| `^ ^` | written between the lines |
| `/ /` | a variant |

For example, in `[,,,, bl]$?n?y nwr` the letters `bl` are in the broken part, and `$` and `n` are unclear. CAL's key does not explain the commas.

**Was the text searched?** For `text_ids`, `text_status` gives the state of each text:

| Value | Meaning |
| --- | --- |
| `searched` | the text has word analyses; 0 means that nothing was found |
| `not_lemmatized` | the text has lines but no word analyses, or CAL excludes it from searching |
| `no_text` | CAL stores no lines, for example Panamuwa (`12200214`) |
| `restricted` | the text is not public and was not searched |

CAL's public API guide does not describe these states yet, and `not_lemmatized` and `restricted` have not been seen in an answer. `total` counts all the texts together; to learn whether one of them lacks the word, search it alone.

A search by dialect has no `text_status`, and CAL leaves restricted texts out of it.

**Variant readings.** `variant_only: true` marks a word found only in a variant reading and not in the main text. Do not take the mark as exact: a few such marks may only show a word boundary, and some older variants are not marked. CAL's public API guide does not describe it yet.

`status` is one of:

- `found`;
- `no_hits`: the total in this scope is 0. If you gave several texts, this covers only those that are `searched` in `text_status`; for a dialect CAL does not say which texts it could search;
- `not_searched`: the total is 0 and CAL could search none of your texts, so this says nothing about the word;
- `not_found`: CAL has neither an entry nor an occurrence.

`quota` is what is left of the key's daily allowance, or `null` for a cached result.

**Cost.** Each page is one request and one unit; a lemma that is not found costs a unit too. A common lemma can run to dozens of pages, so ask for `count_only` first, and read many pages only if you decide to. No page is fetched automatically. A large dialect can take CAL several seconds: this tool waits up to 35 seconds, and retries only a failed connection or HTTP 503. Any other cut-off or failed search is not repeated, because CAL may still count it. Other CAL requests wait until it returns.

**Errors.** When CAL rejects the lemma, dialect or texts (HTTP 400, no unit used), the `invalid_input` error gives CAL's reason. Key, quota and refusal errors have the same kinds and pauses as for [word analysis](token-analysis.md#requests-quota-and-errors). CAL-MCP does not switch to the public pages by itself; `cal_kwic_texts` and `cal_kwic_dialect` work without a key.

**From an occurrence to its analysis.** Pass `coord` as `coordinate` and `word_num` as `word_index` to `cal_token_analysis` or `cal_token_analysis_api`. This matched in Targum Neofiti, the Peshitta, a Babylonian Aramaic text and a Mandaic text on 2026-12-25. `line` was in CAL code in all four, with CAL's own text signs; for Mandaic it is CAL's Mandaic code. `cal_convert_script` can rewrite it in another script.

**Check the scope.** CAL refuses an unknown dialect or text, such as dialect `99` or text `99999`, with an `invalid_input` error and uses no unit. That is a mistake in the request, not a result. A page after the last one has empty `hits`; compare `page` with `pages`.

**Counts can differ from the public pages.** For `hdh R` in Targum Neofiti this search counts 133 words and `cal_kwic_texts` 127. The text concordance also gives 133.

## `cal_colloc_api`

Available in 0.6.0 and later. It answers questions such as "where in Targum Neofiti does a word for 'king' stand near a word for 'horse'?". It needs [your own CAL API key](../configuration.md#cal-api-key-optional), and CAL must have opened its `colloc` endpoint for that key.

```python
cal_colloc_api(words=[["mlk N"], ["swsy N", "rk$ N"]], within=30, text_ids=["54001"])
cal_colloc_api(words=[["$nh N"], ["yld V"]], any_order=False, text_ids=["54001"], count_only=True)
```

| Argument | Meaning |
| --- | --- |
| `words` | Two or three positions. Each is a list of one to eight CAL lemma keys, any of which may fill it. The keys are written as for `cal_kwic_api`. |
| `within` | The largest distance, in words, between the outermost two: 1 to 50, normally 5. Words next to each other are 1 apart; two lemmas in one written word, such as a prefix and its noun, are 0 apart and also match. |
| `any_order` | `false` requires the words in the order you give them. |
| `dialect_id`, `text_ids`, `count_only`, `include_xrefs`, `page` | As for [`cal_kwic_api`](#cal_kwic_api). |

**Searching by meaning.** CAL searches lemmas, not English words. Find the Aramaic words first, for example with [`cal_gloss_search`](search.md), and give them as alternatives. The result covers only the words you chose and the entries CAL cross-refers to them, so name them when you report it.

`collocations` in the result is CAL's JSON as CAL sends it, including any fields CAL adds later:

| Field | Meaning |
| --- | --- |
| `requested`, `searched` | the lemmas you gave and all those CAL searched, for each position |
| `scope`, `within`, `order` | the dialects or texts, the distance, and `either` or `forward` |
| `total`, `page`, `pages` | the number of matches, this page and the number of pages |
| `hits` | for each match: `distance`; `words`, with `lemma`, `coord` (the line), `word_num` (the position), `parsing` and `variant_only`; `variant_only` for the whole match; and `lines`, the text of each line involved |
| `text_status` | as for `cal_kwic_api` |
| `not_in_lexicon` | alternatives without a lexicon entry, often a typing error; present only when there are any. CAL does not list proper names here |

`status` is `found`, `no_hits`, `not_searched` (as for `cal_kwic_api`), or `not_found` when CAL knows none of the lemmas of one position. If it knows some of them, it searches those, so look at `not_in_lexicon` in every result; a mistyped proper name is not reported there. `quota` is as for `cal_kwic_api`.

**How CAL counts.** Each occurrence of the first word gives at most one match, the closest. So exchanging the words can change the total. In one case on 2026-12-25 CAL listed the same match twice, for a word to which it gives two analyses. CAL counts the second part of a compound together with the first, so `distance` can differ from the difference between two `word_num` values.

**Matches in variant readings.** A match marked `variant_only` rests on a variant reading of at least one word. It may join readings that do not occur together in any one manuscript.

**Matches across lines.** CAL's guide says that in texts divided into verses all the words are in one verse, and that in other texts a match can run over a line but not into another section. On 2026-12-25 five of 46 matches in Daniel (text 32000) joined two neighbouring verses. If you want one verse only, compare the `coord` of the words. In poetry CAL does not recognize stanzas, so check that a match does not join two of them.

**Before you report that nothing was found,** look at `not_in_lexicon` and check that each word occurs in these texts at all, with `cal_kwic_api` and `count_only`. CAL may file the word under another key: a search for `byt N` finds nothing in Targum Neofiti or Daniel. Look at `text_status` too: a text CAL could not search says nothing about the words.

**Cost.** Each search costs one unit, also when a position is not found or the words are too common; a badly formed request costs nothing. CAL refuses a search in which every word is very common (more than 20,000 occurrences), so include a rarer word. One search across all Syriac took 32 seconds on 2026-12-25; this tool waits up to 55 seconds. That search asked for the total only, so `count_only` does not make a large search quick; choose one dialect or a few texts. A search is repeated only if CAL never started it. When CAL refuses a search (HTTP 400), the `invalid_input` error gives its reason.

## `cal_kwic_full_context`

```text
cal_kwic_full_context(
    file_id: string,
    target_coordinate: string,
    charset: string,
    subtext_id: string | null = null,
)
```

This operation consumes the typed selectors already returned on a `KwicHit`. It does not accept `full_context_url` or any other arbitrary URL. `file_id` must be a decimal CAL identifier. Pass `subtext_id` and `target_coordinate` exactly as the hit returned them: CAL's KWIC selectors can contain ASCII letters (for example subtext `AR` with target `23350AR201`, or subtext `12` with target `2235212A1` in Imperial Aramaic texts). A non-null `subtext_id` is one to eight ASCII letters or digits. A letter-bearing `target_coordinate` must start with `file_id` plus `subtext_id`, and a decimal target cannot be combined with a subtext that uses an uppercase letter, a leading letter, or more than one letter (such as `AR` or `C01`). Such coordinates are opaque: CAL-MCP never splits or reinterprets them. The ordinary text tools (`cal_text_page`, `cal_text_information`, `cal_token_analysis`) keep their narrower identifier grammar, so a letter subtext or uppercase-letter coordinate from a KWIC hit is not yet accepted there. `charset` is the exact CAL hit charset and must be one of `R`, `H`, `M`, `S`, `T`, or `U`. `M` is CAL’s Mandaic rendering, returned by Mandaic dialect KWIC. `U` is CAL's current Unicode Syriac rendering, returned by one-dialect KWIC hits such as Syriac `cset=U` links. `T` is CAL's current Unicode transliteration (for example `mrʾ`, `ḥ`, `ṭ`), returned by Old Aramaic and other epigraphic hits such as `cset=T` links on Tell Fakhariyeh.

A cache miss submits exactly one logical request to CAL's target-centered context route. Returned navigation or lexical links are validated as metadata but are not followed. The response has:

- `status: "found"` with ordered full-context `lines`; or
- `status: "not_found"` and an empty `lines` array when CAL explicitly reports the requested target coordinate as absent;
- the requested `file_id`, optional `subtext_id`, `target_coordinate`, and `charset`;
- per line: machine `coordinate`, rendered `display_coordinate`, rendered text, ordered lexical `tokens`, optional CAL `comment_url`, and `empty_word_indexes` (see below);
- per token: coordinate, zero-based word index as CAL returned it, rendered token text, and validated CAL lexical URL;
- CAL provenance and retrieval time.

For `found`, the requested target coordinate must appear in exactly one parsed line. The parser also verifies that the response route and selectors match the request, that the page identifies the requested CAL file, and that lexical/comment links remain on the expected CAL routes with consistent coordinates. A mismatched or contradictory page fails closed as `ConcordanceParseError`. Linked scholarly-text cells may contain only CAL's observed link/span/`<cal-variant>` structure: non-whitespace text outside lexical anchors or an unknown element fails closed rather than being flattened or dropped. Preserved lexical and comment URLs must point to the exact CAL-root `getlex.php`, `bablex.php`, or `comment.php` endpoint with no fragment; a same-origin nested lookalike path is rejected.

CAL leaves empty word slots in some rows: after the last word in Hebrew and Mandaic script, and inside or at the start of a row in some fragmentary texts. They are listed in `empty_word_indexes`, as on text pages, and are not tokens. On Babylonian Talmud rows only one slot, after the last word in Hebrew or Mandaic script, is accepted.

Some Mandaic context pages contain plain lines with `tokens: []`. The marked target line carries the requested coordinate when its displayed number matches the file-relative part of the CAL target. Other plain lines carry a machine coordinate only when CAL provides a matching comment link. See [R-099](../../research.md#r-099--mandaic-kwic-returns-m-links-and-two-context-layouts-2026-12-03-380).

The page must name exactly one text in its file-information link. As on text pages, current CAL renders that link's coordinate either as the file id followed by the submitted `subtext_id` (for example `56000112` for `56000`/`112`, or `310004` for `31000`/`4`) or as the bare file id (for example `71002` on BT Shabbat pages). Its label always starts with the file id (`56000: SamTgJ Gen chapter 12`). CAL-MCP accepts exactly those two coordinates with a label naming the requested file, and fails closed on a coordinate or label naming another file or subtext. Because the composed coordinate only echoes the submitted `subtext_id`, the target row itself must also carry the file id and submitted `subtext_id` as its coordinate prefix. Pass the `subtext_id` exactly as the KWIC hit returned it: as on text pages, CAL matches `sub` as a prefix, so an unpadded value whose digits begin the hit's real subtext cannot be told apart. Full-context pages with rows in suffix-bearing CPA subtexts have not been verified yet. Babylonian Talmud rows link their tokens through CAL's `bablex.php` family (selectors `coord` and `word` only) instead of `getlex.php`. CAL-MCP accepts either family with its exact selector set and returns the row's own lexical URL; a row mixing the two fails closed. CAL's manuscript-variant readings (`<cal-variant>`) stay inline in the token text, as on `cal_text_page`.

`not_found` is not parser drift: it is accepted only when CAL returns the explicit `Target coordinate <id> not found.` marker for the requested target and no text rows contradict it. An unrelated marker, repeated marker, or marker mixed with parsed text rows fails closed.

## CAL lemma keys and homographs

The KWIC tools consume **canonical CAL lemma keys**, not free-form transliteration queries. A key consists of CAL's lemma identity plus its key/POS suffix, for example:

```text
mlk N
)ryk#2 A
```

A terminal `#<positive decimal>` homograph marker is part of CAL's upstream lemma identity and is preserved. CAL-MCP validates the CAL-code base separately rather than treating `#2` as ordinary user transliteration. In practice, callers should reuse canonical lemma keys returned by CAL-MCP lexicon, search, concordance, or token-analysis results instead of constructing them heuristically.

## No `lth` / context-window parameter

CAL's historical/current concordance help still describes an `lth` / “number of words” context-width field with a maximum of 20. During bounded live research on **2026-09-05**, however:

- the current advanced-search form did not render that control; and
- otherwise identical one-hit requests with `lth=1` and `lth=20` produced byte-for-byte identical result output.

CAL-MCP therefore does **not** expose a context-window option that the current service appears to ignore. If CAL restores a meaningful supported control later, it should be researched and added through a new tested public contract rather than silently forwarded now.

## Request and result bounds

Each valid explicit operation submits at most one new logical CAL request to the shared client:

- one text concordance request;
- one text-scoped KWIC request over at most eight explicit text IDs;
- one dialect-selector request;
- one one-dialect KWIC request;
- one full-context request for one explicit returned-hit selector set.

There is no automatic pagination, continuation, all-text/all-dialect expansion, full-context prefetch, background indexing, or corpus mirror. No current KWIC result pagination/continuation was observed during the 2026-09-05 CAL audit, so CAL-MCP does not invent a continuation token.

### Spacing between KWIC and concordance calls

CAL asks automated clients to give KWIC concordances "more spacing" than ordinary pages. Until CAL says which pages need what, every tool on this page except `cal_kwic_api` and `cal_colloc_api` uses the same fixed queue as word analyses ([#396](https://github.com/alexsosn/CAL-MCP/issues/396)): one request at a time, each starting strictly more than 10 seconds after the previous KWIC, concordance or word-analysis request returned. So `cal_kwic_full_context` right after `cal_kwic_dialect`, or a second concordance call, waits until more than 10 seconds have passed since the earlier request returned (15 seconds by default if that request failed). Cached results do not wait, and ordinary tools are served meanwhile. At most six of these requests may wait or be in flight together; a seventh fails at once with `local_rate_limit` and no CAL request. If a client sends several of these calls in parallel, they run one after another, so the last ones can take a minute or more and may exceed a client's per-call timeout. The wait cannot be configured. Releases before v0.2.2 do not apply this wait; with them, leave at least 10 seconds between the end of one of these calls and the start of the next yourself. See [Heavy pages such as KWIC concordances](../configuration.md#heavy-pages-such-as-kwic-concordances).

The shared HTTP client still enforces its origin, redirect, timeout, concurrency, retry, cache/single-flight, and maximum-response-size policy. The default decoded response-body ceiling is 2 MiB, with a hard configurable ceiling of 16 MiB. An oversized result raises the shared response-size error before endpoint parsing and is not cached or retried as a transient failure.

### Shared cache, single-flight, and retry semantics

Each valid explicit operation in this family submits at most one new logical CAL request to the shared client. A completed cache hit performs zero new upstream I/O, and an identical simultaneous call can be a single-flight follower without duplicating the active request. Retryable failures may consume bounded retry transport attempts under the shared policy. These mechanisms do not create hidden traversal, prefetch, or background work.

## Empty results, upstream failures, and parser drift

These states remain distinct:

- a CAL result with an explicit zero total/no-examples marker is a valid empty KWIC result;
- an exact full-context target-not-found marker for the requested coordinate is a valid typed `not_found` result;
- an exact, unlinked text-concordance `no data found for <text_id>` line for the requested text, in the position and on the otherwise empty page described under `cal_text_concordance`, is a valid typed `not_found` result;
- caller validation errors fail before transport;
- network, timeout, HTTP, maintenance/content, redirect, and oversized-response failures remain typed request-layer failures;
- a successful-looking CAL page whose totals, target links, scope IDs, selector fields, route identity, target identity, lexical/comment links, or required semantic markers disagree raises `ConcordanceParseError`.

CAL-MCP does not convert parser drift into an empty result.

## Provenance

Results include adapter provenance with:

- `source: "CAL"`;
- the actual CAL `source_url`;
- timezone-aware `retrieved_at`;
- the operation name;
- relevant canonical `lemma_key`, `text_id`, or `scope_ids`;
- the requested public rendering choice where applicable.

Duplicate-request cache hits preserve the original CAL retrieval timestamp and source URL, following the shared request-layer provenance contract.

## Fixture-backed examples

Normal tests use deliberately reduced semantic excerpts captured/rechecked on **2026-09-05**, **2026-09-10**, and **2026-09-24**. The earlier table-row KWIC layout remains supported as a strict compatibility fallback; the 2026-09-24 fixtures cover CAL's current BR-line layout (research: `docs/research/issue-149-concordance-kwic-drift.md`). Representative contracts include:

- one-text concordance rows for CAL text `13250`, including current display labels;
- current BR-line multi-text KWIC and single-form, multi-form (with Unicode Syriac `U` hits), and all-zero one-dialect KWIC;
- multi-text KWIC with one explicitly empty text scope;
- two legitimate hits sharing target coordinate `1325006` but carrying different context;
- a current CAL dialect selector;
- one Biblical Aramaic dialect hit with Hebrew rendering and a subtext ID;
- explicit zero-hit output;
- target-centered Tel Dan full-context rows in Roman and Hebrew rendering;
- CAL's explicit full-context target-not-found marker;
- total-count mismatch, malformed/contextless target links, malformed full-context selectors, and Hebrew empty-anchor drift cases.

The fixtures are parser contracts, not archived CAL pages. Normal CI performs zero CAL requests.
