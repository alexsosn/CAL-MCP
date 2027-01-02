"""Tag publishing gates all 46 tools; manual drift smoke remains representative."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
WEEKLY = ROOT / ".github" / "workflows" / "live-smoke.yml"


def _release_smoke_job() -> str:
    workflow = RELEASE.read_text(encoding="utf-8")
    return workflow.split("\n  live-smoke:\n", 1)[1].split("\n  publish-pypi:\n", 1)[0]


def test_release_smoke_installs_exact_uploaded_wheel_not_source() -> None:
    workflow = RELEASE.read_text(encoding="utf-8")
    job = _release_smoke_job()
    assert "needs: build-and-test" in job
    assert "group: cal-mcp-live-smoke" in job
    assert "cancel-in-progress: false" in job
    assert "actions/download-artifact@v5" in job
    assert "name: python-distributions" in job
    assert "dist/*.whl" in job
    assert "-m cal_mcp.stdio_live_smoke" in job
    assert "actions/checkout@" not in job
    assert "pip install ." not in job
    assert "cal_mcp.live_smoke" not in job
    assert "continue-on-error" not in job

    # Trusted publication remains after, and depends upon, the E2E job.
    publish = workflow.split("\n  publish-pypi:\n", 1)[1]
    assert "- live-smoke" in publish
    assert "pypa/gh-action-pypi-publish@release/v1" in publish


def test_scheduled_smoke_uses_one_installed_wheel_suite_without_source_shadowing() -> None:
    workflow = WEEKLY.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow
    assert "group: cal-mcp-live-smoke" in workflow
    assert "schedule:" not in workflow
    assert "python -m build --wheel" in workflow
    assert "dist/*.whl" in workflow
    assert 'cd "$RUNNER_TEMP"' in workflow
    assert "-m cal_mcp.stdio_live_smoke" in workflow
    assert "-m cal_mcp.live_smoke" not in workflow
    assert "continue-on-error" not in workflow
    assert "pull_request:" not in workflow


def test_tag_uses_three_fixed_wheel_suites_but_manual_smoke_stays_one() -> None:
    release = RELEASE.read_text(encoding="utf-8")
    weekly = WEEKLY.read_text(encoding="utf-8")
    job = _release_smoke_job()
    suites = (
        "cal_mcp.pre_release_followup_smoke",
        "cal_mcp.pre_release_smoke",
        "cal_mcp.stdio_live_smoke",
    )
    assert job.count("-m cal_mcp.stdio_live_smoke") == 1
    assert all(job.count(f"-m {suite}") == 1 for suite in suites)
    # The keyless API check runs once, before any CAL request, and only at tag time.
    assert job.count("-m cal_mcp.keyless_api_smoke") == 1
    assert job.index("-m cal_mcp.keyless_api_smoke") < job.index(f"-m {suites[0]}")
    assert "keyless_api_smoke" not in weekly
    # So does the local script-conversion check.
    assert job.count("-m cal_mcp.script_conversion_smoke") == 1
    assert job.index("-m cal_mcp.script_conversion_smoke") < job.index(f"-m {suites[0]}")
    assert "script_conversion_smoke" not in weekly
    launch_order = [job.index(f"-m {suite}") for suite in suites]
    assert launch_order == sorted(launch_order)
    assert job.count("sleep 60") >= 2
    assert "actions/checkout@" not in job
    assert all(suite not in weekly for suite in suites[:-1])
    assert weekly.count("cal_mcp.stdio_live_smoke") == 1
    assert "cal_mcp.live_smoke" not in release + weekly


def test_both_smoke_workflow_jobs_allow_bounded_inter_case_wait() -> None:
    assert "timeout-minutes: 90" in _release_smoke_job()
    weekly = WEEKLY.read_text(encoding="utf-8")
    job = weekly.split("  live-smoke:", 1)[1]
    assert "timeout-minutes: 30" in job
    # No automatic live CAL probing while the observed 429 release gate is open.
    assert "workflow_dispatch:" in weekly
    assert "schedule:" not in weekly


def test_release_notes_include_only_the_tagged_section_and_publish_evidence() -> None:
    import subprocess
    import textwrap
    import tomllib

    workflow = RELEASE.read_text(encoding="utf-8").split("  github-release:", 1)[1]
    command = textwrap.dedent(workflow.split("          version=", 1)[1].split("\n", 1)[1])
    extract = command.split(" > notes.md", 1)[0]
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    result = subprocess.run(
        ["bash", "-c", extract],
        cwd=ROOT,
        env={"version": version},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith(f"## {version} — ")
    assert "\n## " not in result.stdout
    section = (ROOT / "CHANGELOG.md").read_text().split(f"## {version} — ", 1)[1]
    assert result.stdout.strip() == f"## {version} — " + section.split("\n## ", 1)[0].strip()
    assert "sha256sum dist/*" in command
    assert "actions/runs/$GITHUB_RUN_ID" in command
    assert "--notes-file notes.md" in command
