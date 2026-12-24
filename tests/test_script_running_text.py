"""Running text in local script conversion: convert and report, or refuse (#420, #421).

By default a sign without a form in the target is left out and reported; ``strict=True`` refuses
it. Signs CAL has a code for (R-114) are converted in both modes. Nothing here contacts CAL.
"""

from __future__ import annotations

import html
import re
import time
import unicodedata
from pathlib import Path

import pytest
from mcp.client import Client

from cal_mcp.normalization import UnsupportedQueryError, convert_to_cal_code
from cal_mcp.script_conversion import (
    ConversionScript,
    ScriptConversion,
    ScriptWordConversion,
    convert_script,
)

S = ConversionScript
FIXTURES = Path(__file__).parent / "fixtures" / "cal"


def _one(value: str, target: ConversionScript = S.CAL_CODE, **kwargs: object) -> str:
    """The only candidate of every word, joined."""

    words = convert_script(value, target=target, **kwargs).words  # type: ignore[arg-type]
    assert all(len(word.candidates) == 1 for word in words), words
    return " ".join(word.candidates[0] for word in words)


def _word(
    value: str, target: ConversionScript = S.CAL_CODE, **kwargs: object
) -> ScriptWordConversion:
    (word,) = convert_script(value, target=target, **kwargs).words  # type: ignore[arg-type]
    return word


def _left_out(result: ScriptConversion | ScriptWordConversion) -> list[str]:
    words = result.words if isinstance(result, ScriptConversion) else (result,)
    return [item.character for word in words for item in word.omitted]


# --- CAL's own pages (R-114) ------------------------------------------------------------------


def _kwic_words(name: str) -> list[str]:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    text = text[text.index("<hr>") : text.index("total examples")]
    text = html.unescape(re.sub(r"<BDO.*?</BDO>|<[^>]*>", " ", text))
    return [word for word in text.split() if not re.fullmatch(r"[0-9:]+", word)]


def test_cals_peshitta_line_converts_to_cals_syriac_and_back() -> None:
    codes = _kwic_words("kwic_texts_astl_60040_tet_cal_code_current.html")
    syriac = _kwic_words("kwic_texts_astl_60040_tet_current.html")
    assert len(codes) == len(syriac) == 37
    assert {"b:ny", "s:pr)", "wpr:y$)", "hw,", "hww%", "lklh."} <= set(codes)
    for code, word in zip(codes, syriac, strict=True):
        if code != "lklh.":  # The generic CAL reader does not interpret this Syriac dot.
            assert word in _word(code, S.SYRIAC, source=S.CAL_CODE, strict=True).candidates
        assert word in _word(code, S.SYRIAC, source=S.SYRIAC_CAL_CODE, strict=True).candidates
        assert _word(word, strict=True).candidates == (code,)


@pytest.mark.parametrize(
    ("code", "syriac"),
    [(")x);", "ܐܚܐ܃"), ("m$yx),", "ܡܫܝܚܐ܂"), ("hww%", "ܗܘܘ܀"), ("b:ny", "ܒ̈ܢܝ")],
)
def test_syriac_signs_convert_in_both_modes(code: str, syriac: str) -> None:
    for strict in (False, True):
        assert _word(syriac, strict=strict).candidates == (code,)
        assert syriac in _word(code, S.SYRIAC, strict=strict).candidates


@pytest.mark.parametrize(
    ("hebrew", "code"),
    [
        # Ezra 4:13-14, CAL's KWIC Hebrew and its CAL code page.
        ("מִנְדָּה־בְלוֹ", "min:d.Ah+ b:lO"),
        ("תְּהַנְזִק׃", "t.:han:ziq%"),
        ("דִּי־מְלַח", "d.iy+ m:lax"),
        ("עַל־דְּנָה", "(al+ d.:nAh"),
    ],
)
def test_maqaf_and_sof_pasuq_convert_in_both_modes(hebrew: str, code: str) -> None:
    for strict in (False, True):
        assert _one(hebrew, strict=strict) == code
        back = _one(code, S.HEBREW, source=S.CAL_CODE, strict=strict)
        assert back == unicodedata.normalize("NFC", hebrew.replace("־", "־ "))


def test_hatef_qamets_is_read_from_both_cal_codes() -> None:
    # CAL's coding page gives `:o`; CAL's Ezra 4:14 writes `q:AbEl` for קֳבֵל.
    for code in ("q:AbEl", "q:obEl"):
        assert _one(code, S.HEBREW) == "קֳבֵל"
        assert _one(code) == code
    assert _one("כָּל־קֳבֵל") == "k.Al+ q:obEl"


def test_final_letters_stay_final_before_a_sign() -> None:
    assert _one("miN+", S.HEBREW) == "מִן־"
    assert _one("mlk%", S.HEBREW) == "מלך׃"


@pytest.mark.parametrize("value", ["q$+", ")s+l", "kl+"])
def test_plus_in_an_unpointed_word_is_not_read_as_maqaf(value: str) -> None:
    # CAL's lexicon links write ṭeth as `+` (R-091).
    with pytest.raises(UnsupportedQueryError, match=r"`\+`"):
        convert_script(value, target=S.HEBREW, source=S.CAL_CODE)


def test_maqaf_after_an_unpointed_word_is_left_out() -> None:
    result = convert_script("כל־קבל", target=S.CAL_CODE)
    assert [word.candidates for word in result.words] == [("kl",), ("qbl",)]
    assert _left_out(result) == ["־"]
    assert "ṭeth" in result.words[0].omitted[0].reason


