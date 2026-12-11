"""Offline conversion between any pair of CAL's scripts and transliterations (#413, D-034)."""

from __future__ import annotations

import socket
from collections.abc import Callable
from itertools import product

import pytest
from mcp import Client

from cal_mcp.normalization import (
    ConversionExpansionError,
    UnsupportedQueryError,
    convert_to_cal_code,
    normalize_query,
)
from cal_mcp.script_conversion import (
    _HATRAN,
    _HEBREW,
    _HEBREW_FINAL,
    _IMPERIAL_ARAMAIC,
    _MANDAIC,
    _NABATAEAN,
    _NABATAEAN_FINAL,
    _PALEO_HEBREW,
    _PALMYRENE,
    _PALMYRENE_FINAL,
    _SAMARITAN,
    _SYRIAC,
    LOCAL_CONVERSION_NOTICE,
    ConversionScript,
    TransliterationStyle,
    convert_script,
)

S = ConversionScript


def _candidates(value: str, target: ConversionScript, **kwargs: object) -> list[list[str]]:
    result = convert_script(value, target=target, **kwargs)  # type: ignore[arg-type]
    return [list(word.candidates) for word in result.words]


# --- CAL's own renderings (R-108 fixtures) -------------------------------------------------


def test_cal_text_page_transliteration_to_hebrew_matches_cal_hebrew_rendering() -> None:
    # Tel Dan line 03: CAL's `T` page writes `wyškb ʾby yhk wyʿl mlk`, its `H` page
    # `וישכב אבי יהך ויעל מלך` (text_page_tel_dan_13250_*_current.html).
    assert _candidates("wyškb ʾby yhk wyʿl mlk", S.HEBREW) == [
        ["וישכב"],
        ["אבי"],
        ["יהך"],
        ["ויעל"],
        ["מלך"],
    ]


def test_cal_code_to_transliteration_matches_cal_text_page_with_cal_text_style() -> None:
    assert _candidates(
        "wy$kb )by wy(l", S.UNICODE_TRANSLITERATION, transliteration_style="cal_text"
    ) == [["wyškb"], ["ʾby"], ["wyʿl"]]


def test_bare_hebrew_shin_back_to_transliteration_keeps_both_readings() -> None:
    result = convert_script("וישכב", target=S.UNICODE_TRANSLITERATION)

    word = result.words[0]
    assert word.candidates == ("wyškb", "wyśkb")
    assert word.cal_code_candidates == ("wy$kb", "wy&kb")
    assert [item.to_dict() for item in word.source_ambiguities] == [
        {"index": 2, "input": "ש", "cal_codes": ["$", "&"]}
    ]


def test_mandaic_cal_code_matches_cal_mandaic_rendering() -> None:
    # 74401/12 row 1: CAL code `m$abamarai blibadakia`, Mandaic `cset=J` page
    # (text_page_mandaic_74401_12_*_current.html).
    assert _candidates("m$abamarai blibadakia", S.MANDAIC, source=S.MANDAIC_CAL_CODE) == [
        ["ࡌࡔࡀࡁࡀࡌࡀࡓࡀࡉ"],
        ["ࡁࡋࡉࡁࡀࡃࡀࡊࡉࡀ"],
    ]


def test_mandaic_script_to_cal_code_and_transliteration_follow_cal() -> None:
    assert _candidates("ࡌࡔࡀࡁࡀࡌࡀࡓࡀࡉ", S.CAL_CODE) == [["m$abamarai"]]
    # CAL's `T` rendering of the same token is `mšabamarai` (R-108).
    assert _candidates("ࡌࡔࡀࡁࡀࡌࡀࡓࡀࡉ", S.UNICODE_TRANSLITERATION) == [["mšabamarai"]]


def test_cal_mandaic_transliteration_reads_back() -> None:
    # CAL's `T` page of plain 74420 writes `kušṭa`, `Dhiia`, `bʿuSrai` (R-108).
    result = convert_script(
        "kušṭa Dhiia bʿuSrai", target=S.CAL_CODE, source=S.MANDAIC_TRANSLITERATION
    )
    assert [word.candidates for word in result.words] == [("ku$Ta",), ("Dhiia",), ("b(uSrai",)]
    assert _candidates("ḏmanda šumẖ", S.MANDAIC, source=S.MANDAIC_TRANSLITERATION) == [
        ["ࡖࡌࡀࡍࡃࡀ"],
        ["ࡔࡅࡌࡇ"],
    ]
    # Written back to transliteration, CAL's coding page letters are used (D = ḏ, H = ẖ).
    assert _candidates("ࡖࡌࡀࡍࡃࡀ ࡔࡅࡌࡇ", S.UNICODE_TRANSLITERATION) == [
        ["ḏmanda"],
        ["šumẖ"],
    ]


