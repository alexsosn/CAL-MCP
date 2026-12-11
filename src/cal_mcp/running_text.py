"""Take running text apart for local script conversion (#420, D-037).

A reader in ``script_conversion`` takes one word: the letters of its script and the signs that
have a CAL code. This module finds those words in ordinary text. It leaves out the other signs and
reports each one. It never leaves out a letter and never joins two words.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto

from cal_mcp.normalization import UnsupportedQueryError, _describe_character

NO_CAL_CODE = "CAL code has no sign for it"

# Signs that end a word wherever they stand. With a CAL code: sof pasuq, maqaf and the Syriac
# final punctuation (R-114). In Roman text the same signs are CAL's own codes.
_ENDS_WORD = "־׃܀܂܃"
_ROMAN_ENDS_WORD = ",;%"
# Other signs that stand between words, never inside one. Dashes (Unicode category Pd) too.
_SEPARATORS = frozenset(
    ",.;:!¡…·•‥"
    "׀׆"  # Hebrew paseq and nun hafukha
    "،؛۔"
    "܁܄܅܆܇܈܉"  # Syriac stops and colons
    "࠰࠱࠲࠳࠴࠵࠷࠸࠹࠺࠻࠼࠽࠾"  # Samaritan punctuation
    "࡞"  # Mandaic punctuation
    "\U00010857"  # Imperial Aramaic section sign
    "\U0001091f"  # Phoenician word separator
    "\u200b"  # zero width space
    "«»“„‟"  # quotation marks that no script writes inside a word, unlike gershayim
)
_OPENING_QUOTES = frozenset("«“„‟")  # between two words they belong to the second
_QUOTES = frozenset("\"'`´‘’‚‛”′″׳״")
# In Roman text an apostrophe may be somebody's aleph or ayin; so may a Greek breathing.
_APOSTROPHES = frozenset("'`´‘’‛′᾽᾿῾")
_PARENTHESES = frozenset("()")
_NO_LETTER_BEFORE = "it has no letter before it"
_WORD_HAS_ENDED = "another sign already ends the word"
_NOTHING_TO_JOIN = "it is CAL's compound joiner, and it has no part to join on this side"


@dataclass(frozen=True, slots=True)
class OmittedSign:
    """A sign of the input that the output does not have, and why."""

    index: int  # in the word as typed
    character: str
    name: str
    reason: str


@dataclass(frozen=True, slots=True)
class SourceText:
    """What one script's reader takes, and why the other signs of that script are left out."""

    name: str
    is_letter: Callable[[str], bool]
    marks: frozenset[str] = frozenset()  # on or between letters: points, `.`, `:`, `_`
    end_signs: frozenset[str] = frozenset()  # after the last letter: sof pasuq, maqaf
    roman: bool = False
    # Left out after a letter, though they look like letters or quotes: CAL's `~`, `F`.
    diacritics: frozenset[str] = frozenset()
    reasons: Mapping[str, str] = field(default_factory=dict)
    mark_reason: str = NO_CAL_CODE
    sign_reason: str = NO_CAL_CODE

    def reason(self, char: str) -> str:
        if char in self.reasons:
            return self.reasons[char]
        if char in _ENDS_WORD:
            return f"it is not a sign of {self.name}"
        category = unicodedata.category(char)
        if category == "Cf":
            return "it is an invisible formatting character"
        return self.mark_reason if category.startswith("M") else self.sign_reason


@dataclass(frozen=True, slots=True)
class CleanWord:
    text: str  # what the reader takes; empty if the word has no letter
    positions: tuple[int, ...]  # index in the word as typed of each character of ``text``
    omitted: tuple[OmittedSign, ...]


class _Kind(Enum):
    LETTER = auto()  # also a letter of another script, which is then refused
    MARK = auto()
    END = auto()
    SEPARATOR = auto()
    LEFT_OUT = auto()
    UNCLEAR = auto()  # left out at the edge of a word, refused between two letters
    REFUSED = auto()  # may be a letter wherever it stands


