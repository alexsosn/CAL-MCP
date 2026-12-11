"""ETCBC's and SEDRA's ASCII codes as named sources of local script conversion (#423, R-115).

The words are single words of ETCBC corpora, cited with version, commit and licence. Each one has
the corpus's own Unicode text beside its ASCII code. Nothing here contacts CAL.
"""

from __future__ import annotations

import unicodedata

import pytest
from mcp.client import Client

from cal_mcp.normalization import UnsupportedQueryError, convert_to_cal_code
from cal_mcp.script_conversion import (
    SOURCE_ONLY_SCRIPTS,
    ConversionScript,
    ScriptWordConversion,
    TransliterationStyle,
    convert_script,
)

S = ConversionScript
CODES = (S.ETCBC_HEBREW, S.ETCBC_SYRIAC, S.SEDRA_ASCII)


def _word(
    value: str, source: ConversionScript, target: ConversionScript = S.CAL_CODE, **kwargs: bool
) -> ScriptWordConversion:
    (word,) = convert_script(value, target=target, source=source, **kwargs).words
    return word


# --- Letters and points, against the corpora's own Unicode -------------------------------------


@pytest.mark.parametrize(
    ("ascii_code", "unicode_text", "expected"),
    [
        # ETCBC BHSA 2021 (v1.8.1, commit b112c161, CC BY-NC 4.0), Biblical Aramaic, g_cons.
        ("MLK>", "מלכא", "mlk)"),
        ("F<RH", "שׂערה", "&(rh"),
        ("CMJ>", "שׁמיא", "$my)"),
        # The same, g_word: vowels, dagesh, accents and meteg.
        ("MAL:K.@63>", "מַלְכָּ֨א", "mal:k.A)"),
        ("PIC:R;73H.", "פִשְׁרֵ֖הּ", "pi$:rEh."),
        ("JOWM@73T", "יֹומָ֖ת", "yOmAt"),
        ("D.IJ&", "דִּי־", "d.iy+"),
        ("T.:HAN:ZI75Q00", "תְּהַנְזִֽק׃", "t.:han:ziq%"),
    ],
)
def test_etcbc_hebrew_reads_as_its_unicode_text(
    ascii_code: str, unicode_text: str, expected: str
) -> None:
    word = _word(ascii_code, S.ETCBC_HEBREW)
    assert expected in word.candidates
    assert word.candidates == _word(unicode_text, S.HEBREW).candidates


@pytest.mark.parametrize(
    ("ascii_code", "expected"),
    [
        # ETCBC Peshitta 0.2 (v0.5, commit 9850f5ad, CC BY-NC 4.0), word_etcbc.
        ("BRCJT", "br$yt"),
        ('>"PJ', "):py"),
        ("WX#Z>", "wxz)"),
        ("WBWH^", "wbwh"),
        ("LCWLVN>", "l$wlTn)"),
    ],
)
def test_etcbc_syriac_reads_letters_and_syame(ascii_code: str, expected: str) -> None:
    assert _word(ascii_code, S.ETCBC_SYRIAC).candidates == (expected,)


@pytest.mark.parametrize(
    ("ascii_code", "expected"),
    # ETCBC SyrNT 0.1 (commit a997b71c, licence not stated; from SEDRA 3), word_sedra.
    [
        ("CTBA", "ktb)"),
        ("D;WOE", "dy$w("),
        ("LIR/", "lprc"),
        ("OLZRK", "wlzrx"),
        ("LA;SKX", "l)ysxq"),
    ],
)
def test_sedra_ascii_reads_its_letters(ascii_code: str, expected: str) -> None:
    word = _word(ascii_code, S.SEDRA_ASCII, strict=True)
    assert word.candidates == (expected,)
    assert word.original == ascii_code


