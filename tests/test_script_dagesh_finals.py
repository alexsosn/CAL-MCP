"""Dagesh, šureq, plene holem and CAL's final letters in local script conversion (#418).

CAL's own pages fix these mappings: the CAL code (cset=R) and the Hebrew (cset=H) of BA Ezra
4:13-15 line up word by word (R-112). Everything not shown there fails closed.
"""

from __future__ import annotations

import contextlib
import itertools
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.concordance import parse_kwic_full_context_page
from cal_mcp.normalization import UnsupportedQueryError, convert_to_cal_code
from cal_mcp.script_conversion import ConversionScript, convert_script

S = ConversionScript
FIXTURES = Path(__file__).parent / "fixtures" / "cal"
EZRA_HEBREW = FIXTURES / "kwic_full_context_ba_ezra_31000_4_current.html"
EZRA_CAL_CODE = FIXTURES / "kwic_full_context_ba_ezra_31000_4_cal_code_current.html"

# Words that CAL's code ends with maqaf (`+`), which its KWIC context page in Hebrew leaves out.
EZRA_MAQAF = {"min:d.Ah+", "d.iy+", "(al+", "b.is:par+", "miN+"}


def _ezra_words(path: Path, cset: str) -> dict[tuple[str, int], str]:
    page = parse_kwic_full_context_page(
        CalResponse(
            status_code=200,
            url=(
                "https://cal.huc.edu/get_a_kwicchapter.php?file=31000&sub=4"
                f"&cset={cset}&target=31000414"
            ),
            body=path.read_bytes(),
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 9, tzinfo=UTC),
        ),
        requested_file_id="31000",
        requested_subtext_id="4",
        requested_target_coordinate="31000414",
        requested_charset=cset,
    )
    return {
        (token.coordinate, token.word_index): token.text
        for line in page.lines
        for token in line.tokens
    }


def _ezra_pairs() -> list[tuple[str, str]]:
    cal_code = _ezra_words(EZRA_CAL_CODE, "R")
    hebrew = _ezra_words(EZRA_HEBREW, "H")
    assert cal_code.keys() == hebrew.keys()
    return [(cal_code[key], hebrew[key]) for key in sorted(cal_code)]


def _word(value: str, target: ConversionScript, **kwargs: object) -> dict[str, object]:
    result = convert_script(value, target=target, **kwargs).to_dict()  # type: ignore[arg-type]
    words = result["words"]
    assert isinstance(words, list) and len(words) == 1
    word = words[0]
    assert isinstance(word, dict)
    return word


def _nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


# --- CAL's own pages ----------------------------------------------------------------------


def test_ezra_fixture_pairs_every_word() -> None:
    pairs = _ezra_pairs()
    assert len(pairs) == 65
    assert {code for code, _hebrew in pairs} >= EZRA_MAQAF


def _converted(value: str, target: ConversionScript, **kwargs: object) -> list[str]:
    words = convert_script(value, target=target, strict=True, **kwargs).words  # type: ignore[arg-type]
    assert all(len(word.candidates) == 1 for word in words)
    return [word.candidates[0] for word in words]


def test_cal_code_of_ezra_converts_to_cals_own_hebrew() -> None:
    for code, hebrew in _ezra_pairs():
        maqaf = "־" if code in EZRA_MAQAF else ""
        assert "".join(_converted(code, S.HEBREW, source=S.CAL_CODE)) == _nfc(hebrew) + maqaf, code


def test_cals_hebrew_of_ezra_converts_back_to_cals_code() -> None:
    # Final letters come back in lower case, as from any Hebrew; CAL's text pages write K M N.
    # CAL writes ֳ as `:A` once, against its own coding page, which gives `:o`.
    for code, hebrew in _ezra_pairs():
        expected = code.translate(str.maketrans("KMN", "kmn")).replace(":A", ":o")
        maqaf = "־" if code in EZRA_MAQAF else ""
        assert " ".join(_converted(hebrew + maqaf, S.CAL_CODE)) == expected, hebrew


# --- dagesh and mappiq --------------------------------------------------------------------


