# CAL-MCP user documentation

CAL-MCP lets your AI assistant use the [Comprehensive Aramaic Lexicon (CAL)](https://cal.huc.edu/). The assistant asks CAL for what you need and passes on CAL's answer, together with the CAL page it came from and when it was retrieved. CAL-MCP does not copy or store CAL's data, and it does not change CAL's answers.

This documentation describes CAL-MCP **0.10.0**, which has 46 tools. Install it from [PyPI](https://pypi.org/project/cal-mcp/0.10.0/) (see [Installation](installation.md)); the [release notes](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.10.0) and the [changelog](../CHANGELOG.md) list what each version added.

## Start here

- [Installation](installation.md) — install CAL-MCP and add it to your assistant.
- [Getting started](getting-started.md) — the common research steps, one tool call at a time.
- [Configuration](configuration.md) — your CAL API key, request limits, retries and the cache.
- [Limitations](limitations.md) — what CAL-MCP does not do.

## Guides and concepts

- [Lexical research](guides/lexical-research.md) — lemmas, English search, concordance and bibliography.
- [Corpus context](guides/corpus-context.md) — finding texts, reading pages, line comments and word analysis.
- [Reproducible citations](guides/reproducible-citations.md) — recording what CAL returned and when.
- [CAL identifiers](concepts/cal-identifiers.md) — text, category and lemma identifiers, coordinates, and how stable they are.
- [Input and transliteration](concepts/input-and-transliteration.md) — how Aramaic typed in a script or in transliteration becomes CAL code.
- [Provenance and citation](concepts/provenance-and-citation.md) — source URLs, retrieval dates and citing CAL.
- [Errors and upstream drift](concepts/errors-and-upstream-drift.md) — what each kind of error means.
- [Standalone MCP](integrations/standalone-mcp.md) — for developers who connect CAL-MCP to an MCP client.
- [Agora integration](integrations/agora.md) — CAL-MCP in Agora, a marketplace of research plugins for AI assistants. CAL-MCP does not need Agora.

## Tool reference

- [Input conversion and transliteration](concepts/input-and-transliteration.md) — `cal_convert_to_code` and how lexicon input is converted.
- [Script conversion](tools/script-conversion.md) — `cal_convert_script` between scripts and transliterations.
- [Lexicon lookup and citation context](tools/lexicon.md) — `cal_lexicon_lookup` and `cal_lexicon_citation_context`.
- [Lexicon browsing](tools/lexicon-browse.md) — `cal_lexicon_browse`.
- [English search](tools/search.md)
- [Texts](tools/texts.md)
- [Token analysis](tools/token-analysis.md)
- [Concordance and KWIC](tools/concordance.md)
- [Bibliography](tools/bibliography.md)
- [Dictionary spelling collation](tools/dictionary-collation.md)
- [External citations](tools/external-citations.md)
- [Comparing texts](tools/comparison.md)
- [Targum Studies](tools/targum.md)
- [Syriac Studies](tools/syriac.md)

## What CAL-MCP covers

| CAL research area | Status | Tools |
| --- | --- | --- |
| Turn Aramaic typed in a script or in transliteration into CAL code | **Local** | [`cal_convert_to_code`](concepts/input-and-transliteration.md); makes no CAL request |
| Rewrite words or text from one script or transliteration into another: Hebrew, Syriac, Mandaic, Paleo-Hebrew, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan, CAL code, transliteration | **Local** | [`cal_convert_script`](tools/script-conversion.md); Hebrew pointing and supported West Syriac signs convert to and from CAL code; every possible spelling and every sign left out is listed; labelled as CAL-MCP's conversion, not CAL's rendering, and makes no CAL request |
| Look up a word, root, headword or form; browse the lexicon by its first letters; open the passage behind a citation | **Available** | [`cal_lexicon_lookup`, `cal_lexicon_citation_context`](tools/lexicon.md) and [`cal_lexicon_browse`](tools/lexicon-browse.md); browsing returns one CAL page at a time |
| CAL's Dictionary of the Jewish Literary Aramaic Tradition | No key | [`cal_jla`](tools/lexicon.md#jewish-literary-aramaic) |
| English gloss, specialised gloss-field and citation-text search | **Available** | [`cal_gloss_search`, `cal_gloss_field`, `cal_citation_text_search`](tools/search.md) |
| Find texts, including the Onkelos/Jonathan and Mandaic catalogues; search texts by topic; read a page in a chosen script; see a text's source and edition; read line comments and translations | **Available** | [`cal_text_catalogue`, `cal_text_search`, `cal_text_information`, `cal_text_page`, `cal_text_line_comments`](tools/texts.md) |
| CAL's analysis of one word in a text | **Available** | [`cal_token_analysis`](tools/token-analysis.md), with a coordinate and word index from a text page |
| CAL's structured JSON analysis of one word | **Needs your CAL API key** | [`cal_token_analysis_api`](tools/token-analysis.md#structured-analysis-with-your-own-cal-api-key), with the same coordinate and word index; without a key it makes no CAL request and explains how to request one ([Configuration](configuration.md#cal-api-key-optional)) |
| CAL's analysis of every word of one line | **Needs your CAL API key** | [`cal_line_analysis_api`](tools/token-analysis.md#whole-lines); costs one unit per word |
| Text concordance, keyword in context (KWIC) by text or dialect, and the full context of one hit | **Available** | [`cal_text_concordance`, `cal_kwic_texts`, `cal_kwic_dialects`, `cal_kwic_dialect`, `cal_kwic_full_context`](tools/concordance.md); full context is fetched only when asked for |
| Every occurrence of a word and its variant entries, in a dialect, all Syriac, all Jewish Babylonian Aramaic, or chosen texts | **Needs your CAL API key**; 0.6.0 and later | [`cal_kwic_api`](tools/concordance.md#cal_kwic_api), one page of 100 per call, or totals only |
| Places where two or three words stand near one another, each with up to eight alternatives, in a dialect or chosen texts | **Needs your CAL API key**; 0.6.0 and later | [`cal_colloc_api`](tools/concordance.md#cal_colloc_api), one page of 100 per call, or the total only |
| The same passages in two to four texts, aligned morpheme by morpheme | **Needs your CAL API key** | [`cal_compare_api`](tools/comparison.md) |
| The Greek Bible text of a verse or chapter, beside the Peshitta | **Needs your CAL API key** | [`cal_greek_text_api`](tools/syriac.md#cal_greek_text_api) |
| CAL's text and subject tags for the bibliography | No key | [`cal_bibliography_tags`](tools/bibliography.md#find-a-tag) |
| Bibliography by author, text or subject tag, or lemma | **Available** | [`cal_bibliography_authors`, `cal_bibliography_author`, `cal_bibliography_keyword`, `cal_bibliography_lemma`](tools/bibliography.md) |
| CAL's list of recent publications (its “five most recent years”) | **Available** | [`cal_bibliography_recent()`](tools/bibliography.md) returns CAL's list in CAL's order, with no year selector |
| Dictionary spelling collation | **Available** | [`cal_dictionary_collation`](tools/dictionary-collation.md) |
| Citations from sources that are not online CAL texts | **Available** | [`cal_external_citation_dialects`, `cal_external_citation_sources`, `cal_external_citations`](tools/external-citations.md) |
| Targum parallel verse, Targum concordance, and the Targum equivalents of a Hebrew word | **Available** | [`cal_targum_parallel`, `cal_targum_concordance`, `cal_targum_concordance_examples`, `cal_targum_hebrew_lemmas`, `cal_targum_hebrew_reflexes`, `cal_targum_reflex_examples`](tools/targum.md) |
| Read one Targum and analyse its words | **Through the text tools** | Use the [text tools](tools/texts.md), then [token analysis](tools/token-analysis.md); CAL itself opens the Targums in its general text browser. |
| Syriac text categories and groups, words missing from *A Syriac Lexicon*, MT/Peshitta comparison | **Available** | [`cal_syriac_texts`, `cal_syriac_group`, `cal_syriac_missing_words`, `cal_syriac_peshitta_parallel`](tools/syriac.md) |
| Syriac citations from texts that are not online | **Through external citations** | Use the [external-citation tools](tools/external-citations.md) with the Syriac dialect. |
| CAL's static bibliography addenda and archive documents | **Not offered** | They are ordinary web pages; read them on CAL's site. |

Each call is one research step; the next step, such as the next page or the full context of a hit, is a separate call. [Limitations](limitations.md) lists what CAL-MCP deliberately does not do.
