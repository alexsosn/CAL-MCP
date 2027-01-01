"""cal_greek_text_api: the Greek Bible beside the Peshitta, with the user's key (#491, D-049).

The answers below are synthetic: they have the shape of CAL's answers (R-146) but are not
recorded responses.
"""

from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import pytest
from mcp import Client

from cal_mcp.api_key import ApiKeySetting, CalApiKeyInvalidError, CalApiKeyRequiredError
from cal_mcp.biblical import BIBLICAL_BOOK_LABELS
from cal_mcp.client import (
    CalClientConfig,
    CalHttpClient,
    CalRequest,
    CalResponse,
    CalUpstreamError,
)
from cal_mcp.errors import CalInputError, CalParseError, classify_public_tool_error
from cal_mcp.greek_text_api import GREEK_BOOK_LABELS, GreekTextApiService, greek_coordinate

pytestmark = pytest.mark.anyio

SECRET = "cal_TESTONLYSECRETVALUE0123"
CONFIGURED = ApiKeySetting.from_environment({"CAL_API_KEY": SECRET})
OPERATION = "cal_greek_text_api"
GENESIS: dict[str, Any] = {
    "requested": "G20010101",
    "truncated": False,
    "greek": [{"coord": "G20010101", "line": "synthetic Greek"}],
    "peshitta": [{"coord": "620010101", "line": "synthetic Syriac"}],
}
# Chapter 1, verse 2 of every book. The numbers come from CAL's Peshitta and apocrypha
# catalogues, read on 2027-01-01 (62030 is Ruth), and the layouts from its answers (R-146).
# A wrong number would silently return another book, so this list is written out in full.
EVERY_BOOK = {
    "Gen": "G20010102",
    "Exod": "G20020102",
    "Levit": "G20030102",
    "Numb": "G20040102",
    "Deut": "G20050102",
    "Joshua": "G20060102",
    "Judges": "G20070102",
    "1 Sam": "G20080102",
    "2 Sam": "G20090102",
    "1 Kings": "G20100102",
    "2 Kings": "G20110102",
    "Isaiah": "G20120102",
    "Jeremiah": "G20130102",
    "Ezekiel": "G20140102",
    "Hosea": "G20150102",
    "Joel": "G20160102",
    "Amos": "G20170102",
    "Obadiah": "G20180102",
    "Jonah": "G20190102",
    "Micah": "G20200102",
    "Nahum": "G20210102",
    "Hab.": "G20220102",
    "Zeph.": "G20230102",
    "Haggai": "G20240102",
    "Zechariah": "G20250102",
    "Malachi": "G20260102",
    "Job": "G20280102",
    "Proverbs": "G20290102",
    "Ruth": "G20300102",
    "Song of Songs": "G20310102",
    "Qoheleth": "G20320102",
    "Lamentations": "G20330102",
    "Esther": "G20340102",
    "Ezra": "G20360102",
    "Nehemiah": "G20370102",
    "1 Chronicles": "G20380102",
    "2 Chronicles": "G20390102",
    "Matthew": "G20400102",
    "Mark": "G20410102",
    "Luke": "G20420102",
    "John": "G20430102",
    "Acts": "G20440102",
    "Romans": "G20450102",
    "1 Corinthians": "G20460102",
    "2 Corinthians": "G20470102",
    "Galatians": "G20480102",
    "Ephesians": "G20490102",
    "Philippians": "G20500102",
    "Colossians": "G20510102",
    "1 Thessalonians": "G20520102",
    "2 Thessalonians": "G20530102",
    "1 Timothy": "G20540102",
    "2 Timothy": "G20550102",
    "Titus": "G20560102",
    "Philemon": "G20570102",
    "Hebrews": "G20580102",
    "James": "G20590102",
    "1 Peter": "G20600102",
    "1 John": "G20620102",
    "Judith": "G20650102",
    "Sirach": "G20660102",
    "Tobit": "G20670102",
    "Baruch": "G20690102",
    "Wisdom": "G20700102",
    "1 Maccabees": "G20770102",
    "2 Maccabees": "G20790102",
    "3 Maccabees": "G20800102",
    "4 Maccabees": "G20810102",
    "1 Esdras": "G20820102",
    "Psalms of Solomon": "G20870102",
    "2 John": "G30630102",
    "3 John": "G30640102",
    "Jude": "G30650102",
    "Revelation": "G30660102",
    "Psalms": "G2027001002",
    "2 Peter": "G3061102",
    "Daniel": "G20350010102",
    "Bel": "G20350020002",
    "Dragon": "G20350030002",
    "Susanna": "G20350402",
    "Letter of Jeremiah": "G207402",
}
NO_LINES = {"error": "no lines for this coordinate"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class RecordingTransport:
    def __init__(self, answer: object, status_code: int = 200) -> None:
        self.answer = answer
        self.status_code = status_code
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return CalResponse(
            status_code=self.status_code,
            url=f"https://cal.huc.edu/{request.path}?{urlencode(request.params)}",
            body=json.dumps(self.answer).encode(),
            content_type="application/json; charset=utf-8",
            retrieved_at=datetime(2027, 1, 1, 12, 0, tzinfo=UTC),
            units_remaining=1999,
            units_limit=2000,
        )


def _service(
    answer: object, status_code: int = 200, key: ApiKeySetting = CONFIGURED
) -> tuple[GreekTextApiService, RecordingTransport]:
    transport = RecordingTransport(answer, status_code)
    client = CalHttpClient(config=CalClientConfig(retry_backoff_seconds=0), transport=transport)
    return GreekTextApiService(client, key), transport


@pytest.mark.parametrize(
    ("book", "chapter", "verse", "expected"),
    [
        # CAL answered each of these on 2027-01-01, or a wider request that contains it (R-146).
        ("Gen", 1, 1, "G20010101"),
        # The Peshitta file number, not CAL's Targum selector number (34).
        ("1 Chronicles", 12, None, "G203812"),
        ("Jeremiah", 31, None, "G201331"),
        ("Matthew", 5, None, "G204005"),
        ("Psalms", 23, None, "G2027023"),
        ("Psalms", 23, 1, "G2027023001"),
        ("1 Kings", 7, None, "G201007"),
        # CAL adds a digit to the verses of 1 Kings; the prefix finds them.
        ("1 Kings", 7, 1, "G20100701"),
        ("2 Peter", 1, None, "G30611"),
        ("2 Peter", 1, 1, "G3061101"),
        ("2 John", 1, None, "G306301"),
        ("Jude", 1, None, "G306501"),
        ("Revelation", 22, None, "G306622"),
        ("Daniel", 1, None, "G203500101"),
        ("Daniel", 3, 24, "G20350010324"),
        ("Bel", 1, None, "G203500200"),
        ("Bel", 1, 2, "G20350020002"),
        ("Dragon", 1, 23, "G20350030023"),
        ("Susanna", 1, None, "G203504"),
        ("Susanna", 1, 64, "G20350464"),
        ("Letter of Jeremiah", 1, 2, "G207402"),
        ("1 Maccabees", 1, None, "G207701"),
    ],
)
def test_the_coordinate_follows_the_layout_of_the_book(
    book: str, chapter: int, verse: int | None, expected: str
) -> None:
    assert greek_coordinate(book, chapter, verse) == expected


def test_books_shared_with_the_other_tools_keep_their_labels() -> None:
    assert set(BIBLICAL_BOOK_LABELS) < set(GREEK_BOOK_LABELS)


def test_every_book_has_its_own_catalogue_number_and_layout() -> None:
    assert {book: greek_coordinate(book, 1, 2) for book in GREEK_BOOK_LABELS} == EVERY_BOOK


ESTHER_ADDITIONS = (
    "Esther 10:4-16:24 of printed Bibles are the additions, which CAL has inside verses 1:1, "
    "3:13, 4:17, 5:1, 5:2, 8:12 and 10:3"
)
DANIEL_3_ADDITIONS = (
    "Daniel 3:91-100 of Greek editions is 3:24-33 in CAL's numbering, in the lines marked x"
)


@pytest.mark.parametrize(
    ("book", "chapter", "verse", "message"),
    [
        (
            "Daniel",
            13,
            None,
            "CAL files Daniel 13 as another book: use 'Susanna', chapter 1",
        ),
        (
            "Daniel",
            14,
            None,
            "CAL files Daniel 14 as other books: use 'Bel' (verses 1-22) or 'Dragon' (verses "
            "23-42), chapter 1",
        ),
        (
            "Baruch",
            6,
            None,
            "CAL files Baruch 6 as another book: use 'Letter of Jeremiah', chapter 1, one verse "
            "at a time",
        ),
        (
            "Malachi",
            4,
            None,
            "Malachi has three chapters in CAL's numbering: Malachi 4:1-6 is 3:19-24",
        ),
        ("Esther", 10, 4, ESTHER_ADDITIONS),
        ("Esther", 10, 13, ESTHER_ADDITIONS),
        *(("Esther", chapter, None, ESTHER_ADDITIONS) for chapter in range(11, 17)),
        ("Daniel", 3, 91, DANIEL_3_ADDITIONS),
        ("Daniel", 3, 100, DANIEL_3_ADDITIONS),
    ],
)
async def test_a_reference_cal_numbers_otherwise_is_explained(
    book: str, chapter: int, verse: int | None, message: str
) -> None:
    service, transport = _service(NO_LINES, 404)
    for asked in {verse, verse or 1}:
        with pytest.raises(CalInputError) as caught:
            await service.read(book, chapter, asked)
        assert str(caught.value) == message
    assert transport.requests == []


@pytest.mark.parametrize(
    ("book", "chapter", "verse"),
    [
        ("Daniel", 12, None),
        ("Daniel", 3, 90),
        ("Daniel", 4, 91),
        ("Baruch", 5, None),
        ("Malachi", 3, 24),
        ("Esther", 10, None),
        ("Esther", 10, 3),
        ("Esther", 9, 4),
        ("Joel", 4, None),
    ],
)
def test_the_references_next_to_them_are_read(book: str, chapter: int, verse: int | None) -> None:
    assert greek_coordinate(book, chapter, verse)


@pytest.mark.parametrize(
    "arguments",
    [
        ("Genesis", 1, 1),
        ("", 1, 1),
        (None, 1, 1),
        ("Gen", 0, 1),
        ("Gen", 100, None),
        ("Gen", True, None),
        ("Gen", "1", None),
        ("Gen", 1, 0),
        ("Gen", 1, 100),
        ("Gen", 1, True),
        ("Psalms", 1000, None),
        ("2 Peter", 10, None),
        ("Bel", 2, None),
        ("Susanna", 13, None),
        # It has no chapters, and CAL refuses the book number alone.
        ("Letter of Jeremiah", 1, None),
    ],
)
async def test_invalid_references_make_no_request(arguments: tuple[Any, Any, Any]) -> None:
    service, transport = _service(GENESIS)
    book, chapter, verse = arguments
    with pytest.raises(CalInputError):
        await service.read(book, chapter, verse)
    assert transport.requests == []


def test_the_message_for_an_unknown_book_is_not_cut() -> None:
    with pytest.raises(CalInputError) as caught:
        greek_coordinate("Genesis", 1)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert public.message == str(caught.value)
    assert "input schema" in public.message and "'Matthew'" in public.message


async def test_include_peshitta_must_be_a_boolean() -> None:
    service, transport = _service(GENESIS)
    with pytest.raises(CalInputError):
        await service.read("Gen", 1, 1, include_peshitta="no")  # type: ignore[arg-type]
    assert transport.requests == []


async def test_one_request_is_sent_and_cals_answer_passed_on() -> None:
    answer = {**GENESIS, "new_field": {"kept": True}}
    service, transport = _service(answer)
    result = (await service.read("Gen", 1, 1)).to_dict()
    assert [(r.method, r.path, r.params) for r in transport.requests] == [
        ("GET", "text_api.php", (("coord", "G20010101"), ("pair", "1")))
    ]
    assert result["status"] == "found"
    assert (result["book"], result["chapter"], result["verse"]) == ("Gen", 1, 1)
    assert result["coordinate"] == "G20010101"
    assert result["text"] == answer
    assert result["quota"] == {"units_remaining": 1999, "units_limit": 2000}
    provenance = result["provenance"]
    assert isinstance(provenance, dict)
    url = "https://cal.huc.edu/text_api.php?coord=G20010101&pair=1"
    assert (provenance["source_url"], provenance["api_url"]) == (url, url)
    assert provenance["retrieved_at"] == "2027-01-01T12:00:00+00:00"
    assert SECRET not in json.dumps(result)


async def test_the_edition_to_credit_depends_on_the_testament() -> None:
    service, _ = _service(GENESIS)
    old = (await service.read("Gen", 1, 1)).to_dict()["provenance"]
    service, _ = _service(
        {"requested": "G306501", "truncated": False, "greek": [{"coord": "G30650101"}]}
    )
    new = (await service.read("Jude", 1, include_peshitta=False)).to_dict()["provenance"]
    assert isinstance(old, dict) and isinstance(new, dict)
    assert "Swete" in old["greek_source"]["edition"]
    assert old["greek_source"]["url"] == "https://github.com/eliranwong/LXX-Swete-1930"
    assert "SBL Greek New Testament" in new["greek_source"]["edition"]


async def test_the_new_testament_runs_from_matthew_to_revelation() -> None:
    books = list(GREEK_BOOK_LABELS)
    new_testament = books[books.index("Matthew") :]
    assert (len(new_testament), new_testament[-1]) == (27, "Revelation")
    for book in books:
        service, _ = _service(NO_LINES, 404)
        provenance = (await service.read(book, 1, 1)).to_dict()["provenance"]
        assert isinstance(provenance, dict)
        assert ("SBL" in provenance["greek_source"]["edition"]) is (book in new_testament), book


async def test_the_peshitta_can_be_left_out() -> None:
    answer = {key: value for key, value in GENESIS.items() if key != "peshitta"}
    service, transport = _service(answer)
    result = await service.read("Gen", 1, 1, include_peshitta=False)
    assert transport.requests[0].params == (("coord", "G20010101"),)
    assert result.to_dict()["text"] == answer


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"truncated": True}, "found"),
        # CAL has verses that only one of the two texts contains.
        ({"greek": []}, "found"),
        ({"peshitta": []}, "found"),
        ({"greek": [], "peshitta": []}, "not_found"),
    ],
)
async def test_one_sided_and_truncated_answers_are_kept(
    change: dict[str, Any], status: str
) -> None:
    service, _ = _service({**GENESIS, **change})
    result = (await service.read("Gen", 1, 1)).to_dict()
    assert (result["status"], result["text"]) == (status, {**GENESIS, **change})


