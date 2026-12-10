"""Local, deterministic conversion between CAL's scripts and transliterations (#413, D-034).

Every source is parsed into CAL-code letters by the evidence-backed tables of
``convert_to_cal_code`` (plus Paleo-Hebrew and CAL's Mandaic code and transliteration),
and every target is written by one explicit renderer table. A renderer only writes a
character whose own parse gives back the same letter, so no conversion invents a
correspondence that the input tables do not already make. Nothing here contacts CAL.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import product

from cal_mcp.normalization import (
    _CAL_CODE_ALLOWED,
    _MANDAIC_TO_CAL_CODE,
    _MAX_CANDIDATES_PER_WORD,
    AmbiguousQueryError,
    CalCodeAmbiguity,
    CalCodeConversion,
    ConversionExpansionError,
    InputRepresentation,
    UnsupportedQueryError,
    _describe_character,
    convert_to_cal_code,
)

LOCAL_CONVERSION_NOTICE = (
    "Local conversion by CAL-MCP from its own character tables; this is not CAL's rendering "
    "and no CAL request was made. CAL remains the authority for its texts and lexicon."
)


class ConversionScript(StrEnum):
    """Scripts and transliterations that ``cal_convert_script`` reads or writes."""

    CAL_CODE = "cal_code"
    MANDAIC_CAL_CODE = "mandaic_cal_code"
    UNICODE_TRANSLITERATION = "unicode_transliteration"
    MANDAIC_TRANSLITERATION = "mandaic_transliteration"
    HEBREW = "hebrew"
    SYRIAC = "syriac"
    PALEO_HEBREW = "paleo_hebrew"
    IMPERIAL_ARAMAIC = "imperial_aramaic"
    PALMYRENE = "palmyrene"
    NABATAEAN = "nabataean"
    HATRAN = "hatran"
    SAMARITAN = "samaritan"
    MANDAIC = "mandaic"


# Read only: CAL's Mandaic code and transliteration are never auto-detected, and a Mandaic
# word written to `cal_code` or `unicode_transliteration` already uses CAL's Mandaic letters.
SOURCE_ONLY_SCRIPTS = frozenset(
    {ConversionScript.MANDAIC_CAL_CODE, ConversionScript.MANDAIC_TRANSLITERATION}
)


class TransliterationStyle(StrEnum):
    """How `unicode_transliteration` output writes aleph and ayin (R-109)."""

    CAL_BROWSER = "cal_browser"  # ˀ ˁ, CAL's lexicon browser table
    CAL_TEXT = "cal_text"  # ʾ ʿ, CAL's transliterated text pages
    IPA = "ipa"  # ʔ ʕ


_STYLE_ALEPH_AYIN = {
    TransliterationStyle.CAL_BROWSER: ("ˀ", "ˁ"),
    TransliterationStyle.CAL_TEXT: ("ʾ", "ʿ"),
    TransliterationStyle.IPA: ("ʔ", "ʕ"),
}

# Pivot letters are CAL-code consonants. CAL codes six Mandaic letters with their own
# symbols (prova.html: D = ḏ, H = ẖ, S = ṣ; a, u, i as letters; R-109), so they get
# their own identities instead of being merged into the general letters.
_GENERAL_LETTERS = ")bgdhwzxTyklmns(pPcqr$&t"
_COMPOUND_JOINER = "@"  # CAL's connector inside a compound; space in every other script
_BOUND_FORM = "_"  # CAL's bound-form marker (w_, b_); CAL code and transliteration only
_M_HALQA = "mandaic:a"
_M_USHENNA = "mandaic:u"
_M_AKSA = "mandaic:i"
_M_IT = "mandaic:H"
_M_ASZ = "mandaic:S"
_M_DUSHENNA = "mandaic:D"
_MANDAIC_SPECIFIC = {
    "a": _M_HALQA,
    "u": _M_USHENNA,
    "i": _M_AKSA,
    "H": _M_IT,
    "S": _M_ASZ,
    "D": _M_DUSHENNA,
}
# Letter correspondences of Wikipedia's Mandaic alphabet table (its Hebrew and Syriac
# columns): halqa = א/ܐ, ushenna = ו/ܘ, aksa = י/ܝ, it = ח/ܚ, asz = צ/ܨ. Dushenna has no
# letter of its own in other scripts.
_MANDAIC_TO_GENERAL: dict[str, str | None] = {
    _M_HALQA: ")",
    _M_USHENNA: "w",
    _M_AKSA: "y",
    _M_IT: "x",
    _M_ASZ: "c",
    _M_DUSHENNA: None,
}
_GENERAL_TO_MANDAIC_SPECIFIC = {
    general: mandaic for mandaic, general in _MANDAIC_TO_GENERAL.items() if general
}

# CAL's Jewish Aramaic vowel codes (prova.html) and the Unicode Hebrew point of the same name
# (R-111). Each is one-to-one. šureq `U` and plene holem `O` stand for a waw with a point, as
# CAL's own Hebrew renders them (R-112).
_VOWEL_PREFIX = "vowel:"
_VOWEL_NAMES = {
    "a": "pataḥ",
    "A": "qameṣ",
    "e": "seghol",
    "E": "ṣere",
    "i": "ḥireq",
    "u": "qibbuṣ",
    "o": "holem",
    "U": "šureq",
    "O": "plene holem",
    ":": "shewa",
    ":a": "ḥaṭef pataḥ",
    ":e": "ḥaṭef seghol",
    ":o": "ḥaṭef qameṣ",
}
_VOWEL_LETTERS = {"U": "וּ", "O": "וֹ"}  # waw with dagesh / with holam
_VOWEL_LETTER_TOKENS = frozenset(_VOWEL_PREFIX + code for code in _VOWEL_LETTERS)
# CAL's text pages write word-final kaph, mem and nun as K, M, N (R-112).
_FINAL_CAPITALS = {"K": "k", "M": "m", "N": "n"}
_CONSONANTS = frozenset(_GENERAL_LETTERS) | frozenset(_FINAL_CAPITALS)
_LOWERED_FINAL_CAPITALS = str.maketrans(_FINAL_CAPITALS)
# `.` right after a consonant is dagesh or mappiq in CAL's Jewish Aramaic texts (R-112);
# prova.html lists it among the Syriac diacritics as the supralinear point.
_DAGESH = "jewish:dagesh"
_SUPRALINEAR_POINT = "syriac:supralinear point"
_HEBREW_POINTS = {
    "a": "\u05b7",  # HEBREW POINT PATAH
    "A": "\u05b8",  # HEBREW POINT QAMATS
    "e": "\u05b6",  # HEBREW POINT SEGOL
    "E": "\u05b5",  # HEBREW POINT TSERE
    "i": "\u05b4",  # HEBREW POINT HIRIQ
    "u": "\u05bb",  # HEBREW POINT QUBUTS
    "o": "\u05b9",  # HEBREW POINT HOLAM
    ":": "\u05b0",  # HEBREW POINT SHEVA
    ":a": "\u05b2",  # HEBREW POINT HATAF PATAH
    ":e": "\u05b1",  # HEBREW POINT HATAF SEGOL
    ":o": "\u05b3",  # HEBREW POINT HATAF QAMATS
}
_HEBREW_POINT_TO_VOWEL = {point: code for code, point in _HEBREW_POINTS.items()}
_HEBREW_SHIN_SIN_DOTS = frozenset("ׁׂ")
_HEBREW_SHIN_DOT = "ׁ"
_HEBREW_DAGESH = "ּ"  # HEBREW POINT DAGESH OR MAPIQ
_HEBREW_MARK_RANGE = ("֑", "ׇ")  # accents, points and punctuation
_HEBREW_PRESENTATION_RANGE = ("יִ", "ﭏ")
_HEBREW_WAW = "ו"
# prova.html also lists `:` among the Syriac diacritics, as syame.
_SYAME = "syriac:syame"
_SYRIAC_ONLY_DIACRITICS = {"F": "sublinear double point"}
_MANDAIC_CAL_CODE_LETTERS = frozenset("".join(_MANDAIC_TO_CAL_CODE.values()))

_LETTER_NAMES = {
    ")": "aleph",
    "b": "beth",
    "g": "gimel",
    "d": "daleth",
    "h": "he",
    "w": "waw",
    "z": "zayin",
    "x": "heth",
    "T": "teth",
    "y": "yodh",
    "k": "kaph",
    "l": "lamedh",
    "m": "mem",
    "n": "nun",
    "K": "final kaph",
    "M": "final mem",
    "N": "final nun",
    "s": "samekh",
    "(": "ayin",
    "p": "pe",
    "P": "emphatic p",
    "c": "tsade",
    "q": "qoph",
    "r": "resh",
    "$": "shin",
    "&": "sin",
    "t": "taw",
    _M_HALQA: "Mandaic halqa",
    _M_USHENNA: "Mandaic ushenna",
    _M_AKSA: "Mandaic aksa",
    _M_IT: "Mandaic it",
    _M_ASZ: "Mandaic asz",
    _M_DUSHENNA: "Mandaic dushenna",
}


def _letter_label(letter: str) -> str:
    code = letter.split(":", 1)[-1]
    return f"CAL `{code}` ({_LETTER_NAMES[letter]})"


# Renderer tables: letter -> (ordinary form, word-final alternative or None).
_HEBREW = {
    ")": "א",
    "b": "ב",
    "g": "ג",
    "d": "ד",
    "h": "ה",
    "w": "ו",
    "z": "ז",
    "x": "ח",
    "T": "ט",
    "y": "י",
    "k": "כ",
    "l": "ל",
    "m": "מ",
    "n": "נ",
    "s": "ס",
    "(": "ע",
    "p": "פ",
    "c": "צ",
    "q": "ק",
    "r": "ר",
    # CAL's browser table writes shin bare and sin with the sin dot (R-109); CAL's own
    # Hebrew rendering writes shin bare too (`wy$kb` -> וישכב, R-108).
    "$": "ש",
    "&": "שׂ",
    "t": "ת",
}
# Hebrew final letters are written at the end of a word, as CAL's Hebrew rendering does
# (`mlk` -> מלך, `yhk` -> יהך; R-108).
_HEBREW_FINAL = {"k": "ך", "m": "ם", "n": "ן", "p": "ף", "c": "ץ"}

_SYRIAC = {
    ")": "ܐ",
    "b": "ܒ",
    "g": "ܓ",
    "d": "ܕ",
    "h": "ܗ",
    "w": "ܘ",
    "z": "ܙ",
    "x": "ܚ",
    "T": "ܛ",
    "y": "ܝ",
    "k": "ܟ",
    "l": "ܠ",
    "m": "ܡ",
    "n": "ܢ",
    "s": "ܣ",
    "(": "ܥ",
    "p": "ܦ",
    "P": "ܧ",
    "c": "ܨ",
    "q": "ܩ",
    "r": "ܪ",
    "$": "ܫ",
    "t": "ܬ",
}
_PALEO_HEBREW = {
    ")": "\U00010900",
    "b": "\U00010901",
    "g": "\U00010902",
    "d": "\U00010903",
    "h": "\U00010904",
    "w": "\U00010905",
    "z": "\U00010906",
    "x": "\U00010907",
    "T": "\U00010908",
    "y": "\U00010909",
    "k": "\U0001090a",
    "l": "\U0001090b",
    "m": "\U0001090c",
    "n": "\U0001090d",
    "s": "\U0001090e",
    "(": "\U0001090f",
    "p": "\U00010910",
    "c": "\U00010911",
    "q": "\U00010912",
    "r": "\U00010913",
    "$": "\U00010914",
    "&": "\U00010914",
    "t": "\U00010915",
}
# Paleo-Hebrew SHIN writes both shin and sin, as Samaritan SHAN and bare Hebrew ש do.
_PALEO_HEBREW_TO_CAL_CODES: dict[str, tuple[str, ...]] = {}
for _letter, _char in _PALEO_HEBREW.items():
    _PALEO_HEBREW_TO_CAL_CODES.setdefault(_char, ())
    _PALEO_HEBREW_TO_CAL_CODES[_char] += (_letter,)
_PALEO_HEBREW_BLOCK = ("\U00010900", "\U0001091f")

_IMPERIAL_ARAMAIC = {
    ")": "𐡀",
    "b": "𐡁",
    "g": "𐡂",
    "d": "𐡃",
    "h": "𐡄",
    "w": "𐡅",
    "z": "𐡆",
    "x": "𐡇",
    "T": "𐡈",
    "y": "𐡉",
    "k": "𐡊",
    "l": "𐡋",
    "m": "𐡌",
    "n": "𐡍",
    "s": "𐡎",
    "(": "𐡏",
    "p": "𐡐",
    "c": "𐡑",
    "q": "𐡒",
    "r": "𐡓",
    "$": "𐡔",
    "t": "𐡕",
}
_PALMYRENE = {
    ")": "𐡠",
    "b": "𐡡",
    "g": "𐡢",
    "d": "𐡣",
    "h": "𐡤",
    "w": "𐡥",
    "z": "𐡦",
    "x": "𐡧",
    "T": "𐡨",
    "y": "𐡩",
    "k": "𐡪",
    "l": "𐡫",
    "m": "𐡬",
    "n": "\U0001086e",  # PALMYRENE LETTER NUN
    "s": "𐡯",
    "(": "𐡰",
    "p": "𐡱",
    "c": "𐡲",
    "q": "𐡳",
    "r": "𐡴",
    "$": "𐡵",
    "t": "𐡶",
}
_PALMYRENE_FINAL = {"n": "\U0001086d"}  # PALMYRENE LETTER FINAL NUN
_NABATAEAN = {
    ")": "\U00010881",
    "b": "\U00010883",
    "g": "\U00010884",
    "d": "\U00010885",
    "h": "\U00010887",
    "w": "\U00010888",
    "z": "\U00010889",
    "x": "\U0001088a",
    "T": "\U0001088b",
    "y": "\U0001088d",
    "k": "\U0001088f",
    "l": "\U00010891",
    "m": "\U00010893",
    "n": "\U00010895",
    "s": "\U00010896",
    "(": "\U00010897",
    "p": "\U00010898",
    "c": "\U00010899",
    "q": "\U0001089a",
    "r": "\U0001089b",
    "$": "\U0001089d",
    "t": "\U0001089e",
}
_NABATAEAN_FINAL = {
    ")": "\U00010880",
    "b": "\U00010882",
    "h": "\U00010886",
    "y": "\U0001088c",
    "k": "\U0001088e",
    "l": "\U00010890",
    "m": "\U00010892",
    "n": "\U00010894",
    "$": "\U0001089c",
}
_HATRAN = {
    ")": "𐣠",
    "b": "𐣡",
    "g": "𐣢",
    "d": "𐣣",  # DALETH-RESH: Hatran writes daleth and resh with one letter
    "h": "𐣤",
    "w": "𐣥",
    "z": "𐣦",
    "x": "𐣧",
    "T": "𐣨",
    "y": "𐣩",
    "k": "𐣪",
    "l": "𐣫",
    "m": "𐣬",
    "n": "𐣭",
    "s": "𐣮",
    "(": "𐣯",
    "p": "𐣰",
    "c": "𐣱",
    "q": "𐣲",
    "r": "𐣣",
    "$": "𐣴",
    "t": "𐣵",
}
_SAMARITAN = {
    ")": "ࠀ",
    "b": "ࠁ",
    "g": "ࠂ",
    "d": "ࠃ",
    "h": "ࠄ",
    "w": "ࠅ",
    "z": "ࠆ",
    "x": "ࠇ",
    "T": "ࠈ",
    "y": "ࠉ",
    "k": "ࠊ",
    "l": "ࠋ",
    "m": "ࠌ",
    "n": "ࠍ",
    "s": "ࠎ",
    "(": "ࠏ",
    "p": "ࠐ",
    "c": "ࠑ",
    "q": "ࠒ",
    "r": "ࠓ",
    "$": "ࠔ",  # SHAN writes both shin and sin
    "&": "ࠔ",
    "t": "ࠕ",
}
_MANDAIC = {
    "b": "ࡁ",
    "g": "ࡂ",
    "d": "ࡃ",
    "h": "ࡄ",
    "z": "ࡆ",
    "T": "ࡈ",
    "k": "ࡊ",
    "l": "ࡋ",
    "m": "ࡌ",
    "n": "ࡍ",
    "s": "ࡎ",
    "(": "ࡏ",
    "p": "ࡐ",
    "q": "ࡒ",
    "r": "ࡓ",
    "$": "ࡔ",
    "t": "ࡕ",
    _M_HALQA: "ࡀ",
    _M_USHENNA: "ࡅ",
    _M_AKSA: "ࡉ",
    _M_IT: "ࡇ",
    _M_ASZ: "ࡑ",
    _M_DUSHENNA: "ࡖ",
}
_MANDAIC_KAD = "ࡗ"  # Unicode: the kḏ digraph, also written AK + DUSHENNA

_TRANSLITERATION = {
    "x": "ḥ",
    "T": "ṭ",
    "P": "ṗ",
    "c": "ṣ",
    "$": "š",
    "&": "ś",
    # CAL's Mandaic letters: a, u, i as written; D = ḏ, H = ẖ, S = ṣ (prova.html, R-109).
    _M_HALQA: "a",
    _M_USHENNA: "u",
    _M_AKSA: "i",
    _M_IT: "ẖ",
    _M_ASZ: "ṣ",
    _M_DUSHENNA: "ḏ",
}

_MANDAIC_TRANSLITERATION_TO_CAL_CODE = {
    **{letter: letter for letter in "bgdhzklmnspqrt"},
    "a": "a",
    "u": "u",
    "i": "i",
    "ṭ": "T",
    "š": "$",
    "ḏ": "D",
    "ẖ": "H",
    "ṣ": "S",
    # CAL's Mandaic text pages keep D and S Roman (`Dhiia`, `bʿuSrai`; R-108); H is the
    # same kind of Roman Mandaic code.
    "D": "D",
    "H": "H",
    "S": "S",
    "ʿ": "(",
    "ˁ": "(",
    "ʕ": "(",
}

_SCRIPT_TABLES: dict[ConversionScript, tuple[dict[str, str], dict[str, str], bool]] = {
    # script: (ordinary table, word-final table, whether the final form is obligatory)
    ConversionScript.HEBREW: (_HEBREW, _HEBREW_FINAL, True),
    ConversionScript.SYRIAC: (_SYRIAC, {}, False),
    ConversionScript.PALEO_HEBREW: (_PALEO_HEBREW, {}, False),
    ConversionScript.IMPERIAL_ARAMAIC: (_IMPERIAL_ARAMAIC, {}, False),
    ConversionScript.PALMYRENE: (_PALMYRENE, _PALMYRENE_FINAL, False),
    ConversionScript.NABATAEAN: (_NABATAEAN, _NABATAEAN_FINAL, False),
    ConversionScript.HATRAN: (_HATRAN, {}, False),
    ConversionScript.SAMARITAN: (_SAMARITAN, {}, False),
    ConversionScript.MANDAIC: (_MANDAIC, {}, False),
}

_SCRIPT_DISPLAY_NAMES = {
    ConversionScript.CAL_CODE: "CAL code",
    ConversionScript.UNICODE_TRANSLITERATION: "Unicode transliteration",
    ConversionScript.HEBREW: "Hebrew",
    ConversionScript.SYRIAC: "Syriac",
    ConversionScript.PALEO_HEBREW: "Paleo-Hebrew (Phoenician block)",
    ConversionScript.IMPERIAL_ARAMAIC: "Imperial Aramaic",
    ConversionScript.PALMYRENE: "Palmyrene",
    ConversionScript.NABATAEAN: "Nabataean",
    ConversionScript.HATRAN: "Hatran",
    ConversionScript.SAMARITAN: "Samaritan",
    ConversionScript.MANDAIC: "Mandaic",
}

# Why a letter has no character in a target. CAL's browser table leaves sin blank for Syriac
# and emphatic p blank for Hebrew (R-109); the other scripts have no such letter in Unicode
# or in the input tables.
_MISSING_REASONS = {
    ("&", ConversionScript.SYRIAC): "CAL's lexicon browser table gives sin no Syriac letter",
    ("P", ConversionScript.HEBREW): "CAL's lexicon browser table gives emphatic p no Hebrew letter",
}

_REPRESENTATION_TO_SCRIPT = {
    InputRepresentation.CAL_CODE: ConversionScript.CAL_CODE,
    InputRepresentation.ROMAN_SHARED: ConversionScript.CAL_CODE,
    InputRepresentation.UNICODE_TRANSLITERATION: ConversionScript.UNICODE_TRANSLITERATION,
    InputRepresentation.HEBREW: ConversionScript.HEBREW,
    InputRepresentation.SYRIAC: ConversionScript.SYRIAC,
    InputRepresentation.IMPERIAL_ARAMAIC: ConversionScript.IMPERIAL_ARAMAIC,
    InputRepresentation.PALMYRENE: ConversionScript.PALMYRENE,
    InputRepresentation.NABATAEAN: ConversionScript.NABATAEAN,
    InputRepresentation.HATRAN: ConversionScript.HATRAN,
    InputRepresentation.SAMARITAN: ConversionScript.SAMARITAN,
    InputRepresentation.MANDAIC: ConversionScript.MANDAIC,
}
_SCRIPT_TO_REPRESENTATION = {
    ConversionScript.CAL_CODE: InputRepresentation.CAL_CODE,
    ConversionScript.UNICODE_TRANSLITERATION: InputRepresentation.UNICODE_TRANSLITERATION,
    ConversionScript.HEBREW: InputRepresentation.HEBREW,
    ConversionScript.SYRIAC: InputRepresentation.SYRIAC,
    ConversionScript.IMPERIAL_ARAMAIC: InputRepresentation.IMPERIAL_ARAMAIC,
    ConversionScript.PALMYRENE: InputRepresentation.PALMYRENE,
    ConversionScript.NABATAEAN: InputRepresentation.NABATAEAN,
    ConversionScript.HATRAN: InputRepresentation.HATRAN,
    ConversionScript.SAMARITAN: InputRepresentation.SAMARITAN,
    ConversionScript.MANDAIC: InputRepresentation.MANDAIC,
}


class _NoTargetLetterError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class TargetAmbiguity:
    """A letter the target can write more than one way (final forms, Mandaic KAD)."""

    cal_code_index: int
    cal_code: str
    outputs: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "cal_code_index": self.cal_code_index,
            "cal_code": self.cal_code,
            "outputs": list(self.outputs),
        }


@dataclass(frozen=True, slots=True)
class Unconvertible:
    """A CAL-code reading of the word that the target cannot write."""

    cal_code: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {"cal_code": self.cal_code, "reason": self.reason}


@dataclass(frozen=True, slots=True)
class ScriptWordConversion:
    original: str
    candidates: tuple[str, ...]
    cal_code_candidates: tuple[str, ...]
    source_ambiguities: tuple[CalCodeAmbiguity, ...] = ()
    target_ambiguities: tuple[TargetAmbiguity, ...] = ()
    unconvertible: tuple[Unconvertible, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "original": self.original,
            "candidates": list(self.candidates),
            "cal_code_candidates": list(self.cal_code_candidates),
            "source_ambiguities": [item.to_dict() for item in self.source_ambiguities],
            "target_ambiguities": [item.to_dict() for item in self.target_ambiguities],
            "unconvertible": [item.to_dict() for item in self.unconvertible],
        }


@dataclass(frozen=True, slots=True)
class ScriptConversion:
    original: str
    source: ConversionScript
    target: ConversionScript
    transliteration_style: TransliterationStyle | None
    words: tuple[ScriptWordConversion, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "original": self.original,
            "source": self.source.value,
            "target": self.target.value,
            "transliteration_style": (
                self.transliteration_style.value if self.transliteration_style else None
            ),
            "local_conversion": True,
            "notice": LOCAL_CONVERSION_NOTICE,
            "words": [word.to_dict() for word in self.words],
        }


@dataclass(frozen=True, slots=True)
class _ParsedWord:
    original: str
    cal_code_candidates: tuple[str, ...]
    # (CAL code, pivot tokens) per reading. One CAL-code candidate can have several readings:
    # a bare `:` is shewa or Syriac syame.
    readings: tuple[tuple[str, tuple[str, ...]], ...]
    ambiguities: tuple[CalCodeAmbiguity, ...]
    # Why readings were dropped (a malformed shewa reading), reported if nothing can be written.
    notes: tuple[str, ...] = ()


def convert_script(
    value: str,
    *,
    target: ConversionScript,
    source: ConversionScript | None = None,
    transliteration_style: TransliterationStyle | None = None,
) -> ScriptConversion:
    """Convert ``value`` into ``target`` through CAL-code letters, locally and without guessing."""

    target = _as_script(target, "target")
    if target in SOURCE_ONLY_SCRIPTS:
        raise UnsupportedQueryError(
            f"{target.value} is a source only: a Mandaic word written to cal_code or "
            "unicode_transliteration already uses CAL's Mandaic letters"
        )
    if transliteration_style is not None:
        try:
            transliteration_style = TransliterationStyle(transliteration_style)
        except ValueError:
            raise UnsupportedQueryError(
                f"unknown transliteration_style {transliteration_style!r}; use one of "
                + ", ".join(style.value for style in TransliterationStyle)
            ) from None
        if target is not ConversionScript.UNICODE_TRANSLITERATION:
            raise UnsupportedQueryError(
                "transliteration_style applies only to the unicode_transliteration target"
            )
    elif target is ConversionScript.UNICODE_TRANSLITERATION:
        transliteration_style = TransliterationStyle.CAL_BROWSER

    resolved_source, parsed = _parse(value, source)
    words = tuple(
        _render_word(word, target, transliteration_style or TransliterationStyle.CAL_BROWSER)
        for word in parsed
    )
    return ScriptConversion(
        original=value,
        source=resolved_source,
        target=target,
        transliteration_style=transliteration_style,
        words=words,
    )


def _as_script(value: str, name: str) -> ConversionScript:
    try:
        return ConversionScript(value)
    except ValueError:
        raise UnsupportedQueryError(
            f"unknown {name} {value!r}; use one of "
            + ", ".join(script.value for script in ConversionScript)
        ) from None


def _parse(
    value: str, source: ConversionScript | None
) -> tuple[ConversionScript, tuple[_ParsedWord, ...]]:
    if source is not None:
        source = _as_script(source, "source")
    candidate = value.strip(" ")
    if not candidate:
        raise UnsupportedQueryError("conversion input is empty after trimming surrounding spaces")

    if source is None and any(_is_paleo_hebrew_block(char) for char in candidate):
        source = ConversionScript.PALEO_HEBREW
    if source is ConversionScript.PALEO_HEBREW:
        return source, _parse_paleo_hebrew(candidate)
    if source is ConversionScript.MANDAIC_CAL_CODE:
        return source, _parse_mandaic_cal_code(candidate)
    if source is ConversionScript.MANDAIC_TRANSLITERATION:
        return source, _parse_mandaic_transliteration(candidate)
    if source in {None, ConversionScript.HEBREW} and _is_pointed_hebrew(candidate):
        return ConversionScript.HEBREW, _parse_pointed_hebrew(candidate)
    if (
        source in {None, ConversionScript.CAL_CODE}
        and candidate.isascii()
        and any(char in _FINAL_CAPITALS for char in candidate)
    ):
        return ConversionScript.CAL_CODE, _parse_cal_code_with_final_capitals(value, candidate)

    representation = _SCRIPT_TO_REPRESENTATION[source] if source is not None else None
    try:
        conversion = convert_to_cal_code(value, representation=representation)
    except AmbiguousQueryError as exc:
        raise UnsupportedQueryError(str(exc)) from exc
    except UnsupportedQueryError as exc:
        if source in {None, ConversionScript.UNICODE_TRANSLITERATION} and _reads_as_mandaic(
            candidate
        ):
            raise UnsupportedQueryError(
                f"{exc}. If this is Mandaic transliteration, where a, u and i are letters, "
                "pass source='mandaic_transliteration'"
            ) from exc
        raise
    resolved = _REPRESENTATION_TO_SCRIPT[conversion.representation]
    may_be_mandaic_code = (
        source is None
        and resolved is ConversionScript.CAL_CODE
        and all(char == " " or char in _MANDAIC_CAL_CODE_LETTERS for char in candidate)
    )
    try:
        parsed = _parsed_from_conversion(conversion, mandaic=resolved is ConversionScript.MANDAIC)
    except UnsupportedQueryError as exc:
        if may_be_mandaic_code:
            raise UnsupportedQueryError(
                f"{exc}. If this is CAL's Mandaic code, where a, u and i are letters, "
                "pass source='mandaic_cal_code'"
            ) from exc
        raise
    if may_be_mandaic_code and any(_has_vowel(word) for word in parsed):
        raise UnsupportedQueryError(
            f"{candidate} is either CAL code with vowels or CAL's Mandaic code, where a, u and "
            "i are letters; pass source='cal_code' or source='mandaic_cal_code'"
        )
    return resolved, parsed


def _parsed_from_conversion(
    conversion: CalCodeConversion, *, mandaic: bool
) -> tuple[_ParsedWord, ...]:
    parsed: list[_ParsedWord] = []
    for word in conversion.words:
        readings: list[tuple[str, tuple[str, ...]]] = []
        notes: list[str] = []
        for candidate in word.candidates:
            if mandaic:
                readings.append((candidate, _tokenize_mandaic_cal_code(candidate)))
            else:
                kept, dropped = _tokenize_cal_code(candidate)
                readings.extend((candidate, tokens) for tokens in kept)
                notes.extend(note for note in dropped if note not in notes)
        if len(readings) > _MAX_CANDIDATES_PER_WORD:
            raise ConversionExpansionError(
                f"conversion candidate expansion exceeds {_MAX_CANDIDATES_PER_WORD} "
                "readings per word"
            )
        parsed.append(
            _ParsedWord(
                word.original, word.candidates, tuple(readings), word.ambiguities, tuple(notes)
            )
        )
    return tuple(parsed)


def _has_vowel(word: _ParsedWord) -> bool:
    return any(
        _is_vowel_token(token) or _is_mark_token(token)
        for _code, tokens in word.readings
        for token in tokens
    )


def _vowel_label(token: str) -> str:
    vowel = token[len(_VOWEL_PREFIX) :]
    return f"CAL `{vowel}` ({_VOWEL_NAMES[vowel]})"


def _is_vowel_token(token: str) -> bool:
    return token.startswith(_VOWEL_PREFIX)


def _is_mark_token(token: str) -> bool:
    """A point or diacritic on a consonant. šureq and plene holem are not: they are a waw."""

    return (_is_vowel_token(token) and token not in _VOWEL_LETTER_TOKENS) or token in {
        _SYAME,
        _DAGESH,
        _SUPRALINEAR_POINT,
    }


def _tokenize_cal_code(code: str) -> tuple[tuple[tuple[str, ...], ...], tuple[str, ...]]:
    """Return the readings of ``code`` as pivot tokens, and why any reading was dropped.

    A word is read with CAL's Jewish Aramaic pointing (a bare `:` is shewa, `.` is dagesh) and,
    if it has a bare `:` or a `.`, also with CAL's Syriac diacritics (syame, supralinear point).
    """

    slots: list[tuple[str, ...]] = []
    index = 0
    while index < len(code):
        char = code[index]
        if char in _CONSONANTS or char in {_COMPOUND_JOINER, _BOUND_FORM}:
            slots.append((char,))
        elif char == ":" and code[index + 1 : index + 2] in {"a", "e", "o"}:
            slots.append((_VOWEL_PREFIX + code[index : index + 2],))
            index += 1
        elif char == ":":
            slots.append((_VOWEL_PREFIX + ":", _SYAME))
        elif char == ".":
            slots.append((_DAGESH, _SUPRALINEAR_POINT))
        elif char in _VOWEL_NAMES:
            slots.append((_VOWEL_PREFIX + char,))
        elif char in "DHS":
            raise UnsupportedQueryError(
                f"CAL code `{char}` is one of CAL's Mandaic letters (D = ḏ, H = ẖ, S = ṣ); "
                "to convert CAL's Mandaic code, pass source='mandaic_cal_code'"
            )
        elif char in _SYRIAC_ONLY_DIACRITICS:
            raise UnsupportedQueryError(
                f"CAL Syriac diacritic `{char}` ({_SYRIAC_ONLY_DIACRITICS[char]}) in {code} "
                "is not converted"
            )
        else:
            raise UnsupportedQueryError(
                f"CAL diacritic, punctuation or editorial sign `{char}` in {code} is not "
                "converted: script conversion converts consonants, CAL's Jewish Aramaic "
                "vowel codes and dagesh only"
            )
        index += 1
    letters = [slot[0] for slot in slots]
    if _COMPOUND_JOINER in letters and (
        letters[0] == _COMPOUND_JOINER
        or letters[-1] == _COMPOUND_JOINER
        or f"{_COMPOUND_JOINER}{_COMPOUND_JOINER}" in code
    ):
        raise UnsupportedQueryError(
            f"CAL's compound joiner `@` in {code} must stand between two parts of a compound"
        )
    jewish = tuple(slot[0] for slot in slots)
    syriac = tuple(slot[-1] for slot in slots)
    for token, last in zip(jewish, _last_letters(jewish), strict=True):
        if token in _FINAL_CAPITALS and not last:
            raise UnsupportedQueryError(
                f"CAL `{token}` ({_LETTER_NAMES[token]}) in {code} stands inside a word: CAL's "
                "text pages write it at the end of a word, and how CAL renders it inside one "
                "is not known, so it is not converted"
            )
    readings: list[tuple[str, ...]] = []
    errors: list[str] = []
    for tokens in dict.fromkeys((jewish, syriac)):
        error = _pointing_error(tokens, code)
        if error is None:
            readings.append(tokens)
        elif error not in errors:
            errors.append(error)
    if not readings:
        raise UnsupportedQueryError(errors[0] if errors else f"{code} has no reading")
    return tuple(readings), tuple(errors)


def _pointing_error(tokens: tuple[str, ...], code: str) -> str | None:
    """Jewish Aramaic pointing: a consonant, its dagesh, then at most one vowel code.

    šureq `U` and plene holem `O` are a waw after a consonant without a vowel. Only `U` also
    stands at the start of a word.
    """

    previous = "start"  # start, consonant, dagesh, vowel, vowel letter or other
    for token in tokens:
        if token in {_SYAME, _SUPRALINEAR_POINT}:
            continue
        if token == _DAGESH:
            if previous != "consonant":
                return f"CAL `.` in {code}, read as dagesh, does not directly follow a consonant"
            previous = "dagesh"
        elif token in _VOWEL_LETTER_TOKENS:
            vowel = token[len(_VOWEL_PREFIX) :]
            if previous in {"vowel", "vowel letter"}:
                return f"CAL vowel code `{vowel}` ({_VOWEL_NAMES[vowel]}) in {code} follows a vowel"
            if vowel == "O" and previous not in {"consonant", "dagesh"}:
                return f"{_vowel_label(token)} in {code} does not follow a consonant"
            previous = "vowel letter"
        elif _is_vowel_token(token):
            vowel = token[len(_VOWEL_PREFIX) :]
            if previous == "vowel":
                return f"{code} has more than one vowel code on one consonant (`{vowel}`)"
            if previous not in {"consonant", "dagesh"}:
                return f"CAL vowel code `{vowel}` in {code} does not follow a consonant"
            previous = "vowel"
        elif token in _CONSONANTS:
            previous = "consonant"
        else:
            previous = "other"
    return None


def _tokenize_mandaic_cal_code(code: str) -> tuple[str, ...]:
    letters: list[str] = []
    for char in code:
        if char in _MANDAIC_SPECIFIC:
            letters.append(_MANDAIC_SPECIFIC[char])
        elif char in _MANDAIC_CAL_CODE_LETTERS:
            letters.append(char)
        else:
            raise UnsupportedQueryError(
                f"`{char}` in {code} is not one of CAL's Mandaic letters "
                "(a b g d h u z H T i k l m n s ( p S q r $ t D)"
            )
    return tuple(letters)


def _split_words(value: str) -> tuple[str, ...]:
    return tuple(part for part in value.split(" ") if part)


def _parse_cal_code_with_final_capitals(value: str, candidate: str) -> tuple[_ParsedWord, ...]:
    """CAL code with CAL's capital final letters, which cal_convert_to_code does not take."""

    for word in _split_words(candidate):
        for char in word:
            if char not in _CAL_CODE_ALLOWED and char not in _FINAL_CAPITALS:
                raise UnsupportedQueryError(
                    f"query is not valid cal_code input: {_describe_character(char)} in {word}"
                )
    lowered = candidate.translate(_LOWERED_FINAL_CAPITALS)
    try:
        conversion = convert_to_cal_code(lowered, representation=InputRepresentation.CAL_CODE)
    except AmbiguousQueryError as exc:
        raise UnsupportedQueryError(str(exc)) from exc
    words = tuple(
        replace(word, original=original, candidates=(original,))
        for word, original in zip(conversion.words, _split_words(candidate), strict=True)
    )
    return _parsed_from_conversion(replace(conversion, original=value, words=words), mandaic=False)