# --- The default: convert, and report what is left out ------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected", "left_out"),
    [
        ("כְּעַן יְדִיעַ, לֶהֱוֵא לְמַלְכָּא.", "k.:(an y:diy(a leh:ewE) l:mal:k.A)", [",", "."]),
        # ETCBC BHSA 2021 (v1.8.1, commit b112c161, CC BY-NC 4.0), Ezra 4:13.
        ("כְּעַ֗ן יְדִ֨יעַ֙", "k.:(an y:diy(a", ["֗", "֨", "֙"]),
        ("תְּהַנְזִֽק׃", "t.:han:ziq%", ["ֽ"]),
        ("“מַלְכָּא”", "mal:k.A)", ["“", "”"]),
        ("(מַלְכָּא)", "mal:k.A)", ["(", ")"]),
        ("מל[כ]א", "mlk)", ["[", "]"]),
        ("רב״י", "rby", ["״"]),
        ("מ׳ט", "mT", ["׳"]),
        ("ברך_2", "brk", ["_", "2"]),
        ("ܡܠܟܐ ܕܡܠܟܐ.", "mlk) dmlk)", ["."]),
        ("ܗ̇ܘ܀", "hw%", ["̇"]),
        ("ܡܠܟ̈ܐ܆", "mlk:)", ["܆"]),
        ("ܡܲܠܟܵܐ", "mlk)", ["ܲ", "ܵ"]),
        ("𐤌𐤋𐤊𐤟", "mlk", ["𐤟"]),
        ("[m]lk)", "mlk)", ["[", "]"]),
        ("mlk) !", None, ["!"]),
    ],
)
def test_signs_without_a_cal_code_are_left_out_and_reported(
    value: str, expected: str | None, left_out: list[str]
) -> None:
    result = convert_script(value, target=S.CAL_CODE)
    assert _left_out(result) == left_out
    assert result.complete is False
    assert all(word.error is None for word in result.words)
    if expected is not None:
        assert " ".join(word.candidates[0] for word in result.words) == expected
    with pytest.raises(UnsupportedQueryError):
        convert_script(value, target=S.CAL_CODE, strict=True)


def test_omitted_sign_has_its_place_name_and_reason() -> None:
    word = _word("כְּעַ֗ן")
    assert word.original == "כְּעַ֗ן"
    (item,) = word.omitted
    assert word.original[item.index] == item.character == "֗"
    assert item.index == 5
    assert item.name == "U+0597 HEBREW ACCENT REVIA"
    assert item.reason == "CAL code has no sign for it"


def test_result_describes_each_omitted_sign_once() -> None:
    result = convert_script("מַלְכָּ֣א, רַבָּ֣א, מִצְוֹ֣ת הוֹו", target=S.CAL_CODE).to_dict()
    signs = result["omitted_signs"]
    assert isinstance(signs, list)
    assert signs[:2] == [
        {
            "character": "֣",
            "name": "U+05A3 HEBREW ACCENT MUNAH",
            "reason": "CAL code has no sign for it",
            "count": 3,
        },
        {
            "character": ",",
            "name": "U+002C COMMA",
            "reason": "CAL code has no sign for it",
            "count": 2,
        },
    ]
    # One character with two reasons has two entries.
    assert [sign["character"] for sign in signs[2:]] == ["ֹ", "ֹ"]
    assert signs[2]["reason"] != signs[3]["reason"]
    words = result["words"]
    assert isinstance(words, list)
    assert [word["omitted"] for word in words] == [
        [{"index": 7, "sign": 0}, {"index": 9, "sign": 1}],
        [{"index": 5, "sign": 0}, {"index": 7, "sign": 1}],
        [{"index": 5, "sign": 2}, {"index": 6, "sign": 0}],
        [{"index": 2, "sign": 3}],
    ]
    for word in words:
        for item in word["omitted"]:
            assert word["original"][item["index"]] == signs[item["sign"]]["character"]


def test_a_complete_conversion_says_so() -> None:
    result = convert_script("כְּעַן", target=S.CAL_CODE)
    assert result.complete is True
    assert result.words[0].omitted == ()
    assert result == convert_script("כְּעַן", target=S.CAL_CODE, strict=True)


def test_points_the_target_cannot_write_are_left_out() -> None:
    word = _word("כְּעַן", S.SYRIAC)
    assert word.candidates == ("ܟܥܢ",)
    assert word.cal_code_candidates == ("k.:(an",)  # the full reading stays visible
    assert sorted(_left_out(word)) == sorted(["ּ", "ְ", "ַ"])
    assert all(word.original[item.index] == item.character for item in word.omitted)
    with pytest.raises(UnsupportedQueryError, match="dagesh|vowel"):
        convert_script("כְּעַן", target=S.SYRIAC, strict=True)


@pytest.mark.parametrize(
    ("value", "expected", "character", "index"),
    [
        ("כוּל", "ܟܘܠ", "ּ", 2),
        ("יוֹם", "ܝܘܡ", "ֹ", 2),
        ("יֹום", "ܝܘܡ", "ֹ", 1),  # ETCBC's spelling: the holam stands on the yodh
        ("כוּל", "ܟܘܠ", "ּ", 1),  # precomposed waw with dagesh
    ],
)
def test_a_vowel_letter_keeps_its_waw(
    value: str, expected: str, character: str, index: int
) -> None:
    word = _word(value, S.SYRIAC)
    assert word.candidates == (expected,)
    assert [(item.character, item.index) for item in word.omitted] == [(character, index)]


