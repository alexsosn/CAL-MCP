"""Issue #369: TgJob's concordance links proper-noun keys with a capital ``N``.

See R-095. Same pattern as the capital ``C`` in R-072.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.concordance import (
    ConcordanceParseError,
    ConcordanceService,
    parse_text_concordance_page,
)
from cal_mcp.errors import CalInputError

FIXTURE = (
    Path(__file__).parent / "fixtures" / "cal" / "text_concordance_81004_capital_n_current.html"
)
SOURCE_URL = "https://cal.huc.edu/newconcord.php?text=81004&cset=S"


def _parse(body: bytes):
    return parse_text_concordance_page(
        CalResponse(
            status_code=200,
            url=SOURCE_URL,
            body=body,
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 2, tzinfo=UTC),
        ),
        requested_text_id="81004",
        requested_charset="S",
    )


def test_observed_capital_n_keys_are_kept_verbatim_in_cal_order() -> None:
    page = _parse(FIXTURE.read_bytes())

    assert [(item.frequency, item.lemma_key, item.label, item.gloss) for item in page.lemmas] == [
        (1, ")hl#2 N", "ˀhl, ˀhlˀ n.m.", "aloe (?)"),
        (1, ")hrN PN", ")hrN PN", "proper noun"),
        (14, ")w c", "ˀw conj.", "or"),
        (3, "qrN@hpwK PN", "qrN@hpwK PN", "proper noun"),
        (1, "qrs A", "qrs adj.", "dry"),
    ]
    assert page.lemmas[1].kwic_url == (
        "https://cal.huc.edu/showKWIC.php?lemma=%29hrN+PN&charset=S&texts=81004"
    )
    assert page.lemmas[3].kwic_url == (
        "https://cal.huc.edu/showKWIC.php?lemma=qrN%40hpwK+PN&charset=S&texts=81004"
    )


def test_an_unobserved_capital_in_a_returned_key_still_fails_closed() -> None:
    body = FIXTURE.read_bytes().replace(b"lemma=%29hrN+PN", b"lemma=%29hrB+PN")

    with pytest.raises(ConcordanceParseError, match="invalid lemma key"):
        _parse(body)


@pytest.mark.parametrize("key", ["NE+PN", "AN+PN", "N%40N+GN"])
def test_capital_n_needs_lower_case_letters_around_it(key: str) -> None:
    # "N" plus CAL vowel codes ("E", "A") or only connectors would otherwise validate.
    body = FIXTURE.read_bytes().replace(b"lemma=%29hrN+PN", f"lemma={key}".encode())

    with pytest.raises(ConcordanceParseError, match="invalid lemma key"):
        _parse(body)


class _NoRequestClient:
    async def fetch(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("no CAL request expected")


@pytest.mark.anyio
@pytest.mark.parametrize("key", [")hrN PN", "qrN@hpwK PN"])
async def test_capital_n_key_is_rejected_as_kwic_input_like_other_capitals(key: str) -> None:
    with pytest.raises(CalInputError, match="kwic_url of the cal_text_concordance row"):
        await ConcordanceService(_NoRequestClient()).kwic_texts(  # type: ignore[arg-type]
            key, ["81004"]
        )