def _parse_mandaic_cal_code(value: str) -> tuple[_ParsedWord, ...]:
    return tuple(
        _ParsedWord(word, (word,), ((word, _tokenize_mandaic_cal_code(word)),), ())
        for word in _split_words(value)
    )


def _parse_mandaic_transliteration(value: str) -> tuple[_ParsedWord, ...]:
    words: list[_ParsedWord] = []
    for word in _split_words(value):
        code: list[str] = []
        for char in unicodedata.normalize("NFC", word):
            mapped = _MANDAIC_TRANSLITERATION_TO_CAL_CODE.get(char)
            if mapped is None:
                raise UnsupportedQueryError(
                    f"{_describe_character(char)} in {word} is not one of the Mandaic "
                    "transliteration letters (a b g d h u z ẖ ṭ i k l m n s ʿ p ṣ q r š t ḏ)"
                )
            code.append(mapped)
        cal_code = "".join(code)
        words.append(
            _ParsedWord(word, (cal_code,), ((cal_code, _tokenize_mandaic_cal_code(cal_code)),), ())
        )
    return tuple(words)


def _hebrew_chars(word: str) -> list[tuple[int, str]]:
    """The characters of ``word`` with their index; a presentation form (as CAL's own Hebrew
    writes shin, U+FB2A) by its canonical decomposition."""

    chars: list[tuple[int, str]] = []
    for index, char in enumerate(word):
        if _HEBREW_PRESENTATION_RANGE[0] <= char <= _HEBREW_PRESENTATION_RANGE[1]:
            chars.extend((index, part) for part in unicodedata.normalize("NFD", char))
        else:
            chars.append((index, char))
    return chars


