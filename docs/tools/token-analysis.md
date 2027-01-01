# CAL token-at-coordinate lexical analysis

`cal_token_analysis` exposes CAL's existing text-browser lexical-analysis operation for one explicit token already identified by a CAL machine coordinate and zero-based token index.

```text
cal_token_analysis(
    coordinate: string,
    word_index: integer,
)
```

Use `cal_text_page` to obtain the `coordinate` of a line and the `word_index` of a rendered CAL token in it. CAL-MCP does not guess a coordinate from pasted text and does not tokenize arbitrary input for this operation.

Jerusalem Talmud text pages may return a folio-side letter in a coordinate such as `533001202b0802`. Pass the coordinate and the returned word index verbatim.

## Result semantics

A successful result preserves:

- `coordinate`: the exact CAL machine coordinate supplied by the caller;
- `word_index`: CAL's zero-based token index;
- `status`: `found` or `not_found`;
- `candidates`: CAL's ordered **linked** lexical analyses for that token;
- `unlinked_summaries`: ordered rendered CAL analysis-summary lines for lexemes that CAL renders without a linked lemma-entry identity, for example a personal name after a linked prefix; otherwise an empty list;
- `provenance`: CAL source URL and timezone-aware retrieval timestamp plus the requested coordinate and token index.

Each candidate contains:

- `analysis_label`: CAL's compact analysis label exactly as rendered for that candidate, for example `xd n02`, `w_ c`, or the current Syriac redirect label `)syr noun sg. emphatic= )syr N --> )syr A`;
- `analyzed_lemma_key`: the source/analysed CAL lemma key when CAL explicitly renders a linked redirect; otherwise `null`;
- `lemma`: the same typed `LemmaRef` structure used by CAL-MCP lexicon lookup. Its `lemma_key` is the **linked target entry**, with rendered headword(s), pronunciation, part of speech, gloss, and aliases where the linked header supplies them.

For example, current Peshitta Philemon 1:1 word 1 is analysed as `)syr N` but redirects to linked entry `)syr A`. CAL-MCP returns `analyzed_lemma_key: ")syr N"` and `lemma.lemma_key: ")syr A"`; it does not collapse the two identities.

CAL-MCP deliberately does **not** interpret the rest of the compact analysis label into a new morphology schema. It also does not choose a preferred analysis.

## Ambiguity

CAL can return more than one lexical analysis for the same token. Those candidates remain multiple and remain in CAL order.

A fixture-backed current example is CAL machine coordinate `7102601002203`, `word_index=0`, where the upstream page exposes two ordered candidates:

```text
w_ c -> lemma key w_ c
my c -> lemma key my c
```

CAL-MCP returns both. It does not rank, merge, or silently choose between them.

## Coordinates and token indexes

`coordinate` is an opaque CAL identifier. Most observed values are decimal; current Christian Palestinian Aramaic text pages return coordinates such as `5500001001a019001`, embedding one lowercase subtext suffix between decimal segments, and some texts have capital letters in the number (`444086Q80102`, `54003M10202`) or an `R` or `V` for recto and verso before the line number (`22556001R01`, `27351C01V251`). Current Mandaic additionally exposes narrowly researched coordinate families: direct `74425` forms such as `7442500a` and `74425231aa`, direct `74429` forms such as `74429A01`, and the exact subdivided text `74421/col`, whose returned token coordinates use `74421col` plus a non-empty decimal tail such as `74421col13614`. CAL-MCP preserves these values verbatim. Each Mandaic extension is accepted only for its exact researched identity. It does not decode semantic fields from the coordinate or claim that CAL identifiers are permanently stable.

`word_index` is zero-based because that is the index CAL exposes in text-browser token links. It must be an integer greater than or equal to zero. Boolean, negative, and non-integer values are rejected locally.

`cal_text_page` returns both: the `coordinate` with each line and the `word_index` with each token; see [`../concepts/cal-identifiers.md`](../concepts/cal-identifiers.md).

