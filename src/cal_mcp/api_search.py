"""What CAL's JSON API searches have in common (#448, D-043, D-044).

``kwic_api.php`` and ``colloc_api.php`` take the same scope, page and cross-reference parameters and
answer in the same frame. CAL's JSON is passed on as CAL sends it. Only what ties the answer to
the question is checked: what was requested, the dialect or texts, the page, the total, and hits
that do not contradict it.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode

from cal_mcp.api_json import CalApiParseError, json_object, mentions
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import CAL_BASE_URL, CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError, CalRejectedInputError
from cal_mcp.lemma_key import validate_lemma_key

_MAX_TEXTS = 8
_MAX_PAGE = 100_000
_DIALECT_RE = re.compile(r"[0-9]{2}|[67]")
_TEXT_RE = re.compile(r"[0-9]{5,12}")
# The dialects CAL searches for its group 7 (R-127). Group 6 is answered as "6".
_BABYLONIAN = frozenset({"7", "70", "71", "72"})
# CAL's parsing spelling of three part-of-speech codes, as lexicon codes (API guide).
_LEXICON_POS = {"P": "R", "a": "X", "n": "b"}


class ApiSearchStatus(StrEnum):
    FOUND = "found"
    NO_HITS = "no_hits"
    NOT_SEARCHED = "not_searched"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True)
class SearchScope:
    """Where to search and which page of the result to return."""

    dialect_id: str | None
    text_ids: tuple[str, ...] | None
    count_only: bool
    include_xrefs: bool
    page: int | None

    @classmethod
    def validated(
        cls,
        *,
        dialect_id: str | None,
        text_ids: Sequence[str] | None,
        count_only: bool,
        include_xrefs: bool,
        page: int,
    ) -> SearchScope:
        texts = _validate_scope(dialect_id, text_ids)
        if type(page) is not int or not 1 <= page <= _MAX_PAGE:
            raise CalInputError(f"page must be an integer from 1 to {_MAX_PAGE}")
        if count_only and page != 1:
            raise CalInputError("count_only returns totals without pages; omit page")
        return cls(dialect_id, texts, count_only, include_xrefs, None if count_only else page)

    def params(self) -> list[tuple[str, str]]:
        params: list[tuple[str, str]] = []
        if self.text_ids is not None:
            params.append(("texts", " ".join(self.text_ids)))
        elif self.dialect_id is not None:
            params.append(("dialect", self.dialect_id))
        if not self.include_xrefs:
            params.append(("xrefs", "0"))
        if self.count_only:
            params.append(("count_only", "1"))
        elif self.page is not None and self.page != 1:
            params.append(("page", str(self.page)))
        return params

    def to_dict(self) -> dict[str, object]:
        return {
            "dialect_id": self.dialect_id,
            "text_ids": None if self.text_ids is None else list(self.text_ids),
            "count_only": self.count_only,
            "include_xrefs": self.include_xrefs,
            "page": self.page,
        }


@dataclass(frozen=True, slots=True)
class ApiSearchAnswer:
    status: ApiSearchStatus
    payload: dict[str, Any]
    units_remaining: int | None
    units_limit: int | None
    source_url: str
    api_url: str
    retrieved_at: datetime

    def quota(self) -> dict[str, int | None] | None:
        quota = {"units_remaining": self.units_remaining, "units_limit": self.units_limit}
        return None if set(quota.values()) == {None} else quota

    def provenance(self) -> dict[str, object]:
        return {
            "source": "CAL",
            "source_url": self.source_url,
            "api_url": self.api_url,
            "retrieved_via": "cal_json_api",
            "retrieved_at": self.retrieved_at.isoformat(),
        }


async def run_api_search(
    client: CalHttpClient,
    api_key: ApiKeySetting,
    *,
    path: str,
    cache_namespace: str,
    params: list[tuple[str, str]],
    scope: SearchScope,
    check_question: Callable[[dict[str, Any]], None],
    concordance_lemma: str,
) -> ApiSearchAnswer:
    """Send one search for one page; ``check_question`` raises if CAL answered another one."""

    if api_key.status is ApiKeyStatus.INVALID:
        raise CalApiKeyInvalidError()
    key = api_key.key
    if api_key.status is not ApiKeyStatus.CONFIGURED or key is None:
        raise CalApiKeyRequiredError()

    def parse(response: CalResponse) -> tuple[ApiSearchStatus, dict[str, Any]]:
        payload = json_object(response.body)
        # CAL's answer and error text are passed on, so neither may carry the key along.
        if mentions(payload, key.header_value()):
            raise CalApiParseError("CAL API answer contains the API key")
        return _parse_answer(response.status_code, payload, scope, check_question)

    result = await client.fetch(
        CalRequest(method="GET", path=path, params=(*params, *scope.params())),
        parser=parse,
        cache_namespace=cache_namespace,
    )
    status, payload = result.value
    return ApiSearchAnswer(
        status=status,
        # A copy: the cached value must not change if a caller edits the result.
        payload=copy.deepcopy(payload),
        units_remaining=result.units_remaining,
        units_limit=result.units_limit,
        # CAL's page where a person can start this lemma's concordance.
        source_url=f"{CAL_BASE_URL}dKWIC.php?{urlencode({'lemma': concordance_lemma})}",
        api_url=result.source_url,
        retrieved_at=result.retrieved_at,
    )


def validate_search_key(lemma_key: str) -> None:
    # The keys the keyless KWIC tools accept, and CAL's own keys with capitals (R-095).
    if not isinstance(lemma_key, str) or len(lemma_key) > 256:
        raise CalInputError("lemma_key must be a string of at most 256 characters")
    if lemma_key != lemma_key.strip(" "):
        raise CalInputError("lemma_key cannot have surrounding spaces")
    validate_lemma_key(lemma_key, allow_cal_capitals=True)


def key_identity(key: str) -> str:
    """One spelling for the forms CAL treats as the same key: T/+ and three POS codes."""
    lemma, _, pos = key.rpartition(" ")
    return f"{lemma.replace('T', '+')} {_LEXICON_POS.get(pos, pos)}"


def _validate_scope(
    dialect_id: str | None, text_ids: Sequence[str] | None
) -> tuple[str, ...] | None:
    if (dialect_id is None) == (text_ids is None):
        raise CalInputError("give either dialect_id or text_ids, not both")
    if text_ids is None:
        if not isinstance(dialect_id, str) or _DIALECT_RE.fullmatch(dialect_id) is None:
            raise CalInputError(
                "dialect_id must be a two-digit CAL dialect code, 6 (all Syriac) or 7 (all "
                "Jewish Babylonian Aramaic). The one-digit ids 1, 2 and 3 of cal_kwic_dialects "
                "do not work here: use 10-14 for Old, 21-24, 27 or 28 for Imperial and 31 or 32 "
                "for Biblical Aramaic, as listed at https://cal.huc.edu/Cal_dialect_codes.html. "
                "text_ids also work. Do not guess a code"
            )
        return None
    if isinstance(text_ids, (str, bytes)):
        raise CalInputError("text_ids must be a list of CAL text numbers")
    texts = tuple(text_ids)
    if not 1 <= len(texts) <= _MAX_TEXTS:
        raise CalInputError(f"text_ids must contain between 1 and {_MAX_TEXTS} text numbers")
    if any(not isinstance(text, str) or _TEXT_RE.fullmatch(text) is None for text in texts):
        raise CalInputError("each text_id must be a CAL text number of five or more digits")
    if len(set(texts)) != len(texts):
        raise CalInputError("text_ids must not contain duplicates")
    return texts


def _parse_answer(
    status_code: int,
    payload: dict[str, Any],
    search: SearchScope,
    check_question: Callable[[dict[str, Any]], None],
) -> tuple[ApiSearchStatus, dict[str, Any]]:
    try:
        # A lone surrogate parses but cannot be sent on as UTF-8.
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CalApiParseError("CAL API response cannot be passed on as JSON") from exc
    if status_code in (400, 404):
        error = payload.get("error")
        if type(error) is not str or not error.strip():
            raise CalApiParseError(f"CAL API {status_code} has no error text")
        if status_code == 400:
            raise CalRejectedInputError(f"CAL rejected the search: {error}")
        return ApiSearchStatus.NOT_FOUND, payload
    if status_code != 200:
        raise CalApiParseError(f"unexpected CAL API status {status_code}")

    if "requested" not in payload and "error" in payload:
        raise CalApiParseError("CAL API sent an error with status 200")
    check_question(payload)
    texts, dialect_id = search.text_ids, search.dialect_id
    scope = payload.get("scope")
    total = payload.get("total")
    if type(total) is not int or total < 0:
        raise CalApiParseError("CAL API answer has no total")
    # CAL leaves restricted texts out, so it may shorten a list of texts, even to nothing if
    # it found nothing. It must not add a text or answer for another dialect.
    if type(scope) is not list or (not scope and (texts is None or total)):
        raise CalApiParseError("CAL API answer has no scope")
    searched = {str(item) for item in scope}
    if texts is not None:
        in_scope = searched <= set(texts)
    elif dialect_id == "7":
        in_scope = searched <= _BABYLONIAN
    elif dialect_id == "6":
        in_scope = all(item.startswith("6") for item in searched)
    else:
        in_scope = searched == {dialect_id}
    if not in_scope:
        raise CalApiParseError("CAL API answered for a different dialect or text")
    page = search.page
    if page is not None:
        if payload.get("page", page) != page:
            raise CalApiParseError("CAL API answered with a different page")
        hits = payload.get("hits")
        if type(hits) is not list:
            raise CalApiParseError("CAL API answer has no list of hits")
        # A page after the last one is empty; the first and any page up to `pages` are not.
        pages = payload.get("pages")
        within = page == 1 or (type(pages) is int and page <= pages)
        if (hits and not total) or (total and within and not hits):
            raise CalApiParseError("CAL API answer has hits that contradict its total")
    if total:
        return ApiSearchStatus.FOUND, payload
    if _no_text_was_searched(texts, payload.get("text_status")):
        return ApiSearchStatus.NOT_SEARCHED, payload
    return ApiSearchStatus.NO_HITS, payload


def _no_text_was_searched(texts: tuple[str, ...] | None, text_status: object) -> bool:
    """Whether CAL gave a state for every requested text and none is ``searched`` (#478)."""
    if texts is None or type(text_status) is not dict:
        return False
    states = [text_status.get(text) for text in texts]
    return all(type(state) is str and state != "searched" for state in states)


__all__ = [
    "ApiSearchAnswer",
    "ApiSearchStatus",
    "SearchScope",
    "key_identity",
    "run_api_search",
    "validate_search_key",
]
