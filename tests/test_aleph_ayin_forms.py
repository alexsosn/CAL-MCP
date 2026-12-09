"""Every aleph and ayin form a researcher may type (#412, R-109).

CAL's own pages write aleph and ayin two ways: its lexicon browser table uses ``ˀ ˁ``
(U+02C0, U+02C1) and its transliterated text pages use ``ʾ ʿ`` (U+02BE, U+02BF). IPA
writes ``ʔ ʕ`` (U+0294, U+0295). Unicode's NamesList calls U+02C0 and U+02C1
typographical alternates of U+02BE and U+02BF.
"""

from __future__ import annotations

import unicodedata
from datetime import UTC, datetime

import pytest

from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.lexicon import LexiconLookupService
from cal_mcp.normalization import (
    CalCodeConversionStrategy,
    InputRepresentation,
    NormalizationStrategy,
    UnsupportedQueryError,
    convert_to_cal_code,
    normalize_query,
)

ALEPH_FORMS = ("ʔ", "ʾ", "ˀ")  # ʔ ʾ ˀ
AYIN_FORMS = ("ʕ", "ʿ", "ˁ")  # ʕ ʿ ˁ


@pytest.mark.parametrize("aleph", ALEPH_FORMS)
def test_every_aleph_form_converts_to_cal_aleph(aleph: str) -> None:
    result = convert_to_cal_code(f"mr{aleph}")

    assert result.representation is InputRepresentation.UNICODE_TRANSLITERATION
    assert result.strategy is CalCodeConversionStrategy.UNICODE_TRANSLITERATION_TO_CAL_CODE
    assert result.words[0].candidates == ("mr)",)
    assert result.words[0].original == f"mr{aleph}"


@pytest.mark.parametrize("ayin", AYIN_FORMS)
def test_every_ayin_form_converts_to_cal_ayin(ayin: str) -> None:
    result = convert_to_cal_code(f"{ayin}bd")

    assert result.words[0].candidates == ("(bd",)


def test_cal_text_page_transliteration_converts_as_cal_writes_it() -> None:
    # CAL's own transliteration of Tel Dan line 03 (fixture
    # text_page_tel_dan_13250_transliteration_current.html; R-108).
    result = convert_to_cal_code("wyškb ʾby wyʿl mlk")

    assert [word.candidates for word in result.words] == [
        ("wy$kb",),
        (")by",),
        ("wy(l",),
        ("mlk",),
    ]


def test_explicit_transliteration_override_accepts_every_form() -> None:
    result = convert_to_cal_code(
        "ʔʾˀ ʕʿˁ",
        representation=InputRepresentation.UNICODE_TRANSLITERATION,
    )

    assert [word.candidates for word in result.words] == [(")))",), ("(((",)]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("šlm", "$lm"),  # s + COMBINING CARON
        ("ḥṭ", "xT"),  # h + DOT BELOW, t + DOT BELOW
        ("ś", "&"),  # s + COMBINING ACUTE
        ("ṗṣ", "Pc"),  # p + DOT ABOVE, s + DOT BELOW
    ],
)
def test_decomposed_transliteration_converts_like_composed(value: str, expected: str) -> None:
    result = convert_to_cal_code(value)

    assert result.words[0].candidates == (expected,)
    # The caller's own spelling is kept, not the composed one.
    assert result.words[0].original == value
    assert result.original == value


@pytest.mark.parametrize("aleph", ("ʔ", "ʾ"))
def test_lexicon_query_uses_cal_browser_aleph(aleph: str) -> None:
    query = normalize_query(f"mr{aleph}")

    assert query.original == f"mr{aleph}"
    assert query.normalized == "mrˀ"
    assert query.representation is InputRepresentation.UNICODE_TRANSLITERATION
    assert query.strategy is NormalizationStrategy.UNICODE_TRANSLITERATION_CANONICAL