# --- Mandaic across scripts ----------------------------------------------------------------


def test_mandaic_letters_follow_the_published_letter_correspondence() -> None:
    # halqa = א, ushenna = ו, aksa = י, it = ח, asz = צ (Wikipedia, Mandaic alphabet).
    assert _candidates("ࡀࡅࡉࡇࡑ", S.HEBREW) == [["אויחץ"]]
    assert _candidates("ࡀࡅࡉࡇࡑ", S.SYRIAC) == [["ܐܘܝܚܨ"]]
    assert _candidates(")wyxc", S.MANDAIC) == [["ࡀࡅࡉࡇࡑ"]]


def test_mandaic_dushenna_has_no_letter_elsewhere() -> None:
    with pytest.raises(UnsupportedQueryError, match="dushenna"):
        convert_script("ࡖࡌࡀࡍࡃࡀ", target=S.HEBREW, strict=True)


def test_mandaic_kad_offers_both_unicode_spellings() -> None:
    result = convert_script("ࡗ", target=S.MANDAIC)

    word = result.words[0]
    assert word.cal_code_candidates == ("kD",)
    assert word.candidates == ("ࡊࡖ", "ࡗ")
    assert [item.to_dict() for item in word.target_ambiguities] == [
        {"cal_code_index": 0, "cal_code": "k", "outputs": ["ࡊࡖ", "ࡗ"]}
    ]


def test_sin_and_emphatic_p_have_no_mandaic_letter() -> None:
    for value in ("&", "P"):
        with pytest.raises(UnsupportedQueryError, match="no letter in Mandaic"):
            convert_script(value, target=S.MANDAIC, source=S.CAL_CODE, strict=True)


# --- letters a target lacks, and ambiguity ---------------------------------------------------


def test_reading_without_target_letter_is_reported_not_dropped() -> None:
    result = convert_script("שלם", target=S.SYRIAC)

    word = result.words[0]
    assert word.candidates == ("ܫܠܡ",)
    assert word.cal_code_candidates == ("$lm", "&lm")
    assert [item.to_dict() for item in word.unconvertible] == [
        {
            "cal_code": "&lm",
            "reason": "CAL `&` (sin) has no letter in Syriac "
            "(CAL's lexicon browser table gives sin no Syriac letter)",
        }
    ]


@pytest.mark.parametrize(
    ("value", "target", "letter"),
    [
        ("&lm", S.SYRIAC, "sin"),
        ("&lm", S.IMPERIAL_ARAMAIC, "sin"),
        ("Plws", S.HEBREW, "emphatic p"),
        ("Plws", S.PALEO_HEBREW, "emphatic p"),
    ],
)
def test_word_with_no_writable_reading_fails_closed(
    value: str, target: ConversionScript, letter: str
) -> None:
    with pytest.raises(UnsupportedQueryError, match=letter):
        convert_script(value, target=target, source=S.CAL_CODE, strict=True)


def test_syriac_emphatic_p_is_kept() -> None:
    assert _candidates("ܧܠܘܣ", S.CAL_CODE) == [["Plws"]]
    assert _candidates("Plws", S.SYRIAC) == [["ܧܠܘܣ"]]
    assert _candidates("Plws", S.UNICODE_TRANSLITERATION) == [["ṗlws"]]


def test_syriac_final_semkath_is_read_but_never_written() -> None:
    # U+0724 SYRIAC LETTER FINAL SEMKATH is semkath; the writer uses U+0723 everywhere.
    assert _candidates("\u0722\u0726\u072b\u0724", S.CAL_CODE) == [["np$s"]]
    assert _candidates("nps", S.SYRIAC) == [["\u0722\u0726\u0723"]]


