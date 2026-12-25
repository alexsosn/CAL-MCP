# Which CAL keys can we recover?

[Issue #446](https://github.com/alexsosn/CAL-MCP/issues/446) · 2026-12-25 UTC · [Implementation plan](../plans/issue-446-lemma-correspondences.md)

**Finding.** CAL already supplies explicit forward redirects and, separately, dialect-scoped lists of forms. A researcher can use the second to find candidates and the first to verify a particular reading. Neither interface promises every key under which an entry occurs.

## From “this” to text examples

1. English gloss search for `this` with subsidiary glosses returned 78 rows, including `hd) R` but no `hdh R` key. In the [entry](https://cal.huc.edu/cal_entry_web.php?lemma=hd%29+R) and [dialect selector](https://cal.huc.edu/dKWIC.php?lemma=hd%29+R), a check of decoded markup found none of the three alternate R keys below. A spelling in citation prose is insufficient evidence.
2. [Dialect 53 KWIC](https://cal.huc.edu/show1dialectKWIC.php?lemma=hd%29&pos=R&texts=53) for `hd) R` returned the following summaries. The 0.5.1 parser rejected the heading. The installed 0.5.2 candidate accepted CAL’s parsing-code echo and recovered all four summaries.
3. [Neofiti Genesis 5400113151, word 8](https://cal.huc.edu/getlex.php?coord=5400113151&word=8) independently confirms the direction `hdh R` → `hd) R`. The two zero rows remain search candidates only.

| Form returned by CAL | Examples in dialect 53 | Interpretation |
| --- | ---: | --- |
| `hd) R` | 1,124 | Exact requested form |
| `hdh R` | 254 | Another form, also attested by a token redirect |
| `hz) R` | 0 | Listed with explicit zero |
| `(d) R` | 0 | Listed with explicit zero |

The total **1,378** already includes the 254. Do not add a separate search for that form to the total. These are dialect examples, not distinct lines of text 54001. The earlier #445 text probes returned 0 for `hd) R` and 127 for `hdh R` in 54001. A dialect search and a text search have different scopes and grouping behavior.

A second route works without a key. The primary gloss search `camel#` returned six rows, including an ordinary `n)qh N` row and another with `cross_reference_from = nqh N`. [Dialect 71](https://cal.huc.edu/show1dialectKWIC.php?lemma=n%29qh&pos=N&texts=71) for `n)qh N` listed `n)qt) N` (1) and `nqh N` (0). The requested form was **absent from the summaries**, not measured at zero. An English index cross-reference is evidence for discovery, not proof of a token in that dialect.

## What the token interfaces establish

The [JSON guide](https://cal.huc.edu/cal-api-guide.html) documents word and line operations. For each non-omitted parse variant, inspect each lemma morpheme and each entry separately. Preserve the strings exactly, including case, underscores and homograph numbers.

| Coordinate / zero-based word | Morpheme code | lookup_key | Explicit redirect target | HTML comparison |
| --- | --- | --- | --- | --- |
| [5400113151 / 8](https://cal.huc.edu/getlex.php?coord=5400113151&word=8) | P01 | `hdh R` | `hd) R` | Same linked pair |
| [620570101 / 1](https://cal.huc.edu/getlex.php?coord=620570101&word=1) | N02 | `)syr N` | `)syr A` | Same linked pair, different POS |
| [620570101 / 2](https://cal.huc.edu/getlex.php?coord=620570101&word=2) | p | `d_ p` | `dy p` | Two unlinked summaries, no structured pair |
| [620570101 / 9](https://cal.huc.edu/getlex.php?coord=620570101&word=9) | c | `d_ c` | `dy c` | JSON line only |
| [11200204 / 6](https://cal.huc.edu/getlex.php?coord=11200204&word=6) | N01 | `gwgl N` | None | Linked entry, no analyzed redirect |

Every positive JSON row had `redirect_from == lookup_key` and `redirect_to == header.cal_lemma`. The last row had two null redirect fields and the same lookup and header key. It is an observation of direct lookup, not an alias. Both `d_` targets had `senses_status=excluded`. Missing senses do not cancel the relationship. Direct lookup of [hdh R](https://cal.huc.edu/cal_entry_web.php?lemma=hdh+R) and [)syr N](https://cal.huc.edu/cal_entry_web.php?lemma=%29syr+N) returned `not_found` on this date. Thus checking whether a redirect source opens as an independent entry would wrongly discard evidence.

One line request for Peshitta Philemon 1:1 (`620570101`) returned ten words, fifteen morphemes (eleven lemma and four proper-noun analyses), and three explicit redirects. The word and line projections for word 1 agreed. Word 8 included `plx#5 N`. Proper nouns used a different structure and did not establish redirect pairs here. The sample is deliberately selected and cannot estimate corpus-wide coverage.

**Four distinct concepts.** `P01` describes a parse, `hdh R` is its lookup key, `hd) R` is a linked entry and `hdh P` is a KWIC parsing spelling. Do not truncate a POS code, infer a lemma from a surface form, or treat a KWIC echo as a redirect. Do not merge the two `d_` keys.

## Reproduction and limits

- Working candidate `f898b41` for word analysis, search and dialect 71. The two direct source lookups and first dialect 53 attempt used main `327ab02`. The dialect 53 comparison and markup checks used the installed candidate.
- Three GETs to `getlex_api.php` (5400113151/8, 620570101/1, 11200204/6) and one to `getlex_line_api.php` (620570101), each with `hasvariant=0`. Total cost 13 units. The line route was enabled only in the isolated research process. It is not a shipped MCP tool. No key in URLs or logs.
- One guide request, four HTML word analyses, two gloss searches, three dialect result requests including the comparison, two exact source lookups, one dialect selector and one target entry. Sequential requests, no automatic retries, no crawling. No raw pages or response dumps retained.
- Earlier evidence [#179](issue-179-syriac-token-redirects.md), [#176](issue-176-kwic-omitted-form.md) and [#445](https://github.com/alexsosn/CAL-MCP/pull/445). The scope is a bounded set of examples. Absence of an exposed reverse endpoint in this guide says nothing about internal CAL tables.