def _has_hebrew_marks(value: str) -> bool:
    return any(
        _HEBREW_MARK_RANGE[0] <= char <= _HEBREW_MARK_RANGE[1] and char not in _HEBREW_SHIN_SIN_DOTS
        for char in value
    )


def _is_pointed_hebrew(value: str) -> bool:
    """Hebrew marks or presentation forms on Hebrew letters; marks alone on other scripts are
    left to the reader."""

    decomposed = "".join(char for _index, char in _hebrew_chars(value))
    return (_has_hebrew_marks(decomposed) or decomposed != value) and any(
        "א" <= char <= "ת" for char in decomposed
    )


_HEBREW_PUNCTUATION = frozenset("־׀׃׆")


def _hebrew_mark_refusal(char: str, word: str) -> str:
    described = f"{_describe_character(char)} in {word} is not converted"
    if char == "ׇ":
        return (
            f"{described}: CAL's coding page names only qameṣ (`A`) and does not say how CAL "
            "codes qameṣ qaṭan"
        )
    if char == "ֺ":
        return f"{described}: CAL's pages show no code for a consonantal waw with holam"
    if char in _HEBREW_PUNCTUATION:
        return (
            f"{described}: Hebrew punctuation is not converted; write words joined by maqaf "
            "as separate words"
        )
    return (
        f"{described}: only dagesh and the Hebrew vowel points named on CAL's coding page are "
        "converted"
    )