def test_hebrew_sin_is_written_with_the_sin_dot_as_in_cal_browser_table() -> None:
    assert _candidates("&lm", S.HEBREW) == [["שׂלם"]]
    assert _candidates("$lm", S.HEBREW) == [["שלם"]]


def test_dotless_dalath_rish_gives_both_hebrew_letters() -> None:
    assert _candidates("ܖܢ", S.HEBREW) == [["דן", "רן"]]


def test_hatran_daleth_resh_merges_daleth_and_resh() -> None:
    assert _candidates("dr", S.HATRAN) == [["𐣣𐣣"]]
    assert _candidates("𐣣𐣣", S.HEBREW) == [["דד", "דר", "רד", "רר"]]


def test_hebrew_final_letters_only_at_word_end_and_before_compound_joiner() -> None:
    assert _candidates("kmnpc ckpnm", S.HEBREW) == [["כמנפץ"], ["צכפנם"]]
    assert _candidates("br@mwt)", S.HEBREW) == [["בר מותא"]]
    assert _candidates("bn@)dm", S.HEBREW) == [["בן אדם"]]


def test_compound_joiner_is_a_space_outside_cal_code() -> None:
    assert _candidates("br@mwt)", S.UNICODE_TRANSLITERATION) == [["br mwtˀ"]]
    assert _candidates("br@mwt)", S.CAL_CODE) == [["br@mwt)"]]


def test_bound_form_marker_stays_in_cal_code_and_transliteration_only() -> None:
    assert _candidates("w_", S.UNICODE_TRANSLITERATION) == [["w_"]]
    with pytest.raises(UnsupportedQueryError, match="bound-form"):
        convert_script("w_", target=S.HEBREW, strict=True)


def test_palmyrene_and_nabataean_final_forms_are_candidates_at_word_end() -> None:
    assert _candidates("mn nm", S.PALMYRENE) == [["𐡬𐡮", "𐡬𐡭"], ["𐡮𐡬"]]
    result = convert_script("mlk", target=S.NABATAEAN)
    assert result.words[0].candidates == ("𐢓𐢑𐢏", "𐢓𐢑𐢎")
    assert [item.to_dict() for item in result.words[0].target_ambiguities] == [
        {"cal_code_index": 2, "cal_code": "k", "outputs": ["𐢏", "𐢎"]}
    ]


def test_paleo_hebrew_is_the_phoenician_block_and_its_shin_is_ambiguous() -> None:
    result = convert_script("𐤔𐤋𐤌 𐤌𐤋𐤊", target=S.CAL_CODE)

    assert result.source is S.PALEO_HEBREW
    assert [word.candidates for word in result.words] == [("$lm", "&lm"), ("mlk",)]
    assert _candidates("mlk", S.PALEO_HEBREW) == [["𐤌𐤋𐤊"]]
    assert _candidates("𐤔𐤋𐤌", S.HEBREW) == [["שלם", "שׂלם"]]


def test_paleo_hebrew_rejects_word_separator_and_numbers() -> None:
    for value in ("𐤌\U0001091f𐤋", "𐤌\U00010916"):
        with pytest.raises(UnsupportedQueryError, match="Phoenician-block letters"):
            convert_script(value, target=S.CAL_CODE, strict=True)


@pytest.mark.parametrize(
    ("style", "expected"),
    [("cal_browser", "ˀbˁ"), ("cal_text", "ʾbʿ"), ("ipa", "ʔbʕ")],
)
def test_transliteration_styles_differ_only_in_aleph_and_ayin(style: str, expected: str) -> None:
    result = convert_script(
        ")b(", target=S.UNICODE_TRANSLITERATION, transliteration_style=TransliterationStyle(style)
    )
    assert result.words[0].candidates == (expected,)
    assert result.transliteration_style == style


def test_default_transliteration_style_is_cal_browser() -> None:
    result = convert_script("אב", target=S.UNICODE_TRANSLITERATION)

    assert result.transliteration_style is TransliterationStyle.CAL_BROWSER
    assert result.words[0].candidates == ("ˀb",)


