# Comparing texts

`cal_compare_api` compares the same passages in two to four CAL texts, morpheme by morpheme: parallel Targums, the Peshitta and the Old Syriac Gospels, or any other related texts. CAL does the alignment. CAL-MCP returns CAL's JSON unchanged.

The tool needs your own CAL API key; see [Configuration](../configuration.md#cal-api-key-optional). One call costs one unit. To see one biblical verse in the Targums or the Peshitta without a key, use [`cal_targum_parallel`](targum.md#cal_targum_parallel) or [`cal_syriac_peshitta_parallel`](syriac.md). They show the verses but do not align them.

## Call it

```text
cal_compare_api(witness1="540011", witness2="51001", passages="2201-2203")
cal_compare_api(witness1="62040", witness2="600401", witness3="600402", passages="0503-0505")
```

The first compares Targum Neofiti with Targum Onqelos in Genesis 22:1–3. The second compares the Peshitta of Matthew 5:3–5 with the Curetonian and the Sinaitic Old Syriac.

**Witnesses.** A witness is the beginning that a text's line coordinates share: the five-digit file number, often with more digits. Open the text with [`cal_text_page`](texts.md) and take it from a `coordinate`. In the second example `60040` alone finds nothing, because the two Old Syriac manuscripts are stored under `600401` and `600402`. Every other witness is compared with `witness1`.

**Passages.** A passage is the rest of the coordinate. Separate several with commas or spaces.

| Form | Example | Meaning |
| --- | --- | --- |
| One passage | `2201` | the same number in every text |
| A range | `2201-2203` | both ends have the same number of digits |
| One number per text | `2201:0107` | for texts that are numbered differently, in the order of the witnesses |

Some coordinates end with one more character, as in Onqelos. You can leave it out. Otherwise give the number in full: `22` does not select chapter 22.

CAL accepts up to 50 passages per call, counting every passage of a range. Two texts give about 9 KB per verse, so ask for a few verses at a time.

## Read the answer

`status` is `compared`, or `not_compared` if CAL could not compare anything. `comparison` is CAL's answer:

| Field | Content |
| --- | --- |
| `witnesses` | the texts in your order, each with its `prefix` and CAL's `label`. An empty label suggests a wrong number |
| `passages[].lines` | one line per text with `coord`, `words`, `morphemes` and manuscript `variants`, or `missing: true` |
| `passages[].comparisons` | one comparison with the first text for each other `witness` (2, 3 or 4): `pairs`, `gaps` and `variants`, or `not_comparable: true` |
| `totals` | the number of pairs of each kind, for each witness; an empty list if nothing was compared |

Positions count from 0. In `pairs`, `base` is a position in the first text's `morphemes` and `other` one in the compared text's. `gaps` holds the morphemes without a partner; there `base` and `other` are lists, and both can be filled where the texts have different words in the same place. CAL returned these kinds on 2027-01-02:

| `status` of a pair | Meaning |
| --- | --- |
| `same_lemma` | the same lemma. The `code` in the two lines can still differ, so look at both |
| `form` | the same lemma with another analysis `code`, such as another verbal stem or noun state, or another spelling |
| `same_root` | different lemmas that CAL's lexicon links; `root_link` is the kind of link |
| `moved` | the same lemma at another place in the line |

In `totals`, `unmatched_base` and `unmatched_other` count the morphemes in `gaps`.

According to information from the CAL project, three further fields mean the following. `via_xref` marks a pair that CAL made by following a lexicon cross-reference. `prefix_vs_word` marks a word that is attached in one text and stands alone in the other. In a comparison's `variants`, CAL also compares manuscript readings with the other text, and `closer` names the one that agrees with it better: `base`, `variant`, `both` or `neither`.

## What not to conclude

- **`missing` is not evidence.** CAL answers the same way for a line it does not have and for a wrong text number. Check the coordinate with `cal_text_page` first.
- **`not_comparable` is not a difference.** One side has no line or no analysis.
- **The alignment is automatic.** Check pairs, gaps and `closer` against the lines. Two `code` values can also differ because one text was analysed differently, not because it says something else.

`provenance.source_url` is the API request. It opens only with a key, so cite the text pages for readers, with the Comprehensive Aramaic Lexicon and `retrieved_at`.

## Errors

CAL's reason for a request it rejects (HTTP 400) is quoted in the `invalid_input` message and costs nothing. HTTP 403 can mean that one of the texts is not public. CAL-MCP does not repeat a comparison that timed out or failed with HTTP 500, 502 or 504, because it may have used a unit. See [Errors and upstream drift](../concepts/errors-and-upstream-drift.md#cal-api-key-errors).
