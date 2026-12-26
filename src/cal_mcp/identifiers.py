from __future__ import annotations

import re

# Two Qumran texts have a capital letter: 44408/6Q8 and 44001/7A (R-133). A bare "6Q" is
# not an identifier: CAL could match it as a prefix of 6Q8.
_SUBTEXT_ID_RE = re.compile(r"[0-9]+[a-z]?|[0-9]{1,2}(?:[A-PR-Z]|Q[0-9]{1,3})")
_MACHINE_COORDINATE_RE = re.compile(r"[0-9]+|[0-9]+[a-z][0-9]+|44[0-9]{3}[0-9]{1,2}[A-Z][0-9]+")
_MANDAIC_74421_COL_MACHINE_COORDINATE_RE = re.compile(r"^74421col[0-9]+$")
_MANDAIC_74425_MACHINE_COORDINATE_RE = re.compile(r"^74425[0-9]+[a-z]{0,2}$")
_MANDAIC_74429_MACHINE_COORDINATE_RE = re.compile(r"^74429(?:[0-9]+[a-z]?|A[0-9]+)$")


def is_cal_subtext_id(value: object) -> bool:
    """Return whether value matches CAL's researched public subtext-ID grammar."""

    return isinstance(value, str) and _SUBTEXT_ID_RE.fullmatch(value) is not None


def is_cal_machine_coordinate(value: object) -> bool:
    """Return whether value matches CAL's researched machine-coordinate grammar."""

    return isinstance(value, str) and _MACHINE_COORDINATE_RE.fullmatch(value) is not None


def is_cal_mandaic_machine_coordinate(value: object) -> bool:
    """Return whether value matches a researched special Mandaic machine coordinate."""

    if not isinstance(value, str):
        return False
    return (
        _MANDAIC_74421_COL_MACHINE_COORDINATE_RE.fullmatch(value) is not None
        or _MANDAIC_74425_MACHINE_COORDINATE_RE.fullmatch(value) is not None
        or _MANDAIC_74429_MACHINE_COORDINATE_RE.fullmatch(value) is not None
    )


def has_subtext_letter(value: str) -> bool:
    """Return whether an already validated CAL subtext ID contains a letter."""

    return not value.isdecimal()


__all__ = [
    "has_subtext_letter",
    "is_cal_machine_coordinate",
    "is_cal_mandaic_machine_coordinate",
    "is_cal_subtext_id",
]
