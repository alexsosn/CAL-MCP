"""CAL's JSON concordance search, with the user's own CAL API key (#448, D-043).

``kwic_api.php`` returns the occurrences of one lemma, and of the lexicon entries that
cross-refer to it, in one dialect or in selected texts (R-127). ``api_search`` holds what it
shares with CAL's other API search.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from cal_mcp.api_json import CalApiParseError
from cal_mcp.api_key import ApiKeySetting
from cal_mcp.api_search import (
    ApiSearchAnswer,
    ApiSearchStatus,
    SearchScope,
    key_identity,
    run_api_search,
    validate_search_key,
)
from cal_mcp.client import CalHttpClient

API_PATH = "kwic_api.php"
_CACHE_NAMESPACE = "kwic-api-v1"
KwicApiStatus = ApiSearchStatus


@dataclass(frozen=True, slots=True)
class KwicApiResult:
    lemma_key: str
    scope: SearchScope
    answer: ApiSearchAnswer

    @property
    def kwic(self) -> dict[str, Any]:
        return self.answer.payload

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.answer.status.value,
            "lemma_key": self.lemma_key,
            **self.scope.to_dict(),
            "kwic": self.answer.payload,
            "quota": self.answer.quota(),
            "provenance": self.answer.provenance(),
        }


class KwicApiService:
    def __init__(self, client: CalHttpClient, api_key: ApiKeySetting) -> None:
        self._client = client
        self._api_key = api_key

    async def search(
        self,
        lemma_key: str,
        *,
        dialect_id: str | None = None,
        text_ids: Sequence[str] | None = None,
        count_only: bool = False,
        include_variants: bool = True,
        page: int = 1,
    ) -> KwicApiResult:
        validate_search_key(lemma_key)
        scope = SearchScope.validated(
            dialect_id=dialect_id,
            text_ids=text_ids,
            count_only=count_only,
            include_variants=include_variants,
            page=page,
        )

        def check_question(payload: dict[str, Any]) -> None:
            requested = payload.get("requested")
            if type(requested) is not str or key_identity(requested) != key_identity(lemma_key):
                raise CalApiParseError("CAL API answered for a different lemma")

        answer = await run_api_search(
            self._client,
            self._api_key,
            path=API_PATH,
            cache_namespace=_CACHE_NAMESPACE,
            params=[("lemma", lemma_key)],
            scope=scope,
            check_question=check_question,
            concordance_lemma=lemma_key,
        )
        return KwicApiResult(lemma_key, scope, answer)


__all__ = ["API_PATH", "KwicApiResult", "KwicApiService", "KwicApiStatus"]
