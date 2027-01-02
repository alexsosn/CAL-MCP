"""Keep historical published and new release-candidate tool counts version-scoped."""

from __future__ import annotations

import re
from pathlib import Path

from cal_mcp.release_surface import (
    V01_PUBLIC_TOOLS,
    V02_PUBLIC_TOOLS,
    V03_PUBLIC_TOOLS,
    V04_PUBLIC_TOOLS,
    V06_PUBLIC_TOOLS,
)

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_user_facing_versioned_tool_counts_match_both_manifests() -> None:
    assert len(V01_PUBLIC_TOOLS) == 36
    assert len(V02_PUBLIC_TOOLS) == 37
    assert len(V03_PUBLIC_TOOLS) == 38
    assert len(V04_PUBLIC_TOOLS) == 39
    assert len(V06_PUBLIC_TOOLS) == 41
    assert {"cal_bibliography_recent"} == V02_PUBLIC_TOOLS - V01_PUBLIC_TOOLS

    # The docs state the current release and its count; the changelog keeps the history.
    for path in (
        "docs/index.md",
        "docs/installation.md",
        "docs/integrations/standalone-mcp.md",
    ):
        content = _read(path)
        # The count must refer to the release, not an unrelated nearby number.
        assert re.search(r"0\.10\.0[\s\S]{0,60}\b46 tools\b", content), path

    changelog = _read("CHANGELOG.md")
    for version, count in (
        ("0.8.0", "41"),
        ("0.10.0", "46"),
        ("0.9.0", "45"),
        ("0.7.1", "41"),
        ("0.7.0", "41"),
        ("0.6.1", "41"),
        ("0.6.0", "41"),
        ("0.5.3", "39"),
        ("0.5.2", "39"),
        ("0.5.1", "39"),
        ("0.5.0", "39"),
        ("0.4.0", "39"),
        ("0.3.0", "38"),
    ):
        section = changelog.split(f"\n## {version} — ", 1)[1].split("\n## ", 1)[0]
        assert re.search(rf"\b{count}\b", section), version
    assert "## 0.1.0" in changelog
    historical = changelog.split("## 0.1.0", 1)[1]
    assert "v0.1.0 freezes **36 public tools**" in historical
    candidate = changelog.split("## 0.2.0", 1)[1].split("## 0.1.0", 1)[0]
    assert "37/37 tools" in candidate
    assert "47/47 scenarios" in candidate