@pytest.mark.parametrize(
    ("code", "alphabet", "expected"),
    [
        (S.ETCBC_HEBREW, "><BGDHWZXVJKLMNSPYQRCFT", ")(bgdhwzxTyklmnspcqr$&t"),
        (S.ETCBC_HEBREW, "kmnpy", "kmnpc"),  # final forms
        (S.ETCBC_SYRIAC, "><BGDHWZXVJKLMNSPYQRCT", ")(bgdhwzxTyklmnspcqr$t"),
        (S.SEDRA_ASCII, "AEBGDHOZKY;CLMNSI/XRWT", ")(bgdhwzxTyklmnspcqr$t"),
    ],
)
def test_every_letter_of_each_code(code: ConversionScript, alphabet: str, expected: str) -> None:
    for letter, cal in zip(alphabet, expected, strict=True):
        assert _word(letter, code, strict=True).candidates == (cal,)


def test_every_vowel_of_etcbcs_hebrew_code() -> None:
    vowels = {":": ":", ":E": ":e", ":A": ":a", ":@": ":o", "I": "i", ";": "E", "E": "e", "A": "a"}
    vowels |= {"@": "A", "O": "o", "U": "u", ".": "."}
    for etcbc, cal in vowels.items():
        assert _word("B" + etcbc, S.ETCBC_HEBREW, strict=True).candidates == ("b" + cal,)


def test_two_dots_can_be_dagesh_and_shin_dot() -> None:
    assert _word("#..cLM", S.ETCBC_HEBREW, strict=True).candidates == ("$.lm",)
    assert _word("C.LM", S.ETCBC_HEBREW, strict=True).candidates == ("$.lm",)


def test_undotted_shin_stays_ambiguous() -> None:
    word = _word("#LM", S.ETCBC_HEBREW)
    assert word.candidates == ("$lm", "&lm")
    assert word.source_ambiguities[0].index == 0
    assert word.source_ambiguities[0].input == "#"
    assert _word("#.cLM", S.ETCBC_HEBREW).candidates == ("$lm",)
    assert _word("#.fLM", S.ETCBC_HEBREW).candidates == ("&lm",)


def test_the_two_etcbc_codes_differ() -> None:
    # `"` is gershayim in Hebrew and syame in Syriac; `A` is pataḥ and zqapha.
    hebrew, syriac = _word('MLK">', S.ETCBC_HEBREW), _word('MLK">', S.ETCBC_SYRIAC)
    assert hebrew.candidates == ("mlk)",) and syriac.candidates == ("mlk:)",)
    assert _word("BA", S.ETCBC_HEBREW).candidates == ("ba",)
    assert _word("BA", S.ETCBC_SYRIAC).omitted[0].name == "U+0733 SYRIAC ZQAPHA ABOVE"


def test_codes_are_written_to_any_target() -> None:
    assert _word("MAL:K.@63>", S.ETCBC_HEBREW, S.HEBREW).candidates == ("מַלְכָּא",)
    assert _word("MLK>", S.ETCBC_HEBREW, S.SYRIAC).candidates == ("ܡܠܟܐ",)
    assert _word("CTBA", S.SEDRA_ASCII, S.HEBREW).candidates == ("כתבא",)
    latin = convert_script(
        ">B",
        target=S.UNICODE_TRANSLITERATION,
        source=S.ETCBC_SYRIAC,
        transliteration_style=TransliterationStyle.CAL_TEXT,
    )
    assert latin.words[0].candidates == ("ʾb",)
    assert latin.transliteration_style is TransliterationStyle.CAL_TEXT
    assert _word('MLK">', S.ETCBC_SYRIAC, S.SYRIAC).candidates == ("ܡܠܟ̈ܐ",)


