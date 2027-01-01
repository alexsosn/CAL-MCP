"""CAL's Greek Bible beside the Peshitta, with the user's own key (#491, D-049).

``text_api.php`` returns the Greek lines whose coordinate starts with a given prefix and, if
asked, the Peshitta lines at the same coordinates (R-146). CAL's JSON is passed on as CAL sends
it. Only what ties the answer to the question is checked: the coordinate, and that every line
belongs to it.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from cal_mcp.api_json import CalApiParseError, json_object, mentions
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError

API_PATH = "text_api.php"
_CACHE_NAMESPACE = "greek-text-api-v1"


class GreekTextStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True)
class _Book:
    """How CAL numbers one book: the digits after ``G``, then chapter and verse digits."""

    prefix: str
    # 0: one chapter, whose digits (if CAL has any) are already in the prefix.
    chapter_digits: int = 2
    verse_digits: int = 2
    verse_required: bool = False


# CAL's Peshitta file numbers without their leading 6. They are not the numbers of CAL's
# Targum selectors (cal_mcp.biblical). Labels shared with that list are the same.
_OLD_TESTAMENT = {
    "Gen": _Book("2001"),
    "Exod": _Book("2002"),
    "Levit": _Book("2003"),
    "Numb": _Book("2004"),
    "Deut": _Book("2005"),
    "Joshua": _Book("2006"),
    "Judges": _Book("2007"),
    "1 Sam": _Book("2008"),
    "2 Sam": _Book("2009"),
    # CAL adds one more digit after the verse; the prefix finds it.
    "1 Kings": _Book("2010"),
    "2 Kings": _Book("2011"),
    "Isaiah": _Book("2012"),
    "Jeremiah": _Book("2013"),
    "Ezekiel": _Book("2014"),
    "Hosea": _Book("2015"),
    "Joel": _Book("2016"),
    "Amos": _Book("2017"),
    "Obadiah": _Book("2018"),
    "Jonah": _Book("2019"),
    "Micah": _Book("2020"),
    "Nahum": _Book("2021"),
    "Hab.": _Book("2022"),
    "Zeph.": _Book("2023"),
    "Haggai": _Book("2024"),
    "Zechariah": _Book("2025"),
    "Malachi": _Book("2026"),
    "Psalms": _Book("2027", chapter_digits=3, verse_digits=3),
    "Job": _Book("2028"),
    "Proverbs": _Book("2029"),
    "Ruth": _Book("2030"),
    "Song of Songs": _Book("2031"),
    "Qoheleth": _Book("2032"),
    "Lamentations": _Book("2033"),
    "Esther": _Book("2034"),
    "Daniel": _Book("2035001"),
    "Bel": _Book("203500200", chapter_digits=0),
    "Dragon": _Book("203500300", chapter_digits=0),
    "Susanna": _Book("203504", chapter_digits=0),
    "Ezra": _Book("2036"),
    "Nehemiah": _Book("2037"),
    "1 Chronicles": _Book("2038"),
    "2 Chronicles": _Book("2039"),
    "Judith": _Book("2065"),
    "Sirach": _Book("2066"),
    "Tobit": _Book("2067"),
    "Baruch": _Book("2069"),
    "Wisdom": _Book("2070"),
    # It has no chapters, and CAL refuses the book number alone (R-146).
    "Letter of Jeremiah": _Book("2074", chapter_digits=0, verse_required=True),
    "1 Maccabees": _Book("2077"),
    "2 Maccabees": _Book("2079"),
    "3 Maccabees": _Book("2080"),
    "4 Maccabees": _Book("2081"),
    "1 Esdras": _Book("2082"),
    "Psalms of Solomon": _Book("2087"),
}
_NEW_TESTAMENT = {
    "Matthew": _Book("2040"),
    "Mark": _Book("2041"),
    "Luke": _Book("2042"),
    "John": _Book("2043"),
    "Acts": _Book("2044"),
    "Romans": _Book("2045"),
    "1 Corinthians": _Book("2046"),
    "2 Corinthians": _Book("2047"),
    "Galatians": _Book("2048"),
    "Ephesians": _Book("2049"),
    "Philippians": _Book("2050"),
    "Colossians": _Book("2051"),
    "1 Thessalonians": _Book("2052"),
    "2 Thessalonians": _Book("2053"),
    "1 Timothy": _Book("2054"),
    "2 Timothy": _Book("2055"),
    "Titus": _Book("2056"),
    "Philemon": _Book("2057"),
    "Hebrews": _Book("2058"),
    "James": _Book("2059"),
    "1 Peter": _Book("2060"),
    "2 Peter": _Book("3061", chapter_digits=1),
    "1 John": _Book("2062"),
    "2 John": _Book("3063"),
    "3 John": _Book("3064"),
    "Jude": _Book("3065"),
    "Revelation": _Book("3066"),
}
_BOOKS = {**_OLD_TESTAMENT, **_NEW_TESTAMENT}
GREEK_BOOK_LABELS: tuple[str, ...] = tuple(_BOOKS)
# References of printed Bibles whose text CAL has under another number. CAL answers "no lines"
# for them, which would read as if the text were missing (R-146).
_ESTHER_ADDITIONS = (
    "Esther 10:4-16:24 of printed Bibles are the additions, which CAL has inside verses 1:1, "
    "3:13, 4:17, 5:1, 5:2, 8:12 and 10:3"
)
_NUMBERED_OTHERWISE = {
    ("Daniel", 13): "CAL files Daniel 13 as another book: use 'Susanna', chapter 1",
    ("Daniel", 14): (
        "CAL files Daniel 14 as other books: use 'Bel' (verses 1-22) or 'Dragon' (verses 23-42), "
        "chapter 1"
    ),
    ("Baruch", 6): (
        "CAL files Baruch 6 as another book: use 'Letter of Jeremiah', chapter 1, one verse at a "
        "time"
    ),
    ("Malachi", 4): "Malachi has three chapters in CAL's numbering: Malachi 4:1-6 is 3:19-24",
    **{("Esther", chapter): _ESTHER_ADDITIONS for chapter in range(11, 17)},
}
# The same for verses after the last one CAL has in a chapter.
_VERSES_NUMBERED_OTHERWISE = {
    ("Daniel", 3): (
        90,
        "Daniel 3:91-100 of Greek editions is 3:24-33 in CAL's numbering, in the lines marked x",
    ),
    ("Esther", 10): (3, _ESTHER_ADDITIONS),
}

# The editions CAL took the text from.
_SWETE = {
    "edition": "H. B. Swete, The Old Testament in Greek, digital edition LXX-Swete-1930",
    "url": "https://github.com/eliranwong/LXX-Swete-1930",
}
_SBLGNT = {
    "edition": "SBL Greek New Testament (Society of Biblical Literature and Logos Bible Software)",
    "url": "https://github.com/LogosBible/SBLGNT",
}


@dataclass(frozen=True, slots=True)
class GreekTextApiResult:
    status: GreekTextStatus
    book: str
    chapter: int
    verse: int | None
    coordinate: str
    include_peshitta: bool
    # CAL's JSON; for not_found with HTTP 404, CAL's error answer.
    text: dict[str, Any]
    units_remaining: int | None
    units_limit: int | None
    api_url: str
    retrieved_at: datetime

    def to_dict(self) -> dict[str, object]:
        quota = {"units_remaining": self.units_remaining, "units_limit": self.units_limit}
        return {
            "status": self.status.value,
            "book": self.book,
            "chapter": self.chapter,
            "verse": self.verse,
            "coordinate": self.coordinate,
            "include_peshitta": self.include_peshitta,
            "text": self.text,
            "quota": None if set(quota.values()) == {None} else quota,
            "provenance": {
                "source": "CAL",
                # CAL has no public page of the Greek text, so the request is the only source.
                "source_url": self.api_url,
                "api_url": self.api_url,
                "retrieved_via": "cal_json_api",
                "retrieved_at": self.retrieved_at.isoformat(),
                "greek_source": dict(_SBLGNT if self.book in _NEW_TESTAMENT else _SWETE),
            },
        }


class GreekTextApiService:
    def __init__(self, client: CalHttpClient, api_key: ApiKeySetting) -> None:
        self._client = client
        self._api_key = api_key

    async def read(
        self,
        book: str,
        chapter: int,
        verse: int | None = None,
        *,
        include_peshitta: bool = True,
    ) -> GreekTextApiResult:
        coordinate = greek_coordinate(book, chapter, verse)
        if type(include_peshitta) is not bool:
            raise CalInputError("include_peshitta must be true or false")
        if self._api_key.status is ApiKeyStatus.INVALID:
            raise CalApiKeyInvalidError()
        key = self._api_key.key
        if self._api_key.status is not ApiKeyStatus.CONFIGURED or key is None:
            raise CalApiKeyRequiredError()

        def parse(response: CalResponse) -> tuple[GreekTextStatus, dict[str, Any]]:
            payload = json_object(response.body)
            # CAL's answer is passed on whole, so make sure it cannot carry the key along.
            if mentions(payload, key.header_value()):
                raise CalApiParseError("CAL API answer contains the API key")
            return _parse_answer(response.status_code, payload, coordinate, include_peshitta)

        params = [("coord", coordinate)]
        if include_peshitta:
            params.append(("pair", "1"))
        result = await self._client.fetch(
            CalRequest(method="GET", path=API_PATH, params=tuple(params)),
            parser=parse,
            cache_namespace=_CACHE_NAMESPACE,
        )
        status, payload = result.value
        return GreekTextApiResult(
            status=status,
            book=book,
            chapter=chapter,
            verse=verse,
            coordinate=coordinate,
            include_peshitta=include_peshitta,
            # A copy: the cached value must not change if a caller edits the result.
            text=copy.deepcopy(payload),
            units_remaining=result.units_remaining,
            units_limit=result.units_limit,
            api_url=result.source_url,
            retrieved_at=result.retrieved_at,
        )


def greek_coordinate(book: str, chapter: int, verse: int | None = None) -> str:
    """CAL's coordinate of a chapter or verse, always with the full width of the chapter.

    CAL matches by prefix, so a shorter chapter would silently select others: ``G202702`` is
    Psalms 20 to 29.
    """

    layout = _BOOKS.get(book) if isinstance(book, str) else None
    if layout is None:
        raise CalInputError(
            "book must be one exact label from this tool's input schema, such as 'Gen' (not "
            "'Genesis'), '1 Sam', 'Qoheleth', 'Song of Songs', 'Wisdom' or 'Matthew'"
        )
    last_chapter = 10**layout.chapter_digits - 1 if layout.chapter_digits else 1
    if type(chapter) is not int or not 1 <= chapter <= last_chapter:
        raise CalInputError(
            f"chapter must be an integer from 1 to {last_chapter} for {book}"
            if last_chapter > 1
            else f"{book} has one chapter; use chapter 1"
        )
    explanation = _NUMBERED_OTHERWISE.get((book, chapter))
    if explanation is not None:
        raise CalInputError(explanation)
    coordinate = f"G{layout.prefix}"
    if layout.chapter_digits:
        coordinate += str(chapter).zfill(layout.chapter_digits)
    if verse is None:
        if layout.verse_required:
            raise CalInputError(f"CAL-MCP reads {book} one verse at a time; give a verse")
        return coordinate
    last_of_chapter, explanation = _VERSES_NUMBERED_OTHERWISE.get((book, chapter), (None, ""))
    if last_of_chapter is not None and type(verse) is int and verse > last_of_chapter:
        raise CalInputError(explanation)
    last_verse = 10**layout.verse_digits - 1
    if type(verse) is not int or not 1 <= verse <= last_verse:
        raise CalInputError(f"verse must be an integer from 1 to {last_verse} for {book}")
    return coordinate + str(verse).zfill(layout.verse_digits)


def _parse_answer(
    status_code: int, payload: dict[str, Any], coordinate: str, include_peshitta: bool
) -> tuple[GreekTextStatus, dict[str, Any]]:
    try:
        # A lone surrogate parses but cannot be sent on as UTF-8.
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CalApiParseError("CAL API response cannot be passed on as JSON") from exc
    if status_code == 404:
        error = payload.get("error")
        if type(error) is not str or not error.strip():
            raise CalApiParseError("CAL API 404 has no error text")
        return GreekTextStatus.NOT_FOUND, payload
    if status_code != 200:
        raise CalApiParseError(f"unexpected CAL API status {status_code}")
    if payload.get("requested") != coordinate:
        raise CalApiParseError("CAL API answered for a different coordinate")
    # Without it a shortened text could pass for a whole one.
    if type(payload.get("truncated")) is not bool:
        raise CalApiParseError("CAL API answer does not say whether it is truncated")
    found = _has_lines(payload, "greek", coordinate)
    if include_peshitta:
        found = _has_lines(payload, "peshitta", f"6{coordinate[1:]}") or found
    return (GreekTextStatus.FOUND if found else GreekTextStatus.NOT_FOUND), payload


def _has_lines(payload: dict[str, Any], language: str, coordinate: str) -> bool:
    lines = payload.get(language)
    if type(lines) is not list:
        raise CalApiParseError(f"CAL API answer has no list of {language} lines")
    for line in lines:
        found = line.get("coord") if type(line) is dict else None
        if type(found) is not str or not found.startswith(coordinate):
            raise CalApiParseError(f"CAL API answer has a {language} line from another place")
    return bool(lines)


__all__ = [
    "API_PATH",
    "GREEK_BOOK_LABELS",
    "GreekTextApiResult",
    "GreekTextApiService",
    "GreekTextStatus",
    "greek_coordinate",
]
