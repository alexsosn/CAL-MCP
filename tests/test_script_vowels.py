"""Vowels in local script conversion (#414): CAL's Jewish Aramaic vowel codes <-> Hebrew points.

Each mapping pairs a vowel code named on CAL's coding page (https://cal.huc.edu/prova.html)
with the one Unicode Hebrew point of the same name (R-111). Everything else fails closed.
"""

from __future__ import annotations

import time
import unicodedata

import pytest

from cal_mcp.normalization import UnsupportedQueryError
from cal_mcp.script_conversion import ConversionScript, _last_letters, convert_script

S = ConversionScript

# prova.html "Jewish Aramaic" codes and the Hebrew point Unicode names them.
PROVA_VOWELS = [
    ("a", "ַ"),  # pataḥ — HEBREW POINT PATAH
    ("A", "ָ"),  # qameṣ — HEBREW POINT QAMATS
    ("e", "ֶ"),  # seghol — HEBREW POINT SEGOL
    ("E", "ֵ"),  # ṣere — HEBREW POINT TSERE
    ("i", "ִ"),  # ḥireq — HEBREW POINT HIRIQ
    ("u", "ֻ"),  # qibbuṣ — HEBREW POINT QUBUTS
    ("o", "ֹ"),  # holem — HEBREW POINT HOLAM
    (":a", "ֲ"),  # ḥataf pataḥ — HEBREW POINT HATAF PATAH
    (":e", "ֱ"),  # ḥataf seghol — HEBREW POINT HATAF SEGOL
    (":o", "ֳ"),  # ḥataf qameṣ — HEBREW POINT HATAF QAMATS
]


def _word(value: str, target: ConversionScript, **kwargs: object) -> dict[str, object]:
    result = convert_script(value, target=target, **kwargs).to_dict()  # type: ignore[arg-type]
    words = result["words"]
    assert isinstance(words, list) and len(words) == 1
    word = words[0]
    assert isinstance(word, dict)
    return word


@pytest.mark.parametrize(("code", "point"), PROVA_VOWELS)
def test_each_prova_vowel_code_writes_its_hebrew_point(code: str, point: str) -> None:
    word = _word(f"k{code}l", S.HEBREW, source="cal_code")
    assert word["candidates"] == [f"כ{point}ל"]
    assert word["unconvertible"] == []


@pytest.mark.parametrize(("code", "point"), PROVA_VOWELS)
def test_each_hebrew_point_reads_as_its_prova_vowel_code(code: str, point: str) -> None:
    word = _word(f"כ{point}ל", S.CAL_CODE)
    assert word["candidates"] == [f"k{code}l"]
    assert word["cal_code_candidates"] == [f"k{code}l"]


def test_shewa_is_written_and_read_but_bare_colon_may_also_be_syriac_syame() -> None:
    # prova.html: `:` is shewa in Jewish Aramaic and syame among the Syriac diacritics.
    word = _word("mlk:", S.HEBREW)
    assert word["candidates"] == ["מלךְ"]
    assert word["cal_code_candidates"] == ["mlk:"]
    unconvertible = word["unconvertible"]
    assert isinstance(unconvertible, list) and len(unconvertible) == 1
    assert "syame" in unconvertible[0]["reason"]
    assert _word("מלךְ", S.CAL_CODE)["candidates"] == ["mlk:"]
    # CAL code is written back unchanged, whichever reading is meant.
    assert _word("mlk:", S.CAL_CODE)["candidates"] == ["mlk:"]


def test_vocalized_word_round_trips_between_cal_code_and_hebrew() -> None:
    # ʾelāhā "god": aleph with ḥaṭef seghol, lamedh and he with qameṣ, final aleph.
    hebrew = "אֱלָהָא"
    assert _word("):elAhA)", S.HEBREW)["candidates"] == [hebrew]
    assert _word(hebrew, S.CAL_CODE)["candidates"] == ["):elAhA)"]


def test_final_letter_keeps_its_final_form_under_a_vowel() -> None:
    # לְךָ: the last consonant is final even though a vowel point follows it.
    assert _word("l:kA", S.HEBREW, source="cal_code")["candidates"] == ["לְךָ"]
    assert _word("mAlEk", S.HEBREW, source="cal_code")["candidates"] == ["מָלֵך"]


def test_sin_with_vowel_is_written_in_canonical_order_and_read_in_any_order() -> None:
    written = _word("&Ar", S.HEBREW, source="cal_code")["candidates"]
    assert written == [unicodedata.normalize("NFC", "שָׂר")]
    for spelling in ("שָׂר", "שָׂר"):
        assert _word(spelling, S.CAL_CODE)["candidates"] == ["&Ar"]


def test_bare_shin_with_vowel_keeps_both_readings_and_points_at_the_letter() -> None:
    word = _word("אַשָר", S.CAL_CODE)
    assert word["candidates"] == [")a$Ar", ")a&Ar"]
    assert word["source_ambiguities"] == [{"index": 2, "input": "ש", "cal_codes": ["$", "&"]}]


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("kFl", "sublinear double point"),
        ("ak", "does not follow a consonant"),
        ("kaAl", "more than one vowel"),
    ],
)
def test_unmapped_or_malformed_cal_code_vowels_fail_closed(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.HEBREW, source=S.CAL_CODE, strict=True)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("כׇל", "QAMATS QATAN"),
        ("וֺ", "HOLAM HASER"),
        ("כ֑ל", "ETNAHTA"),  # cantillation
        ("כַָל", "more than one vowel"),
        ("ַכ", "no letter"),
    ],
)
def test_unmapped_hebrew_marks_fail_closed(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.CAL_CODE, strict=True)


