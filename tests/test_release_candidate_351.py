"""Prepublication contract for the reviewed v0.2.2 CAL Automated Access Policy release.

Pure local inspection: no CAL requests, no PyPI publication, no git tagging.
"""

import re
import tomllib
from pathlib import Path

from cal_mcp.release_surface import CURRENT_PUBLIC_TOOLS, V01_PUBLIC_TOOLS

ROOT = Path(__file__).resolve().parents[1]
RELEASE_WORKFLOW = ROOT / ".github/workflows/release.yml"


def test_stable_candidate_version_without_mutating_historical_v01_contract() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "cal-mcp"
    assert project["readme"] == "README.md"
    assert project["version"] == "0.2.2"
    assert len(V01_PUBLIC_TOOLS) == 36
    assert len(CURRENT_PUBLIC_TOOLS) == 37
    assert V01_PUBLIC_TOOLS <= CURRENT_PUBLIC_TOOLS
    assert {"cal_bibliography_recent"} == CURRENT_PUBLIC_TOOLS - V01_PUBLIC_TOOLS


def test_documentation_distinguishes_candidate_and_published_releases() -> None:
    current_documents = (
        "README.md",
        "CHANGELOG.md",
        "docs/index.md",
        "docs/installation.md",
        "docs/getting-started.md",
        "docs/limitations.md",
        "docs/tools/bibliography.md",
    )
    for path in current_documents:
        content = (ROOT / path).read_text(encoding="utf-8")
        assert "0.2.2" in content, path
        assert "0.2.0" in content, path
        current = content
        if path == "CHANGELOG.md":
            # Older sections keep historical candidate notes; the 0.2.2 section must not.
            # 0.2.2 has its own dated heading above 0.2.1 (a later Unreleased section may
            # precede it).
            assert re.search(r"^## 0\.2\.2 — \d{4}-\d{2}-\d{2} ", content, re.MULTILINE)
            assert content.index("\n## 0.2.2 — ") < content.index("\n## 0.2.1 — ")
            current = content.split("\n## 0.2.2 — ", 1)[1].split("\n## ", 1)[0]
        assert "release candidate" not in current.lower(), path
        assert "0.2.0.dev0" not in content, path
        assert "0.1.0" in content, path
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    assert "v0.2.0 release candidate (not yet published)" not in readme.lower()
    assert "continue using the published 0.1.0 pin until" not in readme.lower()
    assert "pypi.org/project/cal-mcp/" in readme
    assert "36" in readme and "37" in readme
    assert "v0.2.0 release candidate (not yet published)" not in installation.lower()
    assert "current confirmed pypi package pin remains" not in installation.lower()
    for document in (readme, installation):
        assert 'pip install "cal-mcp==0.2.2"' in document
        for older in ("0.1.0", "0.2.0", "0.2.1"):
            assert f'pip install "cal-mcp=={older}"' not in document
        # Until the tag pipeline publishes 0.2.2, the pin is conditional on PyPI listing it.
        assert "does not list 0.2.2 yet" in document
        assert "PyPI" in document
        assert "https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1" in document
        assert "https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2" not in document
    assert "checkout" in installation
    assert "Install the exact current release" not in installation
    assert "git clone https://github.com/alexsosn/CAL-MCP.git" in installation
    assert "git clone https://github.com/alexsosn/CAL-MCP.git" in readme
    assert "https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.0" in readme
    assert "https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.0" in installation


def test_release_tag_pipeline_checks_full_37_47_same_artifact_before_pypi() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    assert '    tags:\n      - "v*"' in workflow
    assert "timeout-minutes: 90" in workflow
    assert "Full 37-tool" in workflow
    assert "len(CURRENT_PUBLIC_TOOLS) == 37" in workflow
    assert "len(names) == len(set(names)) == 47" in workflow
    assert "base | extra | dependent == CURRENT_PUBLIC_TOOLS" in workflow
    assert "cal_mcp.pre_release_followup_smoke" in workflow
    assert "cal_mcp.pre_release_smoke" in workflow
    assert "cal_mcp.stdio_live_smoke" in workflow
    assert (
        workflow.index("-m cal_mcp.pre_release_followup_smoke")
        < workflow.index("-m cal_mcp.pre_release_smoke")
        < workflow.index("-m cal_mcp.stdio_live_smoke")
    )
    assert workflow.count("sleep 60") >= 2
    assert "name: publish-pypi" not in workflow
    assert "  publish-pypi:\n    needs:\n      - build-and-test\n      - live-smoke" in workflow
    assert "    environment: pypi" in workflow
    assert 'python scripts/verify_release_artifact.py dist --tag "${GITHUB_REF_NAME}"' in workflow


# Every guide that names 0.2.2 must say it is prepared, not published, until the tag
# pipeline publishes it. The README has its own conditional-install contract above.
_VERSION_GUIDES = (
    "docs/index.md",
    "docs/installation.md",
    "docs/getting-started.md",
    "docs/limitations.md",
    "docs/tools/bibliography.md",
    "docs/integrations/standalone-mcp.md",
    "docs/integrations/agora.md",
)
_UNPUBLISHED_MARKER = re.compile(
    r"prepare[ds]|once pypi lists|once it is listed|does not list 0\.2\.2 yet", re.IGNORECASE
)
_FENCED_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def test_every_version_guide_calls_022_prepared_until_published() -> None:
    unconditional: list[str] = []
    for path in _VERSION_GUIDES:
        content = (ROOT / path).read_text(encoding="utf-8")
        assert "0.2.2" in content, path
        assert "releases/tag/v0.2.2" not in content, path
        prose = _FENCED_BLOCK.sub("", content)
        for paragraph in re.split(r"\n\s*\n", prose):
            if "0.2.2" in paragraph and _UNPUBLISHED_MARKER.search(paragraph) is None:
                unconditional.append(f"{path}: {paragraph.strip()[:80]}")
    assert unconditional == []