@pytest.mark.parametrize("ayin", ("ʕ", "ʿ"))
def test_lexicon_query_uses_cal_browser_ayin(ayin: str) -> None:
    query = normalize_query(f"{ayin}bd")

    assert query.normalized == "ˁbd"
    assert query.strategy is NormalizationStrategy.UNICODE_TRANSLITERATION_CANONICAL


def test_lexicon_query_composes_decomposed_transliteration() -> None:
    query = normalize_query("šlm")

    assert query.normalized == "šlm"
    assert query.strategy is NormalizationStrategy.UNICODE_TRANSLITERATION_CANONICAL


@pytest.mark.parametrize("value", ["mrˀ", "šlm", "ˁbd ḥṭṗṣś"])
def test_cal_browser_transliteration_still_passes_through(value: str) -> None:
    query = normalize_query(value)

    assert query.normalized == value
    assert query.strategy is NormalizationStrategy.PASS_THROUGH


def _browse_response(request: CalRequest) -> CalResponse:
    return CalResponse(
        status_code=200,
        url="https://cal.huc.edu/browseSKEYheaders.php",
        body=b"<html><body>No matching lexical entries were found</body></html>",
        content_type="text/html; charset=UTF-8",
        retrieved_at=datetime(2026, 12, 9, tzinfo=UTC),
    )


async def _lookup_requests(value: str) -> list[tuple[str, tuple[tuple[str, str], ...]]]:
    requests: list[CalRequest] = []

    async def transport(request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        requests.append(request)
        return _browse_response(request)

    client = CalHttpClient(transport=transport)
    try:
        await LexiconLookupService(client).lookup(value)
    finally:
        await client.aclose()
    return [(request.path, tuple(request.params)) for request in requests]


@pytest.mark.anyio
@pytest.mark.parametrize("aleph", ("ʔ", "ʾ"))
async def test_lexicon_lookup_sends_cal_the_documented_aleph(aleph: str) -> None:
    assert await _lookup_requests(f"mr{aleph}") == await _lookup_requests("mrˀ")


VOWEL_MARK_FORMS = (
    ("ả", "aleph"),  # ả
    ("ỉ", "aleph"),  # ỉ
    ("ủ", "aleph"),  # ủ
    ("e͗", "aleph"),  # e͗
    ("o͗", "aleph"),  # o͗
    ("a͑", "ayin"),  # a͑
    ("i͑", "ayin"),  # i͑
    ("u͑", "ayin"),  # u͑
    ("e͑", "ayin"),  # e͑
    ("o͑", "ayin"),  # o͑
)


@pytest.mark.parametrize(("form", "mark"), VOWEL_MARK_FORMS)
@pytest.mark.parametrize("normal_form", ["NFC", "NFD"])
def test_vowel_with_aleph_or_ayin_mark_fails_closed_and_says_what_it_is(
    form: str, mark: str, normal_form: str
) -> None:
    value = unicodedata.normalize(normal_form, f"mlk{form}")

    with pytest.raises(UnsupportedQueryError) as raised:
        convert_to_cal_code(value)

    message = str(raised.value)
    assert mark in message
    assert "vowel" in message
    assert unicodedata.normalize("NFC", form) in message


@pytest.mark.parametrize(("form", "mark"), VOWEL_MARK_FORMS)
def test_vowel_mark_message_also_under_explicit_override_and_lookup(form: str, mark: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=mark):
        convert_to_cal_code(form, representation=InputRepresentation.UNICODE_TRANSLITERATION)
    with pytest.raises(UnsupportedQueryError, match=mark):
        normalize_query(form)


@pytest.mark.parametrize("value", ["ẻ", "ỏ", "a͗", "ʼ", "ʻ"])
def test_other_marks_and_apostrophes_stay_unsupported(value: str) -> None:
    # Not evidenced as aleph or ayin forms: ẻ, ỏ, a͗ and the modifier apostrophes.
    with pytest.raises(UnsupportedQueryError):
        convert_to_cal_code(f"mlk{value}")
