from __future__ import annotations

import re

from cal_mcp.errors import CalInputError, CalParseError

_BOOK_IDS = {
    "Gen": "01",
    "Exod": "02",
    "Levit": "03",
    "Numb": "04",
    "Deut": "05",
    "Joshua": "06",
    "Judges": "07",
    "1 Sam": "08",
    "2 Sam": "09",
    "1 Kings": "10",
    "2 Kings": "11",
    "Isaiah": "12",
    "Jeremiah": "13",
    "Ezekiel": "14",
    "Hosea": "15",
    "Joel": "16",
    "Amos": "17",
    "Obadiah": "18",
    "Jonah": "19",
    "Micah": "20",
    "Nahum": "21",
    "Hab.": "22",
    "Zeph.": "23",
    "Haggai": "24",
    "Zechariah": "25",
    "Malachi": "26",
    "Psalms": "27",
    "Job": "28",
    "Song of Songs": "29",
    "Ruth": "30",
    "Qoheleth": "31",
    "Lamentations": "32",
    "Proverbs": "33",
    "1 Chronicles": "34",
    "2 Chronicles": "35",
    "Esther": "36",
}


# CAL's own book label in its MT/Peshitta and MT/Targum verse headings, recorded for all
# 36 books on 2026-09-29 (R-044). It identifies the verse CAL actually returned.
_CAL_HEADING_LABELS = {
    "Gen": "Gen",
    "Exod": "Exod",
    "Levit": "Lev",
    "Numb": "Num",
    "Deut": "Deut",
    "Joshua": "Joshua",
    "Judges": "Judges",
    "1 Sam": "Sam1",
    "2 Sam": "Sam2",
    "1 Kings": "Kings1",
    "2 Kings": "Kings2",
    "Isaiah": "Isaiah",
    "Jeremiah": "Jer",
    "Ezekiel": "Ezek",
    "Hosea": "Hosea",
    "Joel": "Joel",
    "Amos": "Amos",
    "Obadiah": "Obad",
    "Jonah": "Jonah",
    "Micah": "Micah",
    "Nahum": "Nahum",
    "Hab.": "Hab",
    "Zeph.": "Zeph",
    "Haggai": "Haggai",
    "Zechariah": "Zech",
    "Malachi": "Mal",
    "Psalms": "Ps",
    "Job": "Job",
    "Song of Songs": "Song",
    "Ruth": "Ruth",
    "Qoheleth": "Qoheleth",
    "Lamentations": "Lam",
    "Proverbs": "Prov",
    "1 Chronicles": "Chron1",
    "2 Chronicles": "Chron2",
    "Esther": "Esther",
}
_HEADING_VERSE_RE = re.compile(r"(?P<label>.+) (?P<chapter>[0-9]+):(?P<verse>[0-9]+)")
# Any chapter:verse-shaped token left in MT text is CAL coordinate metadata, whatever surrounds it
# (glued to a word, bracketed, a range, or bare), so it fails closed rather than leaking.
_ANY_COORDINATE_RE = re.compile(r"[0-9]+\s*:\s*[0-9]+")
# Parsers mark CAL's <br> display-line boundaries with this separator. Raw source newlines are
# ordinary whitespace, not display lines.
MT_LINE_BREAK = "\u2029"


# CAL's selector labels in its own selector order (rechecked 2026-10-10; R-078).
BIBLICAL_BOOK_LABELS: tuple[str, ...] = tuple(_BOOK_IDS)


def cal_biblical_book_id(book: str) -> str:
    """Return CAL's current selector ID for one exact biblical book label."""

    if not isinstance(book, str) or book not in _BOOK_IDS:
        raise CalInputError(
            "book must be one exact CAL selector label (for example 'Gen', not 'Genesis'): "
            + ", ".join(repr(label) for label in BIBLICAL_BOOK_LABELS)
        )
    return _BOOK_IDS[book]


def cal_biblical_heading_matches(heading: str, *, book: str, chapter: int, verse: int) -> bool:
    """Whether a verse heading (after its prefix) names the requested book, chapter and verse.

    The book may appear as CAL's heading label for that book or as the exact selector
    label (the earlier layout). A page for any other book, or with an empty label, does
    not match, so a shifted CAL coordinate can never be served as the requested verse.
    """

    found = _HEADING_VERSE_RE.fullmatch(heading)
    if found is None:
        return False
    return (
        found.group("label") in {book, _CAL_HEADING_LABELS.get(book)}
        and int(found.group("chapter")) == chapter
        and int(found.group("verse")) == verse
    )


def _clean_parallel_mt_text(raw_text: str, *, display_coordinate: str) -> str:
    """Remove only CAL's validated per-line verse label from parallel MT text."""

    if _HEADING_VERSE_RE.fullmatch(display_coordinate) is None:
        raise ValueError("display coordinate must be one validated CAL biblical heading")

    lines = tuple(
        cleaned for line in raw_text.split(MT_LINE_BREAK) if (cleaned := " ".join(line.split()))
    )
    if not lines:
        raise ValueError("MT block contains no rendered text")

    exact_suffixes = tuple(
        line == display_coordinate or line.endswith(f" {display_coordinate}") for line in lines
    )
    if any(exact_suffixes):
        if not all(exact_suffixes):
            raise ValueError("MT block mixes labeled and unlabeled display lines")

        cleaned_lines: list[str] = []
        for line in lines:
            text = line[: -len(display_coordinate)].rstrip()
            if not text:
                raise ValueError("MT display line contains only a verse label")
            if _ANY_COORDINATE_RE.search(text):
                raise ValueError("MT display line contains embedded coordinate metadata")
            cleaned_lines.append(text)
        return " ".join(cleaned_lines)

    if any(_ANY_COORDINATE_RE.search(line) for line in lines):
        raise ValueError("MT block contains contradictory coordinate metadata")
    return " ".join(lines)


def _parallel_span_script(
    attrs: list[tuple[str, str | None]], *, nested: bool, error: type[CalParseError]
) -> str | None:
    """Only Hebrew and Syriac are verified script roles on parallel pages."""
    values = [value or "" for name, value in attrs if name == "class"]
    classes = set(values[0].split()) if values else set()
    scripts = classes & {"heb", "syr"}
    if (
        len(values) > 1
        or classes & {"mand", "ssyr", "psyr", "rom", "uni"}
        or len(scripts) > 1
        or (nested and scripts)
    ):
        raise error("CAL parallel span has ambiguous script semantics")
    return next(iter(scripts), None)


__all__ = ["cal_biblical_book_id", "cal_biblical_heading_matches"]