# The signs that CAL code has no code for, with the names of the characters that Text-Fabric
# 13.1.2 (tf/writing/transcription.py) gives them.
SIGNS_WITHOUT_CAL_CODE = {
    S.ETCBC_HEBREW: {
        "92": "HEBREW ACCENT ETNAHTA",
        "01": "HEBREW ACCENT SEGOL",
        "65": "HEBREW ACCENT SHALSHELET",
        "80": "HEBREW ACCENT ZAQEF QATAN",
        "85": "HEBREW ACCENT ZAQEF GADOL",
        "73": "HEBREW ACCENT TIPEHA",
        "81": "HEBREW ACCENT REVIA",
        "82": "HEBREW ACCENT ZARQA",
        "03": "HEBREW ACCENT PASHTA",
        "10": "HEBREW ACCENT YETIV",
        "91": "HEBREW ACCENT TEVIR",
        "61": "HEBREW ACCENT GERESH",
        "11": "HEBREW ACCENT GERESH MUQDAM",
        "62": "HEBREW ACCENT GERSHAYIM",
        "84": "HEBREW ACCENT QARNEY PARA",
        "14": "HEBREW ACCENT TELISHA GEDOLA",
        "44": "HEBREW ACCENT TELISHA GEDOLA",
        "83": "HEBREW ACCENT PAZER",
        "74": "HEBREW ACCENT MUNAH",
        "70": "HEBREW ACCENT MAHAPAKH",
        "71": "HEBREW ACCENT MERKHA",
        "72": "HEBREW ACCENT MERKHA KEFULA",
        "94": "HEBREW ACCENT DARGA",
        "63": "HEBREW ACCENT QADMA",
        "33": "HEBREW ACCENT QADMA",
        "04": "HEBREW ACCENT TELISHA QETANA",
        "24": "HEBREW ACCENT TELISHA QETANA",
        "93": "HEBREW ACCENT YERAH BEN YOMO",
        "60": "HEBREW ACCENT OLE",
        "64": "HEBREW ACCENT ILUY",
        "13": "HEBREW ACCENT DEHI",
        "02": "HEBREW ACCENT ZINOR",
        "97": "HEBREW ACCENT ATNAH HAFUKH",
        "25": "HEBREW POINT METEG",
        "45": "HEBREW POINT METEG",
        "35": "HEBREW POINT METEG",
        "75": "HEBREW POINT METEG",
        "95": "HEBREW POINT METEG",
        "&": "HEBREW PUNCTUATION MAQAF",
        ",": "HEBREW POINT RAFE",
        "05": "HEBREW PUNCTUATION PASEQ",
        ".c": "HEBREW POINT SHIN DOT",
        ".f": "HEBREW POINT SIN DOT",
        "52": "HEBREW MARK UPPER DOT",
        "53": "HEBREW MARK LOWER DOT",
        "ñ": "HEBREW PUNCTUATION NUN HAFUKHA",
        "Ñ": "HEBREW PUNCTUATION NUN HAFUKHA",
        "'": "HEBREW PUNCTUATION GERESH",
        '"': "HEBREW PUNCTUATION GERSHAYIM",
    },
    S.ETCBC_SYRIAC: {
        "#": "COMBINING DOT BELOW",
        "^": "COMBINING DOT ABOVE",
        "^!": "SYRIAC TWO VERTICAL DOTS ABOVE",
        "A": "SYRIAC ZQAPHA ABOVE",
        "A1": "SYRIAC ZQAPHA BELOW",
        "A2": "SYRIAC ZQAPHA DOTTED",
        "O": "SYRIAC RWAHA",
        "@": "SYRIAC PTHAHA ABOVE",
        "@1": "SYRIAC PTHAHA BELOW",
        "@2": "SYRIAC PTHAHA DOTTED",
        "E": "SYRIAC RBASA ABOVE",
        "E1": "SYRIAC RBASA BELOW",
        "E2": "SYRIAC DOTTED ZLAMA HORIZONTAL",
        "I": "SYRIAC HBASA ABOVE",
        "I1": "SYRIAC HBASA BELOW",
        "U": "SYRIAC ESASA ABOVE",
        "U1": "SYRIAC ESASA BELOW",
        "#\\": "SYRIAC SUBLINEAR COLON SKEWED RIGHT",
        "=.": "FULL STOP",
        "=#": "SYRIAC COLON SKEWED RIGHT",
        "=:": "COLON",
        "=^": "SYRIAC COLON SKEWED LEFT",
        "=/": "SYRIAC COLON SKEWED RIGHT",
        "=\\": "SYRIAC COLON SKEWED LEFT",
        "^\\": "SYRIAC SUPRALINEAR COLON SKEWED LEFT",
        ".": "MIDDLE DOT",
        "_": "EM DASH",
        "o": "BULLET",
    },
}


