import html
import re
from pathlib import Path

import pytest

from cal_mcp.normalization import UnsupportedQueryError
from cal_mcp.script_conversion import ConversionScript as S
from cal_mcp.script_conversion import convert_script


def words(suffix):
    page = (
        Path(__file__).parent / "fixtures/cal" / f"text_page_philemon_62057{suffix}_current.html"
    ).read_text()
    text = html.unescape(re.sub("<[^>]+>", " ", page)).split("[ai]")[1]
    return text.split()[:10]


def test_philemon_both_directions():
    codes, forms = words(""), words("_syriac")
    assert len(codes) == len(forms) == 10
    for code, form in zip(codes, forms, strict=True):
        assert convert_script(form, target=S.CAL_CODE, strict=True).words[0].candidates == (code,)
        assert convert_script(code, source="syriac_cal_code", target=S.SYRIAC, strict=True).words[
            0
        ].candidates == (form,)


@pytest.mark.parametrize(("form", "code"), [("ܒ݁ܰ", "b.a"), ("ܒ݂ܶ", "b_e"), ("ܒ̈ܳ", "b:A"), ("ܒܺ", "bi")])
def test_points(form, code):
    assert convert_script(form, target=S.CAL_CODE, strict=True).words[0].candidates == (code,)


@pytest.mark.parametrize("word", ["w_", "b..a", "a", "b:aA", "l_", "b_", "b:o", "w_a"])
def test_refuse_unresolved(word):
    with pytest.raises(UnsupportedQueryError):
        convert_script(word, source="syriac_cal_code", target=S.SYRIAC, strict=True)


@pytest.mark.parametrize(("form", "code"), [("ܒܽ݁ܘ", "b.w_"), ("ܒܰ݁", "b.a"), ("ܒܳ̈", "b:A")])
def test_points_order_before_mater(form, code):
    assert convert_script(form, target=S.CAL_CODE, strict=True).words[0].candidates == (code,)


def test_hbasa_on_medial_yodh_cannot_round_trip():
    with pytest.raises(UnsupportedQueryError, match="yodh"):
        convert_script("ܒܝܺ", target=S.CAL_CODE, strict=True)


def test_omissions_identify_source_signs_without_internal_tokens():
    word = convert_script("dye$w_(", source=S.SYRIAC_CAL_CODE, target=S.HEBREW).words[0]
    assert [(s.index, s.character) for s in word.omitted] == [(2, "e"), (5, "_")]
    assert "RBASA ABOVE" in word.omitted[0].name
    assert "ESASA ABOVE" in word.omitted[1].name
    assert all("west:" not in s.name for s in word.omitted)


@pytest.mark.parametrize("word", ["biy", "by:i", "bA:", "ba.", "yi:", "by:ia"])
def test_west_code_cannot_silently_change_spelling(word):
    with pytest.raises(UnsupportedQueryError):
        convert_script(word, source=S.SYRIAC_CAL_CODE, target=S.CAL_CODE, strict=True)


@pytest.mark.parametrize("form", ["ܒ݂", "ܕ݂", "ܟ݂", "ܗ݁"])
def test_unresolved_syriac_context(form):
    with pytest.raises(UnsupportedQueryError):
        convert_script(form, target=S.CAL_CODE, strict=True)


def test_west_source_documented():
    doc = (Path(__file__).parents[1] / "docs/tools/script-conversion.md").read_text()
    assert "syriac_cal_code" in next(
        line for line in doc.splitlines() if line.startswith("- `source`")
    )
    assert "West Syriac" in next(line for line in doc.splitlines() if line.startswith("| SEDRA |"))
