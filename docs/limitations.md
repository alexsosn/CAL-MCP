# Limitations

**Version guide:** The historical `cal-mcp==0.1.0` distribution has 36 tools; published **v0.2.0** has 37 and passed full live smoke, and **v0.2.1** added the fixed six-request `getlex.php` ceiling. Published **v0.2.2** keeps them and follows CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html); earlier releases do not fully follow it. Published **v0.3.0** adds `cal_token_analysis_api` (38 tools), which needs your own CAL API key. See [Installation](installation.md).

CAL-MCP is a thin live adapter, not a local replacement for the Comprehensive Aramaic Lexicon. These boundaries apply to published v0.1.0, v0.2.0, v0.2.1, v0.2.2 and v0.3.0 code, except where a version-specific change is explicitly identified.

## CAL is a live upstream dependency

CAL-backed tools require CAL to be reachable over the network. CAL-MCP does not bundle an offline lexicon/corpus/bibliography copy and does not promise that a result retrieved on one date will remain unchanged after CAL is corrected or extended.

Keep the returned source URL and retrieval timestamp with research results. See [Provenance and citation](concepts/provenance-and-citation.md).

## CAL web interfaces are not a versioned machine API

The current adapter is built against public CAL web forms/result pages for which no published versioned JSON/REST compatibility contract has been found.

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

Most public operations map to exactly one explicit CAL request. The documented bounded exception is `cal_lexicon_lookup`: a successful exact lookup normally uses two CAL requests (browser discovery followed by the selected entry fetch). Multi-stage workflows otherwise expose each stage as a separate caller-controlled tool.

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

## Recent bibliography (0.2.0 and later)

The immutable v0.1.0 release implements targeted author/text-subject/lemma bibliography queries, but not the recent-years snapshot. v0.2.0 adds [`cal_bibliography_recent()`](tools/bibliography.md) for one CAL-owned ordered snapshot, with no selectable years and no computed recency boundary. CAL showed 2021–2025 in 2026. Unknown pagination or missing entries fail closed as parser drift; there is no local archive traversal.

## Token analysis needs CAL's permission and is paced

On 2026-12-03 the CAL maintainer confirmed access for CAL-MCP within agreed limits, including six `getlex.php` requests per minute. CAL's published Automated Access Policy also asks for at least 10 seconds between word analyses. CAL-MCP sends them one at a time, each more than 10 seconds after the previous one returned, so analysing a passage token by token takes more than 10 seconds plus the request time per token. KWIC and concordance calls share this spacing until CAL says which pages need what, so following a KWIC search with its full context or a word analysis waits more than 10 seconds after the first returned. More than six such requests at once fail locally. Releases before v0.2.2 do not enforce the 10-second spacing for word analyses, KWIC or concordance pages; v0.2.2 and later do. A refusal still returns a typed error and the CAL page's link, pauses new CAL requests for at least 60 seconds, and is never retried; no bypass is attempted. See [Token analysis](tools/token-analysis.md#cal-access-policy-for-word-analysis).

## CAL's JSON API needs your own key

`cal_token_analysis_api`, added in v0.3.0, reads CAL's [JSON API](https://cal.huc.edu/cal-api-guide.html) only with a personal key that the user asks CAL for and sets as `CAL_API_KEY`; CAL-MCP does not come with one. Its limits:

- **One word per call.** It reads one token with `getlex_api.php`. CAL's line endpoint (`getlex_line_api.php`) is not used, so analysing a line still takes one call per word.
- **Same pacing as word-analysis pages.** Until CAL says which limit applies to the API, its requests share the 10-second word-analysis queue.
- **Daily quota.** CAL counts each request against the key's daily allowance, which resets at 00:00 UTC; `quota` shows what is left. Cached results use none. When the allowance runs out, CAL answers 429; CAL-MCP pauses new requests for at least 60 seconds, does not retry and reports the error as not retryable. A transient server error is retried once, which may use a second unit.
- **`hasvariant=0`.** Requests send `hasvariant=0`, as the word links on CAL's text pages do, so `has_variant_note` is `false`. CAL's guide says a client passes `hasvariant=1` for a word with an adjacent manuscript variant; CAL-MCP does not.
- **Prose comments unobserved.** CAL's guide documents a `prose_comment` answer for words it explains in prose. CAL-MCP passes it on like any other answer but has not yet seen one from CAL.
- **Passed on as CAL sends it.** CAL's API is still changing; for example, its guide added `pos_description` on 2026-12-07, which CAL had not started sending on 2026-12-08. The tool passes on whatever CAL sends, including fields its documentation does not describe yet, so the assistant may see fields that [Token analysis](tools/token-analysis.md#result) does not explain; CAL's [API guide](https://cal.huc.edu/cal-api-guide.html) is the reference.
- **No automatic fallback.** A rejected key, a used-up quota or a refusal is an error; CAL-MCP does not quietly switch to the HTML page. After a 403 or 429, CAL asks clients to stop: ask the user before trying anything else.

See [Token analysis](tools/token-analysis.md#structured-analysis-with-your-own-cal-api-key).

## Static/legacy CAL documents are not wrapped automatically

A public CAL link does not automatically justify an MCP tool. Static bibliography addenda, front matter, help pages, and historical documents remain ordinary references unless a focused issue demonstrates a research operation that benefits from a bounded typed adapter.

This avoids tool proliferation and accidental content redistribution.

## Published and development installation status

The standalone [v0.1.0 release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.1.0), [v0.2.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.0), [v0.2.1](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1), [v0.2.2](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2) and [v0.3.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.3.0) releases are published. Install `cal-mcp==0.3.0`. v0.2.2 follows CAL's published access policy but lacks `cal_token_analysis_api`; earlier releases do not fully follow that policy, and v0.1.0 and v0.2.0 also lack the agreed `getlex.php` ceiling. Future releases require their own strict bounded validation and publishing gates.

See [Installation](installation.md).

## Agora is not part of the runtime

CAL-MCP runs independently over local stdio. Agora registration **merged** in November 2026 through [Agora PR #268](https://github.com/alexsosn/Agora/pull/268), completing issue #16. Its registry entry is part of an Agora **candidate v1.1** marketplace release, **not yet published**; it is not required to run CAL-MCP. The generated Codex launch has bounded real CAL verification, whereas the generated Claude manifest has deterministic checks only and remains community-status. Registration does not turn CAL-MCP into a hosted service or upgrade the published `cal-mcp==0.1.0` package.

See [Standalone MCP](integrations/standalone-mcp.md).

## Rights boundary

The CAL-MCP MIT license applies to CAL-MCP software and repository documentation. It does not grant rights to CAL data, CAL website content, source editions, or third-party dictionaries. CAL-MCP does not redistribute a local copy of those materials.