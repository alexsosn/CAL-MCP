# Issue #383 — connected Codex tool inventory

## Verified on 2026-12-03

| Layer | Observation |
| --- | --- |
| Personal plugin configuration | The enabled local plugin identifies itself as v0.2.1 and launches the locally installed release command over stdio. The effective `codex mcp get cal-mcp --json` output has no local `enabled_tools` or `disabled_tools` list. |
| Exact executable | `cal-mcp --version` reported `0.2.1`. Its independent `tools/list` returned all 37 [published tools](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1), including `cal_text_search` and `cal_token_analysis`. |
| Connected chat | The personal plugin exposed the other 35 tools. Both named tools were absent from the connected inventory in this chat. The effective per-chat restriction or discovery failure remains unidentified. |
| Standalone live verification | The exact installed executable found Tel Dan (file `13250`) at 17:20:31 UTC and returned `)ty V` for coordinate `533001202b0802`, word index 1, at 17:20:34 UTC. Both explicit CAL requests returned HTTP 200. |

Sources: [CAL text-search form](https://cal.huc.edu/searching/searchtopic.html), [CAL token result](https://cal.huc.edu/getlex.php?coord=533001202b0802&word=1), and [Codex plugin tool policy](https://developers.openai.com/plugins/build/plugins#configure-installed-server-policy).

The executable and its advertised schemas are available through the supported [standalone path](../integrations/standalone-mcp.md). The remaining acceptance gate is to identify the connected chat’s tool-availability decision and verify both calls through that connection. A fresh connected inventory or host diagnostic that records the omission reason would narrow that check.

## Connected verification on 2026-12-31 UTC

The connected Codex `cal` namespace and independent stdio discovery using the effective local launcher (0.7.1 with the XX parser backport) both exposed all 41 names in V06_PUBLIC_TOOLS. The symmetric difference was empty. The tool description identifies the index of text names and descriptions. One connected [Tel Dan search](https://cal.huc.edu/newsearchtxts.php) returned file 13250 at 00:01:13. One connected [token call](https://cal.huc.edu/getlex.php?coord=533001202b0802&word=1) returned a candidate at 00:01:21.

The missing tools could not be reproduced on this connection. The old 35/37 observation occurred after standalone discovery. No historical host trace establishes why those names were absent. This check covers the current local override and does not establish parity for all marketplace installations.