@pytest.mark.parametrize(
    ("source", "sign", "name"),
    [(source, *item) for source, signs in SIGNS_WITHOUT_CAL_CODE.items() for item in signs.items()],
)
def test_every_other_sign_is_left_out_by_its_name(
    source: ConversionScript, sign: str, name: str
) -> None:
    words = convert_script(f"B{sign}B", target=S.CAL_CODE, source=source).words
    assert [letter for word in words for code in word.candidates for letter in code] == ["b", "b"]
    assert "".join(word.original for word in words) == f"B{sign}B"
    # Punctuation ends the word that it stands after.
    (item,) = words[0].omitted
    assert (item.index, item.character) == (1, sign)
    assert item.name == f"U+{ord(unicodedata.lookup(name)):04X} {name}"
    with pytest.raises(UnsupportedQueryError):
        convert_script(f"B{sign}B", target=S.CAL_CODE, source=source, strict=True)


# --- Places refer to the text as typed -----------------------------------------------------------


def test_places_and_names_of_omitted_signs() -> None:
    word = _word("MAL:K.@63>", S.ETCBC_HEBREW)
    assert word.original == "MAL:K.@63>"
    (accent,) = word.omitted
    assert (accent.index, accent.character) == (7, "63")
    assert accent.name == "U+05A8 HEBREW ACCENT QADMA"

    word = _word("B.:", S.ETCBC_HEBREW, S.SYRIAC)
    assert [(item.index, item.character) for item in word.omitted] == [(1, "."), (2, ":")]
    word = _word("X:ALO", S.ETCBC_HEBREW, S.SYRIAC)
    assert [(item.index, item.character) for item in word.omitted] == [(1, ":A"), (4, "O")]


def test_places_count_from_the_start_of_their_word() -> None:
    result = convert_script("  B.@R73 #M75/", target=S.CAL_CODE, source=S.ETCBC_HEBREW)
    first, second = result.words
    assert (first.original, second.original) == ("B.@R73", "#M75/")
    assert [(item.index, item.character) for item in first.omitted] == [(4, "73")]
    assert [(item.index, item.character) for item in second.omitted] == [(2, "75"), (4, "/")]
    assert [(item.index, item.input) for item in second.source_ambiguities] == [(0, "#")]


def test_words_keep_their_typed_text() -> None:
    # Ezra 4:16 and Genesis 1:1 in ETCBC's running text: `-` joins, `&` is maqaf, `_` a space.
    value = "<AL&D.:N@80H  B.:-R;>CI73JT TWBL_QJN 00"
    result = convert_script(value, target=S.CAL_CODE, source=S.ETCBC_HEBREW)
    assert [word.original for word in result.words] == [
        "<AL&",
        "D.:N@80H",
        "B.:-R;>CI73JT",
        "TWBL_",
        "QJN",
        "00",
    ]
    assert [word.candidates for word in result.words] == [
        ("(al+",),
        ("d.:nAh",),
        ("b.:rE)$iyt",),
        ("twbl",),
        ("qyn",),
        (),
    ]
    assert result.original == value
    assert result.source is S.ETCBC_HEBREW


def test_hyphen_joins_in_etcbc_and_is_complete() -> None:
    result = convert_script("B.:-R;>CIJT", target=S.CAL_CODE, source=S.ETCBC_HEBREW, strict=True)
    assert result.complete is True
    assert result.words[0].candidates == ("b.:rE)$iyt",)


def test_signs_at_the_start_of_a_word_stay_with_it() -> None:
    value = "MLK -BR\tMLK_\u00a0_BR - 73BR"
    result = convert_script(value, target=S.CAL_CODE, source=S.ETCBC_HEBREW)
    # A sign that stands alone has no word of its own and stays with the one before it.
    assert [word.original for word in result.words] == ["MLK", "-BR", "MLK_", "_BR -", "73BR"]
    assert [word.candidates for word in result.words] == [("mlk",), ("br",)] * 2 + [("br",)]
    (accent,) = result.words[-1].omitted
    assert (accent.index, accent.character) == (0, "73")


