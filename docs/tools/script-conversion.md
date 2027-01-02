# Script conversion

`cal_convert_script` rewrites words or running text from one of the scripts or transliterations CAL covers into another: Syriac into Hebrew, Hebrew into Mandaic, CAL code into Paleo-Hebrew, a Mandaic word into its transliteration, and so on. It runs on your computer from CAL-MCP's own character tables and makes no CAL request. West Syriac pointing was added in 0.5.0 and is available in 0.10.0.

The result is **CAL-MCP's conversion, not CAL's rendering**. Every result says so with `local_conversion: true` and a `notice`. CAL remains the authority for how its texts and lexicon are written; to see CAL's own rendering of a text in another script, use [`cal_text_page`](texts.md) with its `script` argument.

## Examples

| Input | `target` | Result |
| --- | --- | --- |
| `ܡܠܟܐ` | `hebrew` | מלכא |
| `ܡܠܟܐ` | `paleo_hebrew` | 𐤌𐤋𐤊𐤀 |
| `ܡܠܟܐ` | `mandaic` | ࡌࡋࡊࡀ |
| `ܡܠܟܐ` | `unicode_transliteration` | mlkˀ |
| `מַלְכָּא` | `cal_code` | mal:k.A) |
| `שלם` | `syriac` | ܫܠܡ |

The input's script is detected, so `source` is usually left out. Each word may have more than one spelling, and all of them are listed. Hebrew ש without a dot is shin or sin, and Syriac has no sin, so the last example reads ש as shin and reports the sin reading as one Syriac cannot write (see [Reading the result](#reading-the-result)).

