# Lexicon lookup and CAL-code conversion

`cal_convert_to_code` is a local-only conversion helper for supported Aramaic input representations. `cal_lexicon_lookup` resolves a CAL-supported root, headword, alias, or full form to structured lexicon data while preserving CAL's own homograph and sense distinctions. `cal_lexicon_citation_context` explicitly follows one typed citation-context selector returned by lexicon lookup.

The converter performs **zero network requests**. Lexicon lookup and citation-context follow-up perform live, bounded requests to CAL. CAL remains the authority for lexical and citation content; CAL-MCP supplies deterministic conversion/normalization, typed structure, request policy, and provenance.

## Local converter

```text
cal_convert_to_code(value, representation=None)
```

The converter returns ordered CAL-code candidates per explicit space-separated word. A deterministic word has one candidate. A grapheme with a researched finite ambiguity returns every justified candidate rather than choosing one. For example, bare square-script `ש` expands to CAL `$` (shin) and `&` (sin), while `שׁ` and `שׂ` remain deterministic.

The result includes `original`, `representation`, `strategy`, and `words`. Each word records `original`, ordered `candidates`, and `ambiguities`; an ambiguity records its input index, input grapheme, and ordered CAL-code alternatives.

Candidate expansion is bounded. Unsupported or unverified vowels, combining marks, punctuation, editorial notation, mixed scripts, or other characters are rejected rather than silently stripped or linguistically guessed. Ordinary spaces are not converted to CAL `@`, because `@` carries CAL lexical-structure semantics that whitespace alone does not establish.

The conversion is table-driven and grows only after script-specific research and tests. See [Input and transliteration](../concepts/input-and-transliteration.md).

## Lookup tool

```text
cal_lexicon_lookup(query=None, lemma_key=None)
```

### `query`

The lexical form to look up. The shared normalization layer accepts the CAL-supported input representations implemented by CAL-MCP, including CAL code (`$` for shin), Unicode transliteration (`š`), Hebrew square script, and Syriac. See [Input and transliteration](../concepts/input-and-transliteration.md).

For CAL-native Hebrew/Syriac lookup, verified base letters may retain documented pointing/vocalization and the CAL-native bound-form `_` separator even when the stricter local converter cannot represent the whole query. The lookup keeps those forms unchanged on the bounded native browser path; unverified base letters, unsupported punctuation, and unattached marks still fail locally before CAL I/O.

Normalization is deterministic. The lookup layer does not infer roots, apply fuzzy spelling correction, rank senses semantically, or choose a homograph by probability.

When the input contains a researched finite orthographic ambiguity, lookup generates the corresponding bounded CAL-code candidates and searches every required **unique** CAL browser prefix. Duplicate prefixes are requested once, and multiple encoding paths that resolve to the same CAL lemma are deduplicated by canonical `lemma_key`.

### `lemma_key`

Pass at least one of `query` and `lemma_key`. For a known CAL entry use the key exactly as returned, including case, homograph number and suffix.

```python
cal_lexicon_lookup(lemma_key="mn@(lm X")
cal_lexicon_lookup(query="mn@(lm", lemma_key="mn@(lm X")
```

A key can contain up to 256 characters without surrounding spaces. Separate nonempty components with `@`, keep any bound-form underscore at the end of its component and preserve the original homograph and suffix. CAL's `+` in a key matches `T` (ṭ) in a query. The entry request keeps the key spelling.

