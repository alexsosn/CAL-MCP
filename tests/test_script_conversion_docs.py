"""The examples and tables of the script conversion page are what the tool returns."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cal_mcp.script_conversion import ConversionScript, convert_script

S = ConversionScript
PAGE = (Path(__file__).parents[1] / "docs" / "tools" / "script-conversion.md").read_text(
    encoding="utf-8"
)


def _table(heading: str) -> list[list[str]]:
    """The cells of the table whose first row starts with ``heading``, without its header."""

    rows = PAGE[PAGE.index(heading) :].split("\n\n")[0].splitlines()[2:]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]


def test_examples_table() -> None:
    rows = _table("| Input | `target` | Result |")
    assert len(rows) == 6
    for typed, target, written in rows:
        result = convert_script(typed.strip("`"), target=S(target.strip("`")))
        (word,) = result.words
        assert word.candidates == (written,), (typed, target)
        assert word.error is None
    # The last example's sin reading is reported, as the text under the table says.
    assert convert_script("שלם", target=S.SYRIAC).words[0].unconvertible


def test_json_examples() -> None:
    whole, part = re.findall(r"```json\n(.*?)```", PAGE, re.DOTALL)
    expected = json.loads(whole)
    assert convert_script(expected["original"], target=S.SYRIAC).to_dict() == expected
    expected = json.loads("{" + part + "}")
    result = convert_script(expected["words"][0]["original"], target=S.CAL_CODE).to_dict()
    assert {key: result[key] for key in expected} == expected


def test_vowel_table() -> None:
    rows = _table("| CAL code | Vowel or sign | Hebrew |")
    assert len(rows) == 14
    for codes, _name, hebrew in rows:
        (point,) = re.findall(r"U\+([0-9A-F]{4})", hebrew)
        for code in re.findall(r"`([^`]+)`", codes):
            result = convert_script(f"b{code}", target=S.HEBREW, source=S.CAL_CODE, strict=True)
            written = result.words[0].candidates[0]
            assert written.endswith(chr(int(point, 16))), (code, written)
            assert ("ו" in written) == ("waw" in hebrew)


def test_table_of_the_ascii_codes() -> None:
    header = "| | מלכא | תפת | aleph | ayin | ḥeth | ṭeth | yodh | ṣade | shin | waw |"
    cal, *others = _table(header)
    for sources, *cells in others:
        for source in re.findall(r"`([^`]+)`", sources):
            for typed, expected in zip(cells, cal[1:], strict=True):
                result = convert_script(
                    typed.strip("`"), target=S.CAL_CODE, source=S(source), strict=True
                )
                assert result.words[0].candidates == (expected.strip("`"),)


@pytest.mark.parametrize("script", list(S))
def test_table_of_scripts_names_every_value(script: ConversionScript) -> None:
    assert f"| `{script.value}` | yes |" in PAGE