def test_dagesh_follows_its_consonant_before_the_vowel() -> None:
    assert _word("k.:(aN", S.HEBREW)["candidates"] == [_nfc("כְּעַן")]
    # Mappiq in final he is the same point, and the same CAL `.`.
    assert _word("b.:gaw.ah.", S.HEBREW)["candidates"] == [_nfc("בְּגַוַּהּ")]
    # Read in any point order.
    dagesh_first = "\u05db\u05bc\u05b0\u05e2\u05b7\u05df"
    shewa_first = "\u05db\u05b0\u05bc\u05e2\u05b7\u05df"
    for spelling in (dagesh_first, shewa_first):
        assert _word(spelling, S.CAL_CODE)["candidates"] == ["k.:(an"]


def test_bare_dot_may_also_be_the_syriac_supralinear_point() -> None:
    # prova.html lists `.` among the Syriac diacritics; that reading has no Hebrew form.
    word = _word("k.:(aN", S.HEBREW)
    unconvertible = word["unconvertible"]
    assert isinstance(unconvertible, list) and len(unconvertible) == 1
    assert "supralinear point" in unconvertible[0]["reason"]
    assert _word("k.:(aN", S.CAL_CODE)["candidates"] == ["k.:(aN"]


def test_a_word_has_two_readings_not_one_per_sign() -> None:
    # Jewish Aramaic pointing throughout, or Syriac diacritics with one syame.
    word = _word("k.:k.k.", S.HEBREW, source="cal_code")
    assert word["candidates"] == [_nfc("כְּכּךּ")]
    assert isinstance(word["unconvertible"], list) and len(word["unconvertible"]) == 1
    # Four of `:` are shewas; a word has one syame. The last kaph is final under its points.
    word = _word("k.:k.:k.:k.:", S.HEBREW, source="cal_code")
    assert word["candidates"] == [_nfc("כְּכְּכְּךְּ")]
    assert word["unconvertible"] == []


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (".k", "does not directly follow a consonant"),
        ("k:.", "does not directly follow a consonant"),
        ("k..", "does not directly follow a consonant"),
    ],
)
def test_misplaced_dagesh_fails_closed_in_hebrew(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.HEBREW, source=S.CAL_CODE, strict=True)


@pytest.mark.parametrize("target", [S.SYRIAC, S.UNICODE_TRANSLITERATION, S.MANDAIC])
def test_dagesh_has_no_form_outside_hebrew(target: ConversionScript) -> None:
    with pytest.raises(UnsupportedQueryError, match="dagesh"):
        convert_script("k.l", target=target, source=S.CAL_CODE, strict=True)
    with pytest.raises(UnsupportedQueryError, match="dagesh"):
        convert_script("כּל", target=target, strict=True)


def test_two_dageshes_on_one_letter_fail_closed() -> None:
    with pytest.raises(UnsupportedQueryError, match="more than one dagesh"):
        convert_script("כּּל", target=S.CAL_CODE, strict=True)


# --- šureq and plene holem ----------------------------------------------------------------


def test_shureq_is_waw_with_dagesh() -> None:
    assert _word("kUl", S.HEBREW, source="cal_code")["candidates"] == ["כוּל"]
    assert _word("Um:dinAN", S.HEBREW)["candidates"] == [_nfc("וּמְדִנָן")]
    assert _word("כוּל", S.CAL_CODE)["candidates"] == ["kUl"]
    assert _word("וּמְדִנָן", S.CAL_CODE)["candidates"] == ["Um:dinAn"]
    # A waw with dagesh and a vowel of its own is a consonant: `w.` and the vowel.
    assert _word("גַוַּה", S.CAL_CODE)["candidates"] == ["gaw.ah"]


def test_plene_holem_is_waw_with_holam() -> None:
    assert _word("yOmAt", S.HEBREW)["candidates"] == [_nfc("יוֹמָת")]
    assert _word("יוֹמָת", S.CAL_CODE)["candidates"] == ["yOmAt"]
    # Holam on another letter stays `o`.
    assert _word("תֹם", S.CAL_CODE)["candidates"] == ["tom"]


