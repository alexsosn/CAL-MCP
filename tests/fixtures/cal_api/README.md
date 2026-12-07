# CAL JSON API fixtures

These fixtures are reduced excerpts of CAL's authenticated JSON word-analysis API (`getlex_api.php`, see the [CAL JSON API guide](https://cal.huc.edu/cal-api-guide.html)), not archived responses. Each was captured on **2026-12-07 at about 19:07 UTC**, in the second paced probe recorded in research R-105, after CAL had updated its API that day, then reduced and re-serialized as UTF-8 JSON. Entries carry the new `senses_status` and `senses_excluded_reason` fields. In the morning CAL sent a `<meta http-equiv="Content-Type" …>` line and seven newlines before every body; by the second probe it no longer did. The tests add that earlier prefix themselves where they check that it is still tolerated. No API key was used in a URL, and none is stored.

| Fixture | CAL request (`hasvariant=0`) | Reduction | Purpose |
| --- | --- | --- | --- |
| `getlex_api_simple_noun.json` | `getlex_api.php?coord=11200204&word=6` | none | one lemma, one sense, empty `vocalized_shape`, one dialect tag |
| `getlex_api_redirect_entities.json` | `getlex_api.php?coord=620570101&word=1` | first of three senses, with the first of four sub-senses | redirect `)syr N` → `)syr A` with the target header; `<sup>` dialect exclusions; numeric character references and `<small>` in `gloss_html` |
| `getlex_api_redirect_excluded_proper_noun.json` | `getlex_api.php?coord=620570101&word=2` | none | redirect `d_ p` → `dy p` with the target header, `senses_status: "excluded"` and its reason; a typed proper noun |
| `getlex_api_verb_and_particle.json` | `getlex_api.php?coord=56000112010&word=0` | `)mr V`: the first G and first Gt sense, without sub-senses | `w_ c` with `senses_status: "excluded"` and no senses; verb header with vowel class in `vocalized_shape`; morpheme `binyan_label` holding the decoded parse; sense-level stem tags |
| `getlex_api_comma_headwords_subsense.json` | `getlex_api.php?coord=5101801011&word=0` | none | comma-joined `formal_shape`; one sub-sense |