def test_holem_on_waw_is_not_written_either() -> None:
    # A consonantal waw with holam would read back as plene holem (CAL `O`).
    with pytest.raises(UnsupportedQueryError, match="plene holem"):
        convert_script("kwol", target=S.HEBREW, source=S.CAL_CODE, strict=True)


@pytest.mark.parametrize(
    "target",
    [S.SYRIAC, S.UNICODE_TRANSLITERATION, S.PALEO_HEBREW, S.IMPERIAL_ARAMAIC, S.MANDAIC],
)
def test_vowels_are_written_only_in_cal_code_and_hebrew(target: ConversionScript) -> None:
    with pytest.raises(UnsupportedQueryError, match="vowel"):
        convert_script("mAlEk", target=target, source=S.CAL_CODE, strict=True)
    with pytest.raises(UnsupportedQueryError, match="vowel"):
        convert_script("מָלֵך", target=target, strict=True)


def test_word_that_is_also_mandaic_code_needs_a_named_source() -> None:
    # `malka` is vocalized CAL code or CAL's Mandaic code (halqa for a): never guessed.
    with pytest.raises(UnsupportedQueryError, match="mandaic_cal_code"):
        convert_script("malka", target=S.HEBREW, strict=True)
    # Read as CAL code: mem with pataḥ, lamedh, then the last consonant final under pataḥ.
    assert _word("malka", S.HEBREW, source="cal_code")["candidates"] == ["מַלךַ"]
    assert _word("malka", S.MANDAIC, source="mandaic_cal_code")["candidates"] == ["ࡌࡀࡋࡊࡀ"]
    # Codes Mandaic does not use are not ambiguous.
    assert _word("mAlEk", S.HEBREW)["candidates"] == ["מָלֵך"]


def test_consonant_only_input_is_unchanged() -> None:
    assert _word("mlk", S.HEBREW)["candidates"] == ["מלך"]
    assert _word("מלך", S.SYRIAC)["candidates"] == ["ܡܠܟ"]


def test_transliteration_vowels_and_vowel_mark_forms_stay_refused() -> None:
    # No source maps transliteration vowels, so the aleph/ayin vowel-mark forms cannot be
    # decomposed into a mapped vowel either (R-109, R-111).
    with pytest.raises(UnsupportedQueryError):
        convert_script("ảlāhā", target=S.HEBREW, strict=True)
    with pytest.raises(UnsupportedQueryError):
        convert_script("ʾalāhā", target=S.HEBREW, strict=True)


def test_syriac_text_with_a_stray_hebrew_accent_is_not_read_as_hebrew() -> None:
    with pytest.raises(UnsupportedQueryError) as excinfo:
        convert_script("ܡܠܟ֑", target=S.CAL_CODE, strict=True)
    assert "only the Hebrew vowel points" not in str(excinfo.value)


def test_hebrew_punctuation_gets_its_own_message() -> None:
    with pytest.raises(UnsupportedQueryError, match="punctuation"):
        convert_script("כָל׀", target=S.CAL_CODE, strict=True)


def test_dropped_shewa_reading_explains_itself() -> None:
    with pytest.raises(UnsupportedQueryError, match="more than one vowel code"):
        convert_script("ma:", target=S.HEBREW, source=S.CAL_CODE, strict=True)


@pytest.mark.anyio
async def test_mcp_tool_returns_vowels_and_refusals() -> None:
    from mcp import Client

    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        ok = await client.call_tool("cal_convert_script", {"value": "mlk:", "target": "hebrew"})
        refused = await client.call_tool(
            "cal_convert_script", {"value": "כׇל", "target": "cal_code", "strict": True}
        )
    assert ok.is_error is False
    assert ok.structured_content is not None
    (word,) = ok.structured_content["words"]
    assert word["candidates"] == ["מלךְ"]
    assert "syame" in word["unconvertible"][0]["reason"]
    assert refused.is_error is True
    assert refused.structured_content is not None
    assert refused.structured_content["error"]["kind"] == "invalid_input"
    assert "QAMATS QATAN" in refused.structured_content["error"]["message"]


# --- Text from outside CAL (R-113) ---------------------------------------------------------


@pytest.mark.parametrize(("hebrew", "code"), [("מִ", "mi"), ("כַ", "ka"), ("נְ", "n:")])
def test_one_letter_word_with_a_vowel_keeps_the_ordinary_letter(hebrew: str, code: str) -> None:
    # ETCBC's BHSA writes the proclitic מִ as a word of its own.
    assert convert_script(hebrew, target=S.CAL_CODE).words[0].candidates == (code,)
    assert convert_script(code, target=S.HEBREW, source=S.CAL_CODE).words[0].candidates == (hebrew,)


def test_last_letter_of_each_part_is_found_past_its_marks() -> None:
    letters = ("k", "vowel:a", "m", "vowel::", "@", "n", "vowel:i")
    last = _last_letters(letters)
    assert [last[index] for index in (0, 2, 5)] == [False, True, True]


@pytest.mark.parametrize("value", ["b" * 100_000, "בַ" * 50_000], ids=["code", "pointed"])
def test_long_word_takes_linear_time(value: str) -> None:
    # 200,000 letters took 39 s when the time grew with the square of the length. The limit is
    # far above the linear time (under a second) and far below the quadratic one.
    target = S.HEBREW if value.isascii() else S.CAL_CODE
    started = time.perf_counter()
    convert_script(value, target=target)
    assert time.perf_counter() - started < 5