def test_shureq_and_plene_holem_keep_a_final_letter_before_them_ordinary() -> None:
    # The waw is a letter in Hebrew, so the kaph before it is not word-final.
    assert _word("mlkU", S.HEBREW, source="cal_code")["candidates"] == ["מלכוּ"]


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("kaOl", "follows a vowel"),
        ("kUa", "does not follow a consonant"),
        ("kUO", "follows a vowel"),
        ("kwol", "consonantal waw"),
        ("kw.ol", "consonantal waw"),
        # CAL's pages show `O` only after a consonant (R-112).
        ("OlAd", "does not follow a consonant"),
        ("k@OlAd", "does not follow a consonant"),
    ],
)
def test_misplaced_shureq_or_plene_holem_fails_closed(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.HEBREW, source=S.CAL_CODE, strict=True)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("מִצְוֹת", "consonantal waw"),  # holam on a waw after a vowel
        ("וֺ", "HOLAM HASER"),
        ("וֹּ", "consonantal waw"),
        ("קוֹּל", "consonantal waw"),
        ("בוּוֹ", "consonantal waw"),  # after šureq, which is a vowel
        ("וֹלָד", "in וֹלָד .*start of a word"),
        ("וֹו", "in וֹו .*start of a word"),
        ("הוֹּו", "two ways"),
        ("הַוֹּו", "not šureq"),
    ],
)
def test_consonantal_waw_with_holam_fails_closed(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.CAL_CODE, strict=True)


@pytest.mark.parametrize("value", ["צִוּוּי", "בוּוּל", "קֹלוֹוּ"])
def test_waw_with_dagesh_after_a_vowel_is_not_shureq(value: str) -> None:
    with pytest.raises(UnsupportedQueryError, match="not šureq"):
        convert_script(value, target=S.CAL_CODE, strict=True)


@pytest.mark.parametrize("code", ["hw.", "bw.l", "w.b", "w.", "ciw.Uy", "kw.@b"])
def test_waw_with_dagesh_and_no_vowel_is_not_written_in_hebrew(code: str) -> None:
    # Hebrew waw with dagesh and no vowel is šureq: הוּ would read back as `hU`.
    with pytest.raises(UnsupportedQueryError, match="šureq"):
        convert_script(code, target=S.HEBREW, source=S.CAL_CODE, strict=True)


def test_hebrew_written_from_cal_code_reads_back_as_the_same_code() -> None:
    # Every CAL-code word of up to four signs around waw, dagesh, shewa, holem and šureq.
    written = 0
    for length in range(1, 5):
        for signs in itertools.product("wb$.:oaUO", repeat=length):
            code = "".join(signs)
            try:
                (word,) = convert_script(
                    code, target=S.HEBREW, source=S.CAL_CODE, strict=True
                ).words
            except UnsupportedQueryError:
                continue
            for hebrew in word.candidates:
                (back,) = convert_script(hebrew, target=S.CAL_CODE, source=S.HEBREW).words
                assert code in back.candidates, (code, hebrew, back.candidates)
                written += 1
    assert written > 1000


@pytest.mark.parametrize("target", [S.SYRIAC, S.UNICODE_TRANSLITERATION, S.PALEO_HEBREW])
def test_shureq_and_plene_holem_are_written_only_in_cal_code_and_hebrew(
    target: ConversionScript,
) -> None:
    for value in ("kUl", "yOm"):
        with pytest.raises(UnsupportedQueryError, match="vowel"):
            convert_script(value, target=target, source=S.CAL_CODE, strict=True)


# --- CAL's final letters K, M, N -----------------------------------------------------------


def test_final_capitals_read_as_their_letters() -> None:
    assert _word("lm)N", S.HEBREW)["candidates"] == ["למאן"]
    assert _word("lm)N", S.SYRIAC)["candidates"] == ["ܠܡܐܢ"]
    assert _word("lm)N", S.UNICODE_TRANSLITERATION)["candidates"] == ["lmˀn"]
    assert _word("dAK:", S.HEBREW)["candidates"] == [_nfc("דָךְ")]
    assert _word("mal:kiyM", S.HEBREW)["candidates"] == [_nfc("מַלְכִים")]