def test_cal_code_vowels_are_left_out_for_a_script_without_them() -> None:
    word = _word("):elAhA)", S.PALEO_HEBREW)
    assert word.candidates == ("𐤀𐤋𐤄𐤀",)
    assert [(item.index, item.character) for item in word.omitted] == [
        (1, ":e"),
        (4, "A"),
        (6, "A"),
    ]
    assert word.omitted[0].name == "CAL `:e` (ḥaṭef seghol)"


def test_syame_is_left_out_of_hebrew_with_its_meaning() -> None:
    word = _word("ܒ̈ܢܝ", S.HEBREW)
    assert word.candidates == ("בני",)
    (item,) = word.omitted
    assert item.index == 1
    assert "plural" in item.reason


def test_shewa_and_vowels_have_their_own_reasons() -> None:
    word = _word("mal:kA)", S.SYRIAC, source=S.CAL_CODE)
    assert [item.reason for item in word.omitted] == [
        "it has no form in Syriac",
        "read as shewa, it has no form in Syriac; another candidate has it as syame",
        "it has no form in Syriac",
    ]
    pointed = _word("מַלְכָא", S.SYRIAC)  # Hebrew points have no reading as syame
    assert [item.reason for item in pointed.omitted] == [
        "it has no form in Syriac",
        "read as shewa, it has no form in Syriac",
        "it has no form in Syriac",
    ]


@pytest.mark.parametrize(
    ("value", "target"),
    [
        ("b:ny", S.SYRIAC),
        ("b:ny", S.HEBREW),
        ("_mlk", S.UNICODE_TRANSLITERATION),
        ("h\u0323s\u030cmlk", S.HEBREW),  # ḥš with combining marks, as macOS writes them
        ("b.", S.HEBREW),
        ("mlk%", S.SYRIAC),
        ("&lm", S.HEBREW),
        ("שלם", S.SYRIAC),
        ("מִן", S.CAL_CODE),
        ("ܡܠܟ̈ܐ", S.CAL_CODE),
        ("ࡌࡀࡋࡊࡀ", S.UNICODE_TRANSLITERATION),
    ],
)
def test_a_word_converts_the_same_beside_a_sign_that_is_left_out(
    value: str, target: ConversionScript
) -> None:
    alone = convert_script(value, target=target, strict=True)
    in_text = convert_script(f"{value} !", target=target)
    assert in_text.source is alone.source
    assert in_text.words[0] == alone.words[0]


def test_jewish_pointing_gives_no_syame_in_syriac() -> None:
    # `:` is shewa here, not syame: a word has one syame at most, and `O` is a Jewish code.
    for code, expected in (("l:mal:k.A)", "ܠܡܠܟܐ"), ("b:lO", "ܒܠܘ")):
        assert _word(code, S.SYRIAC, source=S.CAL_CODE).candidates == (expected,)
    # One `:` and nothing else: both readings stay.
    assert set(_word("b:nay", S.SYRIAC, source=S.CAL_CODE).candidates) == {"ܒܢܝ", "ܒ̈ܢܝ"}


@pytest.mark.parametrize(
    ("value", "expected", "character"),
    [
        ("מִצְוֹת", "mic:wt", "ֹ"),
        ("עֲוֹנִי", "(:awniy", "ֹ"),
        ("וֹלָד", "wlAd", "ֹ"),
        ("הוֹו", "hww", "ֹ"),
        ("יִשְׁתַּחֲוּוּ", "yi$:t.ax:awU", "ּ"),
        ("חׇכְמָה", "xk:mAh", "ׇ"),
        ("עֲוֺן", "(:awn", "ֺ"),
    ],
)
def test_points_without_a_settled_cal_code_are_left_out(
    value: str, expected: str, character: str
) -> None:
    word = _word(value)
    assert word.candidates == (expected,)
    assert _left_out(word) == [character]


@pytest.mark.parametrize(
    ("value", "target", "expected", "left_out"),
    [
        ("מׁלכא", S.CAL_CODE, "mlk)", [1]),  # a shin dot on mem
        ("ׁמלכא", S.CAL_CODE, "mlk)", [0]),
        ("כּּל", S.CAL_CODE, "k.l", [2]),  # two dagesh on one letter
        ("כּּל", S.SYRIAC, "ܟܠ", [1, 2]),
        ("מַוֹּת", S.CAL_CODE, "mawt", [3, 4]),  # without its holam the waw is not šureq either
    ],
)
def test_misplaced_points_are_left_out(
    value: str, target: ConversionScript, expected: str, left_out: list[int]
) -> None:
    word = _word(value, target)
    assert word.candidates == (expected,)
    assert [item.index for item in word.omitted] == left_out


@pytest.mark.parametrize(
    ("code", "expected"),
    [("hw.", "הו"), ("kwol", "כול"), ("kw.ol", "כול"), ("kow", "כו"), ("ciw.Uy", "צִווּי")],
)
def test_hebrew_leaves_out_points_that_would_change_the_word(code: str, expected: str) -> None:
    word = _word(code, S.HEBREW, source=S.CAL_CODE)
    assert word.candidates == (expected,)
    assert word.omitted
    # What is written reads back as the code without the reported signs.
    kept = "".join(
        char for index, char in enumerate(code) if index not in {i.index for i in word.omitted}
    )
    assert _word(expected).candidates == (kept,)