async def test_half_verses_and_extra_digits_belong_to_the_verse() -> None:
    answer = {
        "requested": "G20350010324",
        "truncated": False,
        "greek": [{"coord": "G20350010324"}, {"coord": "G20350010324x"}],
        "peshitta": [{"coord": "620350010324x"}],
    }
    service, _ = _service(answer)
    assert (await service.read("Daniel", 3, 24)).to_dict()["status"] == "found"


async def test_no_lines_is_a_result_and_not_an_error() -> None:
    service, transport = _service(NO_LINES, 404)
    result = (await service.read("Gen", 99, 1)).to_dict()
    assert (result["status"], result["text"]) == ("not_found", NO_LINES)
    assert len(transport.requests) == 1


@pytest.mark.parametrize(
    "answer",
    [
        [],
        {"error": "something"},
        {**GENESIS, "requested": "G20010102"},
        {**GENESIS, "truncated": None},
        {**GENESIS, "greek": None},
        {**GENESIS, "greek": ["line"]},
        {**GENESIS, "greek": [{"line": "no coordinate"}]},
        {**GENESIS, "greek": [{"coord": "G20010201", "line": "another chapter"}]},
        {**GENESIS, "peshitta": [{"coord": "620010201", "line": "another chapter"}]},
        {**GENESIS, "greek": [{"coord": "G20010102", "line": "another verse"}]},
        {**GENESIS, "peshitta": [{"coord": "620010102", "line": "another verse"}]},
        {key: value for key, value in GENESIS.items() if key != "peshitta"},
        {**GENESIS, "note": SECRET},
        {**GENESIS, "note": "\ud800"},
    ],
)
async def test_malformed_answers_and_answers_to_another_question_fail(answer: object) -> None:
    service, _ = _service(answer)
    with pytest.raises(CalParseError):
        await service.read("Gen", 1, 1)