# --- fail-closed input -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("qaAbEl", "more than one vowel"),
        ("m$abamarai", "mandaic_cal_code"),
        ("Dhiia", "Mandaic letters"),
        ("mlk[", "editorial"),
        ("מִצְוֹת", "consonantal waw"),
        ("ܡܰܠܟܳܐ", "Syriac"),
    ],
)
def test_vowels_marks_and_editorial_signs_fail_closed(value: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        convert_script(value, target=S.HEBREW, strict=True)


def test_mandaic_transliteration_needs_an_explicit_source() -> None:
    with pytest.raises(UnsupportedQueryError, match="mandaic_transliteration"):
        convert_script("kušṭa", target=S.MANDAIC, strict=True)


def test_source_only_scripts_cannot_be_targets() -> None:
    for target in (S.MANDAIC_CAL_CODE, S.MANDAIC_TRANSLITERATION):
        with pytest.raises(UnsupportedQueryError, match="source only"):
            convert_script("mlk", target=target, strict=True)


def test_transliteration_style_needs_transliteration_target() -> None:
    with pytest.raises(UnsupportedQueryError, match="transliteration_style"):
        convert_script(
            "mlk", target=S.HEBREW, transliteration_style=TransliterationStyle.IPA, strict=True
        )


def test_mixed_scripts_are_rejected() -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script("מלך ܡܠܟ", target=S.CAL_CODE, strict=True)
    with pytest.raises(UnsupportedQueryError):
        convert_script("𐤌𐤋𐤊 מלך", target=S.CAL_CODE, strict=True)


def test_candidate_bound_is_an_error_not_a_truncation() -> None:
    with pytest.raises(ConversionExpansionError):
        convert_script("𐣣𐣣𐣣𐣣𐣣𐣣", target=S.HEBREW, strict=True)


def test_explicit_source_validates_rather_than_coerces() -> None:
    with pytest.raises(UnsupportedQueryError):
        convert_script("mlk", target=S.CAL_CODE, source=S.HEBREW, strict=True)


# --- every pair -------------------------------------------------------------------------------

_SCRIPTS = (
    S.CAL_CODE,
    S.UNICODE_TRANSLITERATION,
    S.HEBREW,
    S.SYRIAC,
    S.PALEO_HEBREW,
    S.IMPERIAL_ARAMAIC,
    S.PALMYRENE,
    S.NABATAEAN,
    S.HATRAN,
    S.SAMARITAN,
    S.MANDAIC,
)


@pytest.mark.parametrize(("first", "second"), list(product(_SCRIPTS, _SCRIPTS)))
def test_every_pair_round_trips_shared_consonants(
    first: ConversionScript, second: ConversionScript
) -> None:
    # Every script writes these letters, so the CAL code must be among the readings that
    # come back. Shin is ambiguous in Hebrew, Paleo-Hebrew and Samaritan, so a candidate may
    # read back as sin only; the original must still be among all readings.
    word = "bgzTklmns(pqt$"
    for a in convert_script(word, target=first, source=S.CAL_CODE).words[0].candidates:
        back: set[str] = set()
        for b in convert_script(a, target=second, source=first).words[0].candidates:
            back.update(convert_script(b, target=S.CAL_CODE, source=second).words[0].candidates)
        assert word in back, (first, a, second, back)


_TABLES = [
    (S.HEBREW, _HEBREW),
    (S.HEBREW, _HEBREW_FINAL),
    (S.SYRIAC, _SYRIAC),
    (S.PALEO_HEBREW, _PALEO_HEBREW),
    (S.IMPERIAL_ARAMAIC, _IMPERIAL_ARAMAIC),
    (S.PALMYRENE, _PALMYRENE),
    (S.PALMYRENE, _PALMYRENE_FINAL),
    (S.NABATAEAN, _NABATAEAN),
    (S.NABATAEAN, _NABATAEAN_FINAL),
    (S.HATRAN, _HATRAN),
    (S.SAMARITAN, _SAMARITAN),
    (S.MANDAIC, _MANDAIC),
]


@pytest.mark.parametrize(("script", "table"), _TABLES)
def test_every_renderer_character_reads_back_as_its_letter(
    script: ConversionScript, table: dict[str, str]
) -> None:
    for letter, char in table.items():
        read = convert_script(char, target=S.CAL_CODE, source=script).words[0]
        assert letter.split(":", 1)[-1] in read.candidates, (script, letter, char, read)


# --- MCP tool ---------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_mcp_tool_is_local_only_and_labelled(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError("cal_convert_script must stay local-only")

    monkeypatch.setattr(socket.socket, "connect", deny_connect)
    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        response = await client.call_tool(
            "cal_convert_script", {"value": "שלם", "target": "syriac"}
        )

    assert response.structured_content == {
        "original": "שלם",
        "source": "hebrew",
        "target": "syriac",
        "transliteration_style": None,
        "complete": True,
        "local_conversion": True,
        "notice": LOCAL_CONVERSION_NOTICE,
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
                        "reason": "CAL `&` (sin) has no letter in Syriac "
                        "(CAL's lexicon browser table gives sin no Syriac letter)",
                    }
                ],
                "omitted": [],
                "error": None,
            }
        ],
    }
    assert "not CAL's rendering" in LOCAL_CONVERSION_NOTICE