@pytest.mark.parametrize(
    ("code", "expected", "left_out"),
    [("w.b.", "ובּ", [1]), ("w:wo", "וְו", [3]), ("k.w.b", "כּוב", [3])],
)
def test_a_sign_that_was_written_is_not_reported(
    code: str, expected: str, left_out: list[int]
) -> None:
    word = _word(code, S.HEBREW, source=S.CAL_CODE)
    assert word.candidates == (expected,)
    assert [item.index for item in word.omitted] == left_out


# --- Word boundaries ----------------------------------------------------------------------------


@pytest.mark.parametrize("space", ["\t", "\n", "\r\n", " ", " ", "　"])
def test_any_white_space_separates_words(space: str) -> None:
    for strict in (False, True):
        assert _one(f"מלכא{space}רבא", strict=strict) == "mlk) rb)"


@pytest.mark.parametrize(
    ("value", "words"),
    [
        ("ܒܝܬ-ܠܚܡ", ["ܒܝܬ-", "ܠܚܡ"]),
        ("מלכא,ומלכא", ["מלכא,", "ומלכא"]),
        ("מלכא—“ומלכא”", ["מלכא—", "“ומלכא”"]),
        ("מלכא...ומלכא", ["מלכא...", "ומלכא"]),
        ("מלכא׀ומלכא", ["מלכא׀", "ומלכא"]),
        ("מַלְכָּא׃וּמַלְכָּא", ["מַלְכָּא׃", "וּמַלְכָּא"]),
        ("𐤌𐤋𐤊𐤟𐤌𐤋𐤊", ["𐤌𐤋𐤊𐤟", "𐤌𐤋𐤊"]),
        ("mlk)-mlk)", ["mlk)-", "mlk)"]),
    ],
)
def test_two_words_are_never_joined(value: str, words: list[str]) -> None:
    result = convert_script(value, target=S.CAL_CODE)
    assert [word.original for word in result.words] == words
    assert all(word.candidates for word in result.words)


@pytest.mark.parametrize("sign", ["?", "/", "\\", "*", "#", "=", "3"])
def test_unclear_sign_between_letters_leaves_the_word_unconverted(sign: str) -> None:
    result = convert_script(f"מל{sign}כא רבא", target=S.CAL_CODE)
    first, second = result.words
    assert first.candidates == () and first.omitted == ()
    assert first.error is not None and "between two letters" in first.error
    assert second.candidates == ("rb)",)
    assert result.complete is False


@pytest.mark.parametrize("mark", ["‏", "‍", "͏", "⁦", "­", "﻿"])
def test_invisible_characters_are_left_out_inside_a_word(mark: str) -> None:
    word = _word(f"מל{mark}כא")
    assert word.candidates == ("mlk)",)
    assert _left_out(word) == [mark]


@pytest.mark.parametrize("value", ["׀", "–", "12", "׃", "..."])
def test_item_without_a_letter_is_reported_as_left_out(value: str) -> None:
    result = convert_script(f"מַלְכָּא {value} רַבָּא", target=S.CAL_CODE)
    assert [word.candidates for word in result.words] == [("mal:k.A)",), (), ("rab.A)",)]
    middle = result.words[1]
    assert middle.error is None
    assert "".join(item.character for item in middle.omitted) == value


def test_text_without_any_letter_fails() -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script("12 – !", target=S.HEBREW)


# --- CAL code as running text ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected", "left_out"),
    [
        ("mlk_1", ["מלך"], ["_", "1"]),  # a homograph number
        ("<mlk)>", ["מלכא"], ["<", ">"]),
        ("mlk)...mlk)", ["מלכא", "מלכא"], [".", ".", "."]),
        ("mlk)~ mlkF", ["מלכא", "מלך"], ["~", "F"]),
        ("mr'", ["מר"], ["'"]),  # CAL's abbreviation sign
        ("@mlk) mlk)@", ["מלכא", "מלכא"], ["@", "@"]),
        ("byt@mlk) !", ["בית מלכא", None], ["!"]),
        ("31000 mlk)", [None, "מלכא"], ["3", "1", "0", "0", "0"]),
    ],
)
def test_cal_code_text_leaves_out_signs_without_a_rule(
    value: str, expected: list[str | None], left_out: list[str]
) -> None:
    result = convert_script(value, target=S.HEBREW, source=S.CAL_CODE)
    assert [word.candidates[0] if word.candidates else None for word in result.words] == expected
    assert all(word.error is None for word in result.words)
    assert _left_out(result) == left_out


@pytest.mark.parametrize(
    ("value", "source", "reason"),
    [
        ("mr' mlk)", None, "write those letters as CAL code"),
        ("mlk< mlk)", S.CAL_CODE, "as in ETCBC's transcription"),
        ("ml@@k mlk)", S.CAL_CODE, "compound"),
        ("Fmlk mlk)", S.CAL_CODE, "F"),
    ],
)
def test_cal_code_word_with_an_unclear_sign_is_not_converted(
    value: str, source: ConversionScript | None, reason: str
) -> None:
    first, second = convert_script(value, target=S.HEBREW, source=source).words
    assert first.candidates == () and reason in (first.error or "")
    assert second.candidates == ("מלכא",)