def _move_holam_to_bare_waw(
    word: str, bases: list[str], vowels: list[str | None], dageshes: list[bool]
) -> list[str | None]:
    """ETCBC writes plene holem as a holam on the letter before a bare waw (`yo` + `w`), CAL as a
    holam on the waw (`yOmAt`). Give the holam to the waw, as CAL does (R-113)."""

    moved = list(vowels)
    for index in range(1, len(bases)):
        bare_waw = bases[index] == _HEBREW_WAW and vowels[index] is None and not dageshes[index]
        if not bare_waw or vowels[index - 1] != "o":
            continue
        waw_before = bases[index - 1] == _HEBREW_WAW
        if waw_before and index == 1:
            continue  # refused below: a word-initial waw with holam
        if waw_before and vowels[index - 2] is None:
            raise UnsupportedQueryError(
                f"waw with holam before another waw in {word} can be read two ways, as plene holem "
                "and waw (CAL `Ow`) or as waw and plene holem (CAL `wO`); it is not converted"
            )
        moved[index - 1], moved[index] = None, "o"
    return moved


def _hebrew_vowel_letters(
    word: str, bases: list[str], vowels: list[str | None], dageshes: list[bool]
) -> list[str | None]:
    """Per letter, CAL's `U` (waw with dagesh and no vowel) or `O` (waw with holam), as CAL's
    own Hebrew renders them (R-112); None for any other letter."""

    units: list[str | None] = []
    after_vowel = False
    for base, vowel, dagesh in zip(bases, vowels, dageshes, strict=True):
        unit: str | None = None
        if base == _HEBREW_WAW and vowel == "o":
            if not units:
                raise UnsupportedQueryError(
                    f"waw with holam at the start of {word} has no consonant before it, so it is "
                    "not plene holem (CAL `O`); a consonantal waw with holam is not converted"
                )
            if dagesh or after_vowel:
                raise UnsupportedQueryError(
                    f"waw with holam in {word} is a consonantal waw, not plene holem (CAL `O`), "
                    "and a consonantal waw with holam is not converted: CAL's pages show no "
                    "case of it"
                )
            unit = "O"
        elif base == _HEBREW_WAW and dagesh and vowel is None:
            if after_vowel:
                raise UnsupportedQueryError(
                    f"waw with dagesh in {word} has no vowel and follows a vowel, so it is "
                    "not šureq (CAL `U`); it is not converted"
                )
            unit = "U"
        units.append(unit)
        after_vowel = vowel is not None or unit is not None
    return units


