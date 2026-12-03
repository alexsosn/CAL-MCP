# Issue #381 — exact-form counts versus KWIC totals

2026-12-03. Evidence recorded in [issue #381](https://github.com/alexsosn/CAL-MCP/issues/381); the upstream requests below were made during that investigation, not repeated in this implementation.

- [JBABowl index](https://cal.huc.edu/newconcord.php?text=70700&cset=R): 131 for `lyly#2 N`.
- [CAL's linked KWIC](https://cal.huc.edu/showKWIC.php?lemma=lyly%232+N&charset=R&texts=70700): one example for `br@lyly) N`, zero for `lly N`, no summary for the requested form.
- [Dialect 71](https://cal.huc.edu/show1dialectKWIC.php?lemma=lyly%232&pos=N&texts=71): zero for the other listed forms, no requested-form summary.
- [Bava Batra token](https://cal.huc.edu/bablex.php?coord=7102201073127&word=5): CAL identifies the token as `lyly#2 N`.

These observations concern different scopes and surfaces. They do not establish an exact count in another scope or prove CAL's KWIC index is complete.

## Plan

The existing `KwicResult.requested_form_listed` property distinguishes false (other forms only), true (exact key listed), and null (no summaries). The current text-scoped MCP route has no per-form output; it is not the same route as the linked GET page. Do not change the schema, reinterpret keys, change counts, or silently issue additional requests.

1. Add offline public `tools/list` description tests for dialect and text KWIC.
2. Clarify both descriptions and the research guide, including explicit-zero versus omitted and unavailable cases. Retain the existing parser regressions for all three states.
3. Review for false zero inference, misattribution of related forms, and conflating text and dialect scope. Check CI at the exact head; no live request needed for description-only changes.
