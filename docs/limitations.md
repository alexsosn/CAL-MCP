# Limitations

CAL-MCP is a thin live adapter, not a local replacement for the Comprehensive Aramaic Lexicon. This page describes release 0.10.0; where an older release differs, the section says so.

## CAL is a live upstream dependency

CAL-backed tools require CAL to be reachable over the network. CAL-MCP does not bundle an offline lexicon/corpus/bibliography copy and does not promise that a result retrieved on one date will remain unchanged after CAL is corrected or extended.

Keep the returned source URL and retrieval timestamp with research results. See [Provenance and citation](concepts/provenance-and-citation.md).

## CAL's web pages are not a versioned machine API

Apart from `cal_token_analysis_api`, `cal_kwic_api`, `cal_colloc_api`, `cal_greek_text_api`, `cal_line_analysis_api` and `cal_compare_api`, which use CAL's JSON API, CAL-MCP reads CAL's public web pages, which have no published machine contract.

Parsers therefore fail closed when required semantics change unexpectedly. A successful HTTP response with unrecognized markup is not silently treated as an empty result.

See [Errors and upstream drift](concepts/errors-and-upstream-drift.md).

## Bounded requests, not corpus traversal

CAL-MCP intentionally does not provide:

- corpus-wide crawling or mirroring;
- background indexing/prefetch/cache warming;
- automatic traversal of all pages, books, dialects, sources, authors, lemmas, or bibliography years;
- an unbounded “show all” text operation;
- hidden following of returned entry/context links;
- a persistent CAL cache/database.

Most public operations map to exactly one explicit CAL request. The documented bounded exception is `cal_lexicon_lookup`: direct entry retrieval takes one request, while discovery can use up to eight prefixes and one entry. When `matches_complete` is false, more homographs may exist. Multi-stage workflows otherwise expose each stage as a separate caller-controlled tool.

The shared HTTP client also applies finite timeouts, conservative concurrency/retries, same-origin/redirect boundaries, and a decoded-response size limit. See [Configuration](configuration.md).

## Pagination is surface-specific

CAL does not expose one universal pagination contract. CAL-MCP only exposes page/navigation controls that have been researched for the specific surface.

It does not invent generic `offset`, `limit`, continuation-token, or page parameters merely because a result could be large. Where current CAL shows no stable continuation mechanism, one bounded response is the operation boundary.

## CAL identifiers are upstream-owned

Lemma keys are structurally validated for reuse, but many file/subtext/category/source/selector IDs remain CAL-owned navigation identifiers. CAL-MCP preserves them rather than assigning undocumented local meaning or permanence.

See [CAL identifiers](concepts/cal-identifiers.md).

## Input normalization is deliberately limited

CAL-MCP performs deterministic, documented representation handling. It does not use an LLM to infer roots, reconstruct spellings, resolve linguistic ambiguity, or choose among CAL analyses.

See [Input and transliteration](concepts/input-and-transliteration.md).

## No scholarly correction/enrichment layer

CAL remains the authority for the lexical/textual data returned from CAL. CAL-MCP does not silently fix CAL analyses, merge senses, harmonize version labels, generate missing translations, infer etymology, or rerank results as scholarly truth.

Any downstream interpretation should be identified as the researcher's/agent's work rather than CAL data.

## Specialist upstream limitations remain visible

CAL-MCP only exposes specialist workflows that current CAL supports faithfully. For example, CAL's Targum Hebrew-reflex interface currently supports the adapter's Onqelos/Neofiti path while the corresponding Pseudo-Jonathan path is marked under development by CAL; CAL-MCP does not advertise that unfinished path as implemented.

See [Targum Studies](tools/targum.md) and [Syriac Studies](tools/syriac.md) for current specialist boundaries.

## Recent bibliography is one CAL snapshot

[`cal_bibliography_recent()`](tools/bibliography.md) (0.2.0 and later) returns one CAL-owned ordered snapshot, with no selectable years and no computed recency boundary. CAL showed 2021–2025 in 2026. Unknown pagination or missing entries fail closed as parser drift; there is no local archive traversal.

## Word analysis and concordance are slow by design

