"""ETCBC's and SEDRA's ASCII codes, transcribed to Unicode for script conversion (#423, D-038).

The tables are ETCBC's own (R-115): Text-Fabric's ``hebrew_mapping`` and ``syriac_mapping``, and the
SEDRA table of the SyrNT corpus. The result is read like any other Hebrew or Syriac text, so this
module decides nothing about CAL code.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field

from cal_mcp.normalization import UnsupportedQueryError

# Stands in the Unicode text for a sign that has no Unicode character. The readers leave it out,
# and the caller reports the typed sign in its place.
LEFT_OUT = "\u034f"
# The same for a sign that ends a word. Between two letters the readers refuse this one, because
# two words would be joined.
_LEFT_OUT_AT_THE_END = "/"
_UNICODE_SCRIPTS = "\u0590-\u05ff\u0700-\u074f\ufb1d-\ufb4f"


@dataclass(frozen=True, slots=True)
class AsciiCode:
    name: str
    signs: Mapping[str, str]  # an empty string joins what stands around the sign
    # One sign of the code. Anything that has no entry in a table stays as typed.
    pattern: re.Pattern[str] = re.compile(".", re.DOTALL)
    left_out: Mapping[str, str] = field(default_factory=dict)  # sign, and why it has no character
    ends_word: frozenset[str] = frozenset()  # those signs in ``left_out`` that only end a word
    # A character that shows that the text is in another code.
    foreign: re.Pattern[str] = re.compile(f"[{_UNICODE_SCRIPTS}]")


@dataclass(frozen=True, slots=True)
class Transcription:
    text: str
    places: tuple[tuple[int, int], ...]  # where each character of ``text`` was typed: start, end


def transcribe(value: str, code: AsciiCode, *, strict: bool) -> Transcription:
    """Write ``value`` in Unicode. With ``strict`` a sign without a character is refused."""

    if foreign := code.foreign.search(value):
        raise UnsupportedQueryError(f"the text has `{foreign[0]}`, so it is not {code.name}")
    text: list[str] = []
    places: list[tuple[int, int]] = []
    for match in code.pattern.finditer(value):
        sign = match[0]
        if strict and sign in code.left_out:
            word = re.split(r"\s", value[: match.start()])[-1] + value[match.start() :].split()[0]
            raise UnsupportedQueryError(
                f"`{sign}` in {word} is not converted: {code.left_out[sign]}"
            )
        if sign in code.left_out:
            characters = _LEFT_OUT_AT_THE_END if sign in code.ends_word else LEFT_OUT
        else:
            characters = code.signs.get(sign, sign)
        text.append(characters)
        places.extend([match.span()] * len(characters))
    if not any(unicodedata.category(char) == "Lo" for characters in text for char in characters):
        raise UnsupportedQueryError(f"the text has no letter of {code.name}")
    return Transcription("".join(text), tuple(places))


_ETCBC_LETTERS = ">BGDHWZXVJKLMNS<PYQRT"
_LEXEME_MARKERS = "/[="
_LEXEME_MARKER = "it marks the part of speech or a homograph in an ETCBC lexeme"
_LETTER_SIZE = "it marks a large, small or suspended letter"

ETCBC_HEBREW = AsciiCode(
    name="ETCBC's transcription of Hebrew",
    # A row of dots is an ellipsis, as in ETCBC's Targum corpus, and not a dagesh.
    pattern=re.compile(r":[AE@]|\.\.+(?![cf])|\.[cf]|[0-9][0-9]|.", re.DOTALL),
    signs={
        **dict(zip(_ETCBC_LETTERS, "אבגדהוזחטיכלמנסעפצקרת", strict=True)),
        **{"k": "ך", "m": "ם", "n": "ן", "p": "ף", "y": "ץ"},
        **{"#": "ש", "C": "ש\u05c1", "F": "ש\u05c2", ".c": "\u05c1", ".f": "\u05c2"},
        # Vowels and dagesh.
        **{":": "\u05b0", ":E": "\u05b1", ":A": "\u05b2", ":@": "\u05b3"},
        **{"I": "\u05b4", ";": "\u05b5", "E": "\u05b6", "A": "\u05b7", "@": "\u05b8"},
        **{"O": "\u05b9", "U": "\u05bb", ".": "\u05bc"},
        # Between words: `_` is a space inside a lexeme, `-` joins the parts of a written word.
        **{"_": " ", "-": "", "&": "\u05be", "00": "\u05c3", "05": "\u05c0"},
        **{",": "\u05bf", "'": "\u05f3", '"': "\u05f4"},
        **{"ñ": "\u05c6", "Ñ": "\u05c6", "52": "\u05c4", "53": "\u05c5"},
        **dict.fromkeys(("25", "35", "45", "75", "95"), "\u05bd"),
        # Accents.
        **{"92": "\u0591", "01": "\u0592", "65": "\u0593", "80": "\u0594", "85": "\u0595"},
        **{"73": "\u0596", "81": "\u0597", "82": "\u0598", "03": "\u0599", "10": "\u059a"},
        **{"91": "\u059b", "61": "\u059c", "11": "\u059d", "62": "\u059e", "84": "\u059f"},
        **{"14": "\u05a0", "44": "\u05a0", "83": "\u05a1", "74": "\u05a3", "70": "\u05a4"},
        **{"71": "\u05a5", "72": "\u05a6", "94": "\u05a7", "63": "\u05a8", "33": "\u05a8"},
        **{"04": "\u05a9", "24": "\u05a9", "93": "\u05aa", "60": "\u05ab", "64": "\u05ac"},
        **{"13": "\u05ad", "02": "\u05ae"},
        # In Text-Fabric's table since 13.1.2: all 195 words with it in BHSA 2021 have U+05A2.
        "97": "\u05a2",
    },
    left_out={
        **dict.fromkeys(_LEXEME_MARKERS, _LEXEME_MARKER),
        **dict.fromkeys(("55", "56", "57"), _LETTER_SIZE),
        # Text-Fabric's table has U+05AF, but the corpus's Unicode text leaves it out.
        "*": "it marks a ketiv, a word as written where another is read",
    },
    ends_word=frozenset(_LEXEME_MARKERS),
)

ETCBC_SYRIAC = AsciiCode(
    name="ETCBC's transcription of Syriac",
    pattern=re.compile(r"[AE@IU][12]?|=[.#:^/\\]|[\^#][!:\\]|.", re.DOTALL),
    signs={
        **dict(zip(_ETCBC_LETTERS + "C", "ܐܒܓܕܗܘܙܚܛܝܟܠܡܢܣܥܦܨܩܪܬܫ", strict=True)),
        **{'"': "\u0308", "#": "\u0323", "^": "\u0307", "^!": "\u0743"},
        **{"A": "\u0733", "A1": "\u0734", "A2": "\u0735", "O": "\u073f"},
        **{"@": "\u0730", "@1": "\u0731", "@2": "\u0732"},
        **{"E": "\u0736", "E1": "\u0737", "E2": "\u0738"},
        **{"I": "\u073a", "I1": "\u073b", "U": "\u073d", "U1": "\u073e"},
        **{"#\\": "\u0709", "=.": ".", "=#": "\u0707", "=/": "\u0707", "=:": ":"},
        **{"=^": "\u0706", "=\\": "\u0706", "^:": "\u0703", "^\\": "\u0708"},
        **{"*": "\u0700", ".": "\u00b7", "_": "\u2014", "o": "\u2022"},
    },
    left_out={":": "it is ETCBC's shewa, which has no Syriac sign"},
)

SEDRA_ASCII = AsciiCode(
    name="SEDRA's ASCII code",
    signs=dict(zip("ABGDHOZKY;CLMNSEI/XRWT", "ܐܒܓܕܗܘܙܚܛܝܟܠܡܢܣܥܦܨܩܪܫܬ", strict=True)),
    left_out={",": "ETCBC's table for SEDRA's code gives it no letter"},
    foreign=re.compile(f"[{_UNICODE_SCRIPTS}<>]"),  # `>` and `<` are ETCBC's aleph and ayin
)

__all__ = [
    "ETCBC_HEBREW",
    "ETCBC_SYRIAC",
    "LEFT_OUT",
    "SEDRA_ASCII",
    "AsciiCode",
    "Transcription",
    "transcribe",
]