def test_cal_code_output_keeps_the_capital_it_was_given() -> None:
    assert _word("lm)N", S.CAL_CODE)["candidates"] == ["lm)N"]
    assert _word("mlK", S.CAL_CODE)["candidates"] == ["mlK"]
    # From Hebrew the final letter stays lower case, as before.
    assert _word("למאן", S.CAL_CODE)["candidates"] == ["lm)n"]


def test_final_capital_ends_each_part_of_a_compound() -> None:
    assert _word("qrN@hpwK", S.HEBREW)["candidates"] == ["קרן הפוך"]


def test_final_capital_inside_a_word_fails_closed() -> None:
    # CAL writes such keys for some proper nouns ($lMn) PN, R-045); its Hebrew is not known.
    with pytest.raises(UnsupportedQueryError, match="inside a word"):
        convert_script("$lMn)", target=S.HEBREW, strict=True)


def test_final_capitals_name_cal_code_without_a_source() -> None:
    result = convert_script("mlK", target=S.HEBREW)
    assert result.source is S.CAL_CODE


def test_cal_convert_to_code_still_refuses_final_capitals() -> None:
    # Lexicon keys of proper nouns keep CAL's capitals, so lookups must not lowercase them.
    with pytest.raises(UnsupportedQueryError):
        convert_to_cal_code("lm)N")


@pytest.mark.parametrize("value", ["prC", "swP"])
def test_other_capitals_stay_as_before(value: str) -> None:
    # No CAL Hebrew pairs C or P with a final letter; P is emphatic p on CAL's coding page.
    if value == "prC":
        with pytest.raises(UnsupportedQueryError):
            convert_script(value, target=S.HEBREW, source=S.CAL_CODE, strict=True)
    else:
        assert _word(value, S.CAL_CODE, source="cal_code")["candidates"] == [value]


# --- Hebrew presentation forms --------------------------------------------------------------


def test_presentation_form_shin_reads_as_shin_with_its_dot() -> None:
    # CAL's own Hebrew writes shin with shin dot as U+FB2A (Ezra 4:13).
    assert _word("שָׁלֹם", S.CAL_CODE)["candidates"] == ["$Alom"]
    assert _word("שׁלם", S.CAL_CODE)["candidates"] == ["$lm"]


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("\ufb3bל", "k.l"),  # kaph with dagesh
        ("כ\ufb35ל", "kUl"),  # waw with dagesh
        ("י\ufb4bם", "yOm"),  # waw with holam
        ("\ufb2bם", "&m"),  # shin with sin dot
        ("\ufb2cם", "$.m"),  # shin with dagesh and shin dot
    ],
)
def test_presentation_form_reads_as_its_letter_and_points(value: str, code: str) -> None:
    assert _word(value, S.CAL_CODE)["candidates"] == [code]


def test_ambiguous_presentation_form_is_reported_as_typed() -> None:
    # U+FB49 is shin with dagesh and no shin or sin dot.
    word = _word("ב\ufb49", S.CAL_CODE)
    assert word["candidates"] == ["b$.", "b&."]
    assert word["source_ambiguities"] == [{"index": 1, "input": "\ufb49", "cal_codes": ["$", "&"]}]


def test_shin_keeps_its_dot_when_dagesh_is_the_only_point() -> None:
    assert _word("$.m", S.HEBREW, source="cal_code")["candidates"] == [_nfc("\u05e9\u05c1\u05bcם")]


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("mLK", r"U\+004C LATIN CAPITAL LETTER L in mLK"),
        ("מַלך,", r"U\+002C COMMA in מַלך,"),
        ("רַב״י", r"U\+05F4 HEBREW PUNCTUATION GERSHAYIM in רַב״י"),
    ],
)
def test_refusal_quotes_the_word_as_given(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.HEBREW if value.isascii() else S.CAL_CODE, strict=True)