def _parse_pointed_hebrew(value: str) -> tuple[_ParsedWord, ...]:
    """Read pointed Hebrew: consonants through convert_to_cal_code, points through prova and
    CAL's own Hebrew rendering (R-111, R-112)."""

    words: list[_ParsedWord] = []
    for word in _split_words(value):
        skeleton: list[str] = []
        positions: list[int] = []  # index in ``word`` of each skeleton character
        vowels: list[str | None] = []  # one entry per letter
        dageshes: list[bool] = []  # one entry per letter
        for index, char in _hebrew_chars(word):
            if char in _HEBREW_POINT_TO_VOWEL or char == _HEBREW_DAGESH:
                if not vowels:
                    raise UnsupportedQueryError(
                        f"{_describe_character(char)} in {word} has no letter before it"
                    )
                if char == _HEBREW_DAGESH:
                    if dageshes[-1]:
                        raise UnsupportedQueryError(
                            f"{word} has more than one dagesh on one letter"
                        )
                    dageshes[-1] = True
                elif vowels[-1] is not None:
                    raise UnsupportedQueryError(
                        f"{word} has more than one vowel point on one letter"
                    )
                else:
                    vowels[-1] = _HEBREW_POINT_TO_VOWEL[char]
            elif char in _HEBREW_SHIN_SIN_DOTS:
                skeleton.append(char)
                positions.append(index)
            elif _HEBREW_MARK_RANGE[0] <= char <= _HEBREW_MARK_RANGE[1]:
                raise UnsupportedQueryError(_hebrew_mark_refusal(char, word))
            elif not "א" <= char <= "ת":
                raise UnsupportedQueryError(
                    f"{_describe_character(char)} in {word} is not converted: pointed Hebrew is "
                    "read as Hebrew letters, vowel points and dagesh"
                )
            else:
                skeleton.append(char)
                positions.append(index)
                vowels.append(None)
                dageshes.append(False)
        bases = [char for char in skeleton if char not in _HEBREW_SHIN_SIN_DOTS]
        vowels = _move_holam_to_bare_waw(word, bases, vowels, dageshes)
        units = _hebrew_vowel_letters(word, bases, vowels, dageshes)
        try:
            conversion = convert_to_cal_code(
                "".join(skeleton), representation=InputRepresentation.HEBREW
            )
        except AmbiguousQueryError as exc:
            raise UnsupportedQueryError(str(exc)) from exc
        (consonants,) = conversion.words
        readings: list[tuple[str, tuple[str, ...]]] = []
        for candidate in consonants.candidates:
            if len(candidate) != len(vowels):
                raise UnsupportedQueryError(
                    f"{word}: its CAL-code letters do not line up with its Hebrew letters"
                )
            code: list[str] = []
            tokens: list[str] = []
            for letter, vowel, dagesh, unit in zip(candidate, vowels, dageshes, units, strict=True):
                if unit is not None:
                    code.append(unit)
                    tokens.append(_VOWEL_PREFIX + unit)
                    continue
                code.append(letter)
                tokens.append(letter)
                if dagesh:
                    code.append(".")
                    tokens.append(_DAGESH)
                if vowel is not None:
                    code.append(vowel)
                    tokens.append(_VOWEL_PREFIX + vowel)
            readings.append(("".join(code), tuple(tokens)))
        words.append(
            _ParsedWord(
                word,
                tuple(code for code, _tokens in readings),
                tuple(readings),
                tuple(
                    CalCodeAmbiguity(
                        index=positions[ambiguity.index],
                        input=word[positions[ambiguity.index]],  # as typed, such as U+FB49
                        cal_codes=ambiguity.cal_codes,
                    )
                    for ambiguity in consonants.ambiguities
                ),
            )
        )
    return tuple(words)


