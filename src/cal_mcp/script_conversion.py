"""Local, deterministic conversion between CAL's scripts and transliterations (#413, D-034).

Every source is parsed into CAL-code letters by the evidence-backed tables of
``convert_to_cal_code`` (plus Paleo-Hebrew and CAL's Mandaic code and transliteration),
and every target is written by one explicit renderer table. A renderer only writes a
character whose own parse gives back the same letter, so no conversion invents a
correspondence that the input tables do not already make. Nothing here contacts CAL.

A sign without a form in the target is left out and reported, or refused with ``strict``
(#420, D-037). A letter is never left out.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import product
from string import ascii_uppercase

from cal_mcp import ascii_codes
from cal_mcp.normalization import (
    _CAL_CODE_ALLOWED,
    _CAL_CODE_LETTERS,
    _MANDAIC_TO_CAL_CODE,
    _MAX_CANDIDATES_PER_WORD,
    _SYRIAC_SUPERSCRIPT_ALAPH,
    _UNICODE_TRANSLITERATION_SPECIAL,
    _VOWEL_MARK_FORMS,
    AmbiguousQueryError,
    CalCodeAmbiguity,
    CalCodeConversion,
    ConversionExpansionError,
    InputRepresentation,
    NormalizationError,
    UnsupportedQueryError,
    _describe_character,
    convert_to_cal_code,
)
from cal_mcp.running_text import (
    OmittedSign,
    SourceText,
    clean_word,
    split_at_separators,
    split_words,
)

LOCAL_CONVERSION_NOTICE = (
    "Local conversion by CAL-MCP from its own character tables; this is not CAL's rendering "
    "and no CAL request was made. CAL remains the authority for its texts and lexicon."
)


class ConversionScript(StrEnum):
    """Scripts and transliterations that ``cal_convert_script`` reads or writes."""

    CAL_CODE = "cal_code"
    SYRIAC_CAL_CODE = "syriac_cal_code"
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
    ETCBC_HEBREW = "etcbc_hebrew"
    ETCBC_SYRIAC = "etcbc_syriac"
    SEDRA_ASCII = "sedra_ascii"


# ASCII codes of other projects, and the script that each one transcribes (R-115).
_ASCII_CODES = {
    ConversionScript.ETCBC_HEBREW: (ascii_codes.ETCBC_HEBREW, ConversionScript.HEBREW),
    ConversionScript.ETCBC_SYRIAC: (ascii_codes.ETCBC_SYRIAC, ConversionScript.SYRIAC),
    ConversionScript.SEDRA_ASCII: (ascii_codes.SEDRA_ASCII, ConversionScript.SYRIAC),
}

# Read only and never auto-detected. A Mandaic word written to `cal_code` or
# `unicode_transliteration` already uses CAL's Mandaic letters.
SOURCE_ONLY_SCRIPTS = frozenset(
    {
        ConversionScript.SYRIAC_CAL_CODE,
        ConversionScript.MANDAIC_CAL_CODE,
        ConversionScript.MANDAIC_TRANSLITERATION,
        *_ASCII_CODES,
    }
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
    ":A": "ḥaṭef qameṣ",  # CAL's Ezra 4:14 writes `q:AbEl` for קֳבֵל (R-112)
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
    ":A": "\u05b3",  # HEBREW POINT HATAF QAMATS, read only
    ":o": "\u05b3",  # HEBREW POINT HATAF QAMATS
}
# The last code of a point wins: U+05B3 is written as `:o`, the code of CAL's coding page.
_HEBREW_POINT_TO_VOWEL = {point: code for code, point in _HEBREW_POINTS.items()}
_HEBREW_SHIN_SIN_DOTS = frozenset("ׁׂ")
_HEBREW_SHIN_DOT = "ׁ"
_HEBREW_DAGESH = "ּ"  # HEBREW POINT DAGESH OR MAPIQ
_HEBREW_MARK_RANGE = ("֑", "ׇ")  # accents, points and punctuation
_HEBREW_PRESENTATION_RANGE = ("יִ", "ﭏ")
_HEBREW_WAW = "ו"
# prova.html also lists `:` among the Syriac diacritics, as syame.
_SYAME = "syriac:syame"
_SYRIAC_SYAME = "\u0308"  # COMBINING DIAERESIS, on the letter before it, as CAL writes it (R-114)
# West Syriac in CAL's paired Philemon renderings. Unicode also has dedicated
# qushshaya and rukkakha characters, which SEDRA uses in place of CAL's dots.
_SYR_POINTS = {"a": "ܰ", "A": "ܳ", "e": "ܶ", "i": "ܺ", "u": "ܽ", ".": "ܿ", "_": "ܼ", ":": _SYRIAC_SYAME}
_SYR_CODES = {v: k for k, v in _SYR_POINTS.items()} | {"݁": ".", "݂": "_"}
_SYR_TOKEN = "west:"
# Signs at the end of a word, with CAL's own characters for them (R-114).
_SIGN_PREFIX = "sign:"
_MAQAF = _SIGN_PREFIX + "+"
_SIGN_FORMS = {
    "hebrew": {"%": "׃", "+": "־"},
    "syriac": {"%": "܀", ",": "܂", ";": "܃"},
}
_HEBREW_END_SIGNS = {char: code for code, char in _SIGN_FORMS["hebrew"].items()}
_SYRIAC_END_SIGNS = {char: code for code, char in _SIGN_FORMS["syriac"].items()}
_SIGN_NAMES = {
    "%": "sof pasuq or Syriac final punctuation",
    ",": "Syriac final punctuation",
    ";": "Syriac final punctuation",
    "+": "maqaf",
}
# CAL's lexicon links write ṭeth as `+` (R-091), so `+` is maqaf only after a vowel code.
_MAQAF_NEEDS_A_VOWEL = "CAL `+` is maqaf in pointed words only; in an unpointed word it can be ṭeth"
_SYRIAC_ONLY_DIACRITICS = {"F": "sublinear double point"}
_MANDAIC_CAL_CODE_LETTERS = frozenset("".join(_MANDAIC_TO_CAL_CODE.values()))
_MANDAIC_VOWELS = frozenset("aui")  # letters in CAL's Mandaic code, vowels in its general code
_SPOKEN_VOWELS = frozenset("aAeEiuoUO")  # every vowel code but the shewa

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


def _letter_in(*ranges: tuple[str, str], also: str = "") -> Callable[[str], bool]:
    def is_letter(char: str) -> bool:
        return char in also or (
            any(first <= char <= last for first, last in ranges)
            and unicodedata.category(char) in {"Lo", "Lu", "Ll"}
        )

    return is_letter


def _roman_letter(also: str) -> Callable[[str], bool]:
    """Any Roman letter, so that the reader names one its code does not have."""

    return lambda char: char in also or unicodedata.category(char).startswith("L")


_NOT_CONVERTED = "CAL-MCP has no rule for it"
# What each reader takes from running text; the other signs are left out and reported (R-114).
_SOURCE_TEXTS = {
    ConversionScript.CAL_CODE: SourceText(
        name="CAL code",
        is_letter=_roman_letter(also=")($&"),
        marks=frozenset(".:_@+"),
        end_signs=frozenset(_SIGN_NAMES) - {"+"},
        roman=True,
        diacritics=frozenset(_SYRIAC_ONLY_DIACRITICS),
        reasons={
            "F": "it is CAL's Syriac sublinear double point, which CAL-MCP does not convert",
            "~": "it is CAL's Syriac supralinear line, which CAL-MCP does not convert",
        },
        sign_reason=_NOT_CONVERTED,
    ),
    ConversionScript.UNICODE_TRANSLITERATION: SourceText(
        name="transliteration",
        is_letter=_roman_letter(also="$&"),
        marks=frozenset("_"),
        roman=True,
    ),
    ConversionScript.MANDAIC_CAL_CODE: SourceText(
        name="Mandaic CAL code", is_letter=_roman_letter(also=")($&"), roman=True
    ),
    ConversionScript.MANDAIC_TRANSLITERATION: SourceText(
        name="Mandaic transliteration", is_letter=_roman_letter(also="$&"), roman=True
    ),
    ConversionScript.HEBREW: SourceText(
        name="Hebrew",
        is_letter=_letter_in(("\u0590", "\u05ff"), _HEBREW_PRESENTATION_RANGE),
        marks=frozenset(_HEBREW_POINT_TO_VOWEL) | _HEBREW_SHIN_SIN_DOTS | {_HEBREW_DAGESH},
        end_signs=frozenset(_HEBREW_END_SIGNS),
        reasons={
            "ׇ": "CAL's coding page names only qameṣ (`A`) and does not say how CAL codes qameṣ "
            "qaṭan",
            "ֺ": "CAL's pages show no code for a consonantal waw with holam",
        },
    ),
    ConversionScript.SYRIAC: SourceText(
        name="Syriac",
        is_letter=_letter_in(("\u0700", "\u074f"), also=_SYRIAC_SUPERSCRIPT_ALAPH),
        marks=frozenset(_SYR_CODES),
        end_signs=frozenset(_SYRIAC_END_SIGNS),
        reasons={"\u070f": "it is the Syriac abbreviation mark, which CAL-MCP does not convert"},
        mark_reason="this mark has no verified West Syriac CAL mapping",
    ),
    ConversionScript.SAMARITAN: SourceText(
        name="Samaritan",
        is_letter=_letter_in(("\u0800", "\u083f")),
        reasons={
            char: "CAL-MCP does not convert Samaritan vowels and marks"
            for char in "\u081a\u0824\u0828"  # vowel signs that Unicode counts as letters
        },
        mark_reason="CAL-MCP does not convert Samaritan vowels and marks",
    ),
    **{
        script: SourceText(name=_SCRIPT_DISPLAY_NAMES[script], is_letter=_letter_in(block))
        for script, block in (
            (ConversionScript.PALEO_HEBREW, _PALEO_HEBREW_BLOCK),
            (ConversionScript.IMPERIAL_ARAMAIC, ("\U00010840", "\U0001085f")),
            (ConversionScript.PALMYRENE, ("\U00010860", "\U0001087f")),
            (ConversionScript.NABATAEAN, ("\U00010880", "\U000108af")),
            (ConversionScript.HATRAN, ("\U000108e0", "\U000108ff")),
            (ConversionScript.MANDAIC, ("\u0840", "\u085f")),
        )
    },
}
_ROMAN_CAL_CODE_LETTERS = _CAL_CODE_LETTERS | frozenset(_FINAL_CAPITALS)


_TRANSLITERATIONS = frozenset(
    {ConversionScript.UNICODE_TRANSLITERATION, ConversionScript.MANDAIC_TRANSLITERATION}
)


def _source_text(script: ConversionScript, value: str, *, named: bool) -> SourceText:
    """What the reader of ``script`` takes from ``value``. A named source settles two signs that
    may otherwise be an aleph or ayin: CAL's `'`, and brackets in transliteration."""

    if script is ConversionScript.SYRIAC_CAL_CODE:
        script = ConversionScript.CAL_CODE
    text = _SOURCE_TEXTS[script]
    if named and script is ConversionScript.CAL_CODE:
        reason = "it is CAL's abbreviation sign, which CAL-MCP does not convert"
        return replace(text, reasons={**text.reasons, "'": reason})
    if named and script in _TRANSLITERATIONS and _parentheses_are_paired(value):
        reason = "it is read as a bracket, because the source is transliteration"
        return replace(text, reasons={**text.reasons, "(": reason, ")": reason})
    return text


def _parentheses_are_paired(value: str) -> bool:
    depth = 0
    for char in value:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth < 0:
            return False
    return depth == 0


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


_SignKind = tuple[str, str, str]  # character, name, reason


def _sign_kind(sign: OmittedSign) -> _SignKind:
    return sign.character, sign.name, sign.reason


@dataclass(frozen=True, slots=True)
class ScriptWordConversion:
    original: str
    candidates: tuple[str, ...]
    cal_code_candidates: tuple[str, ...]
    source_ambiguities: tuple[CalCodeAmbiguity, ...] = ()
    target_ambiguities: tuple[TargetAmbiguity, ...] = ()
    unconvertible: tuple[Unconvertible, ...] = ()
    omitted: tuple[OmittedSign, ...] = ()
    error: str | None = None  # why the word was not converted; it has no candidates then

    def to_dict(self, sign_numbers: Mapping[_SignKind, int]) -> dict[str, object]:
        return {
            "original": self.original,
            "candidates": list(self.candidates),
            "cal_code_candidates": list(self.cal_code_candidates),
            "source_ambiguities": [item.to_dict() for item in self.source_ambiguities],
            "target_ambiguities": [item.to_dict() for item in self.target_ambiguities],
            "unconvertible": [item.to_dict() for item in self.unconvertible],
            "omitted": [
                {"index": sign.index, "sign": sign_numbers[_sign_kind(sign)]}
                for sign in self.omitted
            ],
            "error": self.error,
        }


@dataclass(frozen=True, slots=True)
class ScriptConversion:
    original: str
    source: ConversionScript
    target: ConversionScript
    transliteration_style: TransliterationStyle | None
    words: tuple[ScriptWordConversion, ...]

    @property
    def complete(self) -> bool:
        """Whether every word was converted and no sign was left out."""

        return all(word.error is None and not word.omitted for word in self.words)

    def to_dict(self) -> dict[str, object]:
        """The public result. ``omitted_signs`` describes each kind of sign once, because running
        text repeats a few signs in every word."""

        kinds = Counter(_sign_kind(sign) for word in self.words for sign in word.omitted)
        numbers = {kind: number for number, kind in enumerate(kinds)}
        return {
            "original": self.original,
            "source": self.source.value,
            "target": self.target.value,
            "transliteration_style": (
                self.transliteration_style.value if self.transliteration_style else None
            ),
            "complete": self.complete,
            "local_conversion": True,
            "notice": LOCAL_CONVERSION_NOTICE,
            "omitted_signs": [
                {"character": character, "name": name, "reason": reason, "count": count}
                for (character, name, reason), count in kinds.items()
            ],
            "words": [word.to_dict(numbers) for word in self.words],
        }


@dataclass(frozen=True, slots=True)
class _Reading:
    """One reading of a word: its CAL code, its pivot tokens and where each token was typed."""

    cal_code: str
    tokens: tuple[str, ...]
    positions: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _ParsedWord:
    original: str
    cal_code_candidates: tuple[str, ...]
    # One CAL-code candidate can have two readings: a bare `:` is shewa or Syriac syame.
    readings: tuple[_Reading, ...]
    ambiguities: tuple[CalCodeAmbiguity, ...]
    # Why readings were dropped (a malformed shewa reading), reported if nothing can be written.
    notes: tuple[str, ...] = ()


class _AmbiguousSourceError(UnsupportedQueryError):
    """The text may be in more than one code, so the caller has to name the source."""


class _LeftOut:
    """The signs left out of a word. With ``strict`` the first one is refused instead."""

    def __init__(self, *, strict: bool) -> None:
        self.strict = strict
        self._signs: dict[tuple[int, str], OmittedSign] = {}

    @property
    def signs(self) -> tuple[OmittedSign, ...]:
        return tuple(self._signs.values())

    def add(
        self, word: str, index: int, character: str, reason: str, *, name: str | None = None
    ) -> None:
        name = name or _describe_character(character)
        if self.strict:
            raise UnsupportedQueryError(f"{name} in {word} is not converted: {reason}")
        sign = OmittedSign(index, character, name, reason)
        self._signs.setdefault((index, character), sign)


def convert_script(
    value: str,
    *,
    target: ConversionScript,
    source: ConversionScript | None = None,
    transliteration_style: TransliterationStyle | None = None,
    strict: bool = False,
) -> ScriptConversion:
    """Convert ``value`` into ``target`` through CAL-code letters, locally and without guessing.

    A sign without a form in ``target`` is left out and reported, and a word that cannot be read
    is returned with its ``error``. With ``strict`` either one fails the call.
    """

    for char in value:
        if unicodedata.category(char) == "Cs":  # no result could be sent with it
            raise UnsupportedQueryError(
                f"the text contains a surrogate character: U+{ord(char):04X}"
            )
    target = _as_script(target, "target")
    if target in _ASCII_CODES or target is ConversionScript.SYRIAC_CAL_CODE:
        raise UnsupportedQueryError(f"{target.value} is a source only: it is read, not written")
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
    if source is not None:
        source = _as_script(source, "source")
    if source in _ASCII_CODES:
        code, script = _ASCII_CODES[source]
        transcription = ascii_codes.transcribe(value, code, strict=strict)
        try:
            converted = convert_script(
                transcription.text,
                target=target,
                source=script,
                transliteration_style=transliteration_style,
                strict=strict,
            )
        except NormalizationError as refusal:
            reason = str(refusal).replace(ascii_codes.LEFT_OUT, "")
            raise type(refusal)(f"{code.name} is read as Unicode text: {reason}") from None
        words = tuple(_words_as_typed(value, transcription, code, converted.words))
        return replace(converted, original=value, source=source, words=words)

    style = transliteration_style or TransliterationStyle.CAL_BROWSER
    try:
        resolved_source, parsed = _parse(value, source)
        words = tuple(_render_word(word, target, style) for word in parsed)
    except _AmbiguousSourceError:
        raise
    except NormalizationError as refusal:
        if strict:
            raise
        resolved_source, words = _convert_word_by_word(value, source, target, style, refusal)
    return ScriptConversion(
        original=value,
        source=resolved_source,
        target=target,
        transliteration_style=transliteration_style,
        words=words,
    )


def _words_as_typed(
    value: str,
    transcription: ascii_codes.Transcription,
    code: ascii_codes.AsciiCode,
    words: tuple[ScriptWordConversion, ...],
) -> Iterator[ScriptWordConversion]:
    """Put the typed text and its places back into ``words``, which were read from Unicode."""

    # The words hold every character of the text but white space, in order.
    places = [
        place
        for char, place in zip(transcription.text, transcription.places, strict=True)
        if not char.isspace()
    ]
    start = len(value) - len(value.lstrip())
    done = 0
    for word in words:
        own = places[done : done + len(word.original)]
        done += len(word.original)
        end = _end_of_word(value, own[-1][1], places[done][0]) if done < len(places) else len(value)
        original = value[start:end].rstrip()
        omitted: dict[int, OmittedSign] = {}  # two characters can come from one typed sign
        for sign in word.omitted:
            at, to = own[sign.index]
            typed, name, reason = value[at:to], sign.name, sign.reason
            if typed in code.left_out:
                name, reason = f"`{typed}` in {code.name}", code.left_out[typed]
            elif to - at > 1 and typed not in code.signs:
                name = f"`{typed}`"  # an ellipsis, or digits that are no accent
            omitted.setdefault(at, OmittedSign(at - start, typed, name, reason))
        yield replace(
            word,
            original=original,
            source_ambiguities=tuple(
                replace(
                    ambiguity,
                    index=own[ambiguity.index][0] - start,
                    input=value[slice(*own[ambiguity.index])],
                )
                for ambiguity in word.source_ambiguities
            ),
            omitted=tuple(omitted.values()),
            error=word.error
            and f"{original} is read as {word.original}: {word.error}".replace(
                ascii_codes.LEFT_OUT, ""
            ),
        )
        start = end


def _end_of_word(value: str, after: int, before: int) -> int:
    """Where the next word starts. Between ``after`` and ``before`` are only spaces and signs that
    became no character, such as ETCBC's `-`. Those after the last space belong to the next word."""

    spaces = [index for index in range(after, before) if value[index].isspace()]
    return spaces[-1] + 1 if spaces else before


def _convert_word_by_word(
    value: str,
    source: ConversionScript | None,
    target: ConversionScript,
    style: TransliterationStyle,
    refusal: NormalizationError,
) -> tuple[ConversionScript, tuple[ScriptWordConversion, ...]]:
    """Convert what can be converted; raise ``refusal`` if that is nothing."""

    resolved = source or _script_of_text(value)
    if resolved is None:
        raise refusal
    text = _source_text(resolved, value, named=source is not None)
    parts = [part for word in split_words(value) for part in split_at_separators(word, text)]
    if source is None and resolved is ConversionScript.CAL_CODE:
        _refuse_capitals_only_words([*value.split(), *parts])
        _refuse_unnamed_mandaic_code(parts, text)
    words: list[ScriptWordConversion] = []
    first_error: NormalizationError | None = None
    for part in parts:
        try:
            words.append(_convert_part(part, resolved, text, target, style))
        except NormalizationError as error:
            first_error = first_error or error
            words.append(ScriptWordConversion(part, (), (), error=str(error)))
    if not any(word.candidates for word in words):
        raise first_error or refusal
    return resolved, tuple(words)


def _convert_part(
    part: str,
    source: ConversionScript,
    text: SourceText,
    target: ConversionScript,
    style: TransliterationStyle,
) -> ScriptWordConversion:
    cleaned = clean_word(part, text)
    if not cleaned.text:
        return ScriptWordConversion(part, (), (), omitted=cleaned.omitted)
    left_out = _LeftOut(strict=False)
    _source, (parsed,) = _parse(cleaned.text, source, left_out)
    rendered = _render_word(parsed, target, style, left_out)
    omitted = cleaned.omitted + tuple(
        replace(sign, index=cleaned.positions[sign.index]) for sign in left_out.signs
    )
    return replace(
        rendered,
        original=part,
        source_ambiguities=tuple(
            replace(ambiguity, index=cleaned.positions[ambiguity.index])
            for ambiguity in rendered.source_ambiguities
        ),
        omitted=tuple(sorted(omitted, key=lambda sign: sign.index)),
    )


def _as_script(value: str, name: str) -> ConversionScript:
    try:
        return ConversionScript(value)
    except ValueError:
        raise UnsupportedQueryError(
            f"unknown {name} {value!r}; use one of "
            + ", ".join(script.value for script in ConversionScript)
        ) from None


def _script_of_text(value: str) -> ConversionScript | None:
    """The one script whose letters ``value`` has. Roman letters beside another script are not
    counted: those words are reported as not converted."""

    found = {
        script
        for char in value
        for script, text in _SOURCE_TEXTS.items()
        if not text.roman and text.is_letter(char)
    }
    if len(found) > 1:
        raise _AmbiguousSourceError(
            "the text mixes "
            + " and ".join(sorted(_SCRIPT_DISPLAY_NAMES[script] for script in found))
            + " letters; pass source to convert the words of one script"
        )
    if found:
        return found.pop()
    composed = unicodedata.normalize("NFC", value)
    if any(char in _UNICODE_TRANSLITERATION_SPECIAL for char in composed) or any(
        form in composed for form in _VOWEL_MARK_FORMS
    ):
        return ConversionScript.UNICODE_TRANSLITERATION
    if any(char in _ROMAN_CAL_CODE_LETTERS for char in composed):
        return ConversionScript.CAL_CODE
    return None


def _refuse_unnamed_mandaic_code(parts: list[str], text: SourceText) -> None:
    """Ask for ``source`` where the words, without the signs around them, may be Mandaic code."""

    code = " ".join(_code_alone(part, text) for part in parts)
    if _may_be_mandaic_code(code) and any(char in _MANDAIC_VOWELS for char in code):
        raise _mandaic_or_vowels(code)


def _code_alone(part: str, text: SourceText) -> str:
    """``part`` without the signs that are left out, such as the `_1` of `malka_1`."""

    try:
        return clean_word(part, text).text
    except UnsupportedQueryError:
        return "".join(char for char in part if text.is_letter(char) or char in text.marks)


# The capitals that can stand alone: K M N (finals), T, P, šureq, and the letters of CAL's Mandaic
# code, which have their own message.
_CAPITALS_IN_CAL_CODE = "KMNTPUDHS"


def _refuse_capitals_only_words(words: Iterable[str]) -> None:
    """ETCBC and SEDRA write every letter as a capital, and some words then look like CAL code:
    ETCBC `TPT` is תפת, not the CAL code of טפט with emphatic p (R-113). `&` is ETCBC's maqaf,
    which no word starts with, and CAL's sin (`&AM`)."""

    words = tuple(words)
    only_capitals = not any(
        char.isalpha() and char not in ascii_uppercase for word in words for char in word
    )
    for word in words:
        letters = [char for char in word if char.isalpha()]
        if (
            letters
            and all(char in ascii_uppercase for char in letters)
            and not any(char in ")($" for char in word)
            and not _starts_with_cal_sin(word)
            and (
                len(letters) > 1
                or any(char in "<>/;&" for char in word)
                # A single letter: CAL code has some of them as capitals.
                or (only_capitals and letters[0] not in _CAPITALS_IN_CAL_CODE)
            )
        ):
            raise _AmbiguousSourceError(
                f"{word} has capital letters only, as in ETCBC's and SEDRA's ASCII codes; pass "
                + ", ".join(f"source='{code.value}'" for code in _ASCII_CODES)
                + ", or source='cal_code' if it is CAL code"
            )


def _starts_with_cal_sin(word: str) -> bool:
    """Whether `&` stands before the letters, as in `“&AM”`, whatever signs stand before it."""

    return next((char for char in word if char.isalpha() or char == "&"), "") == "&"


def _may_be_mandaic_code(value: str) -> bool:
    """Whether every word has only letters of CAL's Mandaic code, apart from a stop at its end."""

    return all(
        char in _MANDAIC_CAL_CODE_LETTERS for word in value.split() for char in word.rstrip(".:,;%")
    )


def _mandaic_or_vowels(value: str) -> _AmbiguousSourceError:
    word = next(word for word in value.split() if any(char in _MANDAIC_VOWELS for char in word))
    return _AmbiguousSourceError(
        f"{word} is either CAL code with vowels or CAL's Mandaic code, where a, u and "
        "i are letters; pass source='cal_code' or source='mandaic_cal_code'"
    )


def _parse(
    value: str, source: ConversionScript | None, left_out: _LeftOut | None = None
) -> tuple[ConversionScript, tuple[_ParsedWord, ...]]:
    """Read ``value``. With ``left_out``, points that cannot be read are reported there."""

    if not value.split():
        raise UnsupportedQueryError("conversion input is empty after trimming surrounding spaces")
    if source is None and all(char.isascii() or not char.isalpha() for char in value):
        # `;` ends a word in CAL code and is a vowel or a letter in the other codes.
        _refuse_capitals_only_words([*value.split(), *split_words(value)])
    candidate = " ".join(split_words(value))
    left_out = left_out or _LeftOut(strict=True)

    if source is None and any(_is_paleo_hebrew_block(char) for char in candidate):
        source = ConversionScript.PALEO_HEBREW
    if source is ConversionScript.PALEO_HEBREW:
        return source, _parse_paleo_hebrew(candidate)
    if source is ConversionScript.SYRIAC_CAL_CODE:
        return source, tuple(_west_code(word) for word in candidate.split())
    if source is ConversionScript.MANDAIC_CAL_CODE:
        return source, _parse_mandaic_cal_code(candidate)
    if source is ConversionScript.MANDAIC_TRANSLITERATION:
        return source, _parse_mandaic_transliteration(candidate)
    if source in {None, ConversionScript.HEBREW} and (
        _is_pointed_hebrew(candidate) or not left_out.strict
    ):
        return ConversionScript.HEBREW, _parse_pointed_hebrew(candidate, left_out)
    if source in {None, ConversionScript.SYRIAC} and _has_syriac_signs(candidate):
        return ConversionScript.SYRIAC, _parse_syriac_with_signs(candidate, left_out)
    if (
        source in {None, ConversionScript.CAL_CODE}
        and candidate.isascii()
        and any(char in _FINAL_CAPITALS for char in candidate)
    ):
        return ConversionScript.CAL_CODE, _parse_cal_code_with_final_capitals(candidate)

    representation = _SCRIPT_TO_REPRESENTATION[source] if source is not None else None
    try:
        conversion = convert_to_cal_code(candidate, representation=representation)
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
        source is None and resolved is ConversionScript.CAL_CODE and _may_be_mandaic_code(candidate)
    )
    try:
        parsed = _parsed_from_conversion(conversion, mandaic=resolved is ConversionScript.MANDAIC)
    except UnsupportedQueryError as exc:
        if may_be_mandaic_code:
            raise _AmbiguousSourceError(
                f"{exc}. If this is CAL's Mandaic code, where a, u and i are letters, "
                "pass source='mandaic_cal_code'"
            ) from exc
        raise
    if may_be_mandaic_code and any(char in _MANDAIC_VOWELS for char in candidate):
        raise _mandaic_or_vowels(candidate)
    return resolved, parsed


def _parsed_from_conversion(
    conversion: CalCodeConversion, *, mandaic: bool
) -> tuple[_ParsedWord, ...]:
    parsed: list[_ParsedWord] = []
    for word in conversion.words:
        readings: list[_Reading] = []
        notes: list[str] = []
        for candidate in word.candidates:
            if mandaic:
                readings.append(_mandaic_reading(candidate))
            else:
                kept, dropped = _tokenize_cal_code(candidate)
                # A letter typed with its marks (š as s + caron) is one character of CAL code.
                typed = [
                    index
                    for index, char in enumerate(word.original)
                    if not unicodedata.category(char).startswith("M")
                ]
                readings.extend(
                    replace(reading, positions=tuple(typed[i] for i in reading.positions))
                    for reading in kept
                )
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


def _holds_signs(token: str) -> bool:
    """A consonant, or the waw of šureq and plene holem: a letter that a sign can stand on."""

    return token in _CONSONANTS or token in _VOWEL_LETTER_TOKENS


def _is_sign_token(token: str) -> bool:
    return token.startswith(_SIGN_PREFIX)


def _split_end_signs(code: str) -> tuple[str, str]:
    """``code`` without the punctuation at its end, and that punctuation: `%`, `,`, `;` or `+`."""

    body = code.rstrip("%,;")
    if body == code and code.endswith("+"):
        body = code[:-1]
        last_part = body.split(_COMPOUND_JOINER)[-1]
        if last_part and not any(char in _SPOKEN_VOWELS for char in last_part):
            raise UnsupportedQueryError(f"{_MAQAF_NEEDS_A_VOWEL}; {code} is not converted")
    return body, code[len(body) :]


def _tokenize_cal_code(code: str) -> tuple[tuple[_Reading, ...], tuple[str, ...]]:
    """Return the readings of ``code`` as pivot tokens, and why any reading was dropped.

    A word is read with CAL's Jewish Aramaic pointing (a bare `:` is shewa, `.` is dagesh) and,
    if it has a bare `:` or a `.`, also with CAL's Syriac diacritics (syame, supralinear point).
    """

    body, end_signs = _split_end_signs(code)
    slots: list[tuple[str, ...]] = []
    positions: list[int] = []
    index = 0
    while index < len(body):
        char = body[index]
        positions.append(index)
        if char in _CONSONANTS or char in {_COMPOUND_JOINER, _BOUND_FORM}:
            slots.append((char,))
        elif char == ":" and code[index + 1 : index + 2] in {"a", "e", "o", "A"}:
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
        elif char == "+":
            raise UnsupportedQueryError(
                f"CAL `+` inside {code} is not converted: it is maqaf at the end of a word, and "
                "CAL's lexicon links also write ṭeth as `+`"
            )
        else:
            raise UnsupportedQueryError(
                f"CAL diacritic, punctuation or editorial sign `{char}` in {code} is not "
                "converted: script conversion converts consonants, CAL's Jewish Aramaic "
                "vowel codes, dagesh, syame, maqaf and final punctuation only"
            )
        index += 1
    parts_with_letter = [False]
    for slot in slots:
        if slot[0] == _COMPOUND_JOINER:
            parts_with_letter.append(False)
        elif _holds_signs(slot[0]):
            parts_with_letter[-1] = True
    if not any(parts_with_letter):
        raise UnsupportedQueryError(f"{code} has no letter")
    if not all(parts_with_letter):
        raise UnsupportedQueryError(
            f"CAL's compound joiner `@` in {code} must stand between two parts of a compound"
        )
    for index, sign in enumerate(end_signs, start=len(body)):
        slots.append((_SIGN_PREFIX + sign,))
        positions.append(index)
    jewish = tuple(slot[0] for slot in slots)
    syriac = tuple(slot[-1] for slot in slots)
    for token, last in zip(jewish, _last_letters(jewish), strict=True):
        if token in _FINAL_CAPITALS and not last:
            raise UnsupportedQueryError(
                f"CAL `{token}` ({_LETTER_NAMES[token]}) in {code} stands inside a word: CAL's "
                "text pages write it at the end of a word, and how CAL renders it inside one "
                "is not known, so it is not converted"
            )
    readings: list[_Reading] = []
    errors: list[str] = []
    for tokens in dict.fromkeys((jewish, syriac)):
        error = _pointing_error(tokens, code) or _syame_error(tokens, code)
        if error is None:
            readings.append(_Reading(code, tokens, tuple(positions)))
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


def _syame_error(tokens: tuple[str, ...], code: str) -> str | None:
    """Syame marks a word as plural once, and `O` is a Jewish Aramaic code (R-111). Without this
    rule every shewa of a pointed word would also be read as a syame."""

    if _SYAME not in tokens:
        return None
    if tokens.count(_SYAME) > 1:
        return f"{code} has more than one `:`, and one syame is read in a word"
    has_letter = False  # before the syame, in the same part of a compound
    for token in tokens[: tokens.index(_SYAME)]:
        has_letter = token != _COMPOUND_JOINER and (has_letter or _holds_signs(token))
    if not has_letter:
        return f"CAL `:` in {code}, read as syame, has no letter before it"
    if _VOWEL_PREFIX + "O" in tokens:
        return f"{code} has both a syame and `O`, which is a Jewish Aramaic code"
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


def _parse_cal_code_with_final_capitals(value: str) -> tuple[_ParsedWord, ...]:
    """CAL code with CAL's capital final letters, which cal_convert_to_code does not take."""

    typed = value.split()
    for word in typed:
        for char in word:
            if char not in _CAL_CODE_ALLOWED and char not in _FINAL_CAPITALS:
                raise UnsupportedQueryError(
                    f"query is not valid cal_code input: {_describe_character(char)} in {word}"
                )
    lowered = value.translate(_LOWERED_FINAL_CAPITALS)
    try:
        conversion = convert_to_cal_code(lowered, representation=InputRepresentation.CAL_CODE)
    except AmbiguousQueryError as exc:
        raise UnsupportedQueryError(str(exc)) from exc
    words = tuple(
        replace(word, original=original, candidates=(original,))
        for word, original in zip(conversion.words, typed, strict=True)
    )
    return _parsed_from_conversion(replace(conversion, words=words), mandaic=False)


def _parse_mandaic_cal_code(value: str) -> tuple[_ParsedWord, ...]:
    return tuple(
        _ParsedWord(word, (word,), (_mandaic_reading(word),), ()) for word in value.split()
    )


def _mandaic_reading(code: str) -> _Reading:
    tokens = _tokenize_mandaic_cal_code(code)
    return _Reading(code, tokens, (0,) * len(tokens))  # letters only: no sign needs its place


def _parse_mandaic_transliteration(value: str) -> tuple[_ParsedWord, ...]:
    words: list[_ParsedWord] = []
    for word in value.split():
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
        words.append(_ParsedWord(word, (cal_code,), (_mandaic_reading(cal_code),), ()))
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
            f"{described}: Hebrew punctuation is converted only at the end of a word, sof pasuq "
            "to CAL `%` and maqaf to CAL `+`"
        )
    return (
        f"{described}: only dagesh and the Hebrew vowel points named on CAL's coding page are "
        "converted"
    )


@dataclass(slots=True)
class _HebrewLetter:
    """One Hebrew letter with its points; ``*_at`` is where each point was typed."""

    char: str
    at: int
    vowel: str | None = None  # CAL's code
    vowel_at: int = 0
    dagesh: bool = False
    dagesh_at: int = 0
    unit: str | None = None  # CAL's `U` or `O`, for a waw with its point

    @property
    def bare_waw(self) -> bool:
        return self.char == _HEBREW_WAW and self.vowel is None and not self.dagesh


def _move_holam_to_bare_waw(word: str, letters: list[_HebrewLetter], left_out: _LeftOut) -> None:
    """ETCBC writes plene holem as a holam on the letter before a bare waw (`yo` + `w`), CAL as a
    holam on the waw (`yOmAt`). Give the holam to the waw, as CAL does (R-113)."""

    typed_vowels = [letter.vowel for letter in letters]
    bare_waws = [letter.bare_waw for letter in letters]
    for index in range(1, len(letters)):
        if not bare_waws[index] or typed_vowels[index - 1] != "o":
            continue
        holder, waw = letters[index - 1], letters[index]
        if holder.char == _HEBREW_WAW and index == 1:
            continue  # a word-initial waw with holam, which _read_vowel_letters leaves out
        holder.vowel = None
        if holder.char == _HEBREW_WAW and typed_vowels[index - 2] is None:
            left_out.add(
                word,
                holder.vowel_at,
                _HEBREW_POINTS["o"],
                "before another waw it can be read two ways, as plene holem and waw (CAL `Ow`) or "
                "as waw and plene holem (CAL `wO`)",
            )
        else:
            waw.vowel, waw.vowel_at = "o", holder.vowel_at


def _read_vowel_letters(word: str, letters: list[_HebrewLetter], left_out: _LeftOut) -> None:
    """Find CAL's `U` (waw with dagesh and no vowel) and `O` (waw with holam), as CAL's own
    Hebrew renders them (R-112)."""

    after_vowel = False
    for index, letter in enumerate(letters):
        if letter.char == _HEBREW_WAW and letter.vowel == "o":
            refusal = None
            if index == 0:
                refusal = (
                    "a waw at the start of a word is not plene holem (CAL `O`), and CAL's pages "
                    "show no consonantal waw with holam"
                )
            elif letter.dagesh or after_vowel:
                refusal = (
                    "it is on a consonantal waw, so it is not plene holem (CAL `O`), and CAL's "
                    "pages show no consonantal waw with holam"
                )
            if refusal is None:
                letter.unit = "O"
            else:
                letter.vowel = None
                left_out.add(word, letter.vowel_at, _HEBREW_POINTS["o"], refusal)
                if letter.dagesh:
                    letter.dagesh = False
                    left_out.add(
                        word,
                        letter.dagesh_at,
                        _HEBREW_DAGESH,
                        "without its holam the waw would read as šureq (CAL `U`)",
                    )
        elif letter.char == _HEBREW_WAW and letter.dagesh and letter.vowel is None:
            if after_vowel:
                letter.dagesh = False
                left_out.add(
                    word,
                    letter.dagesh_at,
                    _HEBREW_DAGESH,
                    "its waw has no vowel and follows a vowel, so it is not šureq (CAL `U`)",
                )
            else:
                letter.unit = "U"
        after_vowel = letter.vowel is not None or letter.unit is not None


def _split_hebrew_end_signs(word: str) -> tuple[str, str]:
    body = word.rstrip("׃")
    if body == word and word.endswith("־"):
        body = word[:-1]
    return body, word[len(body) :]


def _parse_pointed_hebrew(value: str, left_out: _LeftOut) -> tuple[_ParsedWord, ...]:
    """Read pointed Hebrew: consonants through convert_to_cal_code, points through prova and
    CAL's own Hebrew rendering (R-111, R-112, R-114)."""

    return tuple(_parse_pointed_hebrew_word(word, left_out) for word in value.split())


def _parse_pointed_hebrew_word(word: str, left_out: _LeftOut) -> _ParsedWord:
    body, end_signs = _split_hebrew_end_signs(word)
    skeleton: list[str] = []
    positions: list[int] = []  # index in ``word`` of each skeleton character
    letters: list[_HebrewLetter] = []
    for index, char in _hebrew_chars(body):
        if char in _HEBREW_POINT_TO_VOWEL or char == _HEBREW_DAGESH:
            if not letters:
                left_out.add(word, index, char, "it has no letter before it")
            elif char == _HEBREW_DAGESH:
                if letters[-1].dagesh:
                    left_out.add(word, index, char, "its letter has more than one dagesh")
                    continue
                letters[-1].dagesh, letters[-1].dagesh_at = True, index
            elif letters[-1].vowel is not None:
                left_out.add(word, index, char, "its letter has more than one vowel point")
            else:
                letters[-1].vowel, letters[-1].vowel_at = _HEBREW_POINT_TO_VOWEL[char], index
        elif char in _HEBREW_SHIN_SIN_DOTS:
            if not left_out.strict and not (letters and letters[-1].char == "ש"):
                left_out.add(word, index, char, "it is not on a shin")
                continue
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
            letters.append(_HebrewLetter(char, index))
    if not letters:
        raise UnsupportedQueryError(f"{word} has no Hebrew letter")
    _move_holam_to_bare_waw(word, letters, left_out)
    _read_vowel_letters(word, letters, left_out)
    if end_signs == "־" and not any(
        letter.unit or letter.vowel not in {None, ":"} for letter in letters
    ):
        left_out.add(word, len(body), end_signs, _MAQAF_NEEDS_A_VOWEL)
        end_signs = ""
    try:
        conversion = convert_to_cal_code(
            "".join(skeleton), representation=InputRepresentation.HEBREW
        )
    except AmbiguousQueryError as exc:
        raise UnsupportedQueryError(str(exc)) from exc
    (consonants,) = conversion.words
    readings: list[_Reading] = []
    for candidate in consonants.candidates:
        if len(candidate) != len(letters):
            raise UnsupportedQueryError(
                f"{word}: its CAL-code letters do not line up with its Hebrew letters"
            )
        parts: list[tuple[str, str, int]] = []  # CAL code, token, index in ``word``
        for code, letter in zip(candidate, letters, strict=True):
            if letter.unit is not None:
                at = letter.vowel_at if letter.unit == "O" else letter.dagesh_at
                parts.append((letter.unit, _VOWEL_PREFIX + letter.unit, at))
                continue
            parts.append((code, code, letter.at))
            if letter.dagesh:
                parts.append((".", _DAGESH, letter.dagesh_at))
            if letter.vowel is not None:
                parts.append((letter.vowel, _VOWEL_PREFIX + letter.vowel, letter.vowel_at))
        readings.append(_reading(parts, _HEBREW_END_SIGNS, end_signs, len(body)))
    return _ParsedWord(
        word,
        tuple(reading.cal_code for reading in readings),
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


def _reading(
    parts: list[tuple[str, str, int]], signs: Mapping[str, str], end_signs: str, at: int
) -> _Reading:
    """``parts`` (CAL code, token, index) and then the punctuation that starts at ``at``."""

    for index, char in enumerate(end_signs, start=at):
        parts.append((signs[char], _SIGN_PREFIX + signs[char], index))
    return _Reading(
        "".join(code for code, _token, _index in parts),
        tuple(token for _code, token, _index in parts),
        tuple(index for _code, _token, index in parts),
    )


def _has_syriac_signs(value: str) -> bool:
    return any(char in _SYRIAC_END_SIGNS or char in _SYR_CODES for char in value) and any(
        _SOURCE_TEXTS[ConversionScript.SYRIAC].is_letter(char) for char in value
    )


def _west_code(word: str) -> _ParsedWord:
    """Read only explicitly named Syriac code. Tokens follow script order."""
    body = word.rstrip("%,;")
    parts: list[tuple[str, str, int]] = []
    for index, char in enumerate(body):
        if char in _SYRIAC:
            parts.append((char, char, index))
        elif char in "aAei.:_":
            if char in "i_" and len(parts) >= 2 and parts[-1][1] == ("y" if char == "i" else "w"):
                # The mater follows the vowel sign in Unicode. Keep CAL order in cal_code.
                mater = parts.pop()
                parts.append((char, _SYR_TOKEN + ("i" if char == "i" else "u"), index))
                parts.append(mater)
            else:
                parts.append((char, _SYAME if char == ":" else _SYR_TOKEN + char, index))
        else:
            raise UnsupportedQueryError(f"Unverified Syriac CAL code {char!r} in {word}")
    if not body:
        raise UnsupportedQueryError("Syriac code needs a letter")
    _check_west(parts, word)
    reading = _reading(parts, {c: c for c in "%,;"}, word[len(body) :], len(body))
    if "".join(_west_cal_order(reading.tokens)) != word:
        raise UnsupportedQueryError(f"Vowel in {word} must follow its mater in CAL code")
    return _ParsedWord(word, (word,), (replace(reading, cal_code=word),), ())


def _check_west(parts: list[tuple[str, str, int]], word: str) -> None:
    letter = ""
    vowel = dot = syame = False
    if (
        len(parts) == 2
        and parts[0][1] in {"w", "b", "l", "d", "k"}
        and parts[1][1] == _SYR_TOKEN + "_"
    ):
        raise UnsupportedQueryError(f"{word} may be a bound form; its underscore is ambiguous")
    letter_index = 0
    for i, (_code, token, position) in enumerate(parts):
        if token in _SYRIAC:
            letter_index = i
            letter = token
            vowel = dot = False
        elif not letter:
            raise UnsupportedQueryError(f"Syriac point in {word} needs a preceding letter")
        elif vowel and token in {_SYAME, _SYR_TOKEN + ".", _SYR_TOKEN + "_"}:
            raise UnsupportedQueryError(f"Syriac points must precede the vowel in {word}")
        elif token == _SYAME:
            if syame:
                raise UnsupportedQueryError(f"More than one syame in {word}")
            syame = True
        elif token in {_SYR_TOKEN + ".", _SYR_TOKEN + "_"}:
            if dot or (
                letter not in "bgdkpt" and not (letter == "h" and word[position] in {".", "ܿ"})
            ):
                raise UnsupportedQueryError(f"Unverified hard or soft point on {letter} in {word}")
            dot = True
        else:
            if (
                token == _SYR_TOKEN + "i"
                and letter == "y"
                and letter_index
                and (i + 1 == len(parts) or parts[i + 1][1] != "y")
            ):
                raise UnsupportedQueryError(
                    f"Hbasa on a medial yodh in {word} would move to the preceding letter"
                )
            if vowel:
                raise UnsupportedQueryError(f"Two vowels on one letter in {word}")
            vowel = True


def _parse_syriac_with_signs(value: str, left_out: _LeftOut) -> tuple[_ParsedWord, ...]:
    words: list[_ParsedWord] = []
    for word in value.split():
        body = word.rstrip("".join(_SYRIAC_END_SIGNS))
        letters = [index for index, char in enumerate(body) if char not in _SYR_CODES]
        if not letters:
            raise UnsupportedQueryError(f"{word} has no Syriac letter")
        conversion = convert_to_cal_code(
            "".join(body[index] for index in letters), representation=InputRepresentation.SYRIAC
        )
        (consonants,) = conversion.words
        readings: list[_Reading] = []
        for candidate in consonants.candidates:
            parts: list[tuple[str, str, int]] = []
            syame = False
            for index, char in enumerate(body[: letters[0]]):
                left_out.add(word, index, char, "it has no letter before it")
            for n, (letter, index) in enumerate(zip(candidate, letters, strict=True)):
                parts.append((letter, letter, index))
                end = letters[n + 1] if n + 1 < len(letters) else len(body)
                # CAL places points and syame before vowels, including vowels
                # carried by the next letter. Keep positions in the typed order.
                positions = sorted(
                    range(index + 1, end), key=lambda pos: _SYR_CODES[body[pos]] not in "._:"
                )
                for pos in positions:
                    mark = _SYR_CODES[body[pos]]
                    if mark == ":":
                        if syame:
                            left_out.add(
                                word, pos, body[pos], "its word has another syame, and one is read"
                            )
                            continue
                        syame = True
                    if mark == "u" and body[end : end + 1] != "ܘ":
                        raise UnsupportedQueryError(f"Esasa in {word} requires a following waw")
                    parts.append((mark, _SYAME if mark == ":" else _SYR_TOKEN + mark, pos))
            _check_west(parts, word)
            reading = _reading(parts, _SYRIAC_END_SIGNS, word[len(body) :], len(body))
            readings.append(replace(reading, cal_code="".join(_west_cal_order(reading.tokens))))
        words.append(
            _ParsedWord(
                word,
                tuple(r.cal_code for r in readings),
                tuple(readings),
                tuple(replace(a, index=letters[a.index]) for a in consonants.ambiguities),
            )
        )
    return tuple(words)


def _west_cal_order(tokens: tuple[str, ...]) -> list[str]:
    codes = [_cal_code_of(t) for t in tokens]
    for i, token in enumerate(tokens[:-1]):
        if token == _SYR_TOKEN + "i" and tokens[i + 1] == "y":
            codes[i : i + 2] = ["y", "i"]
        elif token == _SYR_TOKEN + "u" and tokens[i + 1] == "w":
            codes[i : i + 2] = ["w", "_"]
    return codes


def _reads_as_mandaic(value: str) -> bool:
    composed = unicodedata.normalize("NFC", value)
    return any(char in "aui" for char in composed) and all(
        char == " " or char in _MANDAIC_TRANSLITERATION_TO_CAL_CODE for char in composed
    )


def _is_paleo_hebrew_block(char: str) -> bool:
    return _PALEO_HEBREW_BLOCK[0] <= char <= _PALEO_HEBREW_BLOCK[1]


def _parse_paleo_hebrew(value: str) -> tuple[_ParsedWord, ...]:
    words: list[_ParsedWord] = []
    for word in value.split():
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
                tuple(
                    _Reading(candidate, tuple(candidate), tuple(range(len(candidate))))
                    for candidate in candidates
                ),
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
    word: _ParsedWord,
    target: ConversionScript,
    style: TransliterationStyle,
    left_out: _LeftOut | None = None,
) -> ScriptWordConversion:
    """Write ``word`` in ``target``. A reading is written without some of its signs only where
    ``left_out`` takes them, and only if no reading can be written whole."""

    written, unconvertible = _write_readings(word.readings, target, style)
    if not written and left_out is not None:
        written, unconvertible = _write_readings(word.readings, target, style, left_out, word)
    outputs: list[str] = []
    target_ambiguities: dict[tuple[int, str, tuple[str, ...]], TargetAmbiguity] = {}
    for item in written:
        for index, alternatives in item.slots:
            if len(alternatives) > 1:
                place, token = item.tokens[index]
                offset = sum(len(_cal_code_of(before)) for before in item.reading.tokens[:place])
                ambiguity = TargetAmbiguity(offset, _cal_code_of(token), alternatives)
                target_ambiguities[(offset, ambiguity.cal_code, alternatives)] = ambiguity
        for parts in _bounded_product(tuple(alternatives for _index, alternatives in item.slots)):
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


_PlacedToken = tuple[int, str]  # index of the token in its reading, token
_DroppedSign = tuple[int, str, str | None]  # index of the token in its reading, token, reason


@dataclass(frozen=True, slots=True)
class _Written:
    """One reading as the target writes it."""

    reading: _Reading
    tokens: tuple[_PlacedToken, ...]  # those that are written
    dropped: tuple[_DroppedSign, ...]
    slots: list[tuple[int, tuple[str, ...]]]  # index in ``tokens``, ways to write that letter


def _write_readings(
    readings: tuple[_Reading, ...],
    target: ConversionScript,
    style: TransliterationStyle,
    left_out: _LeftOut | None = None,
    word: _ParsedWord | None = None,
) -> tuple[list[_Written], list[Unconvertible]]:
    """Return the readings that ``target`` can write, and those it cannot."""

    written: list[_Written] = []
    unconvertible: list[Unconvertible] = []
    codes: set[str] = set()  # of the readings written so far
    for reading in readings:
        if left_out is not None and target is ConversionScript.HEBREW and reading.cal_code in codes:
            continue  # the Syriac reading of the same code, whose signs Hebrew does not have
        try:
            tokens = tuple(enumerate(reading.tokens))
            dropped: tuple[_DroppedSign, ...] = ()
            if left_out is not None:
                tokens, dropped = _without_unwritable_signs(reading, target, style)
            slots = _render_letters(tuple(token for _index, token in tokens), target, style)
        except _NoTargetLetterError as exc:
            item = Unconvertible(cal_code=reading.cal_code, reason=exc.reason)
            if item not in unconvertible:
                unconvertible.append(item)
            continue
        written.append(_Written(reading, tokens, dropped, slots))
        codes.add(reading.cal_code)
    if left_out is not None and word is not None:
        _report_dropped_signs(written, word.original, target, left_out)
    return written, unconvertible


def _report_dropped_signs(
    written: list[_Written], word: str, target: ConversionScript, left_out: _LeftOut
) -> None:
    syame_places = {
        item.reading.positions[index]
        for item in written
        for index, token in item.tokens
        if token == _SYAME
    }
    for item in written:
        for index, token, reason in item.dropped:
            place = item.reading.positions[index]
            character, name = _sign_as_typed(token, word[place])
            if reason is None:
                reason = _no_form(token, target, typed_as_code=word[place].isascii())
                if place in syame_places:
                    reason += "; another candidate has it as syame"
            left_out.add(word, place, character, reason, name=name)


def _without_unwritable_signs(
    reading: _Reading, target: ConversionScript, style: TransliterationStyle
) -> tuple[tuple[_PlacedToken, ...], tuple[_DroppedSign, ...]]:
    """Take out the signs that ``target`` has no form for, from the last token to the first.

    šureq and plene holem keep their waw. A letter without a form is not taken out: the caller's
    ``_render_letters`` refuses it.
    """

    kept: list[_PlacedToken] = []  # reversed
    dropped: list[_DroppedSign] = []
    for index in range(len(reading.tokens) - 1, -1, -1):
        token = reading.tokens[index]
        if _is_letter_token(token):
            kept.append((index, token))
            continue
        reason: str | None = None  # None: the target has no form for the sign
        try:
            _render_letter(token, target, style, final=False)
            if target is ConversionScript.HEBREW:
                try:
                    _check_hebrew_reads_back(
                        reading.tokens[max(0, index - 2) : index],
                        token,
                        tuple(after for _index, after in kept[-1:-3:-1]),
                    )
                except _NoTargetLetterError as exc:
                    reason = exc.reason
                    raise
        except _NoTargetLetterError:
            dropped.append((index, token, reason))
            if token in _VOWEL_LETTER_TOKENS:
                kept.append((index, "w"))
        else:
            kept.append((index, token))
    if target is ConversionScript.HEBREW and kept[0][1] == _MAQAF and not _ends_pointed(kept):
        index, token = kept.pop(0)
        dropped.append((index, token, _MAQAF_NEEDS_A_VOWEL))
    return tuple(reversed(kept)), tuple(dropped)


def _ends_pointed(from_the_end: list[_PlacedToken]) -> bool:
    """Whether the last part of a word still has a vowel, so that Hebrew reads its maqaf."""

    for _index, token in from_the_end:
        if token == _COMPOUND_JOINER:
            return False
        if _is_vowel_token(token) and token != _VOWEL_PREFIX + ":":
            return True
    return False


def _is_letter_token(token: str) -> bool:
    return token in _LETTER_NAMES or token == _COMPOUND_JOINER


_HEBREW_SIGN_AS_TYPED = {
    **{_VOWEL_PREFIX + code: point for code, point in _HEBREW_POINTS.items()},
    _VOWEL_PREFIX + "U": _HEBREW_DAGESH,
    _VOWEL_PREFIX + "O": _HEBREW_POINTS["o"],
    _DAGESH: _HEBREW_DAGESH,
}


def _sign_as_typed(token: str, typed: str) -> tuple[str, str]:
    """The sign that ``token`` was read from, and its name. ``typed`` is the character at its
    place: part of a CAL code, or a Hebrew presentation form that holds the sign."""

    if typed.isascii():
        if token.startswith(_SYR_TOKEN):
            point = _SYR_POINTS[token[len(_SYR_TOKEN) :]]
            return typed, f"CAL `{typed}` ({unicodedata.name(point)})"
        return _cal_code_of(token), _cal_sign_label(token)
    char = _HEBREW_SIGN_AS_TYPED.get(token, typed)
    return char, _describe_character(char)


def _no_form(token: str, target: ConversionScript, *, typed_as_code: bool) -> str:
    no_form = f"it has no form in {_SCRIPT_DISPLAY_NAMES[target]}"
    if token in _VOWEL_LETTER_TOKENS and typed_as_code:  # `U` and `O` are waw and point in one
        return f"only its waw is written: the point has no form in {_SCRIPT_DISPLAY_NAMES[target]}"
    if token == _SYAME:
        return f"read as syame, the mark of the plural, {no_form}"
    if token == _VOWEL_PREFIX + ":":
        return f"read as shewa, {no_form}"
    if token == _SUPRALINEAR_POINT:
        return f"read as the Syriac supralinear point, {no_form}"
    return no_form


def _cal_sign_label(token: str) -> str:
    if token in {_DAGESH, _SUPRALINEAR_POINT}:
        return "CAL `.` (dagesh or Syriac supralinear point)"
    if token in {_SYAME, _VOWEL_PREFIX + ":"}:
        return "CAL `:` (shewa or Syriac syame)"
    if _is_vowel_token(token):
        return _vowel_label(token)
    if _is_sign_token(token):
        sign = token[len(_SIGN_PREFIX) :]
        return f"CAL `{sign}` ({_SIGN_NAMES[sign]})"
    return f"CAL `{token}` (bound form or Syriac sublinear point)"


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
    if target is ConversionScript.CAL_CODE and any(t.startswith(_SYR_TOKEN) for t in letters):
        return [(i, (c,)) for i, c in enumerate(_west_cal_order(letters))]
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
            _check_hebrew_reads_back(
                letters[max(0, index - 2) : index], letter, letters[index + 1 : index + 3]
            )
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


def _check_hebrew_reads_back(before: tuple[str, ...], letter: str, after: tuple[str, ...]) -> None:
    """Refuse the points on a waw that Hebrew would turn into another vowel letter when read
    again. ``before`` and ``after`` are up to two neighbours."""

    following = after[0] if after else None
    after_next = after[1] if len(after) > 1 else None
    if (
        letter == _DAGESH
        and before[-1:] == ("w",)
        and not (following is not None and _is_mark_token(following))
    ):
        raise _NoTargetLetterError(
            "a waw with dagesh and no vowel (CAL `w.`) is not written: Hebrew would read it as "
            "šureq (CAL `U`)"
        )
    if letter == _VOWEL_PREFIX + "o" and (before[-1:] == ("w",) or before == ("w", _DAGESH)):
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
        if token != _COMPOUND_JOINER and not _is_mark_token(token) and not _is_sign_token(token):
            open_end = False
    last.reverse()
    return last


def _render_letter(
    letter: str, target: ConversionScript, style: TransliterationStyle, *, final: bool
) -> tuple[str, ...]:
    if target is ConversionScript.CAL_CODE:
        return (_cal_code_of(letter),)
    if letter.startswith(_SYR_TOKEN):
        if target is ConversionScript.SYRIAC:
            return (_SYR_POINTS[letter[len(_SYR_TOKEN) :]],)
        raise _NoTargetLetterError(
            f"West Syriac point has no form in {_SCRIPT_DISPLAY_NAMES[target]}"
        )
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
        if target is ConversionScript.SYRIAC:
            return (_SYRIAC_SYAME,)
        raise _NoTargetLetterError(
            "CAL `:` read as the Syriac syame of CAL's coding page, which marks the plural, has no "
            f"form in {_SCRIPT_DISPLAY_NAMES[target]}"
        )
    if _is_sign_token(letter):
        sign = letter[len(_SIGN_PREFIX) :]
        form = _SIGN_FORMS.get(target.value, {}).get(sign)
        if form is not None:
            return (form,)
        raise _NoTargetLetterError(
            f"CAL `{sign}` ({_SIGN_NAMES[sign]}) has no form in {_SCRIPT_DISPLAY_NAMES[target]}"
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
    "OmittedSign",
    "ScriptConversion",
    "ScriptWordConversion",
    "TargetAmbiguity",
    "TransliterationStyle",
    "Unconvertible",
    "convert_script",
]
