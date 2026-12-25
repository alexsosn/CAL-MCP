"""CAL's JSON search for lemmas near one another, with the user's own key (#454, D-044).

``colloc_api.php`` returns the places where two or three lemmas occur within a number of words
of one another, in one dialect or in selected texts (R-131).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from cal_mcp.api_json import CalApiParseError
from cal_mcp.api_key import ApiKeySetting
from cal_mcp.api_search import (
    ApiSearchAnswer,
    SearchScope,
    key_identity,
    run_api_search,
    validate_search_key,
)
from cal_mcp.client import CalHttpClient
from cal_mcp.errors import CalInputError

API_PATH = "colloc_api.php"
_CACHE_NAMESPACE = "colloc-api-v1"
_MAX_ALTERNATIVES = 8
_MAX_WITHIN = 50


@dataclass(frozen=True, slots=True)
class CollocApiResult:
    words: tuple[tuple[str, ...], ...]
    within: int
    any_order: bool
    scope: SearchScope
    answer: ApiSearchAnswer

    @property
    def collocations(self) -> dict[str, Any]:
        return self.answer.payload

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.answer.status.value,
            "words": [list(alternatives) for alternatives in self.words],
            "within": self.within,
            "any_order": self.any_order,
            **self.scope.to_dict(),
            "collocations": self.answer.payload,
            "quota": self.answer.quota(),
            "provenance": self.answer.provenance(),
        }


class CollocApiService:
    def __init__(self, client: CalHttpClient, api_key: ApiKeySetting) -> None:
        self._client = client
        self._api_key = api_key

    async def search(
        self,
        words: Sequence[Sequence[str]],
        *,
        within: int = 5,
        any_order: bool = True,
        dialect_id: str | None = None,
        text_ids: Sequence[str] | None = None,
        count_only: bool = False,
        include_variants: bool = True,
        page: int = 1,
    ) -> CollocApiResult:
        positions = _validate_words(words)
        if type(within) is not int or not 1 <= within <= _MAX_WITHIN:
            raise CalInputError(f"within must be an integer from 1 to {_MAX_WITHIN}")
        scope = SearchScope.validated(
            dialect_id=dialect_id,
            text_ids=text_ids,
            count_only=count_only,
            include_variants=include_variants,
            page=page,
        )
        params = [
            (f"lemma{number}", "|".join(alternatives))
            for number, alternatives in enumerate(positions, start=1)
        ]
        params.append(("within", str(within)))
        if not any_order:
            params.append(("order", "forward"))

        def check_question(payload: dict[str, Any]) -> None:
            requested = payload.get("requested")
            if (
                type(requested) is not list
                or any(type(item) is not str for item in requested)
                or [{key_identity(key) for key in item.split("|")} for item in requested]
                != [{key_identity(key) for key in alternatives} for alternatives in positions]
            ):
                raise CalApiParseError("CAL API answered for different lemmas")
            distance = payload.get("within")
            if type(distance) is not int or distance != within:
                raise CalApiParseError("CAL API answered for a different distance")
            if payload.get("order") != ("either" if any_order else "forward"):
                raise CalApiParseError("CAL API answered for a different word order")

        answer = await run_api_search(
            self._client,
            self._api_key,
            path=API_PATH,
            cache_namespace=_CACHE_NAMESPACE,
            params=params,
            scope=scope,
            check_question=check_question,
            concordance_lemma=positions[0][0],
        )
        return CollocApiResult(positions, within, any_order, scope, answer)


def _validate_words(words: Sequence[Sequence[str]]) -> tuple[tuple[str, ...], ...]:
    if not isinstance(words, (list, tuple)) or not 2 <= len(words) <= 3:
        raise CalInputError("words must be a list of two or three lists of CAL lemma keys")
    positions = []
    for alternatives in words:
        if not isinstance(alternatives, (list, tuple)) or not (
            1 <= len(alternatives) <= _MAX_ALTERNATIVES
        ):
            raise CalInputError(
                f"each item of words must be a list of 1 to {_MAX_ALTERNATIVES} CAL lemma keys"
            )
        for key in alternatives:
            validate_search_key(key)
            # CAL's separator would turn one key into several.
            if "|" in key:
                raise CalInputError("give alternative lemma keys as separate list items")
        if len({key_identity(key) for key in alternatives}) != len(alternatives):
            raise CalInputError("an item of words must not repeat a lemma key")
        positions.append(tuple(alternatives))
    return tuple(positions)


__all__ = ["API_PATH", "CollocApiResult", "CollocApiService"]