@pytest.mark.anyio
async def test_mcp_tool_reports_invalid_input() -> None:
    from cal_mcp.server import mcp

    async with Client(mcp, raise_exceptions=True) as client:
        response = await client.call_tool(
            "cal_convert_script",
            {"value": "&lm", "target": "syriac", "source": "cal_code"},
        )

    assert response.is_error is True
    assert response.structured_content is not None
    error = response.structured_content["error"]
    assert error["kind"] == "invalid_input"
    assert error["operation"] == "cal_convert_script"


@pytest.mark.parametrize("value", ["mlk@", "@mlk", "m@@lk", "mlk@%", "mA@+"])
def test_compound_joiner_must_join_two_parts(value: str) -> None:
    with pytest.raises(UnsupportedQueryError, match="compound joiner"):
        convert_script(value, target=S.HEBREW, strict=True)


def test_syriac_diacritics_are_not_called_editorial_signs() -> None:
    with pytest.raises(UnsupportedQueryError, match="diacritic, punctuation or editorial sign"):
        convert_script("ml~k", target=S.SYRIAC, strict=True)
    # `.` is named for both its readings (#418).
    with pytest.raises(UnsupportedQueryError, match="supralinear point"):
        convert_script("ml.k", target=S.SYRIAC, strict=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"target": "bogus"},
        {"target": "hebrew", "source": "bogus"},
        {"target": "unicode_transliteration", "transliteration_style": "bogus"},
    ],
)
def test_unknown_script_or_style_is_an_unsupported_query(kwargs: dict[str, str]) -> None:
    with pytest.raises(UnsupportedQueryError, match="bogus"):
        convert_script("mlk", **kwargs, strict=True)  # type: ignore[arg-type]


# --- Text from outside CAL (R-113) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # ETCBC's BHSA writes a proclitic as a word of its own, always with the ordinary
        # letter (Ezra 4:13 begins `כְּ` + `עַן`; R-113).
        ("k", "כ"),
        ("m", "מ"),
        ("n", "נ"),
        ("p", "פ"),
        ("c", "צ"),
        ("כ", "כ"),
        # A longer word still ends in a final letter, and so does a longer part of a compound.
        ("mn", "מן"),
        ("k@mn", "כ מן"),
        ("mn@k", "מן כ"),
    ],
)
def test_one_letter_hebrew_word_keeps_the_ordinary_letter(value: str, expected: str) -> None:
    assert _candidates(value, S.HEBREW) == [[expected]]


def test_one_letter_nabataean_and_palmyrene_words_still_offer_both_forms() -> None:
    assert _candidates("n", S.NABATAEAN) == [["\U00010895", "\U00010894"]]
    assert _candidates("n", S.PALMYRENE) == [["\U0001086e", "\U0001086d"]]


