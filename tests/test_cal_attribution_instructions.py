"""Keep attribution explicit in the instructions advertised to MCP clients."""

from pathlib import Path


def test_server_instructions_require_cal_attribution_and_distinguish_interpretation() -> None:
    source = Path("src/cal_mcp/server.py").read_text(encoding="utf-8")
    instructions = source.split("instructions=(", 1)[1].split("version=__version__", 1)[0]
    assert "explicitly credit the Comprehensive Aramaic Lexicon" in instructions
    assert "cite the actual source_url and retrieved_at" in instructions
    assert "CAL results from your own interpretations" in instructions