def split_words(value: str) -> tuple[str, ...]:
    """Split at white space and after every sign that ends a word."""

    return tuple(part for word in value.split() for part in _split_after_end_signs(word))


def _split_after_end_signs(word: str) -> Iterator[str]:
    signs = _ENDS_WORD + (_ROMAN_ENDS_WORD if word.isascii() else "")
    start = 0
    for index in range(1, len(word)):
        if word[index - 1] in signs and word[index] not in signs:
            yield word[start:index]
            start = index
    yield word[start:]


def split_at_separators(word: str, source: SourceText) -> tuple[str, ...]:
    """Split ``word`` at the dashes, stops and quotation marks between two of its letters."""

    kinds = _kinds(word, source)
    if _Kind.LETTER not in kinds:
        return (word,)
    first, last = _letter_range(kinds)
    between_words = {_Kind.SEPARATOR, _Kind.END}
    cuts: list[int] = []
    is_cut = False  # whether this run of signs has its cut
    for index in range(first + 1, last):
        if kinds[index] not in between_words:
            is_cut = False
        elif not is_cut and word[index] in _OPENING_QUOTES:
            cuts.append(index)
            is_cut = True
        elif not is_cut and kinds[index + 1] not in between_words:
            cuts.append(index + 1)
            is_cut = True
    return tuple(word[a:b] for a, b in zip([0, *cuts], [*cuts, len(word)], strict=True))


def clean_word(word: str, source: SourceText) -> CleanWord:
    """Keep what the reader of ``source`` takes and report the rest, or refuse the word."""

    kinds = _kinds(word, source)
    omitted: list[OmittedSign] = []
    kept: list[int] = []

    def leave_out(index: int, reason: str | None = None) -> None:
        char = word[index]
        omitted.append(
            OmittedSign(index, char, _describe_character(char), reason or source.reason(char))
        )

    if _Kind.LETTER not in kinds:
        for index, kind in enumerate(kinds):
            if kind is _Kind.REFUSED:
                raise UnsupportedQueryError(_refusal(word[index], word))
            in_a_word = kind in {_Kind.MARK, _Kind.END}
            leave_out(index, _NO_LETTER_BEFORE if in_a_word else None)
        return CleanWord("", (), tuple(omitted))

    first, last = _letter_range(kinds)
    end_signs = ""
    for index, (char, kind) in enumerate(zip(word, kinds, strict=True)):
        if kind is _Kind.LETTER:
            if not source.is_letter(char) and not _makes_a_roman_letter(char, source):
                raise UnsupportedQueryError(
                    f"{_describe_character(char)} in {word} is not a {source.name} letter"
                )
            kept.append(index)
        elif kind is _Kind.REFUSED:
            raise UnsupportedQueryError(_refusal(char, word))
        elif kind is _Kind.UNCLEAR and first < index < last:
            raise UnsupportedQueryError(
                f"{_describe_character(char)} stands between two letters of {word}: it may stand "
                "for a letter or separate two words, so the word is not converted"
            )
        elif kind is _Kind.MARK and (index > first or char == "_") and not end_signs:
            kept.append(index)
        elif kind is _Kind.END and index > last and _may_follow(end_signs, char):
            end_signs += char
            kept.append(index)
        elif kind in {_Kind.MARK, _Kind.END}:
            leave_out(index, _WORD_HAS_ENDED if end_signs else _NO_LETTER_BEFORE)
        elif char == "@" and char in source.marks:
            leave_out(index, _NOTHING_TO_JOIN)
        else:
            leave_out(index)
    return CleanWord("".join(word[index] for index in kept), tuple(kept), tuple(omitted))


def _may_follow(end_signs: str, char: str) -> bool:
    """Maqaf joins a word to the next one, so it is the only sign at the end of its word."""

    return not end_signs or (end_signs[-1] not in "+־" and char not in "+־")


def _letter_range(kinds: list[_Kind]) -> tuple[int, int]:
    first = kinds.index(_Kind.LETTER)
    last = len(kinds) - 1 - kinds[::-1].index(_Kind.LETTER)
    return first, last


