"""Public route documentation distinguishes resolved work from deliberate boundaries.

The index is for researchers; these integrator boundaries live on the Standalone MCP page.
"""

from pathlib import Path

_PAGE = Path("docs/integrations/standalone-mcp.md")
_RESOLVED_ROUTE_ISSUES = (
    "#78",
    "#97",
    "#101",
    "#105",
    "#106",
    "#107",
    "#108",
    "#109",
    "#112",
    "#113",
    "#125",
    "#127",
)


def _boundary_section() -> str:
    text = _PAGE.read_text(encoding="utf-8")
    marker = "## Follow-ups and deliberate limits"
    assert marker in text
    section = text.split(marker, 1)[1]
    next_heading = section.find("\n## ")
    return section if next_heading < 0 else section[:next_heading]


def test_public_index_recognizes_completed_followups() -> None:
    section = _boundary_section().casefold()
    assert "targum" in section
    assert "cal_targum_concordance_examples" in section
    assert "cal_targum_reflex_examples" in section
    assert "release candidate" not in section
    # Which tools need a key and which never contact CAL.
    assert "cal_token_analysis_api" in section
    assert "cal_convert_script" in section

    # Do not resurrect historical resolved routes as outstanding reachability gaps.
    for issue in _RESOLVED_ROUTE_ISSUES:
        assert issue not in section


def test_public_index_explains_explicit_followup_and_url_boundaries() -> None:
    section = _boundary_section().casefold()
    assert "selectors" in section
    assert "previous explicit" in section
    assert "never prefetched" in section
    assert "other cal urls" in section
    assert "not automatically mcp-followable" in section


def test_public_index_documents_bounded_alternative_to_show_all() -> None:
    section = _boundary_section().casefold()
    assert "show all" in section
    assert "bounded" in section
    assert "cal_text_page" in section
    assert "not exposed" in section
