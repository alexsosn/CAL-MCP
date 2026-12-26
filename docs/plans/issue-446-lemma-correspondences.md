# Finding examples across lemma keys

> **Status, 2026-12-26.** Written before CAL opened `kwic_api.php`. Since 0.6.0 `cal_kwic_api` does what step 3 asked for: CAL searches a lemma together with the entries that cross-refer to it and lists them in `searched`, with a count for each in `counts`. It needs the user's key; the steps under "Try it with existing tools" work without one. Steps 1 and 2 (`lemma_relations`) were not built, because no research task has needed them since. The line API in step 4 was not built either. Open a new issue if one of them is needed.

[Issue #446](https://github.com/alexsosn/CAL-MCP/issues/446) · [Live evidence and counterexamples](../research/issue-446-lemma-correspondences.md) · 2026-12-25

**Outcome.** Starting with an English meaning, a researcher can identify alternate filing keys, inspect why CAL relates them, then search a chosen text under each selected key. Show exactly what was searched and what remains unknown. The proposed fields below are provisional.

## Try it with existing tools

Use the 0.5.2 KWIC fixes in [#445](https://github.com/alexsosn/CAL-MCP/pull/445) first. The researcher chooses each step explicitly.

1. `cal_gloss_search(query="this", all_glosses=true)` → select `hd) R` after inspecting senses.
2. `cal_kwic_dialects(lemma_key="hd) R")` → select dialect 53 for the example. Do not equate this scope with Neofiti Genesis.
3. `cal_kwic_dialect(lemma_key="hd) R", dialect_id="53")` → inspect `forms`. This can be a large response. Reuse an existing result when available.
4. `cal_token_analysis(coordinate="5400113151", word_index=8)` → compare the analyzed key and linked entry. The optional keyed `cal_token_analysis_api` exposes the explicit JSON redirect.
5. Call `cal_kwic_texts` separately with `text_ids=["54001"]` for `hd) R` and `hdh R`. Report the two counts independently. To list distinct lines, group by returned file, subtext and target coordinate, retaining every original hit and its query key. Never deduplicate by rendered text.

## Implementation order

### 1. Normalize evidence without changing requests

Keep the 0.5.2 heading checks for `R` → `P`, `X` → `a` and `b` → `n` separate from lexical relations. Submit CAL’s lexical key unchanged. An accepted suffix echo alone must never generate a relation.

Build a small, pure extractor alongside the existing adapters. Keep observations separate from relationships. A direct lookup, empty result or missing field cannot create a redirect. Start with synthetic failing tests for the five rows in the research note.

| Existing source | Output | Boundary |
| --- | --- | --- |
| JSON word analysis | Directed token redirect from each explicit entry pair | Keep variant, morpheme and entry indexes. If present, check lookup and header identities against the pair. |
| HTML token analysis | Directed token redirect from `analyzed_lemma_key` to that candidate’s linked key | Do not parse prose or linkless summaries heuristically. |
| English index | Gloss cross-reference from `cross_reference_from` to the row key | Validate both keys. A display alias is not a filing key. |
| Dialect KWIC | Requested key, listed form, dialect and count | Preserve zero, omitted requested form, and unknown separately. Never create an alias from membership. |
| Text concordance and text KWIC | Scoped frequencies and examples | No lexical equivalence implied. Preserve link-only selectors. |

Keep JSON raw analysis available unchanged. Omitted variants, per-word errors, prose, proper-noun xrefs, missing targets and contradictory pairs yield no verified edge. Surface a bounded reason or incomplete status rather than silently dropping the ambiguity. Never infer transitive links, expand by spelling similarity or collapse POS and homograph distinctions.

### 2. Expose relations alongside the current fields

Propose an optional `lemma_relations` array on the evidence-producing results. Preserve original fields including `kwic_variant_hints`. As in 0.5.2, a dialect result omits a hint whose key its `forms` already list, because `total` includes those hits. Apply the same rule to any suggested next key. A token observation could be represented as follows, with retrieval time and source URL inherited from the enclosing result.

```json
{
  "kind": "token_redirect",
  "from_key": "hdh R",
  "to_key": "hd) R",
  "source": "word_api",
  "coordinate": "5400113151",
  "word_index": 8,
  "variant_number": 1,
  "morpheme_index": 0,
  "entry_index": 0
}
```

Define separate shapes for gloss references and dialect membership. For the latter use `query_key`, `form_key`, `dialect_id` and `total`, never a directed redirect. Keep source-specific provenance when combining results. Never expose a key header, raw page or a quota from a cached call.

Group explicit redirects by target **within the selected evidence** to show known sources. Retain all supporting references and conflicting observations. Keep the two directions distinguishable. Use `complete: false` for reverse coverage, even when every supplied row parsed successfully. Distinguish extraction success from lexical exhaustiveness.

### 3. Deliver the reverse workflow without building a corpus

Start with existing tools, descriptions and a worked example. Project already returned evidence into suggested next keys. No persistent learning, cross-user cache, background lookups, enumeration of dialects or automatic variant expansion. An isolated lookup cannot know results from another call. For cross-call comparison the host supplies the selected results in context. Label the small reviewed hints separately from current live data.

Defer a standalone `cal_lemma_correspondences(lemma_key)` until CAL supplies a reverse source with defined scope. Ask CAL whether a bounded key-only endpoint can return lexical target, analyzed key, filing key, dialect restrictions, relation type and a coverage indicator. Obtain explicit terms before considering redistribution of an export. Neither a server-side database nor a new tool is required for the initial workflow.

### 4. Optional, separately gated line API

One explicit line request can expose several redirects, at a cost of one unit per word. A single word remains preferable for a known token. Do not silently substitute line analysis for word analysis. Before adding a line tool, confirm scope and permission with CAL, account for unknown cost before dispatch, and design handling of oversized responses, partial word errors and variant notes. Never split a failed line into automatic word calls.

If approved, add only the exact authenticated line route, preserve the shared API budget and refusal cooldown, validate echoed coordinates, count and word indexes, then reuse the word extractor. Test secret redaction, 401/403/429, 404, malformed JSON, body bounds and per-word errors. Update the release manifest and smoke matrix if the public tool count changes. This optional work does not block the first three steps.

## Release criteria

- Offline fixtures cover POS changes, two POS values for one spelling, homographs, multiple entries, excluded senses, null redirects, conflicts, mixed variants and unlinked HTML. Verify unchanged existing fields and no additional requests through a fake transport.
- Verify a clean installed server over stdio with and without a key. Confirm the HTML-only journey, attribution, bounded output and explicit limits. Recheck one positive redirect and one negative control on CAL. Count actual starts and quota separately. Do not turn changing live counts into permanent test constants.
- For dialect 53, preserve the four observed rows including both zeroes. The aggregate already includes the alternate count. For dialect 71, absence of the requested summary remains unknown. Show text examples separately from index frequencies.
- Review independently for false equivalence, silent omissions, source leakage and increased traffic. Update tool guides, limitations, decisions, changelog, version contracts and the installed-wheel release gate. Require green CI and the tagged live workflow before publication.
