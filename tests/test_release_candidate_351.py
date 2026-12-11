"""Release contract for v0.3.0, which adds CAL's JSON API word analysis with the user's key.

Pure local inspection: no CAL requests, no PyPI publication, no git tagging.
"""

import re
import tomllib
from pathlib import Path

from cal_mcp.release_surface import (
    CURRENT_PUBLIC_TOOLS,
    UNRELEASED_PUBLIC_TOOLS,
    V01_PUBLIC_TOOLS,
    V02_PUBLIC_TOOLS,
    V03_PUBLIC_TOOLS,
)

ROOT = Path(__file__).resolve().parents[1]
RELEASE_WORKFLOW = ROOT / ".github/workflows/release.yml"


def test_release_version_adds_one_tool_without_mutating_historical_surfaces() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "cal-mcp"
    assert project["readme"] == "README.md"
    assert project["version"] == "0.3.0"
    assert len(V01_PUBLIC_TOOLS) == 36
    assert len(V02_PUBLIC_TOOLS) == 37
    assert len(V03_PUBLIC_TOOLS) == 38
    assert V01_PUBLIC_TOOLS <= V02_PUBLIC_TOOLS <= V03_PUBLIC_TOOLS
    assert {"cal_token_analysis_api"} == V03_PUBLIC_TOOLS - V02_PUBLIC_TOOLS
    # Tools on main after 0.3.0 are listed apart and are not part of the 0.3.0 surface.
    assert CURRENT_PUBLIC_TOOLS == V03_PUBLIC_TOOLS | UNRELEASED_PUBLIC_TOOLS
    assert not V03_PUBLIC_TOOLS & UNRELEASED_PUBLIC_TOOLS


def test_documentation_describes_the_current_release() -> None:
    current_documents = (
        "README.md",
        "CHANGELOG.md",
        "docs/index.md",
        "docs/installation.md",
        "docs/getting-started.md",
        "docs/limitations.md",
        "docs/tools/token-analysis.md",
    )
    for path in current_documents:
        content = (ROOT / path).read_text(encoding="utf-8")
        assert "0.3.0" in content, path
        current = content
        released = content
        if path == "CHANGELOG.md":
            # 0.3.0 has its own dated heading above 0.2.2. Changes made on main since then
            # go in an Unreleased section above it, which the checks below leave out.
            assert re.search(r"^## 0\.3\.0 — \d{4}-\d{2}-\d{2} ", content, re.MULTILINE)
            assert content.index("\n## 0.3.0 — ") < content.index("\n## 0.2.2 — ")
            if "## Unreleased" in content:
                assert content.index("\n## Unreleased") < content.index("\n## 0.3.0 — ")
            released = content[content.index("\n## 0.3.0 — ") :]
            current = released.split("\n## 0.3.0 — ", 1)[1].split("\n## ", 1)[0]
            assert "cal_token_analysis_api" in current
            assert "38" in current
        # A row naming a tool that is on main but in no release must say so; nothing else
        # may read as unreleased.
        released = "\n".join(
            line
            for line in released.splitlines()
            if not any(f"`{tool}`" in line for tool in UNRELEASED_PUBLIC_TOOLS)
        )
        assert "release candidate" not in current.lower(), path
        assert "not yet released" not in released.lower(), path
        assert "next release" not in released.lower(), path
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    assert "pypi.org/project/cal-mcp/" in readme
    assert "38 tools" in readme
    for document in (readme, installation):
        assert 'pip install "cal-mcp==0.3.0"' in document
        for older in ("0.1.0", "0.2.0", "0.2.1", "0.2.2"):
            assert f'pip install "cal-mcp=={older}"' not in document
        # The tag freezes these files into the package: they read as released, with no
        # pre-publication conditions.
        assert "does not list 0.3.0 yet" not in document
        assert "once PyPI lists it" not in document.lower()
        assert "PyPI" in document
        assert "https://github.com/alexsosn/CAL-MCP/releases/tag/v0.3.0" in document
    assert "checkout" in installation
    assert "git clone https://github.com/alexsosn/CAL-MCP.git" in installation
    for older in ("v0.2.0", "v0.2.1", "v0.2.2"):
        assert f"https://github.com/alexsosn/CAL-MCP/releases/tag/{older}" in installation
    limitations = (ROOT / "docs/limitations.md").read_text(encoding="utf-8")
    assert "releases/tag/v0.2.1), [v0.2.2]" in limitations


