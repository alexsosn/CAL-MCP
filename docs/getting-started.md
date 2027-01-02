# Getting started

You don't call these tools yourself: ask your assistant in plain language. The calls below show what it does, so you can follow and check its steps. This guide describes CAL-MCP 0.10.0; to set it up, see [Installation](installation.md).

Each tool call is one research step. Start with the narrowest step that answers the question, and pass an identifier CAL returned to a second tool only when you need the next layer of context. [CAL identifiers](concepts/cal-identifiers.md) explains the identifiers.

## Look up an Aramaic form

Use `cal_lexicon_lookup` when you already have an Aramaic form/root/headword or a canonical CAL lemma key.

```text
cal_lexicon_lookup(query="br")
```

If CAL returns several lemma choices, choose one returned `lemma_key` explicitly rather than guessing a preferred analysis. For example, call `cal_lexicon_lookup(lemma_key="br N")`. When `matches_complete` is false, more matches may exist.

See [Lexicon](tools/lexicon.md) and [Input and transliteration](concepts/input-and-transliteration.md).

## Write a word in another script

Use `cal_convert_script` to rewrite a word or a passage from one script or transliteration into another. It runs locally and makes no CAL request:

```text
cal_convert_script(value="ܡܠܟܐ", target="hebrew")
```

This gives מלכא. The result is CAL-MCP's conversion, not CAL's rendering, and it lists every possible spelling and every sign it left out. To read a CAL text in another script as CAL renders it, pass `script` to `cal_text_page` instead.

See [Script conversion](tools/script-conversion.md).

## Start from an English concept

Use `cal_gloss_search` to discover CAL lemmas by an English gloss. If the question concerns English words inside CAL's lexical citations rather than lexical glosses, use `cal_citation_text_search` instead.

```text
cal_gloss_search(query="camel#")
```

The final `#` asks CAL for the whole word only.

Returned lemma keys are reusable in `cal_lexicon_lookup`, concordance tools, or bibliography lookup. CAL-MCP does not fetch all matching entries automatically.

See [English search](tools/search.md) and [Lexical research](guides/lexical-research.md).

## Read a CAL text and inspect one token

Find the text first, then read one page of it. For example, the Tel Dan inscription is CAL file `13250`:

```text
cal_text_search(query="Tel Dan")
cal_text_page(file_id="13250")
```

Add `script="hebrew"` or `script="syriac"` to read a page in that script, where CAL offers it.

A text page gives each line's coordinate and the position of each word in it. To see CAL's analysis of one word, pass the coordinate and the word's index, counted from 0. For example, for the first word of the line with coordinate `7102601002203`:

```text
cal_token_analysis(coordinate="7102601002203", word_index=0)
```

With your own CAL API key, `cal_token_analysis_api` takes a coordinate and word index in the same way and returns CAL's structured analysis from its JSON API, with every sense and dialect. Without a key it makes no CAL request and explains how to ask the CAL project for one; see [Configuration](configuration.md#cal-api-key-optional). The example in CAL's API guide is:

```text
cal_token_analysis_api(coordinate="11200204", word_index=6)
```

CAL-MCP never analyses every token on a page automatically.

See [Texts](tools/texts.md), [Token analysis](tools/token-analysis.md), and [Corpus context](guides/corpus-context.md).

## Find where a word occurs

Use the smallest scope you know. KWIC stands for keyword in context: each hit shows the word with the words around it.

- `cal_text_concordance` — frequency index for one explicit CAL text;
- `cal_kwic_texts` — one lemma across an explicit set of text IDs;
- `cal_kwic_dialects` — discover current dialect-level counts for one lemma;
- `cal_kwic_dialect` — retrieve one selected dialect's KWIC hits;
- `cal_kwic_api` — with your own CAL API key, count or list a lemma together with the entries that cross-refer to it, in texts, one dialect or all Syriac;
- `cal_colloc_api` — with the same key, find the places where two or three lemmas stand near one another.

Take lemma, text and dialect identifiers from earlier results where possible. For the full context of one hit, pass that hit's selectors to `cal_kwic_full_context`; a hit with text coordinates can also be read with `cal_text_page`. Neither happens automatically.

See [Concordance and KWIC](tools/concordance.md).

## Try the newer tools

