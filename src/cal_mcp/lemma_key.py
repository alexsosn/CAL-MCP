from __future__ import annotations

import re
import string

from cal_mcp.errors import CalInputError
from cal_mcp.normalization import _CAL_CODE_LETTERS, InputRepresentation, normalize_query

_SUFFIX_RE = re.compile(r"^[A-Za-z][A-Za-z0-9.]{0,7}$")
_UNDOCUMENTED_KEY_CAPITALS = frozenset(string.ascii_uppercase) - _CAL_CODE_LETTERS
# Only the capitals observed in CAL's own concordance keys (R-045, R-072, R-095).
_OBSERVED_CAL_KEY_CAPITALS = frozenset("CKMN")
# CAL consonants in lemma keys: the documented browser letters, plus "+" for ṭ (R-091).
_CAL_KEY_CONSONANTS = frozenset(")bgdhwzxTyklmns(pPcqr$&t+")


class _UndocumentedCapitalKeyError(CalInputError):
    pass


def validate_lemma_key(value: str, *, allow_cal_capitals: bool = False) -> tuple[str, str, str]:
    if not isinstance(value, str):
        raise CalInputError("lemma_key must be a string")
    candidate = value.strip(" ")
    if any(char.isspace() and char != " " for char in candidate):
        raise CalInputError("lemma_key may contain only ASCII spaces")
    if candidate.count(" ") != 1:
        raise CalInputError("lemma_key must contain one CAL lemma and one key suffix")
    lemma, suffix = candidate.rsplit(" ", 1)
    if not lemma or " " in lemma or _SUFFIX_RE.fullmatch(suffix) is None:
        raise CalInputError("lemma_key has an invalid CAL lemma/key-suffix structure")

    base_lemma = lemma
    if "#" in lemma:
        base_lemma, homograph = lemma.rsplit("#", 1)
        if (
            not base_lemma
            or "#" in base_lemma
            or not homograph.isascii()
            or not homograph.isdecimal()
            or homograph.startswith("0")
        ):
            raise CalInputError("lemma_key has an invalid CAL homograph suffix")
    if not allow_cal_capitals and any(char in _UNDOCUMENTED_KEY_CAPITALS for char in base_lemma):
        raise _UndocumentedCapitalKeyError(
            "lemma_key contains a capital letter outside CAL's documented cal_code letters"
        )
    if allow_cal_capitals:
        # Exact source identifiers: CAL links some keys with capitals outside the
        # documented cal_code letters ("bwlbrK PN"). Only the observed C, K, M and N are
        # exempt; the rest of the key is still validated (R-045, R-072, R-095).
        stripped = "".join(char for char in base_lemma if char not in _OBSERVED_CAL_KEY_CAPITALS)
        if not stripped:
            raise CalInputError("lemma_key has no documented CAL letters")
        # A key using these capitals must keep a CAL consonant ("$M", ")hrN"); otherwise an
        # all-capital key such as "NAME" would pass as the vowel codes "AE" (R-095).
        if stripped != base_lemma and not any(char in _CAL_KEY_CONSONANTS for char in stripped):
            raise CalInputError("lemma_key has CAL capitals but no CAL consonant")
        base_lemma = stripped
    normalize_query(base_lemma, representation=InputRepresentation.CAL_CODE)
    return lemma, suffix, f"{lemma} {suffix}"


def validate_entry_key(value: str) -> tuple[str, str]:
    """Bound direct selectors separately from CAL text and analysis notation."""
    if not isinstance(value, str) or len(value) > 256:
        raise CalInputError("lemma_key must be a string of at most 256 characters")
    if value != value.strip(" "):
        raise CalInputError("lemma_key cannot have surrounding spaces")
    lemma, _, key = validate_lemma_key(value, allow_cal_capitals=True)
    base = lemma.partition("#")[0]
    letters = _CAL_CODE_LETTERS | _OBSERVED_CAL_KEY_CAPITALS | {"+"}
    for part in base.split("@"):
        stem = part.removesuffix("_")
        if not stem or not set(stem) <= letters:
            raise CalInputError("Invalid lemma_key component")
    return base, key
