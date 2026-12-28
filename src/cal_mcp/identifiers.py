from __future__ import annotations

import re

# Numbers with a capital letter: 44408/6Q8 and 44001/7A (R-133), 27351/C01, 22556/X11 and
# the marginalia of Neofiti, 54003/M101 and M239I (R-142). A shortened number is refused: for
# "6Q", "C0" or "M10" CAL returns every text that begins so, under the name of the first.
_SUBTEXT_ID_RE = re.compile(
    r"[0-9]+[a-z]?|[0-9]{1,2}(?:[A-PR-Z]|Q[0-9]{1,3})|[A-DX][0-9]{2}|M[0-9]{3}I?"
)
# Any number CAL may print in a list. One that CAL-MCP cannot open must not hide the others.
_LISTED_SUBTEXT_ID_RE = re.compile(r"(?=[A-Za-z]*[0-9])[0-9A-Za-z]{1,8}")
# R and V before the line number mean recto and verso (R-142).
_MACHINE_COORDINATE_RE = re.compile(
    r"[0-9]+|[0-9]+[a-z][0-9]+|44[0-9]{3}[0-9]{1,2}[A-Z][0-9]+"
    r"|[0-9]{6,}[RV][0-9]+|[0-9]{5}[A-DX][0-9]{2}[RV]?[0-9]+|[0-9]{5}M[0-9]{4,}I?"
)
_MANDAIC_74421_COL_MACHINE_COORDINATE_RE = re.compile(r"^74421col[0-9]+$")
_MANDAIC_74425_MACHINE_COORDINATE_RE = re.compile(r"^74425[0-9]+[a-z]{0,2}$")
_MANDAIC_74429_MACHINE_COORDINATE_RE = re.compile(r"^74429(?:[0-9]+[a-z]?|A[0-9]+)$")


def is_cal_subtext_id(value: object) -> bool:
    """Return whether value matches CAL's researched public subtext-ID grammar."""

    return isinstance(value, str) and _SUBTEXT_ID_RE.fullmatch(value) is not None


def is_listed_subtext_id(value: object) -> bool:
    """Return whether value can be a subtext number in one of CAL's lists."""

    return is_cal_subtext_id(value) or (
        isinstance(value, str) and _LISTED_SUBTEXT_ID_RE.fullmatch(value) is not None
    )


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
    "is_listed_subtext_id",
]