| Ask your assistant | What to expect |
| --- | --- |
| “Look up `mlk` in the Dictionary of the Jewish Literary Aramaic Tradition.” | [`cal_jla`](tools/lexicon.md#jewish-literary-aramaic) lists matching headwords. Choose an entry to read its examples. |
| “Find the bibliography tag for 6Q8.” | [`cal_bibliography_tags`](tools/bibliography.md#find-a-tag) lets you follow the Qumran category to the tag. Use that tag to find publications. |
| “Show Psalm 23 in Greek alongside the Peshitta.” | [`cal_greek_text_api`](tools/syriac.md#cal_greek_text_api) needs a key with `kwic` access. It returns the texts without grammatical analysis. |
| “Analyse each word of this line.” | [`cal_line_analysis_api`](tools/token-analysis.md#whole-lines) uses the line coordinate from the text page. CAL charges one unit per word and requires `getlex_line` access. |
| “Compare Neofiti and Onqelos in Genesis 22:1–3.” | [`cal_compare_api`](tools/comparison.md) needs a key with access to comparisons. It shows which words CAL matches and which have no partner. |

The first two examples work without a key. For the others, see [API key setup](configuration.md#cal-api-key-optional).

## Find bibliography

Choose the workflow that matches the identifier you have:

- discover/select an author with `cal_bibliography_authors` then `cal_bibliography_author`;
- search one exact CAL text/subject tag with `cal_bibliography_keyword`;
- search one exact CAL lemma key with `cal_bibliography_lemma`.

For CAL's ordered, bounded list of recent publications, use:

```text
cal_bibliography_recent()
```

It has no arguments or year selector and preserves CAL's citations and source provenance in its reported order.

See [Bibliography](tools/bibliography.md).

## Work with cited sources that are not online CAL texts

Go one step at a time: choose a dialect, then a source, then read its citations. For example, dialect `6` is Syriac, and `1CorH` is one of its sources:

```text
cal_external_citation_dialects()
cal_external_citation_sources(dialect_id="6")
cal_external_citations(source_abbrev="1CorH")
```

Each stage is explicit. A returned external-source abbreviation is not an online CAL `file_id`, and CAL-MCP does not reconstruct the missing source text.

See [External citations](tools/external-citations.md).

## Compare Targums or study Hebrew reflexes

For one biblical verse across current CAL Targum readings, use `cal_targum_parallel`. For a Targum-specific lemma count, use `cal_targum_concordance`.

To trace a Hebrew word of the Masoretic Text (MT) to its Targum equivalents, find the Hebrew word first, then ask for its equivalents. For example, under Onqelos:

```text
cal_targum_hebrew_lemmas(initial="mem", targum="onqelos")
cal_targum_hebrew_reflexes(targum="onqelos", mt_lemma_id="1751")
```

Use a returned opaque `mt_lemma_id`; do not infer its meaning. For explicit examples, call `cal_targum_concordance_examples(lemma_key, text_ids)` with the text selectors from a returned concordance source group, or `cal_targum_reflex_examples(targum, mt_lemma_id, lemma_key)` with the selected Hebrew/reflex identifiers. Neither follow-up prefetches examples. To read one Targum chapter, use the ordinary text tools.

See [Targum Studies](tools/targum.md).

## Work with Syriac Studies

CAL-MCP exposes:

- `cal_syriac_texts` for one current Syriac text category;
- `cal_syriac_group` to follow one explicitly returned grouped-text `group_id`;
- `cal_syriac_missing_words` for CAL's curated comparison against *A Syriac Lexicon*;
- `cal_syriac_peshitta_parallel` for one MT/Peshitta verse.

Syriac citations from sources not available as full CAL texts use the same [external-citation workflow](tools/external-citations.md) rather than a duplicate Syriac-only tool.

See [Syriac Studies](tools/syriac.md).

## Collate one dictionary page

Use `cal_dictionary_collation` when you start from a page of one of the printed dictionaries CAL supports. For example, page 705 of Jastrow:

```text
cal_dictionary_collation(source="jastrow", page="705")
```

The result preserves the difference between CAL's rendered dictionary spelling and its linked canonical lemma key. Following those lemma keys is a separate explicit lexicon operation.

See [Dictionary spelling collation](tools/dictionary-collation.md).

## Read results reproducibly

Every answer from CAL comes with the CAL page it came from (`source_url`) and when it was retrieved (`retrieved_at`). CAL is a live scholarly database, so keep those fields with results you quote or analyze.

See [Provenance and citation](concepts/provenance-and-citation.md), [Reproducible citations](guides/reproducible-citations.md), and [Errors and upstream drift](concepts/errors-and-upstream-drift.md).