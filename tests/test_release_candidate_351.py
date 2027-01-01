"""Release contract for v0.9.0, which has 45 tools.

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
    V04_PUBLIC_TOOLS,
    V06_PUBLIC_TOOLS,
    V09_PUBLIC_TOOLS,
)

ROOT = Path(__file__).resolve().parents[1]
RELEASE_WORKFLOW = ROOT / ".github/workflows/release.yml"
VERSION = "0.9.0"


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_release_version_has_the_45_tool_surface() -> None:
    project = tomllib.loads(_read("pyproject.toml"))["project"]
    assert project["name"] == "cal-mcp"
    assert project["readme"] == "README.md"
    assert project["version"] == VERSION
    assert len(V01_PUBLIC_TOOLS) == 36
    assert len(V02_PUBLIC_TOOLS) == 37
    assert len(V03_PUBLIC_TOOLS) == 38
    assert len(V04_PUBLIC_TOOLS) == 39
    assert V01_PUBLIC_TOOLS <= V02_PUBLIC_TOOLS <= V03_PUBLIC_TOOLS <= V04_PUBLIC_TOOLS
    assert {"cal_convert_script"} == V04_PUBLIC_TOOLS - V03_PUBLIC_TOOLS
    assert {"cal_kwic_api", "cal_colloc_api"} == V06_PUBLIC_TOOLS - V04_PUBLIC_TOOLS
    assert V04_PUBLIC_TOOLS <= V06_PUBLIC_TOOLS
    assert len(V06_PUBLIC_TOOLS) == 41
    # Keep future additions separate from the 0.9.0 manifest.
    assert CURRENT_PUBLIC_TOOLS == V09_PUBLIC_TOOLS | UNRELEASED_PUBLIC_TOOLS
    assert not V09_PUBLIC_TOOLS & UNRELEASED_PUBLIC_TOOLS


def test_documentation_describes_the_current_release() -> None:
    changelog = _read("CHANGELOG.md")
    # 0.9.0 has its own dated heading above 0.8.0. Changes made on main since then go in an
    # Unreleased section above it, which the checks below leave out.
    assert re.search(r"^## 0\.9\.0 — \d{4}-\d{2}-\d{2} ", changelog, re.MULTILINE)
    assert changelog.index("\n## 0.9.0 — ") < changelog.index("\n## 0.8.0 — ")
    if "## Unreleased" in changelog:
        assert changelog.index("\n## Unreleased") < changelog.index("\n## 0.9.0 — ")
    section = changelog.split("\n## 0.9.0 — ", 1)[1].split("\n## ", 1)[0]
    assert "cal_line_analysis_api" in section
    assert "cal_jla" in section
    assert "cal_greek_text_api" in section
    assert "cal_bibliography_tags" in section
    assert "45 tools" in section

    for path in (
        "README.md",
        "docs/index.md",
        "docs/installation.md",
        "docs/getting-started.md",
        "docs/limitations.md",
        "docs/tools/script-conversion.md",
        "docs/concepts/errors-and-upstream-drift.md",
    ):
        content = _read(path)
        if path in _VERSION_GUIDES:
            assert VERSION in content, path
        # A row naming a tool that is on main but in no release must say so; nothing else
        # may read as unreleased.
        released = "\n".join(
            line
            for line in content.splitlines()
            if not any(f"`{tool}`" in line for tool in UNRELEASED_PUBLIC_TOOLS)
        ).lower()
        for stale in ("release candidate", "not yet released", "not yet in a release", "on main"):
            assert stale not in released, (path, stale)
        assert "next release" not in released, path

    readme = _read("README.md")
    installation = _read("docs/installation.md")
    assert "pypi.org/project/cal-mcp/" in readme
    assert "45 tools" in readme
    for document in (readme, installation):
        assert f'pip install "cal-mcp=={VERSION}"' in document
        for older in ("0.1.0", "0.2.0", "0.2.1", "0.2.2", "0.3.0"):
            assert f'pip install "cal-mcp=={older}"' not in document
        # The tag freezes these files into the package: they read as released, with no
        # pre-publication conditions.
        assert f"does not list {VERSION} yet" not in document
        assert "once PyPI lists it" not in document.lower()
        assert "PyPI" in document
        assert f"https://github.com/alexsosn/CAL-MCP/releases/tag/v{VERSION}" in document
    assert "checkout" in installation
    assert "git clone https://github.com/alexsosn/CAL-MCP.git" in installation


# The pages a new user reads first describe the current release; what each earlier release
# added is in the changelog, which they link.
_NEW_USER_PAGES = (
    "README.md",
    "docs/index.md",
    "docs/getting-started.md",
    "docs/installation.md",
    "docs/limitations.md",
    "docs/integrations/standalone-mcp.md",
)


def test_new_user_pages_name_the_current_release_and_link_the_history() -> None:
    for path in _NEW_USER_PAGES:
        content = _read(path)
        assert set(re.findall(r"releases/tag/(v[0-9.]+)", content)) <= {f"v{VERSION}"}, path
        assert "version guide" not in content.lower(), path
        assert re.search(r"actions/runs/\d+", content) is None, path
    for path in ("README.md", "docs/index.md", "docs/installation.md"):
        assert "CHANGELOG.md" in _read(path), path
    # The one fact about older releases that a user pinned to one needs.
    installation = _read("docs/installation.md")
    assert "before 0.2.2" in installation
    assert "https://cal.huc.edu/automated-access.html" in installation


def test_release_tag_pipeline_checks_full_45_55_same_artifact_before_pypi() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    assert '    tags:\n      - "v*"' in workflow
    assert "timeout-minutes: 90" in workflow
    assert "Full 45-tool" in workflow
    assert "Full 39-tool" not in workflow
    assert "len(CURRENT_PUBLIC_TOOLS) == 45" in workflow
    assert "len(names) == len(set(names)) == 55" in workflow
    assert "base | extra | dependent | keyless | local == CURRENT_PUBLIC_TOOLS" in workflow
    for module in (
        "cal_mcp.keyless_api_smoke",
        "cal_mcp.script_conversion_smoke",
        "cal_mcp.pre_release_followup_smoke",
        "cal_mcp.pre_release_smoke",
        "cal_mcp.stdio_live_smoke",
    ):
        assert module in workflow
    # The two offline checks make no CAL request, so they run first and fail fast.
    assert (
        workflow.index("-m cal_mcp.keyless_api_smoke")
        < workflow.index("-m cal_mcp.script_conversion_smoke")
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
    "docs/tools/script-conversion.md",
    "docs/integrations/standalone-mcp.md",
)
# Pages that mention a release only for what it added or its request policy.
_POLICY_PAGES = (
    "docs/concepts/errors-and-upstream-drift.md",
    "docs/configuration.md",
    "docs/tools/token-analysis.md",
    "docs/tools/bibliography.md",
    "docs/tools/concordance.md",
    "docs/tools/targum.md",
    "docs/integrations/agora.md",
)
_PREPUBLICATION_WORDING = re.compile(
    r"prepare[ds]|in this source|once pypi lists|once it is listed|does not list [0-9.]+ yet"
    r"|for availability|actually available",
    re.IGNORECASE,
)
_FENCED_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def test_version_guides_describe_the_current_version_as_released() -> None:
    project = tomllib.loads(_read("pyproject.toml"))["project"]
    version = project["version"]
    readme = _read("README.md")
    assert f'pip install "cal-mcp=={version}"' in readme
    assert f"https://github.com/alexsosn/CAL-MCP/releases/tag/v{version}" in readme

    hedged: list[str] = []
    for path in (*_VERSION_GUIDES, *_POLICY_PAGES):
        content = _read(path)
        if path in _VERSION_GUIDES:
            assert version in content, path
        prose = _FENCED_BLOCK.sub("", content)
        for paragraph in re.split(r"\n\s*\n", prose):
            if version in paragraph and _PREPUBLICATION_WORDING.search(paragraph):
                hedged.append(f"{path}: {paragraph.strip()[:80]}")
    # The changelog's release section becomes the GitHub Release notes: scan all of it.
    changelog = _read("CHANGELOG.md")
    section = changelog.split(f"\n## {version} — ", 1)[1].split("\n## ", 1)[0]
    if _PREPUBLICATION_WORDING.search(section):
        hedged.append(f"CHANGELOG.md: {version} section")
    assert hedged == []


def test_readme_gives_new_users_a_working_upgrade_and_key_setup() -> None:
    readme = _read("README.md")
    configuration = _read("docs/configuration.md")
    # `pipx install` without --force leaves an older install in place, so give both upgrades.
    assert f'python -m pip install --upgrade "cal-mcp=={VERSION}"' in readme
    assert f'pipx install --force "cal-mcp=={VERSION}"' in readme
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
    # not call 0.9.0 verified or published until the release record confirms PyPI and GitHub.
    checklist = _read("wiki/release-checklist.md")
    goals = _read("PRODUCT_GOALS.md")
    marker = "**Preparation, 2027-01-01: v0.9.0.**"
    assert marker in checklist
    if "**Release record" not in checklist.split(marker, 1)[0]:
        assert re.search(rf"published v?{re.escape(VERSION)}", goals, re.IGNORECASE) is None
        # The sentence that lists the verified releases must not list this one yet.
        verified = re.search(r"Published v0\.1\.0.*?are verified", goals, re.DOTALL)
        assert verified is not None
        assert VERSION not in verified.group(0)
        assert "once the release record" in goals


def test_west_syriac_support_is_versioned_separately():
    assert "West Syriac" in _read("docs/index.md")
    limits = _read("docs/limitations.md")
    assert "0.5.0 adds" in limits and "syriac_cal_code" in limits


def test_setup_help_and_separate_api_budget() -> None:
    readme = _read("README.md")
    assert "python -m pip install --upgrade cal-mcp" in readme
    assert "pipx upgrade cal-mcp" in readme
    assert "Ask your assistant" in readme
    assert "https://cal.huc.edu/AI_assistant_help.html" in readme
    for path in ("docs/configuration.md", "docs/limitations.md", "docs/tools/token-analysis.md"):
        assert "30" in _read(path)
        assert "Until CAL says which limit applies" not in _read(path)