async def test_a_404_without_cals_error_text_fails() -> None:
    service, _ = _service({}, 404)
    with pytest.raises(CalParseError):
        await service.read("Gen", 1, 1)


async def test_a_caller_cannot_alter_the_cached_answer() -> None:
    service, transport = _service(GENESIS)
    first = await service.read("Gen", 1, 1)
    first.text["greek"].clear()
    second = await service.read("Gen", 1, 1)
    assert second.text == GENESIS
    assert second.to_dict()["quota"] is None
    assert len(transport.requests) == 1


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(401, "CAL_API_KEY"), (403, "kwic endpoint"), (429, "quota")],
)
async def test_refusals_are_not_retried(status_code: int, expected: str) -> None:
    service, transport = _service({}, status_code)
    with pytest.raises(CalUpstreamError) as caught:
        await service.read("Gen", 1, 1)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None
    assert expected in public.message
    assert public.retryable is False
    # Advice about word analysis or concordances does not fit a request for a Bible text.
    assert "word-analysis" not in public.message
    assert "cal_token_analysis" not in public.message
    assert "KWIC" not in public.message
    assert len(transport.requests) == 1


async def test_a_quick_read_is_retried_like_other_requests() -> None:
    service, transport = _service({}, 502)
    with pytest.raises(CalUpstreamError) as caught:
        await service.read("Gen", 1, 1)
    public = classify_public_tool_error(OPERATION, caught.value)
    assert public is not None and public.retryable is True
    assert len(transport.requests) == 2