## Not found, invalid input, and parser drift

The states are intentionally distinct:

- **invalid caller input** — a coordinate outside the researched generic or exact Mandaic machine-coordinate families, or an invalid `word_index`, raises local validation failure before any CAL request;
- **not found** — CAL returned one of the adapter's explicitly recognized no-candidate states. These currently include the legacy `there is no data for this word ...` page and a normal token-analysis result marker followed by CAL's exact `unrecognizable query or no such lemma found` message with no lemma-entry link. Both map to `status: "not_found"` and an empty candidate list;
- **upstream/transport failure** — HTTP/content/request failures remain shared CAL client errors;
- **parser drift** — a successful CAL page that has neither a complete recognized analysis nor one of the explicitly recognized no-candidate states fails closed as `TokenAnalysisParseError`.

`status: "not_found"` deliberately does not claim a finer cause than CAL exposes. The legacy no-data page is currently used for cases such as a nonexistent coordinate or out-of-range word index, while the current no-lemma sentence itself conflates an unrecognizable query with an absent lemma. CAL-MCP therefore reports only the observable upstream no-candidate state rather than inventing a scholarly distinction.

The current no-lemma sentence is accepted only together with exactly one normal token-analysis result marker and no lemma-entry link. The explicit no-data page is likewise validated as a complete state: CAL's current title/history-back chrome may precede one unlinked no-data line, but extra semantic lines or a link on the no-data line are parser drift. If CAL mixes either empty state with unexplained result content, the parser fails closed instead of silently treating drift as an empty result.

Current linked result pages render one segment per lexeme of the token, separated by `<hr>`. A linked segment is an analysis label, then a one-row `a.lexlink` table, sometimes followed by a full lexicon sense outline. CAL-MCP returns every segment in CAL order. For example, Samaritan `56000112010` word 0, `w)mr`, gives two candidates: `w_ c` (conj., "and, also") and `)mr V` (verb, "to say"). Word 2, `l)brM`, gives the candidate `l_ p` plus the unlinked summary `)brM PN Personal name`. CAL-MCP treats each table close as that candidate's boundary and does not reinterpret the following sense lines as further analyses. A candidate's `part_of_speech` is CAL's own `<pos>` text, so a verb keeps its vowel class (`vb. a/a`) and `gloss` is only the gloss (`to say`). A segment with two tables, a linked segment without a label, markup other than line breaks in a label or summary, bare text after a result table, a page without CAL's closing navigation, or a `<pos>` that disagrees with the rendered header fails closed as `parser_drift`. `candidates` and `unlinked_summaries` each keep CAL's order; the relative order between a candidate and a summary is not represented. When CAL renders an explicit `SOURCE --> TARGET` suffix (current Peshitta example), TARGET must equal the linked `lemma` selector and SOURCE becomes `analyzed_lemma_key`. Current Targum also uses the same `lexlink` table without redirect notation; in that case `analyzed_lemma_key` remains `null` rather than being inferred from the free-form label.

CAL also currently returns **linkless** successful token-analysis summaries for some Peshitta and CPA tokens. These pages have the normal result marker but no result table and no lemma-entry link. CAL-MCP preserves their ordered rendered lines in `unlinked_summaries` and leaves `candidates` empty. It does not interpret POS-looking text, `=`, or `-->` as typed lemma/redirect semantics because CAL exposes no linked identity against which those interpretations can be validated. A result with one or more such summaries has `status: "found"`; explicit CAL no-data/no-lemma states remain `not_found` with both collections empty.

## Request bound

Each valid explicit operation submits at most one new logical CAL request to the shared client.

It does not:

- fetch the complete linked lexicon entry;
- analyze neighboring tokens;
- retrieve the containing passage;
- try fallback coordinates or token positions;
- batch-analyze a text;
- prefetch or rank alternative analyses;
- build a local token-analysis index.