def _reads_as_mandaic(value: str) -> bool:
    composed = unicodedata.normalize("NFC", value)
    return any(char in "aui" for char in composed) and all(
        char == " " or char in _MANDAIC_TRANSLITERATION_TO_CAL_CODE for char in composed
    )


def _is_paleo_hebrew_block(char: str) -> bool:
    return _PALEO_HEBREW_BLOCK[0] <= char <= _PALEO_HEBREW_BLOCK[1]


def _parse_paleo_hebrew(value: str) -> tuple[_ParsedWord, ...]:
    words: list[_ParsedWord] = []
    for word in _split_words(value):
        candidates = [""]
        ambiguities: list[CalCodeAmbiguity] = []
        for index, char in enumerate(word):
            alternatives = _PALEO_HEBREW_TO_CAL_CODES.get(char)
            if alternatives is None:
                raise UnsupportedQueryError(
                    "Paleo-Hebrew input accepts only the 22 Phoenician-block letters "
                    f"U+10900–U+10915: {_describe_character(char)} in {word}"
                )
            if len(alternatives) > 1:
                ambiguities.append(
                    CalCodeAmbiguity(index=index, input=char, cal_codes=alternatives)
                )
            candidates = _expand(candidates, alternatives)
        words.append(
            _ParsedWord(
                word,
                tuple(candidates),
                tuple((candidate, tuple(candidate)) for candidate in candidates),
                tuple(ambiguities),
            )
        )
    return tuple(words)


