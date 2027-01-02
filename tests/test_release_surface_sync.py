from __future__ import annotations

import importlib
import importlib.util
import socket
from pathlib import Path
from types import ModuleType

import pytest
from mcp import Client

ROOT = Path(__file__).resolve().parents[1]
VERIFIER_PATH = ROOT / "scripts" / "verify_release_artifact.py"


def _load_release_surface() -> ModuleType:
    return importlib.import_module("cal_mcp.release_surface")


def _load_verifier() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "cal_mcp_release_verifier_sync_test",
        VERIFIER_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.anyio
async def test_current_release_surface_matches_actual_runtime_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny_connect(*args: object, **kwargs: object) -> None:
        raise AssertionError("public registry introspection must stay offline")

    monkeypatch.setattr(socket.socket, "connect", deny_connect)
    release_surface = _load_release_surface()
    assert len(release_surface.V01_PUBLIC_TOOLS) == 36
    assert (
        release_surface.V01_PUBLIC_TOOLS | {"cal_bibliography_recent"}
        == release_surface.V02_PUBLIC_TOOLS
    )
    assert (
        release_surface.V02_PUBLIC_TOOLS | {"cal_token_analysis_api"}
        == release_surface.V03_PUBLIC_TOOLS
    )
    assert (
        release_surface.V03_PUBLIC_TOOLS | {"cal_convert_script"}
        == release_surface.V04_PUBLIC_TOOLS
    )
    assert (
        release_surface.V04_PUBLIC_TOOLS | {"cal_kwic_api", "cal_colloc_api"}
        == release_surface.V06_PUBLIC_TOOLS
    )
    assert (
        release_surface.V010_PUBLIC_TOOLS | release_surface.UNRELEASED_PUBLIC_TOOLS
        == release_surface.CURRENT_PUBLIC_TOOLS
    )
    assert not release_surface.V010_PUBLIC_TOOLS & release_surface.UNRELEASED_PUBLIC_TOOLS

    server_module = importlib.import_module("cal_mcp.server")
    async with Client(server_module.mcp, raise_exceptions=True) as client:
        actual = frozenset(tool.name for tool in (await client.list_tools()).tools)

    assert actual == release_surface.CURRENT_PUBLIC_TOOLS


def test_release_gate_covers_every_tool_of_the_release() -> None:
    """The tagged preflight pins 46 tools, each covered by an installed-wheel check."""
    release_surface = _load_release_surface()
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/release.yml").read_text(
        encoding="utf-8"
    )
    assert "assert len(CURRENT_PUBLIC_TOOLS) == 46" in workflow
    assert "assert base | extra | dependent | keyless | local == CURRENT_PUBLIC_TOOLS" in workflow
    assert len(release_surface.V06_PUBLIC_TOOLS) == 41
    # A tool added after 0.10.0 makes the current surface larger, so a tag fails at preflight
    # until a release preparation covers it.
    assert {
        "cal_greek_text_api",
        "cal_line_analysis_api",
        "cal_bibliography_tags",
        "cal_jla",
    } == release_surface.V09_PUBLIC_TOOLS - release_surface.V06_PUBLIC_TOOLS
    assert {
        "cal_compare_api"
    } == release_surface.V010_PUBLIC_TOOLS - release_surface.V09_PUBLIC_TOOLS
    assert len(release_surface.CURRENT_PUBLIC_TOOLS) == 46

    from cal_mcp.keyless_api_smoke import KEYLESS_API_CASES
    from cal_mcp.pre_release_followup_smoke import STEPS
    from cal_mcp.pre_release_smoke import BATCH_CASES
    from cal_mcp.script_conversion_smoke import SCRIPT_CONVERSION_CASE
    from cal_mcp.stdio_live_smoke import DEFAULT_SMOKE_CASES

    live = (
        {case.tool for case in DEFAULT_SMOKE_CASES}
        | {case.tool for case in BATCH_CASES}
        | {step.tool for step in STEPS}
    )
    offline = {case.tool for case in KEYLESS_API_CASES} | {SCRIPT_CONVERSION_CASE.tool}
    assert live | offline == release_surface.V010_PUBLIC_TOOLS
    assert not live & offline


def test_surface_equality_rejects_equal_count_name_drift() -> None:
    release_surface = _load_release_surface()
    expected = release_surface.V01_PUBLIC_TOOLS
    removed = min(expected)
    drifted = (expected - {removed}) | {"cal_equal_count_drift_sentinel"}

    assert len(drifted) == len(expected)
    assert drifted != expected


def test_release_verifier_consumes_shared_manifest_without_duplicate_constants() -> None:
    release_surface = _load_release_surface()
    verifier = _load_verifier()

    assert verifier.CURRENT_PUBLIC_TOOLS is release_surface.CURRENT_PUBLIC_TOOLS
    assert not hasattr(verifier, "EXPECTED_TOOLS")
    assert not hasattr(verifier, "EXPECTED_TOOL_COUNT")