def _refusal(char: str, word: str) -> str:
    described = f"{_describe_character(char)} in {word}"
    if char in _APOSTROPHES:
        return (
            f"{described} may stand for aleph or ayin, so it is not left out; write those letters "
            "as CAL code `)` and `(` or as ʾ and ʿ"
        )
    if char in _PARENTHESES:
        return (
            f"{described} may stand for aleph or ayin, as in CAL code, so it is not left out; "
            "it is read as a bracket if the source is named and every parenthesis has its pair"
        )
    return (
        f"{described} may stand for aleph or ayin, as in ETCBC's transcription, so it is not "
        "left out; to read that code pass source='etcbc_hebrew' or source='etcbc_syriac'"
    )


def _makes_a_roman_letter(char: str, source: SourceText) -> bool:
    """A combining mark makes another letter of a Roman one (s + caron): its reader decides."""

    return source.roman and unicodedata.category(char).startswith("M")


def _kind(char: str, source: SourceText) -> _Kind:
    if source.is_letter(char):
        return _Kind.LETTER
    if char in source.marks:
        return _Kind.MARK
    if char in source.end_signs:
        return _Kind.END
    if char in source.reasons:
        return _Kind.LEFT_OUT
    if source.roman and (char in _APOSTROPHES or char in _PARENTHESES):
        return _Kind.REFUSED
    category = unicodedata.category(char)
    if char in _SEPARATORS or category == "Pd":
        return _Kind.SEPARATOR
    if char in _QUOTES:  # gershayim in Hebrew, nothing known between Roman letters
        return _Kind.UNCLEAR if source.roman else _Kind.LEFT_OUT
    if category in {"Cf", "Ps", "Pe", "Pi", "Pf"}:
        return _Kind.LEFT_OUT
    if category.startswith("M"):
        return _Kind.LETTER if _makes_a_roman_letter(char, source) else _Kind.LEFT_OUT
    if category[0] in "LC":
        return _Kind.LETTER  # another script, or a control, private or unassigned character
    return _Kind.UNCLEAR


def _kinds(word: str, source: SourceText) -> list[_Kind]:
    kinds = [_kind(char, source) for char in word]
    if not source.roman:
        return kinds
    for match in re.finditer(r"\.\.+|_(?=[0-9])", word):  # an ellipsis; a homograph number
        kind = _Kind.UNCLEAR if match[0] == "_" else _Kind.SEPARATOR
        kinds[match.start() : match.end()] = [kind] * len(match[0])
    for match in re.finditer(r"[<>]", word):
        kinds[match.start()] = _Kind.REFUSED
    for match in re.finditer(r"<[^<>]*>", word):  # an editor's pair of brackets
        kinds[match.start()] = kinds[match.end() - 1] = _Kind.LEFT_OUT
    if _Kind.LETTER in kinds:
        first, last = _letter_range(kinds)
        for index, char in enumerate(word):
            if char in source.diacritics and index > first:
                kinds[index] = _Kind.LEFT_OUT
            elif char == "@" and not first < index < last:
                kinds[index] = _Kind.UNCLEAR  # CAL's compound joiner with nothing to join
            elif char == "+" and kinds[index] is _Kind.MARK and index > last:
                kinds[index] = _Kind.END  # maqaf
            elif kinds[index] is _Kind.MARK and _opens_a_bracket(word, kinds, index - 1):
                kinds[index] = _Kind.UNCLEAR  # `[.]` is an illegible letter, not a point
    return kinds


def _opens_a_bracket(word: str, kinds: list[_Kind], index: int) -> bool:
    return (
        index >= 0
        and kinds[index] is _Kind.LEFT_OUT
        and (word[index] == "<" or unicodedata.category(word[index]) == "Ps")
    )


__all__ = [
    "NO_CAL_CODE",
    "CleanWord",
    "OmittedSign",
    "SourceText",
    "clean_word",
    "split_at_separators",
    "split_words",
]