def _expand(prefixes: list[str], alternatives: tuple[str, ...]) -> list[str]:
    if len(prefixes) * len(alternatives) > _MAX_CANDIDATES_PER_WORD:
        raise ConversionExpansionError(
            f"conversion candidate expansion exceeds {_MAX_CANDIDATES_PER_WORD} candidates per word"
        )
    return list(dict.fromkeys(prefix + suffix for prefix in prefixes for suffix in alternatives))


def _render_word(
    word: _ParsedWord, target: ConversionScript, style: TransliterationStyle
) -> ScriptWordConversion:
    outputs: list[str] = []
    target_ambiguities: dict[tuple[int, str, tuple[str, ...]], TargetAmbiguity] = {}
    unconvertible: list[Unconvertible] = []
    for cal_code, letters in word.readings:
        try:
            slots = _render_letters(letters, target, style)
        except _NoTargetLetterError as exc:
            item = Unconvertible(cal_code=cal_code, reason=exc.reason)
            if item not in unconvertible:
                unconvertible.append(item)
            continue
        for index, alternatives in slots:
            if len(alternatives) > 1:
                offset = sum(len(_cal_code_of(token)) for token in letters[:index])
                ambiguity = TargetAmbiguity(offset, _cal_code_of(letters[index]), alternatives)
                target_ambiguities[(offset, ambiguity.cal_code, alternatives)] = ambiguity
        for parts in _bounded_product(tuple(alternatives for _index, alternatives in slots)):
            output = "".join(parts)
            if target is ConversionScript.HEBREW:
                # Points in Unicode's canonical order (vowel before shin or sin dot).
                output = unicodedata.normalize("NFC", output)
            if output not in outputs:
                outputs.append(output)
                if len(outputs) > _MAX_CANDIDATES_PER_WORD:
                    raise ConversionExpansionError(
                        f"conversion candidate expansion exceeds {_MAX_CANDIDATES_PER_WORD} "
                        "candidates per word"
                    )
    if not outputs:
        reasons = "; ".join(
            [f"{item.cal_code}: {item.reason}" for item in unconvertible]
            + [f"read with Jewish Aramaic pointing, {note}" for note in word.notes]
        )
        raise UnsupportedQueryError(
            f"{word.original} cannot be written in {_SCRIPT_DISPLAY_NAMES[target]}: {reasons}"
        )
    return ScriptWordConversion(
        original=word.original,
        candidates=tuple(outputs),
        cal_code_candidates=word.cal_code_candidates,
        source_ambiguities=word.ambiguities,
        target_ambiguities=tuple(target_ambiguities.values()),
        unconvertible=tuple(unconvertible),
    )


def _bounded_product(slots: tuple[tuple[str, ...], ...]) -> Iterator[tuple[str, ...]]:
    count = 1
    for alternatives in slots:
        count *= len(alternatives)
        if count > _MAX_CANDIDATES_PER_WORD:
            raise ConversionExpansionError(
                f"conversion candidate expansion exceeds {_MAX_CANDIDATES_PER_WORD} "
                "candidates per word"
            )
    return product(*slots)


def _cal_code_of(letter: str) -> str:
    if letter == _SYAME:
        return ":"
    if letter in {_DAGESH, _SUPRALINEAR_POINT}:
        return "."
    return letter.split(":", 1)[-1]