@pytest.mark.parametrize(
    ("value", "expected", "left_out"),
    [("דִּי־׃", "d.iy+", ["׃"]), ("דִּי׃־", "d.iy%", ["־"]), ("׃דִּי", "d.iy", ["׃"])],
)
def test_maqaf_is_the_only_sign_at_the_end_of_its_word(
    value: str, expected: str, left_out: list[str]
) -> None:
    result = convert_script(value, target=S.CAL_CODE)
    assert [word.candidates for word in result.words if word.candidates] == [(expected,)]
    assert _left_out(result) == left_out


@pytest.mark.parametrize("aleph", ["א", "ܐ", "ࠀ", "𐤀", "𐡀", "𐡠", "𐢀", "𐣠"])
def test_the_first_letter_of_every_script_is_a_letter(aleph: str) -> None:
    word = _word(f"{aleph},")
    assert word.candidates == (")",)
    assert _left_out(word) == [","]


def test_call_that_fails_names_the_first_word() -> None:
    with pytest.raises(UnsupportedQueryError, match="mr’"):
        convert_script("mr’ ml?k", target=S.SYRIAC)


# --- Letters are never left out -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "target", "named"),
    [
        ("<b>מלכא</b> רבא", S.CAL_CODE, "U\\+0062 LATIN SMALL LETTER B"),
        ("king מלכא", S.CAL_CODE, "LATIN SMALL LETTER K"),
        ("ܐܑܒ ܡܠܟܐ", S.CAL_CODE, "U\\+0711"),
        ("mr’ )mr", S.HEBREW, "aleph or ayin"),
        ("ʾmr malkā", S.HEBREW, "LATIN SMALL LETTER"),
        ("&lm mlk", S.SYRIAC, "sin"),
        ("ששששששש מלכא", S.CAL_CODE, "32"),
    ],
)
def test_a_word_with_an_unreadable_letter_is_the_only_one_left(
    value: str, target: ConversionScript, named: str
) -> None:
    result = convert_script(value, target=target)
    failed = [word for word in result.words if word.error is not None]
    assert len(failed) == 1
    assert re.search(named, failed[0].error or "")
    assert failed[0].candidates == () == failed[0].omitted
    assert all(word.candidates for word in result.words if word.error is None)
    with pytest.raises(Exception, match="."):
        convert_script(value, target=target, strict=True)


@pytest.mark.parametrize("value", ["mr’", "&lm", "ml?k", "ܐܑܒ", "םa"])
def test_call_fails_when_no_word_can_be_converted(value: str) -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script(value, target=S.SYRIAC)


def test_mixed_scripts_need_a_source() -> None:
    with pytest.raises(UnsupportedQueryError, match="mixes"):
        convert_script("מלכא, ܡܠܟܐ", target=S.CAL_CODE)
    result = convert_script("מלכא, ܡܠܟܐ", target=S.CAL_CODE, source=S.HEBREW)
    assert [bool(word.candidates) for word in result.words] == [True, False]


def test_mandaic_code_still_needs_a_source() -> None:
    for value in ("malka", "malka !", '"malka"', "malka%", "malka% !"):
        with pytest.raises(UnsupportedQueryError, match="mandaic_cal_code"):
            convert_script(value, target=S.HEBREW)


@pytest.mark.parametrize("value", ["TPT", "T;TA", "TA;", "/M", "<M", "M>", "TPT mlk)", "TM,ln"])
def test_capitals_only_word_is_not_taken_for_cal_code(value: str) -> None:
    # ETCBC and SEDRA write every letter as a capital: TPT is ETCBC's תפת (#423).
    with pytest.raises(UnsupportedQueryError, match="ETCBC"):
        convert_script(value, target=S.HEBREW, strict=True)


def test_capitals_with_a_letter_only_cal_code_has_are_cal_code() -> None:
    assert _one("TP)", S.SYRIAC, strict=True) == "ܛܧܐ"


def test_punctuation_without_a_letter_is_refused_when_strict() -> None:
    with pytest.raises(UnsupportedQueryError, match="% has no letter"):
        convert_script("mlk) %", target=S.HEBREW, strict=True)


@pytest.mark.parametrize("value", ["_", ".", ":", "_,", "@"])
def test_cal_code_without_a_letter_is_refused(value: str) -> None:
    for strict in (False, True):
        with pytest.raises(UnsupportedQueryError):
            convert_script(value, target=S.CAL_CODE, source=S.CAL_CODE, strict=strict)


def test_capitals_only_word_is_found_inside_quotation_marks() -> None:
    with pytest.raises(UnsupportedQueryError, match="ETCBC"):
        convert_script("“TPT” mlk)", target=S.HEBREW)


def test_capitals_beside_another_script_are_only_an_unconverted_word() -> None:
    result = convert_script("MT מלכא", target=S.CAL_CODE)
    assert [word.candidates for word in result.words] == [(), ("mlk)",)]