The returned `LemmaRef` is sufficient for an explicit follow-up `cal_lexicon_lookup` when a caller wants a full lexicon entry. That follow-up is a separate user-initiated tool call.

The shared CAL HTTP policy still applies its origin, redirect, timeout, concurrency, retry, cache, and maximum-response-byte limits. In the installed MCP server, it sends one CAL request at a time and enforces at least **three seconds between actual HTML transport attempts**, across HTML tools and retries. JSON calls have their own 30-start rolling minute limit. HTML word analyses are spaced further apart, as CAL's access policy asks: see [CAL access policy for word analysis](#cal-access-policy-for-word-analysis). A 37-token passage analysis is 37 explicit operations, with a separate page fetch to obtain its handles. For extended analysis, wait at least 60 seconds after each completed CAL-backed operation before requesting the next token; stop on any error or backpressure rather than retrying the passage automatically. CAL HTTP 403 and 429 are never retried automatically. After either one, the shared client **fails closed** on subsequent uncached operations for at least 60 seconds (or a longer valid 429 Retry-After) with `upstream_reached: false` and **no new CAL request**. Cached successful data is unaffected. The 2026-10-10 trial saw HTTP 429 at three-second spacing. One independently reviewed installed-wheel MCP trial on 2026-10-11 UTC completed all 37 Peshitta John 1:1–4 token analyses with zero 429s, using the caller-controlled 60-second completion waits, concurrency one and zero retries: 38 actual CAL requests including the chapter page, about 37.5 minutes. This verifies that slow invocation only, not completion at the default three-second pace or an official CAL quota. See the [measured acceptance record](../research/issue-262-slow-acceptance.md). A separate local rolling ceiling limits the normal MCP client to **eight actual HTML starts in any 60 seconds**, including retries; further uncached calls are typed `local_rate_limit` with no new CAL attempt or source HTTP status until the oldest start expires (`upstream_reached: false` when no earlier HTTP response occurred in the same fetch). This prevents rapid bulk 37-token bursts but does not guarantee the real CAL service will accept the permitted requests.

### Shared cache, single-flight, and retry semantics

Each valid explicit operation in this family submits at most one new logical CAL request to the shared client. A completed cache hit performs zero new upstream I/O, and an identical simultaneous call can be a single-flight follower without duplicating the active request. Retryable failures may consume bounded retry transport attempts under the shared policy. These mechanisms do not create hidden traversal, prefetch, or background work.

## CAL access policy for word analysis

The CAL maintainer confirmed on 2026-12-03 that CAL-MCP has access within agreed limits, including six `getlex.php` requests per minute. CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html) also asks that word-analysis pages ("lexical display of parsing tags") be spaced no closer than 10 seconds apart to avoid 403 responses, and that clients stop on 403 or 429.