def test_hyphen_separates_in_sedra() -> None:
    # SyrNT 0.1 writes the compound B;T-LKM, ܒܝܬ-ܠܚܡ.
    result = convert_script("B;T-LKM", target=S.CAL_CODE, source=S.SEDRA_ASCII)
    assert [word.candidates for word in result.words] == [("byt",), ("lxm",)]


# --- Signs outside the script ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected", "left_out"),
    [
        # BHSA 2021, lex: `/` noun, `[` verb, `=` homograph.
        ("MLK/", "mlk", [(3, "/")]),
        (">MR[", ")mr", [(3, "[")]),
        ("RMWN==/", "rmwn", [(4, "="), (5, "="), (6, "/")]),
        ("*HWY>", "hwc)", [(0, "*")]),  # g_word: a ketiv
        ("B55R", "br", [(1, "55")]),  # a large letter
        ("<:AYA97T", "(:acat", [(5, "97")]),
        # ETCBC Targum Corpus 0.1 (CC BY-NC 4.0), voc: an ellipsis, not a dagesh.
        ("ZKWRN...", "zkwrn", [(5, "...")]),
    ],
)
def test_etcbc_markers_are_left_out_and_reported(
    value: str, expected: str, left_out: list[tuple[int, str]]
) -> None:
    word = _word(value, S.ETCBC_HEBREW)
    assert word.candidates == (expected,)
    assert [(item.index, item.character) for item in word.omitted] == left_out
    assert all("\u034f" not in item.name + item.reason for item in word.omitted)
    with pytest.raises(UnsupportedQueryError):
        convert_script(value, target=S.CAL_CODE, source=S.ETCBC_HEBREW, strict=True)


@pytest.mark.parametrize("value", ["MLK/BR/", "M=LK", "KTB[MLK", "MLK==BR"])
def test_lexeme_marker_before_a_letter_does_not_join_two_words(value: str) -> None:
    # A lexeme marker stands at the end of every lexeme of BHSA that has one.
    first, second = convert_script(f"{value} BR", target=S.CAL_CODE, source=S.ETCBC_HEBREW).words
    assert first.original == value
    assert first.candidates == () and "stands between two letters" in (first.error or "")
    assert second.candidates == ("br",)


@pytest.mark.parametrize(
    ("value", "source", "name", "reason"),
    [
        (
            "*HWY>",
            S.ETCBC_HEBREW,
            "`*` in ETCBC's transcription of Hebrew",
            "it marks a ketiv, a word as written where another is read",
        ),
        (
            "MLK>:",
            S.ETCBC_SYRIAC,
            "`:` in ETCBC's transcription of Syriac",
            "it is ETCBC's shewa, which has no Syriac sign",
        ),
    ],
)
def test_sign_that_the_unicode_text_lacks_is_explained(
    value: str, source: ConversionScript, name: str, reason: str
) -> None:
    (sign,) = _word(value, source).omitted
    assert (sign.name, sign.reason) == (name, reason)


def test_typed_group_outside_the_table_is_not_named_by_its_first_character() -> None:
    names = {"12": S.ETCBC_HEBREW, "...": S.ETCBC_HEBREW, "#:": S.ETCBC_SYRIAC}
    for typed, source in names.items():
        (sign, *_rest) = _word(f"BR{typed}", source).omitted
        assert (sign.character, sign.name) == (typed, f"`{typed}`")