@pytest.mark.parametrize("value", ["k" + ":" * 20_000, "k" + "." * 20_000], ids=[":", "."])
def test_long_run_of_marks_takes_linear_time(value: str) -> None:
    # 8,000 marks took 22 s when every mark was checked against the rest of the word.
    started = time.perf_counter()
    with contextlib.suppress(UnsupportedQueryError):
        convert_script(value, target=S.CAL_CODE, source=S.CAL_CODE)
    assert time.perf_counter() - started < 5


def test_presentation_ligature_without_canonical_decomposition_fails_closed() -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script("ﭏ", target=S.CAL_CODE, strict=True)


# --- Text from outside CAL (R-113) ---------------------------------------------------------

# ETCBC writes plene holem as a holam on the letter before a bare waw (יֹומָת); CAL writes it as a
# holam on the waw (יוֹמָת, `yOmAt`). Words of Ezra 4:13-15 and 4:20, accents and meteg removed.
# Source: ETCBC BHSA 2021 (v1.8.1, commit b112c161), CC BY-NC 4.0. CAL code: CAL's Ezra 4 page
# (kwic_full_context_ba_ezra_31000_4_cal_code_current.html; `h:awO` is on the full page only).
ETCBC_HOLEM = [
    ("בְלֹו", "b:lO"),
    ("וְהֹודַעְנָא", "w:hOda(:nA)"),
    ("יֹומָת", "yOmAt"),
    ("הֲוֹו", "h:awO"),  # the first waw is a consonant
]


@pytest.mark.parametrize(("hebrew", "code"), ETCBC_HOLEM)
def test_holam_before_a_bare_waw_is_plene_holem(hebrew: str, code: str) -> None:
    (word,) = convert_script(hebrew, target=S.CAL_CODE).words
    assert word.candidates == (code,)
    # Written back as CAL writes it, with the holam on the waw, and read again as the same code.
    (back,) = convert_script(code, target=S.HEBREW).words
    assert back.candidates == (hebrew.replace("ֹו", "וֹ"),)
    assert convert_script(back.candidates[0], target=S.CAL_CODE).words[0].candidates == (code,)


@pytest.mark.parametrize(
    ("hebrew", "code"),
    [
        ("קֹוְלָא", "qow:lA)"),  # shewa: the waw is a consonant
        ("קֹוַל", "qowal"),
        ("קֹול", "qOl"),
        ("קֹּול", "q.Ol"),  # the dagesh stays on its letter
        ("קֹל", "qol"),
    ],
)
def test_only_a_bare_waw_takes_the_holam(hebrew: str, code: str) -> None:
    assert convert_script(hebrew, target=S.CAL_CODE).words[0].candidates == (code,)
    (back,) = convert_script(code, target=S.HEBREW, source=S.CAL_CODE).words
    assert convert_script(back.candidates[0], target=S.CAL_CODE).words[0].candidates == (code,)


def test_waw_with_holam_before_a_bare_waw_fails_closed_without_a_vowel_before_it() -> None:
    # ETCBC's Targum writes הוֹו (HWOW). It can be `hwO`, as in BHSA, or `hOw`, as CAL writes holem.
    with pytest.raises(UnsupportedQueryError, match="two ways"):
        convert_script("הוֹו", target=S.CAL_CODE, strict=True)


@pytest.mark.parametrize("code", ["yowmAt", "hOw", "b:low"])
def test_holem_before_a_bare_waw_is_not_written_in_hebrew(code: str) -> None:
    # The Hebrew spelling would read back as plene holem.
    with pytest.raises(UnsupportedQueryError, match="plene holem"):
        convert_script(code, target=S.HEBREW, strict=True)


@pytest.mark.parametrize(("hebrew", "code"), [("כְּ", "k.:"), ("מִ", "mi"), ("בּ", "b.")])
def test_one_letter_pointed_word_keeps_the_ordinary_letter(hebrew: str, code: str) -> None:
    assert convert_script(hebrew, target=S.CAL_CODE).words[0].candidates == (code,)
    (back,) = convert_script(code, target=S.HEBREW, source=S.CAL_CODE).words
    assert back.candidates == (hebrew,)


def test_explicit_final_capital_is_final_even_alone() -> None:
    assert convert_script("K", target=S.HEBREW).words[0].candidates == ("ך",)