The client therefore sends word-analysis requests (`getlex.php`, and CAL's Babylonian Talmud equivalent `bablex.php`) one at a time, including retries. Each starts strictly more than 10 seconds after the previous one returned, so network delay cannot bring two closer than 10 seconds at CAL. Until CAL says which pages need what, KWIC and concordance requests share this queue (#396, D-030), so a word analysis right after a KWIC or concordance call also waits. A failed or abandoned request delays the next one by an extra connect timeout, in case it is still in transit. Seven word analyses therefore span more than a minute at CAL, which keeps the agreed six-per-minute ceiling. A sequence of calls thus takes more than 10 seconds plus the request time per token; a call waits rather than failing, and other tools keep working meanwhile. At most six word-analysis, KWIC or concordance requests may wait or be in flight at once: a seventh fails locally with a `local_rate_limit` error and no CAL request. Cached results return at once.

A 403 remains an `upstream_http` error with `status_code` 403 and the page as `source_url`; the response alone does not establish the reason for refusal. It is never retried, and it pauses all new CAL requests from the server for at least 60 seconds, as a 429 does. Calls suppressed by that pause report `status_code` 403 and `retryable: false`: CAL asks clients to stop after a 403, so do not retry automatically; ask the user before trying again. CAL-MCP identifies itself honestly and never attempts to bypass access controls. See [Configuration](../configuration.md#word-analysis-spacing-fixed), R-097, R-103, D-028, D-029 and D-030.

## Structured analysis with your own CAL API key

`cal_token_analysis_api` was added in v0.3.0; earlier releases do not have it.

```text
cal_token_analysis_api(
    coordinate: string,
    word_index: integer,
)
```

It takes the same `coordinate` and zero-based `word_index` as `cal_token_analysis` and returns the same token's analysis from CAL's [JSON API](https://cal.huc.edu/cal-api-guide.html) (`getlex_api.php`) instead of the HTML page. The JSON is more detailed: every sense and sub-sense of each dictionary entry, the dialects CAL lists for each, the decoded parse, and each manuscript variant. `cal_token_analysis` is unchanged and needs no key; use it when you do not have one.

### It needs your own key

CAL issues personal API keys on request. CAL-MCP reads one only from the `CAL_API_KEY` environment variable of the `cal-mcp` server and sends it only in the `X-API-Key` header of requests to CAL's API. The key never appears in a URL, result, error, log or cache key. See [Configuration](../configuration.md#cal-api-key-optional) for how to set it in your MCP client.

Without a key, the tool makes no CAL request and returns an `api_key_required` error whose `key_request` field says how to ask CAL for one:

- `guide_url`: CAL's API guide;
- `email_to`, `email_subject` and `email_body`: a request email to the CAL project with `[Your name]`, `[Your affiliation]` and `[Brief description]` placeholders for you to fill in;
- `configure`: where to put the key when it arrives.

CAL-MCP never sends the email; you send it yourself if you want a key. A `CAL_API_KEY` value that cannot be sent as an HTTP header (spaces, non-ASCII characters, more than 512 characters) gives `api_key_invalid`, also without a request. Neither error repeats the value.

### Result

```json
{
  "status": "found",
  "coordinate": "11200204",
  "word_index": 6,
  "analysis": {
    "type": "parse",
    "has_variant_note": false,
    "speculative_reading": false,
    "variants": [
      {
        "variant_number": 1, "variant_count": 1, "omitted": false,
        "morphemes": [
          {
            "type": "lemma", "lemma": "gwgl", "pos_code": "N01",
            "binyan_label": "noun sg. abs. or construct", "lookup_key": "gwgl N", "no_match": false,
            "entries": [
              {
                "redirect_from": null, "redirect_to": null, "meanings_found": true,
                "header": {"cal_lemma": "gwgl N", "formal_shape": "gwgl", "pos": "n.m.", "...": "..."},
                "senses_status": "available",
                "senses_excluded_reason": null,
                "senses": [
                  {
                    "binyan_label": null,
                    "top": {
                      "hier": "", "hlevel": 1,
                      "gloss_html": "canal inspector, supervisor of water-works",
                      "gloss_text": "canal inspector, supervisor of water-works",
                      "dialect_html": "<dial dnumber=\"11\">OA-Mesop</dial>",
                      "dialect_text": "OA-Mesop"
                    },
                    "subs": []
                  }
                ]
              }
            ]
          }
        ]
      }
    ]
  },
  "quota": {"units_remaining": 4990, "units_limit": 5000},
  "provenance": {
    "source": "CAL",
    "source_url": "https://cal.huc.edu/getlex.php?coord=11200204&word=6",
    "api_url": "https://cal.huc.edu/getlex_api.php?coord=11200204&word=6&hasvariant=0",
    "retrieved_via": "cal_json_api",
    "retrieved_at": "2026-12-07T12:00:00+00:00",
    "coordinate": "11200204",
    "word_index": 6
  }
}
```

- `analysis` is CAL's JSON as CAL sends it, including any field CAL adds after the [API guide](https://cal.huc.edu/cal-api-guide.html) and this page were written; only CAL's echo of the word (`coord`, `word_num`) moves to `coordinate` and `word_index`. CAL-MCP adds only `gloss_text` and `dialect_text` after each `gloss_html` and `dialect_html` text: the same text without markup and with character references decoded. A text field is `null` if the markup has a tag or attribute CAL-MCP does not know, a comment or an unfinished tag, and is not added if the HTML field is not text or CAL already sends a field of that name; the HTML field always has everything. Morphemes have the types `lemma`, `proper_noun`, `non_aramaic`, `part_of_previous_word` and `incomplete`. A redirected lemma has `redirect_from` and `redirect_to`; its `header` and senses describe the target. A lemma with `no_match: true` has no entries.
- CAL's guide, updated on 2026-12-07, adds `pos_description` to `lemma` morphemes: the decoded part of speech and form, such as `verb G` or `noun sg. emphatic`, which CAL so far sends in `binyan_label`. `binyan_label` then holds only the short stem tag (`G`, `D`, `C`, …), and `null` for a morpheme that is not a verb. The [guide](https://cal.huc.edu/cal-api-guide.html) still lists word and line analysis on 2026-12-23. The word check at coordinate `11200204`, index 6, still returned `binyan_label` without `pos_description` on that date. When it does, the tool passes the new values on without a CAL-MCP release.
- Each entry's `senses_status` says why `senses` is empty or not: `available` (senses returned), `excluded` (CAL deliberately withholds the senses of very frequent lemmas such as `w_ c` and `dy p`, as its word-analysis page does, and `senses_excluded_reason` says so), `none_on_file` (no senses in the lexicon) or `no_lexicon_entry` (no lexicon row; `header` is `null`). An excluded lemma is not missing data; its `header` still gives the headword and primary gloss.
- `analysis.type` is `parse`, or `prose_comment` with CAL's `form` and `comment` for a word CAL explains in prose. CAL's guide documents `prose_comment`, but CAL-MCP has not yet observed one.
- `status: "not_found"` is CAL's "there is no data for this word" answer (HTTP 404); `analysis` is then CAL's answer as sent, such as `{"error": "there is no data for this word …"}`. As with `cal_token_analysis`, it does not show that the coordinate or word exists.
- `quota` is CAL's remaining daily allowance and limit from the response headers. It is `null` when the result came from CAL-MCP's cache, which uses none of the allowance, or when CAL sent no quota headers; either field can also be `null` on its own if its header is missing or not a number. A call that shared an identical request already in flight reports that request's quota.
- `provenance.source_url` is CAL's word-analysis page for the same token, the page a reader can open and cite. `provenance.api_url` is the API request, which carries no key.

CAL's API is new and still changing, so CAL-MCP does not hold CAL's answer to the documented shape: a field, morpheme type or value that CAL adds later is passed on as CAL sends it, for the assistant to read with the guide. The call fails as `parser_drift` only if CAL's answer cannot be passed on safely: CAL answers with a status other than 200 or 404; the answer is not UTF-8 JSON (`NaN`, infinite numbers and unpaired surrogates included), not an object, repeats a key or nests more than 64 levels; it is about another word (`coord` or `word_num` differs); a 404 lacks CAL's `error` text; or it contains your API key anywhere, which CAL-MCP never passes on.

### Requests, quota and errors

One call sends one logical CAL request, with `hasvariant=0` as in the word links on CAL's text pages and the guide's examples; `has_variant_note` is therefore `false`. A transient HTTP 500, 502, 503 or 504 is retried once, which may use a second unit. Since 0.5.2, the client limits JSON API traffic to 30 starts per rolling minute, including retries, separately from HTML. CAL also enforces a per-key limit across clients. Results are cached like other results for 15 minutes in memory.

| CAL answer | Error | What happens |
| --- | --- | --- |
| HTTP 400 | `upstream_http`, status 400 | CAL rejected the coordinate or word as bad input. Not retried; no pause. |
| HTTP 401 | `upstream_http`, status 401 | CAL rejected the key. Check `CAL_API_KEY`. Not retried; no pause. |
| HTTP 403 | `upstream_http`, status 403 | CAL refused the key (revoked, expired or not authorised for this endpoint). Not retried; new CAL requests pause for at least 60 seconds. |
| HTTP 429 | `upstream_http`, status 429, `retryable: false` | The daily quota is used up (it resets at 00:00 UTC) or a rate limit was hit; CAL's answer does not say which. Not retried; new CAL requests pause for at least 60 seconds, and a `cal_token_analysis_api` call during that pause is also `retryable: false`. |

None of these switches to the HTML page by itself. After a 401 the error mentions that `cal_token_analysis` works without a key. After a 403 or 429 CAL asks clients to stop, so the error says not to retry or work around it and to ask you first. CAL's API data is CAL's: cite the Comprehensive Aramaic Lexicon, the `source_url` and the retrieval date as for any other result ([Provenance and citation](../concepts/provenance-and-citation.md)).

## Fixture-backed examples

Offline tests use reduced semantic excerpts rechecked against current CAL behavior through 2026-09-08. They cover:

- one lexical analysis;
- a real two-candidate ambiguous token;
- Hebrew and Syriac rendered headwords;
- CAL's legacy explicit no-data result;
- CAL's current result-marker plus `unrecognizable query or no such lemma found` empty-analysis state;
- contradictory current empty-state markup with a lemma link;
- current empty-state text without the required result marker;
- current one- and two-line linkless Peshitta summaries plus a CPA linkless summary;
- linkless-summary drift with unexpected links or tables;
- current multi-lexeme pages (2026-10-09): a prefixed verb whose two linked lexemes are both returned, and a linked prefix followed by an unlinked personal-name summary;
- segment drift: a missing closing navigation boundary, links or other markup in a summary segment, bare text after a result table, an `<hr>` inside a sense outline, and duplicate, empty or unclosed `<pos>`;
- incomplete/missing lemma-link markup;
- unknown successful markup;
- local coordinate/token-index validation, including current CPA suffix-bearing coordinates, the exact current `74425` / `74429` Mandaic letter forms, and malformed near-misses;
- single-fetch request construction and provenance;
- MCP schema exposure without private upstream `coord` / `word` parameter names.

The fixtures are parser contracts, not archived CAL pages. Normal CI makes zero CAL requests.

## Whole lines (development)

Not yet released. Call `cal_line_analysis_api` with the exact `coordinate` of a line from `cal_text_page`, for example `7441000101`. It reads that line only, in one API request, and needs [your own CAL API key](../configuration.md#cal-api-key-optional) with CAL's `getlex_line` endpoint.

**Cost.** CAL charges one unit per word, including positions without an analysis. For a long line or a low quota, ask for single words with `cal_token_analysis_api`. After a timeout or a server error CAL may already have charged for the line, so CAL-MCP does not repeat the request.

**Reading the answer.** `analysis` is CAL's JSON as CAL sends it. CAL-MCP only adds `gloss_text` and `dialect_text`, as for [one word](#structured-analysis-with-your-own-cal-api-key).

- `analysis.words` is in CAL's order, and `word_num` starts at 0. There can be more positions than words on the page. A Peshitta verse of 26 words is about 100 KB, far below the 2 MiB limit.
- A word can have an `error` instead of an analysis, or be a `prose_comment`. The other words are still valid.
- `status` is `not_found` if CAL has no such line; `analysis` then has CAL's explanation. If the coordinate fits several lines, the call fails with `invalid_input` and CAL's reason.
- `provenance.source_url` opens CAL's public page for the first word of the line, and `api_url` is the request itself, which needs a key.

`tests/test_line_analysis_api_live.py` checks one line of five positions against CAL. It runs only on request, with a key.