Both examples open the [CAL entry](https://cal.huc.edu/cal_entry_web.php?lemma=mn%40%28lm+X) in one request on a cache miss. This works even if the entry is several pages into a prefix. A key alone is recorded verbatim in both query fields. Direct lookup has no browse prefixes or continuations. Its `matches` row comes from the entry header, so browse-only aliases and vowel-class formatting may differ.

With both inputs the direct path applies when a converted spelling matches the key before its homograph and suffix, allowing spaces for `@`. Other spellings, including aliases, still need evidence from CAL's bounded search. A complete list that excludes the key, even an empty list, fails validation. If the page ends early, use the known entry key alone to open it without testing an alias.

#### Which key opens an entry?

| Result | Selector for `cal_lexicon_lookup(lemma_key=...)` |
| --- | --- |
| Browse | `rows[].lemma.lemma_key` for entries or `target_lemma_key` for arrows |
| Lexicon | `matches[].lemma_key` or a non-null `entry.derivatives[].lemma_key` |
| Gloss search | `matches[].lemma_key` from the linked row |
| Token analysis | `candidates[].lemma.lemma_key` for the linked target. Keep `analyzed_lemma_key` for the analysis |
| JSON word analysis | Use the returned lexical `lookup_key` or explicit redirect target. Never construct it from the grammatical label |
| Text concordance | A non-null `lemma_key` can be tried directly, including observed capitals in names. A concordance row alone cannot establish entry availability. KWIC retains its own restrictions |
| Targum reflex examples | Use `entry_lemma_key` for the article and `lemma_key` for repeating the reflex request. For example, CAL can link `hpk V04` to `hpk V` |

CAL endpoint names, DOM structure, and PHP form parameters are not part of the MCP contract.

## Lookup behavior

For deterministic input without a direct key, discovery uses the minimum bounded CAL flow needed by the current public lexicon interface:

1. one lexicon-browser request using at most the first three normalized browser symbols;
2. exact matching against CAL headwords and aliases returned by that bounded browser page. CAL shows a verb's root in uppercase on those rows (`KTB`, `ˁHR`), so a verb row (lemma key ending ` V`) whose headword is entirely uppercase also matches its lowercase form, and `ktb` finds both `ktb V` and `ktb N`. Matching is otherwise case-sensitive, and `matches` keep CAL's displayed headwords;
3. when exactly one candidate is selected, one entry request for that CAL lemma key.

Therefore:

- a deterministic not-found lookup uses one CAL request;
- a deterministic ambiguous lookup uses one CAL request and does not fetch every candidate entry;
- a successful lookup normally uses two CAL requests;
- the tool does not enumerate neighboring entries or build a local lexicon index.

For finite encoding ambiguity, all complete CAL-code candidates are derived **before** network access. They are grouped by browser prefix. At most eight unique browser-prefix requests are permitted per public lookup; exceeding that cap raises before the first CAL request. Ambiguity occurring after the three-symbol browser prefix therefore adds no request. After browser aggregation the adapter fetches at most one selected entry, so the absolute ambiguity-aware bound is eight browser requests plus one entry request.

For CAL multiword browser input, lookup stops its initial browser prefix at CAL's `@` separator or a word boundary rather than sending that separator as an extra consonant. When CAL itself returns a machine lemma key containing `@`, an exact complete-key comparison can match either the literal `@` or a space-separated query. This matches **only an actual returned CAL key**; the local converter still does not invent `@` when given spaces. Combining marks do not consume an additional browser-symbol slot. CAL-MCP limits the full lookup prefix to 32 Unicode code points including all marks.

## Result states

Every normal lookup result has a `status` field. `matches_complete` is false when any searched page has a continuation. A `found` result with `matches_complete: false` can have additional homographs. A direct lookup is complete for the requested identifier only. It never proves uniqueness of a spelling.

### `found`

`entry` contains the selected structured lexicon entry. `matches` contains the selected lemma reference, and `provenance.upstream_id` is the CAL lemma key.

The entry preserves, where present:

- CAL lemma key;
- headword variants and pronunciation;
- part of speech and entry gloss, including compound/current CAL abbreviations and CAL's literal trailing uncertainty marker (for example `n.f.?`) and parenthesized secondary gender (for example `n.m.(f.)`, `n.f./(m.)`) rather than a small closed local POS vocabulary. On an exact entry, CAL renders a verb's vowel class as the vocalized form, so it is returned as `pronunciation` (for example `vb.` with `a/u`). Browse and search rows mark it inside the part of speech (`vb. a/u`). For discovery, `matches`, including ambiguous candidates, are browse rows, so a found verb shows `vb. a/u` in `matches` and `vb.` with pronunciation `a/u` in `entry.lemma`. CAL's current entry page marks each header field in a `lemma-header` block: headwords, an optional parenthesized vocalization, an optional part of speech, and the gloss. CAL-MCP reads those fields directly. When CAL renders no part-of-speech field, as for `$yp#2 N` ("a type of marsh reed"), `part_of_speech` is `null`. Any other header shape (an unknown or duplicate field, stray text, an empty field) fails as `parser_drift`; a later line is never taken as the header. Pages in the older layout without that block must start with the header line, apart from the document title. Their header is still read with the text grammar, so a malformed older header whose first line happens to look like `<words> <abbrev.> <text>` cannot be distinguished from a real one;
- numbered and recursively nested sense paths;
- verb stem/sense headings: every sense of a stem carries that stem's `heading`, made of CAL's stem label, stem name and stem gloss, for example `G pəˁal to write` or `Gt ˀeṯpəˁel to be written`. `grammar` lists the entry's stems as CAL summarises them, for example `G D C Gt`. Each stem's declared sense count must match the senses read, or the entry fails as `parser_drift`;
- dialect labels, including documented CAL dialect subcodes;
- citation references, source links, short citation text, and typed context selectors when CAL exposes the canonical context-link route;
- root/grammar information;
- form and usage notes;
- derivatives and their hierarchy depth;
- notes and bibliography text exposed in the parsed entry section.

Optional CAL sections are represented as empty lists when absent. Required entry semantics disappearing from an upstream page is treated as parser drift rather than silently returning a partial entry.

Citation text preserves internal punctuation. CAL's structural citation separators
take precedence over semicolons in the text. For older markup without those
boundaries, only a semicolon surrounded by whitespace separates citations;
`mˀlhˀ; snynˀ lkw` stays within one citation. That fallback cannot distinguish
whitespace-surrounded in-text semicolons from separators, so a mismatch with CAL's
declared citation count still produces `parser_drift`. Legacy unlinked fragments
without a separately marked reference retain their full text with `reference`
and `url` set to `null`.

### `ambiguous`

CAL exposes more than one exact matching lemma/homograph after all bounded encoding candidates are aggregated. `entry` is `null`; `matches` contains the typed candidates.

For example, the deterministic fixture for `br` preserves both CAL keys:

```json
{
  "status": "ambiguous",
  "matches": [
    {"lemma_key": "br N", "headwords": ["br", "brˀ"]},
    {"lemma_key": "br#2 N", "headwords": ["br", "brˀ"]}
  ]
}
```

The actual match objects also include pronunciation, part of speech, gloss, and aliases. CAL-MCP does not guess which homograph the caller intended.

To select the first candidate, call:

```text
cal_lexicon_lookup(query="br", lemma_key="br N")
```

### `truncated`

The first CAL browse page has no exact matching candidate **but CAL exposes a validated NEXT PAGE link**. This is **not** evidence that the headword is absent from CAL, so lookup returns `status: "truncated"` rather than `not_found`. It supplies `browse_truncated: true` and one or more ordered `browse_continuations` values of the form `{"prefix":"byt","continuation":"..."}`. To continue the search, **explicitly** call `cal_lexicon_browse(prefix=<returned prefix>, continuation=<returned continuation>)`. The lookup tool never automatically follows the cursor.

For `found` and `ambiguous` responses, `browse_truncated: true` likewise warns that **additional matches** may exist beyond the examined page. This does not invalidate a candidate's source identity, but the result must not be mistaken for an exhaustive list. The additive `browse_continuations` array is empty when all examined prefixes returned complete pages.

### `not_found`

A direct entry request returned HTTP 404. Other HTTP errors and malformed entries remain errors. For discovery, no matching candidate is present on the bounded CAL browse results **and no returned page exposes a NEXT PAGE continuation**. `entry` is `null`, `matches` is empty, `browse_truncated` is false, and `browse_continuations` is empty. This is a result about the examined CAL query/prefixes, **not a global assertion about all CAL lexicon spellings**.

CAL's current explicit `There are no headwords beginning with: <prefix>` browse response is an empty prefix result, not parser drift. If a bare Hebrew `ש` expands to both `$` and `&`, an empty page for one prefix does not prevent a matching candidate from the other. CAL echoes a Hebrew or Syriac prefix in CAL code (`קקק` and `ܩܩܩ` both echo `qqq`), so that single deterministic CAL-code form is also accepted as naming the requested prefix. Missing/unknown result markers still fail closed.

This is a normal structured result and is distinct from a network failure, CAL maintenance/error content, parser drift, or candidate-expansion limit.

## Alias and script examples

The test fixtures include CAL's alias arrow for `bˀyšh`, which resolves to the upstream lemma key `by$h N`. The adapter preserves the CAL key rather than rewriting it to a prettier local identifier.

Hebrew and Syriac inputs are compared deterministically against the same candidate surfaces where the shared normalization/lookup mapping establishes equivalence. The comparison preserves distinctions exposed by CAL's current lexicon-browser character table, including Hebrew shin/sin and Syriac `ܧ`/`ṗ`. This comparison exists to match CAL-supported lexical forms; it is not a general Hebrew↔Syriac transliterator.

## Entry structure

A successful `entry` has these top-level fields:

| Field | Meaning |
| --- | --- |
| `lemma` | CAL lemma reference: key, headwords, pronunciation, part of speech, gloss, aliases. `pronunciation` is CAL's parenthesized vocalization verbatim, including gender labels on numerals (for example `m. ḥəḏaˁsar, f. ḥəḏaˁesrē` for `xd@(sr b`); those labels are never read as the part of speech. `part_of_speech` is `null` where CAL marks no part of speech: an empty `<pos>` on browse rows (`matches`), or no part-of-speech field in an exact entry's header |
| `senses` | ordered CAL senses with `label_path`, optional stem heading, definition, dialects, citations |
| `root` | CAL root text when exposed by the entry |
| `grammar` | grammar/stem labels preceding the senses when present |
| `form_usage` | CAL form/usage lines |
| `derivatives` | linked derivatives with CAL key when available and hierarchy `depth` |
| `notes` | CAL notes/bibliography text parsed from the entry section |

A citation has `reference`, `url`, `text`, and nullable `full_coordinate`. For a linked CAL citation, `reference` and `url` preserve the rendered reference and its CAL link. `full_coordinate` is populated only when that resolved link is the canonical current CAL citation-context route with exactly one positive ASCII-decimal selector. A citation URL that is noncanonical, has extra controls, or is not a context link is still preserved as citation metadata but has `full_coordinate: null`; CAL-MCP never turns an arbitrary returned URL into an executable selector.

Current CAL entries can also render citation fragments without a link or a safely separable structured reference; in that case CAL-MCP preserves the whole fragment in `text` and returns `reference: null`, `url: null`, and `full_coordinate: null` rather than inventing those fields. Unicode citation text is preserved without transliteration.

When CAL renders a citation-count marker, the parsed citation count must agree with it. A mismatch is treated as parser drift so silently dropped citation fragments do not produce an apparently complete entry.

## Linked citation full context

```text
cal_lexicon_citation_context(full_coordinate)
```

Use this only with a non-null `Citation.full_coordinate` returned by `cal_lexicon_lookup`. The selector is treated as an opaque CAL coordinate string: CAL-MCP does not split it into locally invented file, chapter, verse, or subtext fields, and the tool does not accept a URL.

A cache-miss call performs exactly one bounded CAL request for that explicit selector. Lexicon lookup never prefetches citation context, and the context operation never follows its returned source-information, token, comment, or navigation links automatically.

A normal result contains:

- `status`: `found` or `not_found`;
- the exact `full_coordinate` submitted by the caller;
- optional CAL-rendered `source_label` and validated `source_info_url`;
- ordered `lines` using the same `TextLine`/`TextToken` structure as bounded text context. Token `lexical_url` values keep CAL's own lexical endpoint: most texts use `getlex.php`, while some texts use `bablex.php`. Babylonian Talmud texts observed so far (`BT AZ`, `BT Git`, for example the citation `BT Git 48a(50)`) use `bablex.php`. Line `display_coordinate` is CAL's rendered label, which for those texts is manuscript-style (`ms01 pg048 sd1 ln50`);
- provenance with the actual CAL context URL, retrieval timestamp, operation name, and selector.

For `found`, the returned lines must contain the requested target coordinate exactly once. For `not_found`, CAL-MCP accepts only CAL's explicit no-citations marker when that marker is consistent with the requested selector and no text rows are present. A successful-looking page with neither recognizable rows nor the exact empty marker is parser drift.

The adapter validates the CAL response origin, route, selector identity, token/comment routes, and source-information link semantics. Current citation-context pages do **not** share the KWIC route's special tolerance for an empty terminal lexical anchor; an empty lexical token label on this route fails closed.

## Provenance

`provenance` is adapter metadata describing the live CAL retrieval and, when conversion-driven search is used, the exact bounded conversion path that led to the result:

| Field | Meaning |
| --- | --- |
| `source` | `CAL` |
| `source_url` | exact CAL URL represented by the parsed result |
| `retrieved_at` | retrieval timestamp in ISO 8601 form |
| `upstream_id` | selected CAL lemma key for `found`; otherwise `null` |
| `original_query` | caller input before normalization |
| `normalized_query` | deterministic normalized query |
| `representation` | detected/selected input representation |
| `normalization_strategy` | normalization strategy used by CAL-MCP: `pass_through`, `cal_code_to_unicode` or `unicode_transliteration_canonical` (see [Input and transliteration](../concepts/input-and-transliteration.md)) |
| `cal_code_word_candidates` | ordered CAL-code candidate list for each input word when lookup uses the converter; empty for the legacy pass-through lookup path |
| `cal_code_query_candidates` | ordered complete CAL-code query candidates used for conversion-driven matching; empty for the legacy pass-through lookup path |
| `browse_prefixes` | exact ordered unique CAL browser prefixes actually requested for this lookup |
| `selected_cal_code_candidates` | conversion candidates that matched the selected lemma when one entry is fetched; empty for `not_found`, unresolved `ambiguous`, and legacy pass-through results |

The four conversion-path keys are always present in serialized provenance, even when their values are empty. This keeps the result schema stable across deterministic, ambiguous, found, and not-found results. When multiple encoding candidates resolve to one canonical CAL lemma, the lemma is returned once while `selected_cal_code_candidates` retains every matching encoding path in stable candidate order.

Citation-context results use their own smaller provenance object because `full_coordinate` is already the complete researched selector for that route. CAL describes its database as a live work in progress, so scholarly use should retain the source URL and retrieval date. Cache hits preserve the timestamp of the actual CAL retrieval rather than fabricating a newer one.

## Failure modes

The tools keep these cases separate:

- **not found** — normal lexicon `not_found` result, or a citation-context `not_found` result only when CAL returns the validated explicit no-citations marker;
- **ambiguous lexical match** — normal `ambiguous` result with explicit CAL candidates;
- **finite encoding ambiguity** — explicit candidate sets, automatically searched within fixed bounds;
- **candidate expansion overflow** — typed local failure before unbounded computation or CAL traffic;
- **unsupported conversion input** — typed local failure rather than lossy conversion;
- **invalid `lemma_key`** — invalid structure or an incompatible selection among complete candidates;
- **invalid `full_coordinate`** — caller error before CAL I/O; it must be a positive ASCII-decimal string;
- **network/timeout/upstream HTTP failure** — typed request-layer failure under the conservative retry policy;
- **CAL maintenance/error page** — content failure before lexicon parsing;
- **parser drift** — CAL returned HTML, but required semantics can no longer be recognized safely, including inconsistent recursive sense numbering, citation-count mismatches, citation-context route/selector contradictions, or malformed context rows.

See [Configuration](../configuration.md) for request, retry, cache, redirect, and response-size policy.

## Limits and non-capabilities

The converter and lexicon operations do not provide:

- morphological analysis, lemmatization, root inference, or historical spelling reconstruction;
- fuzzy or semantic ranking;
- unsupported-diacritic stripping;
- English gloss search across the lexicon;
- concordance/KWIC queries;
- corpus text browsing;
- token-at-coordinate analysis;
- CAL data correction;
- bulk extraction or lexicon crawling;
- automatic citation-context traversal;
- a generic URL-following operation;
- local decoding of opaque `full_coordinate` values;
- a persistent local CAL database.

Those are separate capabilities or deliberate non-goals. Use `cal_convert_to_code` when the task is representation conversion, `cal_lexicon_lookup` when the task needs CAL lexical content, and `cal_lexicon_citation_context` only for an explicit typed context selector returned by lookup.

## Fixture and reproducibility policy

Normal tests make no CAL requests. Parser tests use deliberately reduced HTML excerpts with source/capture provenance in `tests/fixtures/cal/README.md`; the repository does not archive complete CAL pages. Upstream markup changes should update those fixture contracts only after the new CAL semantics have been checked explicitly.


## Finding examples under another spelling

A lemma returned by lookup or English gloss search can include `kwic_variant_hints`. Each hint is local, with a `lemma_key`, `source_url` and `observed_on` date for a documented token analysis. Currently `hd) R` points to `hdh R`. The hint does not modify the entry or assert that all spellings are known. Check CAL's own `cross_reference_from` separately. See [finding examples from English](concordance.md#from-english-glosses-to-examples-in-a-text).

## Jewish Literary Aramaic (development)

Not yet released. `cal_jla` reads CAL's Dictionary of the Jewish Literary Aramaic Tradition. Each call reads one page, by one of these:

- **`prefix`**: two or three consonants, in CAL code, transliteration, Hebrew or Syriac, such as `mlk`. The result lists `entries` in CAL's alphabetical order, each with `lemma_key`, `headword`, `part_of_speech` and `gloss`. `listed_under` is present where CAL lists an entry a second time under another form: מלפפון leads to `mylppwn N`. A prefix without headwords has status `not_found`.
- **`continuation`**: the `next_continuation` of such a page, unchanged and without a prefix. Later pages run on through the alphabet, past the prefix. It is null if CAL offers no further page.
- **`lemma_key`**: one key with its part of speech, such as `mlk#2 N`. Add `citations=true` for the examples. `lines` has the page's text in CAL's order, dialect labels and link labels included. A key without an entry has status `not_found`.

Use `cal_lexicon_lookup` for the full CAL dictionary and its structured senses. The two dictionaries can differ in their headwords, senses and citations. CAL-MCP keeps them separate.
