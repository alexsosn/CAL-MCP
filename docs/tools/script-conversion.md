# Script conversion

`cal_convert_script` rewrites a word from one of the scripts or transliterations CAL covers into another: Hebrew into Syriac, Syriac into Mandaic, CAL code into Paleo-Hebrew, a Mandaic word into its transliteration, and so on. It runs locally from CAL-MCP's own character tables and makes no CAL request.

The result is **CAL-MCP's conversion, not CAL's rendering**. Every result says so with `local_conversion: true` and a `notice`. CAL remains the authority for how its texts and lexicon are written; to see CAL's own rendering of a text in another script, use [`cal_text_page`](texts.md) with its `script` argument.

This tool is on main and not yet in a release (it is not in 0.3.0).

## Tool

```text
cal_convert_script(value, target, source=None, transliteration_style=None)
```

- `value` — one or more words, separated by spaces.
- `target` — the script or transliteration to write.
- `source` — what `value` is written in. Leave it out to detect it, except for CAL's Mandaic code and Mandaic transliteration, which must be named (see [Mandaic](#mandaic)).
- `transliteration_style` — how the `unicode_transliteration` target writes aleph and ayin (see [Transliteration styles](#transliteration-styles)). Any other target refuses it.

`cal_convert_to_code` is unchanged: it still converts input into CAL code only, with the same arguments and results.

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

Hebrew, Syriac, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan and Mandaic are read with the same tables as [`cal_convert_to_code`](../concepts/input-and-transliteration.md), so the two tools accept the same input in those scripts.

## How a word is converted

Each word is first read into CAL-code letters, and every reading the source allows is kept. Each reading is then written in the target. Nothing is guessed in either direction:

- `cal_code_candidates` lists every CAL-code reading of the word, and `source_ambiguities` says which character allowed more than one. Hebrew ש without a dot, for example, is shin (`$`) or sin (`&`).
- `candidates` lists every way of writing those readings in the target, in order. When the target has two forms of a letter, `target_ambiguities` says which letter and gives both forms.
- `unconvertible` lists any reading the target cannot write, with the reason. That reading is not dropped silently, and the other readings are still written.
- If no reading of a word can be written, the call fails with an `invalid_input` error that names the word and the letter.

```json
{
  "original": "שלם",
  "source": "hebrew",
  "target": "syriac",
  "transliteration_style": null,
  "local_conversion": true,
  "notice": "Local conversion by CAL-MCP from its own character tables; this is not CAL's rendering and no CAL request was made. CAL remains the authority for its texts and lexicon.",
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
      ]
    }
  ]
}
```

A word has at most 32 candidates. A word whose readings would give more fails rather than being cut short.

## Letters a script does not have

Some CAL letters have no letter in some scripts. The conversion refuses them rather than substituting a near letter:

| CAL letter | No letter in | Evidence |
| --- | --- | --- |
| `&` sin | Syriac, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Mandaic | CAL's lexicon browser table leaves sin blank in its Syriac column; the other scripts are read by `cal_convert_to_code` with shin only, and CAL-MCP writes only letters that read back as the same CAL letter |
| `P` emphatic p | Hebrew, Paleo-Hebrew, Imperial Aramaic, Palmyrene, Nabataean, Hatran, Samaritan, Mandaic | CAL's lexicon browser table leaves `P` blank in its Hebrew column and writes it ܧ in Syriac |
| Mandaic dushenna (`D`) and KAD (`kD`) | every target but Mandaic, CAL code and transliteration | no standard letter outside Mandaic |

Paleo-Hebrew and Samaritan write shin and sin with one letter, so `&` can be written in them and reads back as either.

## Final letters and other positional forms

- **Hebrew**: ך ם ן ף ץ are written at the end of a word, and before a space in a compound, because Hebrew spelling requires them there. A word of one letter keeps the ordinary form (`k` is כ), as ETCBC's texts write a proclitic that stands alone. Hebrew input is read whichever form is used.
- **CAL code**: CAL's text pages write a word-final kaph, mem and nun as `K`, `M`, `N` (`lm)N`, `k.:(aN`), and its lexicon keys write common words in lower case (`)ryk`). `K`, `M` and `N` are read at the end of a word or of a compound part, as the same letter as `k`, `m`, `n`; CAL-code output keeps the capital it was given. A capital inside a word, as in some proper-noun keys (`$lMn)`), fails, because how CAL renders it there is not known. Output from any other script writes the lower-case letter. `C` and `P` are not read as final tsade and pe: no CAL page pairs them with a Hebrew final letter, and CAL's coding page gives `P` as emphatic p. `cal_convert_to_code` still refuses `K`, `M` and `N`, so lexicon lookups never lowercase a proper-noun key.
- **Palmyrene**: nun has a final form (U+1086D) beside the ordinary one (U+1086E). Both are given as candidates for a word-final nun, ordinary first; CAL-MCP does not choose between them.
- **Nabataean**: aleph, beth, he, yodh, kaph, lamedh, mem, nun and shin have final forms. Both are given for the last letter of a word, ordinary first; CAL-MCP does not choose between them.
- **Mandaic KAD**: CAL's `kD` can be written as two letters (ࡊࡖ) or as the ligature ࡗ. Both are given, two letters first.
- The other scripts have no positional forms encoded as separate letters. Syriac and Mandaic letters change shape by position, but the font does that, not the text.

## Spaces, compounds and bound forms

Words are separated by spaces and converted one by one. CAL code joins the parts of a compound with `@`, which every other script writes as a space (CAL's browser table says to use the space bar for it). `@` must stand between two parts: a word that starts or ends with `@`, or has two in a row, is refused. CAL's bound-form underscore, as in `w_`, exists only in CAL code and transliteration; a script target refuses a word that has one.

## Syriac: Estrangela, Serto, East Syriac and Christian Palestinian Aramaic

Estrangela, Serto (West Syriac) and East Syriac are three styles of the same letters, and Unicode gives them the same code points. Which one a reader sees is decided by the font, not by the text. Converting between them means only changing the font. `cal_convert_script` reads Syriac input in any of the three styles and writes the shared Unicode letters. Final semkath ܤ (U+0724) is read as semkath, and semkath is always written ܣ (U+0723).

The styles differ in their vowel signs: Serto uses vowels derived from Greek letters, and East Syriac uses dots. This tool does not convert Syriac vowels (see [Vowels](#vowels)), so that difference does not arise here.

Christian Palestinian Aramaic is written with Syriac letters plus ܧ (U+0727 SYRIAC LETTER REVERSED PE) for emphatic p. CAL's browser table writes CAL `P` as ܧ, so `P` converts to and from Syriac.

## Paleo-Hebrew

Paleo-Hebrew has no Unicode block of its own. The Unicode Standard counts it as one of the forms of writing covered by the Phoenician script, so Paleo-Hebrew text is written with the 22 Phoenician letters U+10900–U+10915, and a Paleo-Hebrew font gives them their Paleo-Hebrew shapes. Input in that block is detected as `paleo_hebrew`. Its shin (U+10914) is read as shin or sin, as Hebrew ש is. The Phoenician word separator (U+1091F) is refused; separate words with spaces.

## Mandaic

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
- CAL's Mandaic transliteration, as on CAL's Mandaic text pages (`kušṭa`), likewise needs `source='mandaic_transliteration'`. It accepts `ḏ ẖ ṣ` and also CAL's `D H S`, and `ʿ`, `ˁ` or `ʕ` for in.
- `mandaic_cal_code` and `mandaic_transliteration` are sources only: a Mandaic word written to `cal_code` or `unicode_transliteration` already uses them.

## Text from other sources

The converter was tested on words from other Aramaic sources (R-113). Use their **Unicode** text; the tool does not read their ASCII codes.

| Source | What converts | What is refused |
| --- | --- | --- |
| ETCBC corpora through Context-Fabric (BHSA, Peshitta, SyrNT, DSS, Targum, Samaritan Pentateuch) | the Unicode consonants, such as `g_cons_utf8` or `word`; pointed Hebrew script without accents, such as the Targum's `voc_utf8` | BHSA's accents and meteg; Syriac words with syame or dots; editorial signs; ETCBC transcription such as `BR>CJT` |
| Sefaria | Hebrew-script words with vowels and dagesh | accents, maqaf, punctuation attached to a word, quotation marks, HTML tags |
| SEDRA | the unvocalized form (`syriac`) | the vocalized form (`western`); SEDRA's ASCII code |
| SIMTHO | words without marks | words with syame or dots; punctuation |

A refusal names the character that stands in the way. For Syriac marks it also gives the word without them. CAL-MCP does not remove them itself, because syame, for example, marks a plural.

Give an ETCBC or SEDRA word in ASCII and it is usually refused, because CAL code has few capital letters. A few words consist only of letters that CAL code also has, such as ETCBC `TPT` (תפת), and those are read as CAL code. The Accordance code of the DSS corpus (`glypho`) is lower case like CAL code, and about one Aramaic word in ten is read wrongly without a warning: its `bo` is בע, but CAL's `bo` is `b` with holem. Do not pass that code to this tool; use `glyph`. Support for these sources is planned in #420 (accents and punctuation), #421 (maqaf), #422 (Syriac points) and #423 (ETCBC, SEDRA and Accordance codes).

## Transliteration styles

The `unicode_transliteration` target writes aleph and ayin in one of three styles:

| `transliteration_style` | Aleph, ayin | Used by |
| --- | --- | --- |
| `cal_browser` (default) | `ˀ ˁ` | CAL's lexicon browser and lexicon pages |
| `cal_text` | `ʾ ʿ` | CAL's transliterated text pages; Unicode's recommended letters |
| `ipa` | `ʔ ʕ` | the International Phonetic Alphabet |

The other letters are those of CAL's browser table: `ḥ ṭ ṗ ṣ š ś`.

## Vowels

Vowels and dagesh convert between CAL code and Hebrew only. CAL's coding page ([prova.html](https://cal.huc.edu/prova.html)) names eleven Jewish Aramaic vowel codes, and each has exactly one Unicode Hebrew point of the same name. CAL's own pointed text pages (CAL code and Hebrew of the same verses) fix three more: dagesh, šureq and plene holem.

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
| `:o` | ḥaṭef qameṣ | ֳ U+05B3 |
| `.` | dagesh or mappiq | ּ U+05BC |
| `U` | šureq | וּ waw with U+05BC |
| `O` | plene holem | וֹ waw with U+05B9 |

- In CAL code, a consonant is followed by its dagesh, if it has one, and then by at most one vowel; anything else fails. `):elAhA)` gives אֱלָהָא, `k.:(aN` gives כְּעַן, and back.
- `U` and `O` are a waw after a consonant without a vowel: `yOmAt` gives יוֹמָת. Only `U` also stands at the start of a word: `Um:dinAN` gives וּמְדִנָן. In Hebrew, a waw with dagesh and no vowel reads as `U`; a waw with dagesh and a vowel is a consonant, `w.` and the vowel (`gaw.ah.`, בְּגַוַּהּ). A waw with holam reads as `O`. So does a holam on the letter before a waw that has no point of its own, which is how ETCBC's texts write it (יֹומָת and יוֹמָת both give `yOmAt`). Hebrew output puts the holam on the waw, as CAL does.
- Hebrew points are read in any order and written in Unicode's canonical order. The final-letter rule looks past them (`l:kA` gives לְךָ), but not past `U` or `O`, which are letters in Hebrew (`mlkU` gives מלכוּ).
- In a pointed word, Hebrew writes shin with its shin dot (שׁ), as CAL's pointed Hebrew does; an unpointed word keeps the bare ש of CAL's unpointed rendering. Hebrew presentation forms, such as the precomposed שׁ (U+FB2A) on CAL's own Hebrew pages, are read as the letter and its points.
- CAL's coding page also lists `:` and `.` among the Syriac diacritics, as syame and the supralinear point. A word with a bare `:` or `.` is therefore read two ways: with Jewish Aramaic pointing throughout (shewa, dagesh) and with Syriac diacritics throughout (syame, supralinear point). Hebrew writes the first reading, and the second is listed under `unconvertible`. CAL code writes `:` and `.` either way.
- When `source` is left out, CAL code with vowels that is also valid Mandaic code (such as `malka`) fails until `source` is named (see [Mandaic](#mandaic)).

These fail with a message naming the character, and are never dropped silently:

- A consonantal waw with holam: Hebrew `וֹ` after a vowel (as in מִצְוֹת), at the start of a word, or with a dagesh, holam haser for vav (U+05BA), and CAL code `wo`. CAL's pages show no case of it, and Hebrew waw with holam reads back as `O`. CAL code with `O` at the start of a word is refused too.
- A waw with dagesh and no vowel where it is not šureq: Hebrew `וּ` after a vowel (as in יִשְׁתַּחֲוּוּ), and CAL code `w.` without a vowel written to Hebrew (`hw.`), because הוּ reads back as `hU`.
- A holem before a waw without a point, where Hebrew would change its meaning: CAL code `ow` or `Ow` written to Hebrew, and Hebrew הוֹו, which can be `hOw` or `hwO`.
- Qameṣ qaṭan (U+05C7), meteg, rafe, cantillation and Hebrew punctuation, including maqaf (CAL `+`) and sof pasuq (CAL `%`). Words joined by maqaf must be written as separate words. CAL's `:A` for ḥaṭef qameṣ, seen once inside a maqaf word, is refused as two vowels. Maqaf and `:A` are planned in #421, accents and meteg in #420.
- Every vowel or dagesh written to a target other than CAL code or Hebrew, and every Syriac vowel sign. CAL's coding page gives no Syriac vowel codes. Its other Syriac diacritics (`_`, `~`, `+`, `'`, `F`) and editorial signs are refused too.
- Transliteration vowels, such as `ʾalāhā`. No source maps them to CAL's codes, so the transliterated vowels with an aleph or ayin mark (`ả`, `a͑` and the like) are refused as well.

`cal_convert_to_code` is unchanged: it still refuses pointed Hebrew.

## Errors

Every refusal is an `invalid_input` error with a message that names the word and the character or letter. The call fails, and nothing is guessed, when:

- the input mixes scripts, or contains a character no table lists;
- `source` is given and the input is not in it;
- `target` is `mandaic_cal_code` or `mandaic_transliteration`;
- `transliteration_style` is given for a target other than `unicode_transliteration`;
- a vowel, mark or sign is not one listed in [Vowels](#vowels), or a word has more than one vowel on a consonant;
- no reading of a word can be written in the target;
- a word would have more than 32 candidates.
