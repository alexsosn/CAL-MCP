# Lexical research workflow

CAL-MCP keeps lexical discovery, entry retrieval, attestations, and bibliography as separate explicit operations. This avoids turning one question into hidden corpus traversal and preserves CAL's own ambiguity/order.

## Start from an Aramaic form

Use `cal_lexicon_lookup` directly:

```text
cal_lexicon_lookup(query="br")
```

If CAL returns multiple candidates, retain their order and select a returned canonical `lemma_key` explicitly before a precise follow-up. Do not construct a preferred lemma from an English gloss or local linguistic guess.

See [Lexicon](../tools/lexicon.md) and [Input and transliteration](../concepts/input-and-transliteration.md).

## Start from English

Use `cal_gloss_search` when English describes the lexical meaning you are looking for:

```text
cal_gloss_search(query="camel#")
```

To find the lemma for an English word, prefer `cal_gloss_search(query="word#", all_glosses=true)`. CAL's default primary-gloss index can miss core lemmas (for `word#` it omits `mlh N`), and results are in CAL's Aramaic alphabetical order of lemma keys rather than ranked. See [Choosing a mode](../tools/search.md#choosing-a-mode-for-english-to-lemma-lookup).

Use `cal_citation_text_search` instead when you need English words occurring in the translations/text of CAL lexical citations.

A search result is discovery metadata, not an automatically expanded lexicon entry. Pass a selected returned `lemma_key` to `cal_lexicon_lookup` in a second explicit call when full lexical detail is needed.

See [English search](../tools/search.md).

## Move from a lemma to attestations

Choose the smallest concordance scope that matches the research question:

- one known text → `cal_text_concordance`;
- one lemma over explicit text IDs → `cal_kwic_texts`;
- discover CAL's dialect choices → `cal_kwic_dialects`;
- inspect one chosen dialect → `cal_kwic_dialect`.

For one-dialect KWIC with per-form summaries, `total` sums all forms CAL listed; without summaries it is CAL's reported aggregate. Read the matching `forms` entry only if `requested_form_listed` is `true`: that entry may explicitly report zero. `false` means CAL listed other forms but supplied no count for the exact submitted key, even if the aggregate is zero. `null` means no per-form summaries (including text-scoped KWIC), so the exact-form count is unavailable. Do not equate any of these results with a complete census of the corpus.

For example, the 2026-12-03 [Lilith investigation](../research/issue-381-kwic-exact-form-guidance.md) found an index frequency of 131 for `lyly#2 N` in JBABowl, while CAL's linked KWIC omitted that key. Cite the response's source and retrieval date and distinguish CAL's index from its KWIC report. If needed, use one explicit `cal_text_concordance` for the text in question or inspect a selected hit with `cal_kwic_full_context`; use `cal_token_analysis` on a known page coordinate and token index where supported. Detailed source reading remains an explicit follow-up, such as `cal_text_page`. CAL-MCP does not follow every KWIC/citation link automatically.

See [Concordance and KWIC](../tools/concordance.md) and [Corpus context](corpus-context.md).

## Move from a lemma to bibliography

For a canonical lemma key returned by CAL-MCP, use `cal_bibliography_lemma`. The bibliography fixture contract includes keys such as `cly V`:

```text
cal_bibliography_lemma(lemma_key="cly V")
```

For bibliography organized by author, first discover the exact author choice with `cal_bibliography_authors`, then call `cal_bibliography_author`. Use `cal_bibliography_keyword` for one exact CAL text/subject tag.

For CAL's list of recent publications, call `cal_bibliography_recent()`. It returns CAL's list once, when asked; CAL-MCP never checks it for updates in the background.

See [Bibliography](../tools/bibliography.md).

## Dictionary spelling collation

When your starting evidence is a page in one of CAL's supported dictionaries, use `cal_dictionary_collation`:

```text
cal_dictionary_collation(source="jastrow", page="705")
```

Each returned row keeps both CAL's displayed dictionary spelling and the linked canonical `target_lemma_key`. If those differ, preserve the distinction; following the target into `cal_lexicon_lookup` is another explicit action.

See [Dictionary spelling collation](../tools/dictionary-collation.md).

## External citations

Some lexical citations belong to sources cited by CAL but not available as complete online CAL texts. Discover them through the explicit dialect → source → citations sequence, then optionally follow a returned lemma into the lexicon.

Do not pass an external source abbreviation to `cal_text_page` as though it were an online CAL `file_id`.

See [External citations](../tools/external-citations.md).

## Targum/Syriac lexical workflows

Targum-specific lemma counts use `cal_targum_concordance`. MT-Hebrew reflex research uses the two-step `cal_targum_hebrew_lemmas` → `cal_targum_hebrew_reflexes` workflow so the caller explicitly selects CAL's opaque Hebrew lemma ID.

CAL's curated Syriac comparison against *A Syriac Lexicon* is exposed by `cal_syriac_missing_words`; it is CAL's research surface, not an adapter-inferred dictionary comparison.

See [Targum Studies](../tools/targum.md) and [Syriac Studies](../tools/syriac.md).

## Preserve provenance

For every step that contributes evidence, retain its `source_url`, `retrieved_at`, and relevant CAL identifiers. A later step may be retrieved at a different time, so do not replace the provenance of earlier results with the final call's timestamp.

See [Provenance and citation](../concepts/provenance-and-citation.md).