@pytest.mark.parametrize(
    "value", ["כ" + "ַ" * 20_000, "k" + "~" * 20_000, "כ" + "֑" * 20_000], ids="abc"
)
def test_long_run_of_left_out_signs_takes_linear_time(value: str) -> None:
    started = time.perf_counter()
    assert len(_word(value).omitted) >= 19_999
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    "value",
    [
        "כְּעַ֗ן יְדִ֨יעַ֙ לֶהֱוֵ֣א לְמַלְכָּ֔א",
        "מִצְוֹת “רב״י”, (הוֹו) 12 ׀ קדי?שין—ܐ מל־כא",
        "‏מלכא‏\t[ר]בא׃",
    ],
)
def test_every_character_is_converted_or_reported(value: str) -> None:
    result = convert_script(value, target=S.CAL_CODE, source=S.HEBREW)
    assert "".join(word.original for word in result.words) == "".join(value.split())
    for word in result.words:
        if word.error is not None:
            continue
        left_out = {item.index for item in word.omitted}
        kept = "".join(char for i, char in enumerate(word.original) if i not in left_out)
        if not kept:
            assert word.candidates == ()
            continue
        # What was kept converts completely, to the same candidates.
        again = convert_script(kept, target=S.CAL_CODE, source=S.HEBREW, strict=True)
        assert again.words[0].candidates == word.candidates


# --- Other tools and the MCP surface --------------------------------------------------------------


def test_cal_convert_to_code_still_refuses_running_text() -> None:
    for value in ("כְּעַן", "מלכא.", "ܒ̈ܢܝ", "ܗܘ܂"):
        with pytest.raises(UnsupportedQueryError):
            convert_to_cal_code(value)


@pytest.mark.anyio
async def test_mcp_tool_converts_by_default_and_refuses_when_strict() -> None:
    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        default = await client.call_tool(
            "cal_convert_script", {"value": "מַלְכָּא, ab", "target": "cal_code"}
        )
        strict = await client.call_tool(
            "cal_convert_script",
            {"value": "מַלְכָּא,", "target": "cal_code", "strict": True},
        )
    assert default.is_error is False
    assert default.structured_content is not None
    assert default.structured_content["complete"] is False
    first, second = default.structured_content["words"]
    assert first["candidates"] == ["mal:k.A)"]
    assert first["error"] is None
    assert first["omitted"] == [{"index": 8, "sign": 0}]
    assert default.structured_content["omitted_signs"] == [
        {
            "character": ",",
            "name": "U+002C COMMA",
            "reason": "CAL code has no sign for it",
            "count": 1,
        }
    ]
    assert second["candidates"] == [] and "LATIN SMALL LETTER A" in second["error"]
    assert strict.is_error is True


# --- Found by independent review of #420 ----------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "source"),
    [
        ("mlk) šlm", None),  # CAL code beside transliteration: `)` is CAL's aleph
        ("b(l šlm", None),
        ("(lm) ʿlmʾ", None),  # both parentheses are letters of CAL's `(lm)`
        ("mr) qšyšʾ", None),
        ("(lm šlm", S.UNICODE_TRANSLITERATION),  # no pair of brackets
        ("mlk)( šlm", S.UNICODE_TRANSLITERATION),
        ("b(uSrai malka", S.MANDAIC_TRANSLITERATION),
    ],
)
def test_parenthesis_in_transliteration_may_be_an_aleph_or_ayin(
    value: str, source: ConversionScript | None
) -> None:
    result = convert_script(value, target=S.MANDAIC if "S" in value else S.HEBREW, source=source)
    first, second = result.words
    assert first.candidates == () and "read as a bracket if the source" in (first.error or "")
    assert second.candidates


@pytest.mark.parametrize(
    ("value", "sign"), [("šlm ) mlk", ")"), ("šlm ( mlk", "("), ("mr ' br", "'"), ("mr > br", ">")]
)
def test_sign_that_may_be_a_letter_is_not_left_out_when_it_stands_alone(
    value: str, sign: str
) -> None:
    first, alone, last = convert_script(value, target=S.HEBREW).words
    assert first.candidates and last.candidates
    assert alone.original == sign
    assert alone.omitted == () and "aleph or ayin" in (alone.error or "")


def test_parentheses_in_named_transliteration_are_brackets() -> None:
    result = convert_script("ml(k)ʾ (šlm br)", target=S.CAL_CODE, source=S.UNICODE_TRANSLITERATION)
    assert [word.candidates for word in result.words] == [("mlk)",), ("$lm",), ("br",)]
    assert _left_out(result) == ["(", ")", "(", ")"]
    assert all("bracket" in sign.reason for word in result.words for sign in word.omitted)


@pytest.mark.parametrize(
    ("value", "target", "source", "index"),
    [
        ("מִן", S.PALMYRENE, None, 2),
        ("מַלְכָּא", S.NABATAEAN, None, 7),
        ("ḥ_l", S.NABATAEAN, S.UNICODE_TRANSLITERATION, 2),
        ("k.Ul", S.NABATAEAN, S.CAL_CODE, 3),
        ("l:A)", S.NABATAEAN, S.CAL_CODE, 3),
    ],
)
def test_target_ambiguity_points_into_the_whole_cal_code(
    value: str, target: ConversionScript, source: ConversionScript | None, index: int
) -> None:
    word = _word(value, target, source=source)
    (ambiguity,) = word.target_ambiguities
    assert ambiguity.cal_code_index == index
    (code,) = word.cal_code_candidates
    assert code[index:] == ambiguity.cal_code


@pytest.mark.parametrize(
    "value",
    [
        "malka_1",
        "“malka_1”",
        ".malka",
        "...malka",
        "gabra .malka.",
        "malka @",
        "malka _",
        "malka +",
    ],
)
def test_a_sign_beside_mandaic_code_does_not_make_it_cal_code(value: str) -> None:
    with pytest.raises(UnsupportedQueryError, match="source='mandaic_cal_code'"):
        convert_script(value, target=S.HEBREW)


