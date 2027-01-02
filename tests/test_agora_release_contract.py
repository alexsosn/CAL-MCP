"""Offline contract tests for the released CAL-MCP → Agora handoff (#16)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from cal_mcp.stdio_live_smoke import DEFAULT_SMOKE_CASES

ROOT = Path(__file__).resolve().parents[1]
AGORA_DOC = ROOT / "docs" / "integrations" / "agora.md"


def test_agora_handoff_preserves_published_pin_as_source_version_advances() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "cal-mcp"
    assert project["project"]["version"] == "0.10.0"
    assert project["project"]["requires-python"] == ">=3.11"
    assert project["project"]["scripts"]["cal-mcp"] == "cal_mcp.server:main"

    doc = AGORA_DOC.read_text(encoding="utf-8")
    for exact in (
        "cal-mcp==0.1.0",
        "cal-mcp",
        "stdio",
        "Python 3.11",
        "36 public tools",
        "https://cal.huc.edu/",
        "upstream-dependent",
        "Agora#222",
        "not a hosted",
    ):
        assert exact in doc


def test_agora_handoff_one_call_smoke_is_existing_fixed_release_case() -> None:
    case = next(case for case in DEFAULT_SMOKE_CASES if case.name == "lexicon_noun")
    assert case.tool == "cal_lexicon_lookup"
    assert case.arguments == {"query": "br", "lemma_key": "br N"}
    assert case.expected_statuses == ("found",)

    doc = AGORA_DOC.read_text(encoding="utf-8")
    assert "cal_lexicon_lookup" in doc
    assert '"query": "br"' in doc
    assert '"lemma_key": "br N"' in doc
    assert "one" in doc.lower()
    assert "without contacting CAL" in doc
    assert "3 seconds" in doc
    assert "8 starts" in doc
    assert "60-second" in doc


def test_released_user_documentation_names_the_published_release() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    for page in ("index.md", "installation.md"):
        doc = (ROOT / "docs" / page).read_text(encoding="utf-8")
        assert f"https://github.com/alexsosn/CAL-MCP/releases/tag/v{version}" in doc, page
        assert "release candidate" not in doc.lower(), page
        assert "pre-release" not in doc.lower(), page


def test_agora_guide_reports_merged_integration_with_client_evidence_limits() -> None:
    """Issue #16: an already merged downstream plugin must not be called hypothetical."""
    doc = AGORA_DOC.read_text(encoding="utf-8")
    assert "https://github.com/alexsosn/Agora/pull/268" in doc
    assert "merged into Agora main" in doc
    assert "candidate v1.1" in doc
    assert "not yet published" in doc
    assert "generated **Codex** stdio path is **verified**" in doc
    assert "generated **Claude** path" in doc
    assert "remains **community**" in doc
    assert "36" in doc and "cal_lexicon_lookup" in doc
    assert "not yet implemented" not in doc
    assert "not yet verified as an Agora-generated" not in doc
    assert "remains open until downstream" not in doc


def test_agora_status_is_kept_on_the_handoff_page_only() -> None:
    """Issue #332: no user page may contradict the canonical handoff.

    The status (merged registration, unpublished candidate v1.1, the pinned 0.1.0) is stated
    once, in integrations/agora.md. The other pages say only that CAL-MCP does not need Agora
    and link there, so a later Agora release cannot leave them out of date.
    """
    for page in (
        "docs/index.md",
        "docs/installation.md",
        "docs/limitations.md",
        "docs/integrations/standalone-mcp.md",
    ):
        doc = (ROOT / page).read_text(encoding="utf-8")
        assert "agora.md" in doc, page
        assert "candidate v1.1" not in doc, page
        assert "cal-mcp==0.1.0" not in doc, page
        assert "registration remains downstream work" not in doc, page
        assert "unverified downstream client-launch proposal" not in doc, page