def test_release_tag_pipeline_checks_full_38_48_same_artifact_before_pypi() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    assert '    tags:\n      - "v*"' in workflow
    assert "timeout-minutes: 90" in workflow
    assert "Full 38-tool" in workflow
    assert "37" not in workflow
    assert "len(CURRENT_PUBLIC_TOOLS) == 38" in workflow
    assert "len(names) == len(set(names)) == 48" in workflow
    assert "base | extra | dependent | keyless == CURRENT_PUBLIC_TOOLS" in workflow
    assert "cal_mcp.keyless_api_smoke" in workflow
    assert "cal_mcp.pre_release_followup_smoke" in workflow
    assert "cal_mcp.pre_release_smoke" in workflow
    assert "cal_mcp.stdio_live_smoke" in workflow
    # The keyless check makes no CAL request, so it runs first and fails fast.
    assert (
        workflow.index("-m cal_mcp.keyless_api_smoke")
        < workflow.index("-m cal_mcp.pre_release_followup_smoke")
        < workflow.index("-m cal_mcp.pre_release_smoke")
        < workflow.index("-m cal_mcp.stdio_live_smoke")
    )
    # No CAL API key is ever handed to CI (D-031).
    assert "CAL_API_KEY" not in workflow
    assert "secrets." not in workflow
    assert workflow.count("sleep 60") >= 2
    assert "name: publish-pypi" not in workflow
    assert "  publish-pypi:\n    needs:\n      - build-and-test\n      - live-smoke" in workflow
    assert "    environment: pypi" in workflow
    assert 'python scripts/verify_release_artifact.py dist --tag "${GITHUB_REF_NAME}"' in workflow


# The tag freezes the README and docs into the wheel, the sdist and the PyPI page, so the
# release-preparation PR must write them as they read once released (no "prepared" or
# "once PyPI lists it" wording that a later PR would have to flip).
_VERSION_GUIDES = (
    "README.md",
    "docs/index.md",
    "docs/installation.md",
    "docs/getting-started.md",
    "docs/limitations.md",
    "docs/tools/token-analysis.md",
    "docs/configuration.md",
    "docs/integrations/standalone-mcp.md",
    "docs/integrations/agora.md",
)
# Pages that mention a release only for its request policy.
_POLICY_PAGES = (
    "docs/tools/bibliography.md",
    "docs/tools/concordance.md",
    "docs/tools/targum.md",
)
_PREPUBLICATION_WORDING = re.compile(
    r"prepare[ds]|in this source|once pypi lists|once it is listed|does not list [0-9.]+ yet"
    r"|for availability|actually available",
    re.IGNORECASE,
)
_FENCED_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def test_version_guides_describe_the_current_version_as_released() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f'pip install "cal-mcp=={version}"' in readme
    assert f"https://github.com/alexsosn/CAL-MCP/releases/tag/v{version}" in readme

    hedged: list[str] = []
    for path in (*_VERSION_GUIDES, *_POLICY_PAGES):
        content = (ROOT / path).read_text(encoding="utf-8")
        if path in _VERSION_GUIDES:
            assert version in content, path
        prose = _FENCED_BLOCK.sub("", content)
        for paragraph in re.split(r"\n\s*\n", prose):
            if version in paragraph and _PREPUBLICATION_WORDING.search(paragraph):
                hedged.append(f"{path}: {paragraph.strip()[:80]}")
    # The changelog's release section becomes the GitHub Release notes: scan all of it.
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.split(f"\n## {version} — ", 1)[1].split("\n## ", 1)[0]
    if _PREPUBLICATION_WORDING.search(section):
        hedged.append(f"CHANGELOG.md: {version} section")
    assert hedged == []


def test_readme_gives_new_users_a_working_upgrade_and_key_setup() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    configuration = (ROOT / "docs/configuration.md").read_text(encoding="utf-8")
    # `pipx install` without --force leaves an older install in place, so give both upgrades.
    assert 'python -m pip install --upgrade "cal-mcp==0.3.0"' in readme
    assert 'pipx install --force "cal-mcp==0.3.0"' in readme
    # The README sets up Claude Code and Codex by command: their key setup is linked, and
    # docs/configuration.md gives the exact commands for each.
    key_section = readme.split("## Optional: your own CAL API key", 1)[1].split("\n## ", 1)[0]
    assert "Claude Code" in key_section and "Codex" in key_section
    assert "docs/configuration.md#cal-api-key-optional" in key_section
    assert "claude mcp remove --scope user cal-mcp" in configuration
    assert "claude mcp add --scope user -e CAL_API_KEY=" in configuration
    assert "~/.codex/config.toml" in configuration
    assert "[mcp_servers.cal-mcp]" in configuration
    assert 'env = { CAL_API_KEY = "<your CAL API key>" }' in configuration


def test_release_preparation_does_not_claim_publication_to_agents() -> None:
    # PRODUCT_GOALS steers autonomous agents; it is not frozen into the package, so it must
    # not call 0.3.0 verified or published until the release record confirms PyPI and GitHub.
    checklist = (ROOT / "wiki/release-checklist.md").read_text(encoding="utf-8")
    goals = (ROOT / "PRODUCT_GOALS.md").read_text(encoding="utf-8")
    if "**Release record" not in checklist.split("**Preparation, 2026-12-08: v0.3.0.**", 1)[0]:
        assert "published 0.3.0" not in goals
        assert "once the release record" in goals