def test_mandaic_refusal_names_one_word() -> None:
    with pytest.raises(UnsupportedQueryError) as refusal:
        convert_script("br " * 500 + "malka", target=S.HEBREW)
    assert str(refusal.value).startswith("malka is either CAL code")


@pytest.mark.parametrize("value", ["a͑", "a͑ br", "ả br"])
def test_vowel_with_an_aleph_or_ayin_mark_is_named(value: str) -> None:
    for strict in (False, True):
        try:
            message = convert_script(value, target=S.CAL_CODE, strict=strict).words[0].error
        except UnsupportedQueryError as error:
            message = str(error)
        assert re.search("the vowel a with an (aleph|ayin) mark", message or "")


@pytest.mark.parametrize("code", [":mlk", "byt@:mlk", "_:mlk"])
def test_syame_needs_a_letter(code: str) -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script(code, target=S.SYRIAC, source=S.CAL_CODE, strict=True)


def test_colon_before_the_first_letter_is_left_out() -> None:
    word = _word(":mlk", S.SYRIAC, source=S.CAL_CODE)
    assert word.candidates == ("ܡܠܟ",)
    assert [(sign.character, sign.reason) for sign in word.omitted] == [
        (":", "it has no letter before it")
    ]


def test_colon_that_one_candidate_has_is_reported_for_the_other() -> None:
    word = _word("b:nay", S.SYRIAC, source=S.CAL_CODE)
    assert word.candidates == ("ܒܢܝ", "ܒ̈ܢܝ")
    colon, vowel = word.omitted
    assert (colon.character, vowel.character) == (":", "a")
    assert colon.reason == (
        "read as shewa, it has no form in Syriac; another candidate has it as syame"
    )


@pytest.mark.parametrize(
    ("value", "source", "reason"),
    [
        ("ܡܠܟܐ ܀", None, "it has no letter before it"),
        ("מַלְכָּא ׃", None, "it has no letter before it"),
        ("דִּי ־", None, "it has no letter before it"),
        ("דִּי־׃", None, "another sign already ends the word"),
        ("מַלְכָּא ָ", None, "it has no letter before it"),
        ("ܡܠܟܐ׃", None, "it is not a sign of Syriac"),
        ("מלכא܀", None, "it is not a sign of Hebrew"),
        ("mlk) %", S.CAL_CODE, "it has no letter before it"),
        ("mlk)׃", S.CAL_CODE, "it is not a sign of CAL code"),
        ("d.iy+%", S.CAL_CODE, "another sign already ends the word"),
        ("d.iy+.", S.CAL_CODE, "another sign already ends the word"),
        ("ܡܠܟ܏ܐ", None, "it is the Syriac abbreviation mark, which CAL-MCP does not convert"),
    ],
)
def test_reason_is_true_for_a_sign_that_has_a_cal_code(
    value: str, source: ConversionScript | None, reason: str
) -> None:
    result = convert_script(value, target=S.CAL_CODE, source=source)
    assert [sign.reason for word in result.words for sign in word.omitted] == [reason]


@pytest.mark.parametrize("value", ["מלכא“רבא”", "מלכא«רבא»", "מלכא„רבא“"])
def test_quotation_mark_stands_between_two_words(value: str) -> None:
    result = convert_script(value, target=S.CAL_CODE)
    assert [word.candidates for word in result.words] == [("mlk)",), ("rb)",)]
    assert [word.original for word in result.words] == ["מלכא", value[4:]]


def test_every_dash_ends_a_word() -> None:
    result = convert_script("מלכא—רבא—בר", target=S.CAL_CODE)
    assert [word.original for word in result.words] == ["מלכא—", "רבא—", "בר"]


def test_one_cut_between_two_words_with_several_signs() -> None:
    result = convert_script("מלכא»—«רבא “מלכא“—רבא מלכא!“„רבא", target=S.CAL_CODE)
    assert [word.original for word in result.words] == [
        "מלכא»—",
        "«רבא",
        "“מלכא",
        "“—רבא",
        "מלכא!",
        "“„רבא",
    ]


@pytest.mark.parametrize("sign", ['"', "”", "״", "″"])
def test_gershayim_stay_inside_a_hebrew_word_only(sign: str) -> None:
    assert _word(f"רמב{sign}ם").candidates == ("rmbm",)
    first, _second = convert_script(f"mlk){sign}br br", target=S.HEBREW, source=S.CAL_CODE).words
    assert "separate two words" in (first.error or "")


def test_dot_in_brackets_is_not_a_dagesh() -> None:
    first, second = convert_script("m[.]lk) m[l].k)", target=S.HEBREW, source=S.CAL_CODE).words
    assert first.candidates == () and "stands between two letters" in (first.error or "")
    assert second.cal_code_candidates == ("ml.k)",)
    assert _word("[.]mlk)", S.HEBREW, source=S.CAL_CODE).candidates == ("מלכא",)
    first, _second = convert_script("m<.>lk) br", target=S.HEBREW, source=S.CAL_CODE).words
    assert "stands between two letters" in (first.error or "")
    # After CAL's ayin, which is no bracket, the dot is a dagesh.
    assert _word("m(.k", S.HEBREW, source=S.CAL_CODE).candidates == ("מעּך",)
    assert _word("[m(.k]", S.HEBREW, source=S.CAL_CODE).candidates == ("מעּך",)