@pytest.mark.parametrize(
    ("value", "source", "expected", "left_out"),
    [
        ("MLK>*", S.ETCBC_SYRIAC, "mlk)%", []),
        ("MLK>^:", S.ETCBC_SYRIAC, "mlk);", []),
        ("MLK>:", S.ETCBC_SYRIAC, "mlk)", [":"]),
        ("CTB,A", S.SEDRA_ASCII, "ktb)", [","]),
        ("CTBA*", S.SEDRA_ASCII, "ktb)", ["*"]),
        ("CTB'A", S.SEDRA_ASCII, "ktb)", ["'"]),
    ],
)
def test_syriac_punctuation_and_points(
    value: str, source: ConversionScript, expected: str, left_out: list[str]
) -> None:
    word = _word(value, source)
    assert word.candidates == (expected,)
    assert [sign.character for sign in word.omitted] == left_out


@pytest.mark.parametrize(
    ("sign", "reason"),
    [
        *(
            (sign, "it marks the part of speech or a homograph in an ETCBC lexeme")
            for sign in "/[="
        ),
        *((code, "it marks a large, small or suspended letter") for code in ("55", "56", "57")),
    ],
)
def test_signs_without_a_character_are_explained(sign: str, reason: str) -> None:
    (item,) = _word(f"MLK{sign}", S.ETCBC_HEBREW).omitted
    assert item.reason == reason
    assert item.name == f"`{sign}` in ETCBC's transcription of Hebrew"
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script(f"BR MLK{sign} >B", target=S.CAL_CODE, source=S.ETCBC_HEBREW, strict=True)
    assert str(refusal.value) == f"`{sign}` in MLK{sign} is not converted: {reason}"


def test_typed_invisible_character_is_reported_as_itself() -> None:
    # CAL-MCP uses U+034F inside, for signs without a character. Here it was typed.
    joiner, marker = _word("M\u034fLK/", S.ETCBC_HEBREW).omitted
    assert (joiner.index, joiner.character) == (1, "\u034f")
    assert "U+034F" in joiner.name
    assert (marker.index, marker.character) == (4, "/")


@pytest.mark.parametrize(
    ("value", "source"),
    [("MLKa", S.ETCBC_HEBREW), ("MLF>", S.ETCBC_SYRIAC), ("CTaB,oA", S.SEDRA_ASCII)],
)
def test_word_with_a_letter_outside_the_code_is_not_converted(
    value: str, source: ConversionScript
) -> None:
    first, second = convert_script(f"{value} D", target=S.CAL_CODE, source=source).words
    assert first.original == value
    assert first.candidates == () and first.error is not None
    assert second.candidates == ("d",)


@pytest.mark.parametrize("source", CODES)
@pytest.mark.parametrize("value", ["מלכא", "MLK ܡܠܟܐ", "", "123", "-", "=:", "!"])
@pytest.mark.parametrize("strict", [True, False])
def test_text_that_is_not_in_the_code_is_refused(
    source: ConversionScript, value: str, strict: bool
) -> None:
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script(value, target=S.CAL_CODE, source=source, strict=strict)
    assert "U+034F" not in str(refusal.value)


@pytest.mark.parametrize(("value", "sign"), [("MLK>", ">"), ("<BD>", "<")])
def test_etcbcs_aleph_and_ayin_are_not_sedra(value: str, sign: str) -> None:
    # Read as SEDRA, MLK> would be `mlx` with its last letter reported as a stray sign.
    with pytest.raises(UnsupportedQueryError, match=f"has `{sign}`, so it is not SEDRA's"):
        convert_script(f"CTBA {value}", target=S.CAL_CODE, source=S.SEDRA_ASCII)


def test_messages_say_how_the_text_was_read() -> None:
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script("MLKa/", target=S.CAL_CODE, source=S.ETCBC_HEBREW)
    assert str(refusal.value) == (
        "ETCBC's transcription of Hebrew is read as Unicode text: "
        "U+0061 LATIN SMALL LETTER A in מלכa/ is not a Hebrew letter"
    )
    first, _ = convert_script("MLKa/ BR", target=S.CAL_CODE, source=S.ETCBC_HEBREW).words
    assert first.error == (
        "MLKa/ is read as מלכa/: U+0061 LATIN SMALL LETTER A in מלכa/ is not a Hebrew letter"
    )


# --- The sources in the tool's contract -----------------------------------------------------------


