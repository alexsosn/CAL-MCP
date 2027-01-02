# Product goals — CAL-MCP

## Users and purpose

Researchers of Aramaic, Syriac and Targum traditions should be able to use the existing Comprehensive Aramaic Lexicon (CAL) through a stable, conservative, read-only MCP interface, retrieve original CAL evidence and understand where results or interpretations remain uncertain.

## Representative research journeys

1. Look up an Aramaic or Syriac lemma from a practical input form, inspect CAL lexical senses and follow a citation to its original source.
2. Search texts or concordances by CAL-supported selectors, inspect KWIC contexts and trace examples to stable CAL text identities.
3. Investigate a Syriac textual or lexical question using the specific CAL search/group tools without silently changing dialect or fabricated grouping.
4. Compare a Hebrew lemma with a Targum reflex or parallel where CAL directly supplies the relevant evidence.
5. Find CAL bibliographic material linked to a lemma, keyword, scholar or recent listing and recover the original CAL record/URL.

## Minimum usable release

An independently installed MCP server launches over stdio and a researcher/client can complete representative real, bounded CAL requests across the published tool surface with typed results, source links, honest unavailable/uncertain states, clear failures and documented rate/resource limits. Offline contract checks and limited live CAL smoke both matter. Published v0.1.0, v0.2.0, the access-policy patch v0.2.1, v0.2.2, which follows CAL's published Automated Access Policy, v0.3.0, which adds CAL JSON API word analysis with the user's own key, v0.4.0, which adds local conversion between CAL's scripts and a script choice for text pages, v0.5.0, which adds direct lexicon entry lookup and West Syriac support, v0.5.1, which fixes line comments and parallel readings, v0.5.2, which fixes concordance keys and separates the API limit, v0.5.3, which fixes lexicon browsing, v0.6.0, which searches all forms of a word and words near one another, v0.6.1, which opens the Qumran lists and the Old Aramaic inscriptions, v0.7.0, which shortens text pages and refuses unknown arguments, v0.7.1, which advises other English words when a gloss search finds little, v0.8.0, which opens texts with letters in their numbers and reports when CAL could not search a named text, and v0.9.0, which adds line analysis, the Greek Bible, the Jewish Literary Aramaic dictionary and bibliography tags, are verified on PyPI/GitHub (see the release record in `wiki/release-checklist.md`). Treat 0.10.0 as verified only once the release record on GitHub links the successful workflow and the matching PyPI distributions. A release-preparation PR writes the user documentation as it will read in the tagged package; otherwise distinguish unreleased source changes from published releases.

## Scope boundary and priority

CAL owns lexicon, text, bibliography and scholarly judgment. This service must not mirror, crawl, scrape in bulk, prefetch entire CAL corpora, persist CAL contents or manufacture linguistic analyses. Use one existing stdio/MCP transport, not separate adapters per CAL page. Keep Agora optional. Priority: upgrade downstream pins (Agora) to the latest published release and verify first-researcher workflows before adding more specialized tools or generalized middleware.

## Autonomous-development decision rules

- Select work by the researcher journeys above, not issue count or the ease of adding tests. Prefer finishing active PRs and releases over opening new tickets.
- Before introducing a new adapter, workflow, registry, protocol, or validation layer, demonstrate that an existing mechanism cannot meet a concrete acceptance need.
- Preserve source fidelity, access controls, security, and applicable upstream rights. Do not invent inferred text or silently weaken correctness gates.
- Batch repetitive data changes and reuse parameterized tests. Keep independent adversarial review proportional to risk, and validate the actual researcher path.
- If two successive cycles do not advance a journey or remove an observed blocker, reconsider the approach. Stop when the scoped deliverable works instead of generating optional infrastructure work.