[Arguments](#arguments) and [Reading the result](#reading-the-result) cover everyday use. The sections from [Running text](#running-text) on are reference for particular cases.

## Arguments

```text
cal_convert_script(value, target, source=None, transliteration_style=None, strict=False)
```

- `value` — one or more words, or a piece of text with its vowels, accents and punctuation (see [Running text](#running-text)). Give Aramaic words only: Roman words without a named `source` are read as CAL code where they fit, so English words are converted too.
- `target` — the script or transliteration to write.
- `source` — what `value` is written in. Leave it out to detect it. Always name `syriac_cal_code` for [pointed Syriac CAL input](#west-syriac-vowels-and-points). CAL's Mandaic code and Mandaic transliteration (see [Mandaic](#mandaic)) and the ASCII codes of ETCBC and SEDRA (see [ETCBC and SEDRA codes](#etcbc-and-sedra-codes)) are not detected and must be named.
- `transliteration_style` — how the `unicode_transliteration` target writes aleph and ayin (see [Transliteration styles](#transliteration-styles)). Any other target refuses it.
- `strict` — by default everything that can be converted is converted, and the rest is reported. With `strict=True` the call fails at the first sign or word that cannot be converted.

For lexicon input, [`cal_convert_to_code`](../concepts/input-and-transliteration.md) converts letters into CAL code only.

## Scripts and transliterations

| Value | Reads | Writes | Unicode | Notes |
| --- | --- | --- | --- | --- |
| `cal_code` | yes | yes | ASCII | CAL's Roman letters for its texts: `)` aleph, `(` ayin, `x` ḥeth, `T` ṭeth, `c` ṣade, `$` shin, `&` sin, `P` emphatic p |
| `unicode_transliteration` | yes | yes | Latin | the letters in CAL's lexicon browser table: `ˀ ˁ ḥ ṭ ṗ ṣ š ś`; aleph and ayin are read in every form listed in [Input and transliteration](../concepts/input-and-transliteration.md) |
| `hebrew` | yes | yes | Hebrew U+05D0–U+05EA | square script; final letters at the end of a word (see [Final letters](#final-letters-and-other-positional-forms)) |
| `syriac` | yes | yes | Syriac U+0710–U+072C | Estrangela, Serto and East Syriac alike (see [Syriac](#syriac-estrangela-serto-east-syriac-and-christian-palestinian-aramaic)) |
| `paleo_hebrew` | yes | yes | Phoenician U+10900–U+10915 | see [Paleo-Hebrew](#paleo-hebrew) |
| `imperial_aramaic` | yes | yes | Imperial Aramaic U+10840– | |
| `palmyrene` | yes | yes | Palmyrene U+10860– | final nun offered as a second spelling |
| `nabataean` | yes | yes | Nabataean U+10880– | final forms offered as second spellings |
| `hatran` | yes | yes | Hatran U+108E0– | one letter for daleth and resh |
| `samaritan` | yes | yes | Samaritan U+0800– | one letter for shin and sin |
| `mandaic` | yes | yes | Mandaic U+0840– | see [Mandaic](#mandaic) |
| `mandaic_cal_code` | yes | no | ASCII | CAL's code for Mandaic texts; source only |
| `mandaic_transliteration` | yes | no | Latin | CAL's Mandaic transliteration; source only |
| `etcbc_hebrew` | yes | no | ASCII | ETCBC's code for Hebrew script, `MAL:K.@63>`; source only |
| `syriac_cal_code` | yes | no | ASCII | Explicit vocalized Syriac CAL code, e.g. `p.awlAws` |
| `etcbc_syriac` | yes | no | ASCII | ETCBC's code for Syriac script, `MLK">`; source only |
| `sedra_ascii` | yes | no | ASCII | the letters of SEDRA 3, `MLCA`; source only |

The letters of Hebrew, Syriac, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan and Mandaic are read with the same tables as in [`cal_convert_to_code`](../concepts/input-and-transliteration.md). That tool takes letters only; it refuses the vowels, points and punctuation that this one takes.

## Reading the result

Each word is first read into CAL-code letters, and every reading the source allows is kept. Each reading is then written in the target. Nothing is guessed in either direction:

- `cal_code_candidates` lists every CAL-code reading of the word, and `source_ambiguities` says which character allowed more than one. Hebrew ש without a dot, for example, is shin (`$`) or sin (`&`).
- `candidates` lists every way of writing those readings in the target, in order. When the target has two forms of a letter, `target_ambiguities` gives both in `outputs`, with the letter in `cal_code` and its place in the word's CAL code in `cal_code_index`, counted from 0.
- `unconvertible` lists any reading the target cannot write, with the reason. That reading is not dropped silently, and the other readings are still written.
- `omitted` lists the signs of the word that the output does not have, and `error` says why a word was not converted (see [Running text](#running-text)).
- `complete`, beside the list of words, is true if nothing was left out and every word was converted.

```json
{
  "original": "שלם",
  "source": "hebrew",
  "target": "syriac",
  "transliteration_style": null,
  "complete": true,
  "local_conversion": true,
  "notice": "Local conversion by CAL-MCP from its own character tables; this is not CAL's rendering and no CAL request was made. CAL remains the authority for its texts and lexicon.",
  "omitted_signs": [],
  "words": [
    {
      "original": "שלם",
      "candidates": ["ܫܠܡ"],
      "cal_code_candidates": ["$lm", "&lm"],
      "source_ambiguities": [{"index": 0, "input": "ש", "cal_codes": ["$", "&"]}],
      "target_ambiguities": [],
      "unconvertible": [
        {
          "cal_code": "&lm",
          "reason": "CAL `&` (sin) has no letter in Syriac (CAL's lexicon browser table gives sin no Syriac letter)"
        }
      ],
      "omitted": [],
      "error": null
    }
  ]
}
```

A word has at most 32 candidates. A word whose readings would give more is not converted, rather than being cut short.

## Running text

A text from an edition has signs that CAL code cannot write: accents, quotation marks, brackets. The tool converts the words and reports those signs. `כְּעַ֗ן יְדִ֨יעַ֙, "מַלְכָּא"` written to CAL code gives `k.:(an`, `y:diy(a` and `mal:k.A)`, and the result lists each accent, the comma and the quotation marks. `omitted_signs` describes every kind of sign once, with the reason and how often it was left out. The `omitted` of a word gives the places: `index` counts the Unicode characters of the word as typed, and `sign` is the position in `omitted_signs`, from 0. For `כְּעַ֗ן` alone:

```json
"complete": false,
"omitted_signs": [
  {
    "character": "֗",
    "name": "U+0597 HEBREW ACCENT REVIA",
    "reason": "CAL code has no sign for it",
    "count": 1
  }
],
"words": [
  {
    "original": "כְּעַ֗ן",
    "candidates": ["k.:(an"],
    "cal_code_candidates": ["k.:(an"],
    "source_ambiguities": [],
    "target_ambiguities": [],
    "unconvertible": [],
    "omitted": [{"index": 5, "sign": 0}],
    "error": null
  }
]
```

**What has a CAL code is converted**, in both modes:

| Sign | CAL code | Hebrew | Syriac |
| --- | --- | --- | --- |
| Vowels and dagesh | see [Vowels](#vowels) | yes | left out |
| Maqaf | `+` | ־ U+05BE | left out |
| Sof pasuq; Syriac end of paragraph | `%` | ׃ U+05C3 | ܀ U+0700 |
| Syriac full stop | `,` | left out | ܂ U+0702 |
| Syriac colon | `;` | left out | ܃ U+0703 |
| Syame | `:` | left out | U+0308 |

Maqaf ends its word, so `עַל־דְּנָה` is the two words `(al+` and `d.:nAh`, as on CAL's pages. Maqaf is converted only after a pointed word, or after the pointed last part of a compound. In an unpointed word `+` can be ṭeth, as in CAL's lexicon links, so `mlk+` is not converted to Hebrew, and the maqaf of an unpointed word is left out. CAL-MCP reads one syame per word, and writes it on the letter it stands on.

**What has no form in the target is left out and reported.** These are accents, meteg and rafe; quotation marks, brackets, commas and other punctuation; invisible formatting characters; unsupported Syriac and Samaritan vowels and points; and, for a target without vowels, every vowel and dagesh. `cal_code_candidates` still has the signs that only the target lacks, such as the vowels.

**A letter is never left out.** A word is returned with no candidates and with an `error`, and the other words are converted, when:

- it has a letter that its script does not have or that the target cannot write;
- a digit or a sign such as `? / \ * # =` stands between two letters, because it may stand for a letter, as in `ml?k`. So does a single dot in brackets in Roman text (`m[.]lk)`), and a double quotation mark;
- an apostrophe or a Greek breathing stands in CAL code or transliteration, because it may be an aleph or ayin (`mr'`). Write `)` or `(`, or `ʾ` or `ʿ`. With `source='cal_code'` the plain `'` is CAL's abbreviation sign and is left out;
- a parenthesis stands in transliteration, because in CAL code it is an aleph or ayin, as in the mixed text `mlk) šlm`. If you name the source and every parenthesis has its pair, they are read as brackets and left out;
- `<` or `>` stands in CAL code or transliteration, except as a pair around something, as in `<mlk)>`: ETCBC writes ayin and aleph with them;
- it would have more than 32 candidates.

**Two words are not joined.** A dash, stop, maqaf, word divider or quotation mark between two letters ends its word, so `מלכא,ומלכא` is two words. An item without a letter, such as a dash between spaces, stays in the list with its signs in `omitted` and no candidates.

Four things to know, because the text alone does not decide them:

- In CAL code, `.` and `:` are points, not stops. `mlk).wmlk)` is one word with a dagesh, and the full stop of `mlk).` is a dagesh too. Put spaces between words, and take sentence punctuation out of CAL code.
- Brackets and gershayim (`"`, `”`, `״`) do not end a word, because editions write them inside one: `מל[כ]א`, `רמב״ם`.
- A row of dots is a stop, so a word with a gap, such as `מ[...]א`, comes out as two.
- `(mlk)` without a named source is CAL code for ʿmlkʾ, not a word in brackets.

**`strict=True`** fails the call instead, and names a sign or letter that stands in the way. Use it when an incomplete result is worse than none. When `complete` is true, both modes give the same result.

## Vowels

Jewish Aramaic vowels and dagesh convert between CAL code and Hebrew only; any other target leaves them out and reports them. CAL's coding page ([prova.html](https://cal.huc.edu/prova.html)) names eleven Jewish Aramaic vowel codes, and each has exactly one Unicode Hebrew point of the same name. CAL's own pointed text pages (CAL code and Hebrew of the same verses) fix three more: dagesh, šureq and plene holem.

| CAL code | Vowel or sign | Hebrew |
| --- | --- | --- |
| `a` | pataḥ | ַ U+05B7 |
| `A` | qameṣ | ָ U+05B8 |
| `e` | seghol | ֶ U+05B6 |
| `E` | ṣere | ֵ U+05B5 |
| `i` | ḥireq | ִ U+05B4 |
| `u` | qibbuṣ | ֻ U+05BB |
| `o` | holem | ֹ U+05B9 |
| `:` | shewa | ְ U+05B0 |
| `:a` | ḥaṭef pataḥ | ֲ U+05B2 |
| `:e` | ḥaṭef seghol | ֱ U+05B1 |
| `:o`, also read from `:A` | ḥaṭef qameṣ | ֳ U+05B3 |
| `.` | dagesh or mappiq | ּ U+05BC |
| `U` | šureq | וּ waw with U+05BC |
| `O` | plene holem | וֹ waw with U+05B9 |

- In CAL code, a consonant is followed by its dagesh, if it has one, and then by at most one vowel. A word with a second vowel code there, or with a vowel code on no consonant, is not converted. A `:` or `.` that stands anywhere else is left out and reported. `):elAhA)` gives אֱלָהָא, `k.:(aN` gives כְּעַן, and back.
- `U` and `O` are a waw after a consonant without a vowel: `yOmAt` gives יוֹמָת. Only `U` also stands at the start of a word: `Um:dinAN` gives וּמְדִנָן. In Hebrew, a waw with dagesh and no vowel reads as `U`; a waw with dagesh and a vowel is a consonant, `w.` and the vowel (`gaw.ah.`, בְּגַוַּהּ). A waw with holam reads as `O`. So does a holam on the letter before a waw that has no point of its own, which is how ETCBC's texts write it (יֹומָת and יוֹמָת both give `yOmAt`). Hebrew output puts the holam on the waw, as CAL does.
- Hebrew points are read in any order and written in Unicode's canonical order. The final-letter rule looks past them (`l:kA` gives לְךָ), but not past `U` or `O`, which are letters in Hebrew (`mlkU` gives מלכוּ).
- In a pointed word, Hebrew writes shin with its shin dot (שׁ), as CAL's pointed Hebrew does; an unpointed word keeps the bare ש of CAL's unpointed rendering. Hebrew presentation forms, such as the precomposed שׁ (U+FB2A) on CAL's own Hebrew pages, are read as the letter and its points. The wide letters (U+FB21–U+FB28) and the ligature U+FB4F are not converted.
- CAL's coding page also lists `:` and `.` among the Syriac diacritics, as syame and the supralinear point. A word with a bare `:` or `.` is therefore read two ways: with Jewish Aramaic pointing throughout (shewa, dagesh) and with Syriac diacritics throughout (syame, supralinear point). Hebrew writes the first reading, and the second is listed under `unconvertible`. Syriac writes the second. If the word also has a sign that Syriac lacks, such as a vowel, it is written both ways: `b:nay` gives ܒܢܝ and ܒ̈ܢܝ, and the reason given for `:` says which candidate has it. CAL code writes `:` and `.` either way.
- When `source` is left out, CAL code with vowels that is also valid Mandaic code (such as `malka`) fails until `source` is named (see [Mandaic](#mandaic)).

CAL's coding page gives `:o` for ḥaṭef qameṣ, but CAL's Ezra 4:14 writes `q:AbEl` for קֳבֵל. Both are read, and `:o` is written.

Some points are left out and reported because CAL's pages do not settle their code, or because the output would read back as another word. With `strict=True` they are refused:

- A consonantal waw with holam: Hebrew `וֹ` after a vowel (as in מִצְוֹת, written `mic:wt`), at the start of a word, or with a dagesh, and holam haser for vav (U+05BA). CAL's pages show no case of it, and Hebrew waw with holam reads back as `O`. The same holds for CAL code `wo` written to Hebrew.
- A waw with dagesh and no vowel where it is not šureq: Hebrew `וּ` after a vowel (the first one in יִשְׁתַּחֲוּוּ), and CAL code `w.` without a vowel written to Hebrew (`hw.`), because הוּ reads back as `hU`.
- A holem before a waw without a point, where Hebrew would change its meaning: CAL code `ow` or `Ow` written to Hebrew, and Hebrew הוֹו, which can be `hOw` or `hwO`.
- Qameṣ qaṭan (U+05C7), meteg, rafe and accents.
- A second vowel point or dagesh on one letter. The first one is kept.

CAL code with `O` at the start of a word is not converted. Neither is a transliterated word with vowels, such as `ʾalāhā`: no source maps those vowels to CAL's codes. The same holds for a vowel with an aleph or ayin mark (`ả`, `a͑` and the like). `_` needs the explicit Syriac source for the soft point. The signs `~`, `'` and `F` are not converted, and CAL's coding page gives no Syriac vowel codes.

`cal_convert_to_code` takes no points: it refuses pointed Hebrew.

## Letters a script does not have

Some CAL letters have no letter in some scripts. A word with such a letter is not converted; no near letter is put in its place:

| CAL letter | No letter in | Evidence |
| --- | --- | --- |
| `&` sin | Syriac, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Mandaic | CAL's lexicon browser table leaves sin blank in its Syriac column; the other scripts are read by `cal_convert_to_code` with shin only, and CAL-MCP writes only letters that read back as the same CAL letter |
| `P` emphatic p | Hebrew, Paleo-Hebrew, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan, Mandaic | CAL's lexicon browser table leaves `P` blank in its Hebrew column and writes it ܧ in Syriac |
| Mandaic dushenna (`D`) and KAD (`kD`) | every target but Mandaic, CAL code and transliteration | no standard letter outside Mandaic |

Paleo-Hebrew and Samaritan write shin and sin with one letter, so `&` can be written in them and reads back as either.

## Notes on particular scripts

### Final letters and other positional forms

- **Hebrew**: ך ם ן ף ץ are written at the end of a word, and before a space in a compound, because Hebrew spelling requires them there. A word of one letter keeps the ordinary form (`k` is כ), as ETCBC's texts write a proclitic that stands alone. Hebrew input is read whichever form is used.
- **CAL code**: CAL's text pages write a word-final kaph, mem and nun as `K`, `M`, `N` (`lm)N`, `k.:(aN`), and its lexicon keys write common words in lower case (`)ryk`). `K`, `M` and `N` are read at the end of a word or of a compound part, as the same letter as `k`, `m`, `n`; CAL-code output keeps the capital it was given. A capital inside a word, as in some proper-noun keys (`$lMn)`), fails, because how CAL renders it there is not known. Output from any other script writes the lower-case letter. `C` and `P` are not read as final tsade and pe: no CAL page pairs them with a Hebrew final letter, and CAL's coding page gives `P` as emphatic p. `cal_convert_to_code` still refuses `K`, `M` and `N`, so lexicon lookups never lowercase a proper-noun key.
- **Palmyrene**: nun has a final form (U+1086D) beside the ordinary one (U+1086E). Both are given as candidates for a word-final nun, ordinary first; CAL-MCP does not choose between them.
- **Nabataean**: aleph, beth, he, yodh, kaph, lamedh, mem, nun and shin have final forms. Both are given for the last letter of a word, ordinary first; CAL-MCP does not choose between them.
- **Mandaic KAD**: CAL's `kD` can be written as two letters (ࡊࡖ) or as the ligature ࡗ. Both are given, two letters first.
- The other scripts have no positional forms encoded as separate letters. Syriac and Mandaic letters change shape by position, but the font does that, not the text.

### Spaces, compounds and bound forms

Words are separated by white space and converted one by one. CAL code joins the parts of a compound with `@`, which every other script writes as a space (CAL's browser table says to use the space bar for it). `@` must stand between two parts. At the start or end of a word it is left out and reported, a word with two in a row is not converted, and `strict=True` refuses both. CAL's bound-form underscore, as in `w_`, exists only in CAL code and transliteration; a script target leaves it out and reports it.

### Syriac: Estrangela, Serto, East Syriac and Christian Palestinian Aramaic

Estrangela, Serto (West Syriac) and East Syriac are three styles of the same letters, and Unicode gives them the same code points. Which one a reader sees is decided by the font, not by the text. Converting between them means only changing the font. `cal_convert_script` reads Syriac input in any of the three styles and writes the shared Unicode letters. Final semkath ܤ (U+0724) is read as semkath, and semkath is always written ܣ (U+0723).

#### West Syriac vowels and points

Use `cal_convert_script(value="ܐܰܣܺܝܪܶܗ", target="cal_code")` for `)asyireh`. To read that code back, use `cal_convert_script(value=")asyireh", source="syriac_cal_code", target="syriac")`. This explicit source keeps the Jewish Aramaic reading of ordinary `cal_code` unchanged.

| CAL spelling | Unicode output | How to read it |
| --- | --- | --- |
| `a A e i` | U+0730, U+0733, U+0736, U+073A | West Syriac vowels above |
| `yi` after a consonant | U+073A then yodh | The vowel stands on the preceding consonant |
| `w_` after a consonant | U+073D then waw | As in `dye$w_(`. A standalone `w_` could be a bound form and is refused |
| `.` and `_` | U+073F and U+073C | CAL's points on bgdkpt. SEDRA's U+0741 and U+0742 are also accepted. CAL also shows a dot above he in `lklh.` |
| `:` | U+0308 | Syame. In this source `:a`, `:A` and `:e` give syame and a vowel. No verified West Syriac mapping for `:o` |

The paired Philemon fragments establish the vowel spellings. Write points and syame before vowels in `syriac_cal_code`. Put `i` after its yodh. The converter refuses a spelling that would silently move a vowel when read back. Standalone `b_`, `d_`, `k_`, `l_` and `w_` can be bound forms, so those ambiguous codes are refused in both directions. The dot on he is attested as U+073F, not as U+0741. A ḥbasa on a medial yodh that would move to another letter on reading back is refused. Generic U+0307 and U+0323 cannot reliably identify hard and soft points. East Syriac vowel signs have no verified mapping here. Unsupported signs are reported as omissions when the word can still be read. Invalid combinations give word errors. Use `strict=True` to stop at the first loss.

Christian Palestinian Aramaic is written with Syriac letters plus ܧ (U+0727 SYRIAC LETTER REVERSED PE) for emphatic p. CAL's browser table writes CAL `P` as ܧ, so `P` converts to and from Syriac.

### Paleo-Hebrew

Paleo-Hebrew has no Unicode block of its own. The Unicode Standard counts it as one of the forms of writing covered by the Phoenician script, so Paleo-Hebrew text is written with the 22 Phoenician letters U+10900–U+10915, and a Paleo-Hebrew font gives them their Paleo-Hebrew shapes. Input in that block is detected as `paleo_hebrew`. Its shin (U+10914) is read as shin or sin, as Hebrew ש is. The Phoenician word separator (U+1091F) ends a word and is reported as left out.

### Mandaic

CAL writes Mandaic with its own letters, which the other scripts lack:

| Mandaic | CAL's Mandaic code | Mandaic transliteration | Other scripts |
| --- | --- | --- | --- |
| ࡀ halqa | `a` | `a` | aleph (`)`) |
| ࡅ ushenna | `u` | `u` | waw (`w`) |
| ࡉ aksa | `i` | `i` | yodh (`y`) |
| ࡇ it | `H` | `ẖ` | ḥeth (`x`) |
| ࡑ asz | `S` | `ṣ` | ṣade (`c`) |
| ࡖ dushenna | `D` | `ḏ` | none |
| ࡗ KAD | `kD` | `kḏ` | none |

The correspondences in the last column follow the standard Mandaic tables (halqa = aleph, ushenna = waw, aksa = yodh, it = ḥeth, asz = ṣade). They are used when a Mandaic word is written in another script, and in reverse.

- Mandaic script is detected. Written to `cal_code` or `unicode_transliteration`, it keeps CAL's Mandaic letters: ࡀࡅࡉࡇࡑ gives `auiHS`, or `auiẖṣ` in transliteration. The result's `source` is then `mandaic`. To read that output back, pass `source='mandaic_cal_code'` or `source='mandaic_transliteration'`: read as ordinary CAL code, its `a`, `u` and `i` would be vowel codes.
- CAL's Mandaic code cannot be told apart from ordinary CAL code, where `a`, `u` and `i` are vowels. Pass `source='mandaic_cal_code'` to read it. When `source` is left out, CAL code with `D`, `H` or `S` fails with a message suggesting this. So does CAL code with vowels that is also valid Mandaic code, such as `malka`: pass `source='cal_code'` for the vowels, or `source='mandaic_cal_code'` for Mandaic.
- CAL's Mandaic transliteration, as on CAL's Mandaic text pages (`kušṭa`), likewise needs `source='mandaic_transliteration'`. It accepts `ḏ ẖ ṣ` and also CAL's `D H S`, and `ʿ`, `ˁ` or `ʕ` for the letter in (ࡏ, ayin).
- `mandaic_cal_code` and `mandaic_transliteration` are sources only: a Mandaic word written to `cal_code` or `unicode_transliteration` already uses them.

## Transliteration styles

The `unicode_transliteration` target writes aleph and ayin in one of three styles:

| `transliteration_style` | Aleph, ayin | Used by |
| --- | --- | --- |
| `cal_browser` (default) | `ˀ ˁ` | CAL's lexicon browser and lexicon pages |
| `cal_text` | `ʾ ʿ` | CAL's transliterated text pages; Unicode's recommended letters |
| `ipa` | `ʔ ʕ` | the International Phonetic Alphabet |

The other letters are those of CAL's browser table: `ḥ ṭ ṗ ṣ š ś`.

## Text from other sources

The tool reads text copied from these sources. Pass their Unicode text without a `source`, or an ASCII code with its name (see [ETCBC and SEDRA codes](#etcbc-and-sedra-codes)).

| Source | What converts | What is left out or not converted |
| --- | --- | --- |
| ETCBC corpora (BHSA, Peshitta, SyrNT, DSS, Targum, Samaritan Pentateuch), as Text-Fabric and Agora's Context-Fabric plugin serve them | the Unicode text as stored, with vowels, dagesh, maqaf, sof pasuq and syame | accents and meteg; generic single dots and unverified East Syriac signs; DSS words with an editorial sign between letters |
| Sefaria | Hebrew-script text with vowels, dagesh, maqaf and sof pasuq | accents, punctuation and quotation marks; a word that touches an HTML tag (remove the tags first) |
| SEDRA | letters, verified West Syriac vowels and dedicated hard and soft points | unsupported signs and ambiguous standalone bound forms |
| SIMTHO | letters, syame, supported West Syriac signs and final punctuation | generic single dots and other punctuation |

### ETCBC and SEDRA codes

ETCBC's corpora and SEDRA write the same letters with other ASCII characters than CAL, so the same word needs its `source`:

| | מלכא | תפת | aleph | ayin | ḥeth | ṭeth | yodh | ṣade | shin | waw |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cal_code` | `mlk)` | `tpt` | `)` | `(` | `x` | `T` | `y` | `c` | `$` | `w` |
| `etcbc_hebrew`, `etcbc_syriac` | `MLK>` | `TPT` | `>` | `<` | `X` | `V` | `J` | `Y` | `C` | `W` |
| `sedra_ascii` | `MLCA` | `TIT` | `A` | `E` | `K` | `Y` | `;` | `/` | `W` | `O` |

The text is first written in Unicode with ETCBC's own table and then read like Hebrew or Syriac text, so what this page says about those scripts holds for it. `original` and every `index` refer to the ASCII text as typed: for `MAL:K.@63>` the result is `mal:k.A)`, and the accent `63` is reported with `index` 7 and the name `U+05A8 HEBREW ACCENT QADMA`. Messages about a word that cannot be read show it in Unicode.

- **`etcbc_hebrew`** is the code of BHSA (`g_cons`, `g_word`, `lex`, `voc_lex`, `qere`, `trailer`), the Targum corpus (`voc`) and the Samaritan Pentateuch (`g_cons_raw`). Vowels and dagesh convert. `C` is shin, `F` sin, and `#` either of them. `&` is maqaf, `00` sof pasuq, `-` joins the parts of a written word, and `_` is a space. Left out and reported are accents and meteg (two digits), the ketiv sign `*`, a row of dots, which is an ellipsis, and the lexeme markers `/`, `[` and `=`. Those markers end a lexeme, so a word with a letter after one (`MLK/BR/`) is not converted.
- **`etcbc_syriac`** is the code of the Peshitta (`word_etcbc`, `trailer_etcbc`), SyrNT (`word_etcbc`) and the ETCBC Syriac corpus (`g_word`, `g_cons`). `"` is syame, `*` the end of a paragraph (CAL `%`) and `^:` the Syriac colon (CAL `;`). The same West Syriac rules apply after transcription to Unicode.
- **`sedra_ascii`** is SEDRA 3's code for consonants, as in SyrNT's `word_sedra`, `lexeme_sedra` and `root_sedra`. It has no sin. Signs for vowels and points are not read: `'`, `,` and a `*` at the end of a word are left out and reported, and a word with a lower-case letter, or with `_` or `*` between two letters, is not converted.

Take care with these:

- `etcbc_hebrew` and `etcbc_syriac` have the same letters and different points: `"` is gershayim in one and syame in the other, `A` is pataḥ or zqapha. The result does not show that the wrong one was named.
- The Samaritan Pentateuch corpus writes `C` for sin as well as shin. The tool reads `C` as shin, so use the corpus's Unicode text (`g_cons_utf8`) where the difference matters.
- The letters after a verse in BHSA's `trailer` (`00_S`, `00_P`, `00_N`) mark paragraphs. They are read as words of one letter.
- When `source` is left out, Roman text with a word in capitals only fails with a message that names these three values. So does one with ETCBC's maqaf, such as `KL&`; only before the letters is `&` read as CAL's sin (`&AM`). Two kinds of word do not show their code, so always name the `source`. A single `K`, `M`, `N`, `T`, `P` or `U` is read as CAL code, where `T` is ṭeth, but ETCBC's and SEDRA's `T` is taw, and SEDRA's `K` is ḥeth. (`D`, `H` and `S` fail with a message about CAL's Mandaic code.) And ETCBC's small final letters (`k m n p y`, in BHSA's `qere`) make a word look mixed: it fails with another message, or only a part of it is read.
- **The scrolls' source code** (`glypho` in the DSS corpus) has no `source` value. It is lower case like CAL code, and many of its words are read wrongly without a warning: its `bo` is בע, but CAL's `bo` is `b` with holem. Use `glyph`, the same text in Unicode.

`cal_convert_to_code` and the lexicon lookup do not read these codes. Convert the word first. For the lexicon use `target='unicode_transliteration'`, which has no vowels: `MAL:K.@63>` gives `mlkˀ`.

## Errors

The call fails with an `invalid_input` error, and nothing is guessed, when:

- no word of the input can be converted. The message names the first word and the letter or sign;
- `source` is left out and the input mixes two scripts, such as Hebrew and Syriac, or could be another code: CAL's Mandaic code, or ETCBC's and SEDRA's capitals;
- `target` is one of the values that are only read: `mandaic_cal_code`, `mandaic_transliteration`, `etcbc_hebrew`, `etcbc_syriac`, `sedra_ascii`;
- `source` is one of ETCBC's or SEDRA's codes and the text has Hebrew or Syriac characters, or `source` is `sedra_ascii` and the text has ETCBC's `>` or `<`;
- `transliteration_style` is given for a target other than `unicode_transliteration`;
- `strict` is true and any word or sign cannot be converted.

Otherwise a word that cannot be converted has its own `error` in the result (see [Running text](#running-text)). A Roman word beside words in another script is one of these.