def _render_letters(
    letters: tuple[str, ...], target: ConversionScript, style: TransliterationStyle
) -> list[tuple[int, tuple[str, ...]]]:
    """Return (letter index, alternatives) per output slot, or raise _NoTargetLetterError."""

    slots: list[tuple[int, tuple[str, ...]]] = []
    pointed = any(letter == _DAGESH or _is_vowel_token(letter) for letter in letters)
    last = _last_letters(letters)
    index = 0
    while index < len(letters):
        letter = letters[index]
        if (
            target is ConversionScript.MANDAIC
            and letter == "k"
            and index + 1 < len(letters)
            and letters[index + 1] == _M_DUSHENNA
        ):
            # CAL codes KAD as kD; Unicode writes it as KAD or as AK + DUSHENNA.
            slots.append((index, (_MANDAIC["k"] + _MANDAIC[_M_DUSHENNA], _MANDAIC_KAD)))
            index += 2
            continue
        if target is ConversionScript.HEBREW:
            _check_hebrew_reads_back(letters, index)
        if target is ConversionScript.HEBREW and letter == "$" and pointed:
            # CAL's pointed Hebrew writes shin with its dot (U+FB2A, R-112).
            slots.append((index, (_HEBREW["$"] + _HEBREW_SHIN_DOT,)))
            index += 1
            continue
        final = last[index]
        if target is ConversionScript.HEBREW and (
            index == 0 or letters[index - 1] == _COMPOUND_JOINER
        ):
            # A Hebrew word (or part of a compound) of one letter keeps the ordinary form: ETCBC's
            # texts write proclitic kaph and mem as words of their own that way (R-113).
            final = False
        slots.append((index, _render_letter(letter, target, style, final=final)))
        index += 1
    return slots


def _check_hebrew_reads_back(letters: tuple[str, ...], index: int) -> None:
    """Refuse the waws that Hebrew would turn into another vowel letter when read again."""

    letter = letters[index]
    following = letters[index + 1] if index + 1 < len(letters) else None
    after_next = letters[index + 2] if index + 2 < len(letters) else None
    if (
        letter == "w"
        and following == _DAGESH
        and not (after_next is not None and _is_mark_token(after_next))
    ):
        raise _NoTargetLetterError(
            "a waw with dagesh and no vowel (CAL `w.`) is not written: Hebrew would read it as "
            "šureq (CAL `U`)"
        )
    if letter == _VOWEL_PREFIX + "o" and (
        letters[index - 1] == "w"
        or (letters[index - 1] == _DAGESH and index > 1 and letters[index - 2] == "w")
    ):
        raise _NoTargetLetterError(
            "holem on a consonantal waw is not written: Hebrew waw with holam reads as plene "
            "holem (CAL `O`), and CAL's pages show no other spelling"
        )
    if (
        letter in {_VOWEL_PREFIX + "o", _VOWEL_PREFIX + "O"}
        and following == "w"
        and not (after_next is not None and _is_mark_token(after_next))
    ):
        raise _NoTargetLetterError(
            f"{_vowel_label(letter)} before a waw without a vowel is not written: the Hebrew "
            "would read as plene holem on that waw (CAL `O`)"
        )


def _last_letters(letters: tuple[str, ...]) -> list[bool]:
    """Per token, whether no letter follows it before the end of the word or of its part.

    One backward pass: asking per token would take time in the square of a word's length.
    """

    last: list[bool] = []
    open_end = True  # no letter seen yet, from the right, in this part
    for token in reversed(letters):
        if token == _COMPOUND_JOINER:
            open_end = True
        last.append(open_end)
        if token != _COMPOUND_JOINER and not _is_mark_token(token):
            open_end = False
    last.reverse()
    return last


def _render_letter(
    letter: str, target: ConversionScript, style: TransliterationStyle, *, final: bool
) -> tuple[str, ...]:
    if target is ConversionScript.CAL_CODE:
        return (_cal_code_of(letter),)
    if _is_vowel_token(letter):
        vowel = letter[len(_VOWEL_PREFIX) :]
        if target is ConversionScript.HEBREW:
            return (_VOWEL_LETTERS.get(vowel) or _HEBREW_POINTS[vowel],)
        raise _NoTargetLetterError(
            f"CAL vowel code `{vowel}` ({_VOWEL_NAMES[vowel]}) has no form in "
            f"{_SCRIPT_DISPLAY_NAMES[target]}: vowels are converted only between CAL code and "
            "Hebrew"
        )
    if letter == _SYAME:
        raise _NoTargetLetterError(
            "CAL `:` read as the Syriac syame of CAL's coding page has no form in "
            f"{_SCRIPT_DISPLAY_NAMES[target]}"
        )
    if letter == _SUPRALINEAR_POINT:
        raise _NoTargetLetterError(
            "CAL `.` read as the Syriac supralinear point of CAL's coding page has no form in "
            f"{_SCRIPT_DISPLAY_NAMES[target]}"
        )
    if letter == _DAGESH:
        if target is ConversionScript.HEBREW:
            return (_HEBREW_DAGESH,)
        raise _NoTargetLetterError(
            f"CAL `.` read as dagesh has no form in {_SCRIPT_DISPLAY_NAMES[target]}: dagesh is "
            "converted only between CAL code and Hebrew"
        )
    if letter in _FINAL_CAPITALS:
        letter, final = _FINAL_CAPITALS[letter], True
    if target is ConversionScript.UNICODE_TRANSLITERATION:
        if letter == _COMPOUND_JOINER:
            return (" ",)
        if letter in {")", "("}:
            aleph, ayin = _STYLE_ALEPH_AYIN[style]
            return (aleph if letter == ")" else ayin,)
        return (_TRANSLITERATION.get(letter, letter),)

    if letter == _COMPOUND_JOINER:
        return (" ",)
    if letter == _BOUND_FORM:
        raise _NoTargetLetterError(
            "CAL's bound-form underscore (as in w_) has no form in "
            f"{_SCRIPT_DISPLAY_NAMES[target]}; it exists in CAL code and transliteration only"
        )
    table, final_table, final_obligatory = _SCRIPT_TABLES[target]
    rendered_letter = letter
    if letter not in table and letter in _MANDAIC_TO_GENERAL:
        general = _MANDAIC_TO_GENERAL[letter]
        if general is None:
            raise _NoTargetLetterError(
                f"{_letter_label(letter)} has no letter in {_SCRIPT_DISPLAY_NAMES[target]}"
            )
        rendered_letter = general
    elif letter not in table and target is ConversionScript.MANDAIC:
        rendered_letter = _GENERAL_TO_MANDAIC_SPECIFIC.get(letter, letter)
    ordinary = table.get(rendered_letter)
    if ordinary is None:
        reason = _MISSING_REASONS.get((rendered_letter, target))
        raise _NoTargetLetterError(
            f"{_letter_label(rendered_letter)} has no letter in "
            f"{_SCRIPT_DISPLAY_NAMES[target]}" + (f" ({reason})" if reason else "")
        )
    final_form = final_table.get(rendered_letter) if final else None
    if final_form is None:
        return (ordinary,)
    if final_obligatory:
        return (final_form,)
    return (ordinary, final_form)


__all__ = [
    "LOCAL_CONVERSION_NOTICE",
    "SOURCE_ONLY_SCRIPTS",
    "ConversionScript",
    "ScriptConversion",
    "ScriptWordConversion",
    "TargetAmbiguity",
    "TransliterationStyle",
    "Unconvertible",
    "convert_script",
]