@pytest.mark.parametrize("code", CODES)
def test_ascii_codes_are_sources_only(code: ConversionScript) -> None:
    assert code in SOURCE_ONLY_SCRIPTS
    with pytest.raises(UnsupportedQueryError, match="source only: it is read, not written"):
        convert_script("מלכא", target=code)


@pytest.mark.parametrize(
    "value",
    # `;` ends a word in CAL code, but >;T is אֵת. The last three have one letter each, not CAL's.
    [
        *("MLK>", "TPT", "CTBA", "D;WOE", ">;T", "“>;T”", "<;74T", "W", "B.:-", "W L", "“W”"),
        # `&` is ETCBC's maqaf as well as CAL's sin.
        *("TT&", "PT&", ">;T&", "<AL&", "KL&QBL", "BEN&ZOWX;75T", "<AL&D.:N@80H"),
    ],
)
@pytest.mark.parametrize("strict", [True, False])
def test_capitals_without_a_source_name_the_three_values(value: str, strict: bool) -> None:
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script(value, target=S.HEBREW, strict=strict)
    for code in CODES:
        assert code.value in str(refusal.value)


@pytest.mark.parametrize("value", [">:ASW.RI81Jm", "MLk> BR!", "<m!"])
def test_etcbc_letters_name_the_source_to_pass(value: str) -> None:
    # With ETCBC's small final letters a word is not in capitals only.
    with pytest.raises(UnsupportedQueryError, match="source='etcbc_hebrew'"):
        convert_script(value, target=S.HEBREW)


@pytest.mark.parametrize("value", ["br—MLK é", ">;T é"])  # é: no ASCII code has it
def test_capitals_in_a_text_with_other_letters_name_the_three_values(value: str) -> None:
    with pytest.raises(UnsupportedQueryError, match="etcbc_syriac"):
        convert_script(value, target=S.HEBREW)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("K", [("K",)]),
        ("M N", [("M",), ("N",)]),
        ("T", [("T",)]),
        ("P", [("P",)]),
        ("U", [("U",)]),  # šureq, the one vowel code that starts a word
        ("U%", [("U%",)]),
        ("&M", [("&M",)]),
        ("B mlk)", [(), ("mlk)",)]),
    ],
)
def test_single_capitals_that_can_be_cal_code_are_read(
    value: str, expected: list[tuple[str, ...]]
) -> None:
    result = convert_script(value, target=S.CAL_CODE)
    assert [word.candidates for word in result.words] == expected


@pytest.mark.parametrize("value", ["D", "H", "S"])
def test_single_capitals_of_mandaic_code_have_their_own_message(value: str) -> None:
    with pytest.raises(UnsupportedQueryError, match="source='mandaic_cal_code'"):
        convert_script(value, target=S.HEBREW)


def test_the_same_word_in_three_codes() -> None:
    assert _word("TPT", S.CAL_CODE, S.SYRIAC).candidates == ("ܛܧܛ",)
    assert _word("TPT", S.ETCBC_SYRIAC, S.SYRIAC).candidates == ("ܬܦܬ",)
    with pytest.raises(UnsupportedQueryError):
        convert_script("TPT", target=S.SYRIAC, source=S.SEDRA_ASCII)


def test_cal_convert_to_code_still_takes_cal_code() -> None:
    assert convert_to_cal_code("TPT").words[0].candidates == ("TPT",)


@pytest.mark.anyio
async def test_mcp_tool_takes_the_new_sources() -> None:
    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        response = await client.call_tool(
            "cal_convert_script",
            {"value": "MAL:K.@63>", "target": "cal_code", "source": "etcbc_hebrew"},
        )
    result = response.structured_content
    assert result is not None
    assert result["original"] == "MAL:K.@63>" and result["source"] == "etcbc_hebrew"
    assert result["words"][0]["candidates"] == ["mal:k.A)"]
    assert result["words"][0]["omitted"] == [{"index": 7, "sign": 0}]
    assert result["omitted_signs"][0]["character"] == "63"