@pytest.mark.parametrize(("code", "syriac", "sign"), [("kUl", "ܟܘܠ", "U"), ("lOt", "ܠܘܬ", "O")])
def test_vowel_letter_keeps_its_waw(code: str, syriac: str, sign: str) -> None:
    word = _word(code, S.SYRIAC, source=S.CAL_CODE)
    assert word.candidates == (syriac,)
    ((character, reason),) = [(item.character, item.reason) for item in word.omitted]
    assert character == sign
    assert reason == "only its waw is written: the point has no form in Syriac"
    (from_hebrew,) = _word(_one(code, S.HEBREW, source=S.CAL_CODE), S.SYRIAC).omitted
    assert from_hebrew.reason == "it has no form in Syriac"  # Hebrew types the point by itself


@pytest.mark.parametrize("mark", ["᾽", "᾿", "῾"])
def test_greek_breathing_may_be_an_aleph_or_ayin(mark: str) -> None:
    first, second = convert_script(f"{mark}mr mlk", target=S.HEBREW).words
    assert first.candidates == () and "aleph or ayin" in (first.error or "")
    assert second.candidates == ("מלך",)


@pytest.mark.parametrize(
    ("code", "hebrew", "left_out"),
    [
        ("kow+", "כו", ["o", "+"]),
        ("wo+", "ו", ["o", "+"]),
        ("b:kow+", "בְכו", ["o", "+"]),  # a shewa alone does not make a pointed word
        ("be@kow+", "בֶ כו", ["o", "+"]),
        ("d.iy+%", "דִּי־", ["%"]),
    ],
)
def test_maqaf_is_written_only_after_a_vowel_that_is_written(
    code: str, hebrew: str, left_out: list[str]
) -> None:
    word = _word(code, S.HEBREW, source=S.CAL_CODE)
    assert word.candidates == (hebrew,)
    assert _left_out(word) == left_out
    back = convert_script(hebrew, target=S.CAL_CODE)
    assert back.complete


def test_maqaf_needs_a_vowel_in_its_own_part_of_a_compound() -> None:
    with pytest.raises(UnsupportedQueryError, match="maqaf in pointed words only"):
        convert_script("be@mlk+", target=S.HEBREW, source=S.CAL_CODE)
    assert _word("mlk@be+", S.HEBREW, source=S.CAL_CODE, strict=True).candidates == ("מלך בֶ־",)


def test_every_part_of_a_compound_needs_a_letter() -> None:
    first, _second = convert_script("b@.@b mlk)", target=S.HEBREW, source=S.CAL_CODE).words
    assert "compound joiner" in (first.error or "")


@pytest.mark.parametrize("value", ["מלכא SURROGATE", "mlk) SURROGATE", "SURROGATE"])
def test_surrogate_fails_the_call(value: str) -> None:
    # A result with a lone surrogate could not be sent as JSON.
    with pytest.raises(UnsupportedQueryError, match="U\\+D800"):
        convert_script(value.replace("SURROGATE", chr(0xD800)), target=S.CAL_CODE)


@pytest.mark.parametrize(
    "value",
    [
        *("KL&QBL", "<AL&D.:N@80H", "BEN&ZOWX;75T", "TT&", "PT&", ">;T&", "mlk) TT&", "N&"),
        *("“BR”", "BR…", "“MLK>”", "“TPT”", "BR" + chr(0x200F)),
    ],
)
def test_capitals_are_not_cal_code_whatever_stands_beside_them(value: str) -> None:
    for strict in (False, True):
        with pytest.raises(UnsupportedQueryError, match="capital letters only"):
            convert_script(value, target=S.CAL_CODE, strict=strict)


def test_cal_sin_before_capitals_is_cal_code() -> None:
    assert _word("&M", S.HEBREW).candidates == ("שׂם",)
    assert _word("&AM", S.HEBREW).candidates == ("שָׂם",)


@pytest.mark.parametrize("value", ["“&AM”", '"&AM"', "«&AM»", "[&AM]", "—&AM", "mlk, “&AM”"])
def test_cal_sin_before_capitals_is_cal_code_beside_punctuation(value: str) -> None:
    result = convert_script(value, target=S.HEBREW)
    assert result.source is S.CAL_CODE
    assert result.words[-1].candidates == ("שָׂם",)


def test_joiner_at_the_edge_of_a_word_is_reported_as_a_joiner() -> None:
    (sign,) = _word("kU+@", S.HEBREW, source=S.CAL_CODE).omitted
    assert (sign.character, sign.reason) == (
        "@",
        "it is CAL's compound joiner, and it has no part to join on this side",
    )


def test_dot_that_follows_no_consonant_is_not_a_dagesh() -> None:
    (sign,) = _word("ma.k", S.HEBREW, source=S.CAL_CODE).omitted
    assert sign.reason == "read as the Syriac supralinear point, it has no form in Hebrew"


@pytest.mark.anyio
async def test_mcp_tool_names_a_surrogate() -> None:
    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        for source in (None, "hebrew"):
            result = await client.call_tool(
                "cal_convert_script",
                {"value": "מלכא " + chr(0xD800), "target": "cal_code", "source": source},
            )
            assert result.is_error is True
            assert "U+D800" in result.content[0].text  # type: ignore[union-attr]