CAL asks automated tools to leave at least 10 seconds between HTML word analyses ([Automated Access Policy](https://cal.huc.edu/automated-access.html)). CAL-MCP sends HTML word analyses, KWIC and concordance requests one at a time, each more than 10 seconds after the last, so analysing a passage word by word takes over 10 seconds per word. More than six such requests at once fail locally. If CAL refuses, CAL-MCP reports the error with the CAL link, pauses new CAL requests for at least 60 seconds and does not retry. Releases before 0.2.2 do not keep this spacing. See [Token analysis](tools/token-analysis.md#cal-access-policy-for-word-analysis).

## CAL's JSON API needs your own key

`cal_token_analysis_api` (0.3.0 and later) reads CAL's [JSON API](https://cal.huc.edu/cal-api-guide.html) only with a personal key that the user asks CAL for and sets as `CAL_API_KEY`; CAL-MCP does not come with one. Its limits:

- **One word or one line per call.** `cal_token_analysis_api` reads one word. [`cal_line_analysis_api`](tools/token-analysis.md#whole-lines) reads one line and uses one unit per word. CAL must open its `getlex_line` endpoint for your key. An answer above the 2 MiB limit fails, after CAL has charged for it.
- **One page per search.** [`cal_kwic_api`](tools/concordance.md#cal_kwic_api) and [`cal_colloc_api`](tools/concordance.md#cal_colloc_api) (both 0.6.0 and later) return 100 results per call and fetch no further page by themselves. CAL must open its `kwic` and `colloc` endpoints for your key separately.
- **Nearby words are found by lemma, not by meaning.** `cal_colloc_api` takes CAL lemma keys. To search for "horse", first find the Aramaic words for it and give them as alternatives; a word you leave out is not searched.
- **The Greek Bible text has gaps and no parsing.** [`cal_greek_text_api`](tools/syriac.md#cal_greek_text_api) returns text only, at most one chapter per call. A verse it lacks may be a gap, or one that the edition leaves out, such as John 7:53–8:11. The same verse number can hold different verses in the Greek and the Peshitta, as in Malachi 3:22–24.
- **API pacing.** Each client permits 30 JSON API starts per rolling minute, including retries. CAL applies its limit across all clients that use the same key.
- **A missing line in a comparison is not evidence.** [`cal_compare_api`](tools/comparison.md) (0.10.0 and later) marks a line `missing` both when CAL does not have it and when the text number is wrong. The alignment is CAL's and automatic.
- **Daily quota.** CAL counts each request against the key's daily allowance (for `cal_line_analysis_api`, each word of the line), which resets at 00:00 UTC; `quota` shows what is left. Cached results use none. When the allowance runs out, CAL answers 429; CAL-MCP pauses new requests for at least 60 seconds, does not retry and reports the error as not retryable. A transient server error is retried once, which may use a second unit; `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api` and `cal_compare_api` repeat a request only if CAL never started it.
- **Passed on as CAL sends it.** CAL's API is still changing, so the assistant may see fields that [Token analysis](tools/token-analysis.md#result) does not explain yet; CAL's [API guide](https://cal.huc.edu/cal-api-guide.html) is the reference.
- **No automatic fallback.** A rejected key, a used-up quota or a refusal is an error; CAL-MCP does not quietly switch to the HTML page. After a 403 or 429, CAL asks clients to stop: ask the user before trying anything else.

See [Token analysis](tools/token-analysis.md#structured-analysis-with-your-own-cal-api-key).

## Script conversion is CAL-MCP's, not CAL's

`cal_convert_script` (0.4.0 and later) rewrites text from one script or transliteration into another with CAL-MCP's own tables. It never contacts CAL, and its result is not CAL's rendering: to see how CAL itself writes a text in another script, use [`cal_text_page`](tools/texts.md) with `script`. It converts letters in every script and Hebrew pointing. Version 0.5.0 adds selected West Syriac vowels and points. Use `source="syriac_cal_code"` for CAL's vocalized Syriac. East Syriac vowels and ambiguous generic dots remain unsupported. A letter a script does not have, such as sin in Syriac, is never replaced by a near letter: that word is not converted. See [Script conversion](tools/script-conversion.md).

## Static/legacy CAL documents are not wrapped automatically

A public CAL link does not automatically justify an MCP tool. Static bibliography addenda, front matter, help pages, and historical documents remain ordinary references unless a focused issue demonstrates a research operation that benefits from a bounded typed adapter.

This avoids tool proliferation and accidental content redistribution.

## Which release to install

Install the current release, `cal-mcp==0.10.0`. Releases before 0.2.2 do not fully follow CAL's published access policy. A source checkout can contain changes that are in no release yet. See [Installation](installation.md).

## Agora is not part of the runtime

CAL-MCP runs on its own over local stdio and does not need Agora. See [Standalone MCP](integrations/standalone-mcp.md) and [Agora integration](integrations/agora.md).

## Rights boundary

The CAL-MCP MIT license applies to CAL-MCP software and repository documentation. It does not grant rights to CAL data, CAL website content, source editions, or third-party dictionaries. CAL-MCP does not redistribute a local copy of those materials.