@pytest.mark.parametrize(
    ("environment", "error"),
    [({}, CalApiKeyRequiredError), ({"CAL_API_KEY": "two words"}, CalApiKeyInvalidError)],
)
async def test_without_a_usable_key_no_request_is_made(
    environment: dict[str, str], error: type[Exception]
) -> None:
    service, transport = _service(GENESIS, key=ApiKeySetting.from_environment(environment))
    with pytest.raises(error):
        await service.read("Gen", 1, 1)
    assert transport.requests == []


def test_the_missing_key_message_names_what_works_without_one() -> None:
    public = classify_public_tool_error(OPERATION, CalApiKeyRequiredError())
    assert public is not None
    assert "cal_text_page" in public.message
    assert "cal_token_analysis" not in public.message


async def test_the_tool_passes_every_argument_on(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeResult:
        def to_dict(self) -> dict[str, object]:
            return {"status": "found"}

    async def read(
        self: object, book: str, chapter: int, verse: int | None, *, include_peshitta: bool
    ) -> FakeResult:
        seen.update(book=book, chapter=chapter, verse=verse, include_peshitta=include_peshitta)
        return FakeResult()

    monkeypatch.setattr(GreekTextApiService, "read", read)
    arguments = {"book": "Malachi", "chapter": 3, "verse": 22, "include_peshitta": False}
    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        result = await client.call_tool(OPERATION, arguments)
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert result.structured_content == {"status": "found"}
    assert seen == arguments
    tool = tools[OPERATION]
    assert tool.input_schema["properties"]["book"]["enum"] == list(GREEK_BOOK_LABELS)
    description = tool.description or ""
    assert len(description) <= 2000
    for expected in ("truncated", "Malachi 3", "John 7:53", "greek_source", "ask the user"):
        assert expected in " ".join(description.split())
