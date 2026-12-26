"""Issues #268 and #470: which gloss-search mode to use, and what to do when CAL finds nothing."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from mcp import Client

import cal_mcp.server as server_module
from cal_mcp.client import CalClientConfig, CalHttpClient, CalRequest, CalResponse
from cal_mcp.lexicon import LemmaRef
from cal_mcp.search import (
    EnglishSearchService,
    GlossField,
    GlossFieldSearchResult,
    GlossSearchMatch,
    GlossSearchResult,
    SearchProvenance,
)


@pytest.mark.anyio
async def test_gloss_search_description_recommends_all_glosses_for_reverse_lookup() -> None:
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    description = " ".join((tools["cal_gloss_search"].description or "").split())
    assert "all_glosses=true" in description
    assert "English-to-lemma lookup" in description
    assert "not by relevance" in description


@pytest.mark.anyio
async def test_gloss_search_description_tells_the_assistant_to_try_other_words() -> None:
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    description = " ".join((tools["cal_gloss_search"].description or "").split())
    assert "``octopus`` finds nothing, ``polyp`` finds" in description
    assert "tell the user which words you chose" in description
    assert "without reranking or expanding" in description


class Transport:
    def __init__(self, body: str) -> None:
        self.body = body
        self.requests: list[CalRequest] = []

    async def __call__(self, request: CalRequest, config: CalClientConfig) -> CalResponse:
        del config
        self.requests.append(request)
        return CalResponse(
            status_code=200,
            url="https://cal.huc.edu/newsearchmngs.php",
            body=self.body.encode(),
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
        )


@pytest.mark.anyio
async def test_an_empty_search_explains_itself_and_sends_one_unchanged_query() -> None:
    transport = Transport("<html><body>There are no glosses with the word: octopus</body></html>")

    result = await EnglishSearchService(CalHttpClient(transport=transport)).search_gloss("octopus")

    payload = result.to_dict()
    assert payload["matches"] == []
    hint = payload["search_hint"]
    assert isinstance(hint, str)
    assert "not evidence that the meaning is unattested" in hint
    assert "synonym" in hint
    assert len(transport.requests) == 1
    assert dict(transport.requests[0].data)["English"] == "octopus"


def result(count: int, *, all_glosses: bool = True) -> GlossSearchResult:
    lemma = LemmaRef(
        lemma_key="xlwn) N",
        headwords=("ḥlwnˀ",),
        pronunciation=None,
        part_of_speech="n.m.",
        gloss="hole (??), vagina (??)",
    )
    return GlossSearchResult(
        matches=(GlossSearchMatch(lemma=lemma),) * count,
        all_glosses=all_glosses,
        provenance=SearchProvenance(
            source="CAL",
            source_url="https://cal.huc.edu/newsearchmngs.php",
            retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
            original_query="vagina",
            submitted_query="vagina",
            search_kind="gloss",
        ),
    )


@pytest.mark.parametrize(("count", "has_hint"), [(0, True), (1, True), (5, True), (6, False)])
def test_only_a_short_list_has_the_hint(count: int, has_hint: bool) -> None:
    assert ("search_hint" in result(count).to_dict()) is has_hint


def test_the_hint_says_whether_anything_matched() -> None:
    assert "No CAL gloss matched" in str(result(0).to_dict()["search_hint"])
    assert "Few CAL glosses matched" in str(result(1).to_dict()["search_hint"])


@pytest.mark.parametrize("count", [0, 1])
def test_the_hint_is_conditional_and_limits_further_searches(count: int) -> None:
    hint = str(result(count).to_dict()["search_hint"])
    assert "If the meaning you want is missing" in hint
    assert "two or three in all" in hint
    assert "tell the user which words you chose" in hint


def test_a_primary_search_is_first_repeated_over_all_glosses() -> None:
    advice = "repeat this search with all_glosses=true"
    primary = str(result(0, all_glosses=False).to_dict()["search_hint"])
    assert primary.index(advice) < primary.index("synonym")
    assert advice not in str(result(0).to_dict()["search_hint"])


def test_a_field_search_has_no_hint() -> None:
    field = GlossFieldSearchResult(
        field=GlossField.ALCHEMY,
        label="alchemy",
        matches=(),
        provenance=result(0).provenance,
    )
    assert "search_hint" not in field.to_dict()
