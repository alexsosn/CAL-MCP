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


@pytest.mark.parametrize(("count", "has_hint"), [(0, True), (1, True), (5, True), (6, False)])
def test_only_a_short_list_has_the_hint(count: int, has_hint: bool) -> None:
    lemma = LemmaRef(
        lemma_key="xlwn) N",
        headwords=("ḥlwnˀ",),
        pronunciation=None,
        part_of_speech="n.m.",
        gloss="hole (??), vagina (??)",
        aliases=(),
    )
    result = GlossSearchResult(
        matches=(GlossSearchMatch(lemma=lemma),) * count,
        all_glosses=True,
        provenance=SearchProvenance(
            source="CAL",
            source_url="https://cal.huc.edu/newsearchmngs.php",
            retrieved_at=datetime(2026, 12, 26, tzinfo=UTC),
            original_query="vagina",
            submitted_query="vagina",
            search_kind="gloss",
        ),
    )

    assert ("search_hint" in result.to_dict()) is has_hint
