"""Keep attribution explicit in the instructions advertised to MCP clients."""

from cal_mcp.server import mcp


def test_server_instructions_require_cal_attribution_and_distinguish_interpretation() -> None:
    # Check what the server actually advertises, independent of the working directory.
    instructions = mcp.instructions or ""
    assert "explicitly credit the Comprehensive Aramaic Lexicon" in instructions
    assert "cite the actual source_url and retrieved_at" in instructions
    assert "CAL results from your own interpretations" in instructions
