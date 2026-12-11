"""ETCBC's and SEDRA's ASCII codes as named sources of local script conversion (#423, R-115).

The words are single words of ETCBC corpora, cited with version, commit and licence. Each one has
the corpus's own Unicode text beside its ASCII code. Nothing here contacts CAL.
"""

from __future__ import annotations

import pytest
from mcp.client import Client

from cal_mcp.normalization import UnsupportedQueryError, convert_to_cal_code
from cal_mcp.script_conversion import (
    SOURCE_ONLY_SCRIPTS,
    ConversionScript,
    ScriptWordConversion,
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
        ("DIJ&", "דִּי־", "diy+"),
        ("T.:HAN:ZI75Q00", "תְּהַנְזִֽק׃", "t.:han:ziq%"),
    ],
)
def test_etcbc_hebrew_reads_as_its_unicode_text(
    ascii_code: str, unicode_text: str, expected: str
) -> None:
    word = _word(ascii_code, S.ETCBC_HEBREW)
    assert expected in word.candidates
    if "&" not in ascii_code:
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
    assert _word('MLK">', S.ETCBC_SYRIAC, S.SYRIAC).candidates == ("ܡܠܟ̈ܐ",)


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


def test_words_keep_their_typed_text() -> None:
    # Ezra 4:16 and Genesis 1:1 in ETCBC's running text: `-` joins, `&` is maqaf, `_` a space.
    value = "<AL&D.:NFH  B.:-R;>CI73JT TWBL_QJN 00"
    result = convert_script(value, target=S.CAL_CODE, source=S.ETCBC_HEBREW)
    assert [word.original for word in result.words] == [
        "<AL&",
        "D.:NFH",
        "B.:-R;>CI73JT",
        "TWBL_",
        "QJN",
        "00",
    ]
    assert [word.candidates for word in result.words] == [
        ("(al+",),
        ("d.:n&h",),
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
        # 97 is in BHSA but not in Text-Fabric's table; its Unicode text has U+05A2 there.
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


def test_lexeme_marker_is_explained() -> None:
    (marker,) = _word("MLK/", S.ETCBC_HEBREW).omitted
    assert "lexeme" in marker.reason
    with pytest.raises(UnsupportedQueryError, match="`/` in MLK/ .*lexeme"):
        convert_script("MLK/", target=S.CAL_CODE, source=S.ETCBC_HEBREW, strict=True)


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
        "U+0061 LATIN SMALL LETTER A in מלכa is not a Hebrew letter"
    )
    first, _ = convert_script("MLKa/ BR", target=S.CAL_CODE, source=S.ETCBC_HEBREW).words
    assert first.error == (
        "MLKa/ is read as מלכa: U+0061 LATIN SMALL LETTER A in מלכa is not a Hebrew letter"
    )


# --- The sources in the tool's contract -----------------------------------------------------------


@pytest.mark.parametrize("code", CODES)
def test_ascii_codes_are_sources_only(code: ConversionScript) -> None:
    assert code in SOURCE_ONLY_SCRIPTS
    with pytest.raises(UnsupportedQueryError, match="source only"):
        convert_script("מלכא", target=code)


@pytest.mark.parametrize("value", ["MLK>", "TPT", "CTBA", "D;WOE"])
def test_capitals_without_a_source_name_the_three_values(value: str) -> None:
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script(value, target=S.HEBREW)
    for code in CODES:
        assert code.value in str(refusal.value)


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