@pytest.mark.parametrize(
    ("value", "character"),
    [
        ("ܗ̣ܘ", "U+0323 COMBINING DOT BELOW in ܗ̣ܘ"),
        ("ܡ̇ܠܟܐ", "U+0307 COMBINING DOT ABOVE in ܡ̇ܠܟܐ"),
        ("ܡܰܠܟܐ", "U+0730 SYRIAC PTHAHA ABOVE in ܡܰܠܟܐ"),  # SEDRA's West Syriac vowels
        ("ܡܠܟܐ܆", "U+0706 SYRIAC COLON SKEWED LEFT in ܡܠܟܐ܆"),
        ("ܒܒܝܬ-ܠܚܡ", "U+002D HYPHEN-MINUS in ܒܒܝܬ-ܠܚܡ"),  # SyrNT compounds
        ("דמלכא,", "U+002C COMMA in דמלכא,"),  # Sefaria's running text
        ("𐡀𐡗", "U+10857 IMPERIAL ARAMAIC SECTION SIGN"),
        ("𐡠𐡷", "U+10877 PALMYRENE LEFT-POINTING FLEURON"),
        ("𐢀𐢧", "U+108A7 NABATAEAN NUMBER ONE"),
        ("𐣠𐣻", "U+108FB HATRAN NUMBER ONE"),
        ("ࠀࠖ", "U+0816 SAMARITAN MARK IN"),
        ("ࡀ࡙", "U+0859 MANDAIC AFFRICATION MARK"),
        ("—", "U+2014 EM DASH"),
        ("BR>CJT", "BR>CJT has capital letters only, as in ETCBC's"),
        ("br>Cjt", "U+0043 LATIN CAPITAL LETTER C in br>Cjt"),
        # One foreign character in CAL code: that character is named, not the first CAL symbol.
        (")mr\u2019", "U+2019 RIGHT SINGLE QUOTATION MARK in )mr\u2019"),
        ("$lmʾ", "U+0024 DOLLAR SIGN in $lmʾ"),  # CAL code mixed with transliteration
        # CAL's bound-form underscore does not belong in a script.
        ("ܡ_ܠ", "U+005F LOW LINE in ܡ_ܠ"),
        ("מ_ל", "U+005F LOW LINE in מ_ל"),
        ("𐡀_𐡁", "U+005F LOW LINE in 𐡀_𐡁"),
        ("𐡠_𐡡", "U+005F LOW LINE in 𐡠_𐡡"),
        ("𐢀_𐢂", "U+005F LOW LINE in 𐢀_𐢂"),
        ("𐣠_𐣡", "U+005F LOW LINE in 𐣠_𐣡"),
        ("ࠀ_ࠁ", "U+005F LOW LINE in ࠀ_ࠁ"),
        ("ࡀ_ࡁ", "U+005F LOW LINE in ࡀ_ࡁ"),
        ("רב״י", "U+05F4 HEBREW PUNCTUATION GERSHAYIM in רב״י"),
    ],
)
def test_refusal_names_the_character(value: str, character: str) -> None:
    with pytest.raises(UnsupportedQueryError) as error:
        convert_script(value, target=S.HEBREW, strict=True)
    assert character in str(error.value)


@pytest.mark.parametrize("read", [convert_to_cal_code, normalize_query])
def test_every_reader_names_the_foreign_character(read: Callable[[str], object]) -> None:
    for value in ("$lm\u00a0mlk", "ܡܠܟ\u00a0ܐ"):
        with pytest.raises(UnsupportedQueryError, match=r"U\+00A0 NO-BREAK SPACE"):
            read(value)


def test_refused_syriac_marks_suggest_the_bare_word_without_applying_it() -> None:
    for word in ("ܡ݀ܠܟܐ", "ܡܰܠܟܐ"):
        with pytest.raises(UnsupportedQueryError, match="Without its marks the word is ܡܠܟܐ,"):
            convert_script(word, target=S.HEBREW, strict=True)


@pytest.mark.parametrize(
    "value",
    [
        "ܡܠܟ̈ܐ܆",  # still refused without its mark
        "ܡܠܟܐ \u0308",  # a stray mark: nothing is left without it
        "ܖ̇ܒܐ",  # the dot makes the letter a rish
        "ܐܑܒ",  # superscript alaph is a letter
    ],
)
def test_no_bare_word_is_suggested_where_a_mark_carries_a_letter(value: str) -> None:
    with pytest.raises(UnsupportedQueryError) as error:
        convert_script(value, target=S.HEBREW, strict=True)
    assert "Without its marks" not in str(error.value)


def test_input_without_a_letter_of_its_script_says_so() -> None:
    with pytest.raises(UnsupportedQueryError, match="it has no Hebrew letter"):
        convert_script("׃", target=S.CAL_CODE, strict=True)
    with pytest.raises(UnsupportedQueryError, match="it has no Syriac letter"):
        convert_script("܀", target=S.CAL_CODE, strict=True)
