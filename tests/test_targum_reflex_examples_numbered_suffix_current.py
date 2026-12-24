"""Issue #362: reflex keys with a two-digit suffix number (``hpk V04``, ``qTl V01``).

CAL's reflex example page labels its lexicon-entry link with the full reflex key, but the
link itself names the entry without the two-digit number (``oneentry.php?lemma=hpk V``).
See R-092.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote_plus

import pytest

from cal_mcp.client import CalResponse
from cal_mcp.targum_examples import (
    TargumReflexExamplesPage,
    TargumReflexExamplesParseError,
    parse_targum_reflex_examples_page,
)

FIXTURES = Path(__file__).parent / "fixtures" / "cal"
FIXTURE = FIXTURES / "targum_reflex_examples_onqelos_743_hpk_v04_current.html"
LINK = 'href="/oneentry.php?lemma=hpk V&cits=all" target="lex">hpk V04</a>'


def _parse(body: str, *, lemma_key: str, mt_lemma_id: str = "743") -> TargumReflexExamplesPage:
    return parse_targum_reflex_examples_page(
        CalResponse(
            status_code=200,
            url=f"https://cal.huc.edu/getOMT.php?MT={mt_lemma_id}&cal={quote_plus(lemma_key)}",
            body=body.encode("utf-8"),
            content_type="text/html; charset=UTF-8",
            retrieved_at=datetime(2026, 12, 2, tzinfo=UTC),
        ),
        targum="onqelos",
        mt_lemma_id=mt_lemma_id,
        lemma_key=lemma_key,
    )


def _body(link: str = LINK) -> str:
    body = FIXTURE.read_text(encoding="utf-8")
    assert LINK in body
    return body.replace(LINK, link)


def test_v04_reflex_with_cal_entry_link_without_the_number_parses() -> None:
    page = _parse(_body(), lemma_key="hpk V04")

    assert page.lemma_key == "hpk V04"
    assert page.entry_lemma_key == "hpk V"
    assert page.source_label == "Onqelos"
    assert page.mt_hebrew_lemma == "הפךְ"
    # CAL's order is kept: Gen 3:24, then Exod 7:15.
    assert len(page.examples) == 2
    assert page.examples[0].mt_text.startswith("וַיְגָרֶשׁ אֶת־הָאָדָם")
    assert page.examples[0].mt_text.endswith("Gen 3:24")
    assert "דְמִתהַפכָא" in page.examples[0].targum_text
    assert all(line.endswith("Gen 3:24") for line in page.examples[0].mt_text.splitlines())
    assert all(line.endswith("Exod 7:15") for line in page.examples[1].mt_text.splitlines())


def test_v01_reflex_with_the_observed_qtl_link_shape_parses() -> None:
    body = _body('href="/oneentry.php?lemma=qTl V&cits=all" target="lex">qTl V01</a>')

    page = _parse(body, lemma_key="qTl V01", mt_lemma_id="747")

    assert page.lemma_key == "qTl V01"


def test_an_entry_link_naming_the_full_key_is_still_accepted() -> None:
    page = _parse(
        _body('href="/oneentry.php?lemma=hpk V04&cits=all" target="lex">hpk V04</a>'),
        lemma_key="hpk V04",
    )

    assert page.lemma_key == "hpk V04"
    assert page.entry_lemma_key == "hpk V04"


def test_a_homograph_number_is_kept_when_the_suffix_number_is_dropped() -> None:
    page = _parse(
        _body('href="/oneentry.php?lemma=tyq%232+N&cits=all" target="lex">tyq#2 N01</a>'),
        lemma_key="tyq#2 N01",
    )

    assert page.lemma_key == "tyq#2 N01"


@pytest.mark.parametrize(
    ("lemma_key", "link"),
    [
        # Another lemma, another part of speech, or a wrong number.
        ("hpk V04", 'href="/oneentry.php?lemma=hpx V&cits=all" target="lex">hpk V04</a>'),
        ("hpk V04", 'href="/oneentry.php?lemma=hpk N&cits=all" target="lex">hpk V04</a>'),
        ("hpk V04", 'href="/oneentry.php?lemma=hpk V01&cits=all" target="lex">hpk V04</a>'),
        # Dropping only part of the number, or the part of speech as well.
        ("hpk V04", 'href="/oneentry.php?lemma=hpk V0&cits=all" target="lex">hpk V04</a>'),
        ("hpk V04", 'href="/oneentry.php?lemma=hpk&cits=all" target="lex">hpk V04</a>'),
        # The label must still be the full reflex key (the heading check rejects it first).
        ("hpk V04", 'href="/oneentry.php?lemma=hpk V&cits=all" target="lex">hpk V</a>'),
        # Only a whole, exactly two-digit number may be dropped.
        ("hpk V4", 'href="/oneentry.php?lemma=hpk V&cits=all" target="lex">hpk V4</a>'),
        ("hpk V104", 'href="/oneentry.php?lemma=hpk V&cits=all" target="lex">hpk V104</a>'),
        ("hpk V104", 'href="/oneentry.php?lemma=hpk V1&cits=all" target="lex">hpk V104</a>'),
        # A homograph number is part of the lemma and is never dropped.
        ("tyq#2 N01", 'href="/oneentry.php?lemma=tyq+N&cits=all" target="lex">tyq#2 N01</a>'),
        ("tyq#2 N01", 'href="/oneentry.php?lemma=tyq%233+N&cits=all" target="lex">tyq#2 N01</a>'),
    ],
)
def test_entry_link_naming_anything_else_still_fails_closed(lemma_key: str, link: str) -> None:
    with pytest.raises(
        TargumReflexExamplesParseError,
        match="lemma link contradicts request|heading names another CAL lemma",
    ):
        _parse(_body(link), lemma_key=lemma_key)
