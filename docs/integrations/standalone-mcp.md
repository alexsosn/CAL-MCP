# Standalone MCP

CAL-MCP is designed to run as a normal local MCP server without Agora. The current release is `cal-mcp==0.8.0`, with 41 tools, and its transport is stdio. See [Installation](../installation.md).

For the setup commands of common clients, see [Installation](../installation.md#add-cal-mcp-to-your-assistant). Client configuration syntax differs by client and changes independently of CAL-MCP, so the stable launch contract is the pinned package plus executable, arguments and transport.

Release pin:

```text
package: cal-mcp==0.8.0
command: cal-mcp
arguments: none
transport: stdio
```

Optional environment: `CAL_API_KEY`, the user's own CAL API key, read only for `cal_token_analysis_api`, `cal_kwic_api` and `cal_colloc_api` (the last two in 0.6.0 and later), and for the unreleased `cal_greek_text_api` and `cal_line_analysis_api`. Every other tool works without it. Keep it in the client's environment or secret settings, never in shared metadata; see [Configuration](../configuration.md#cal-api-key-optional).

For a source/development environment where the module entry point is preferred:

```text
command: python
arguments: -m cal_mcp
transport: stdio
```

The client should launch the command in an environment where CAL-MCP and its dependencies are installed. Downstream metadata must pin an actually published and verified package; do not infer a release from the version string in a source checkout.

## Checking the tool inventory in a connected client

When a client omits a tool, compare its advertised inventory with `tools/list` from the exact executable configured for that server. Release 0.8.0 exposes 41 tools. The example below can list tools without contacting CAL.

For a local Codex plugin, `codex mcp get cal-mcp --json` shows the effective launch command and any local tool allowlist or denylist. The [Codex plugin documentation](https://developers.openai.com/plugins/build/plugins#configure-installed-server-policy) describes plugin-scoped tool controls. When the executable exposes a tool and the current chat omits it, record both inventories and the active plugin configuration for client-side diagnosis. A permitted standalone stdio client can use the tools the installed server advertises.

## Proxy and certificate environments

The server's HTTP client honors supported proxy and certificate environment
variables inherited by the child process, including `HTTPS_PROXY`,
`HTTP_PROXY`, `NO_PROXY`, `SSL_CERT_FILE` and `SSL_CERT_DIR`. The
`StdioServerParameters` default environment provided by some Python MCP SDK
versions/launchers may omit `HTTPS_PROXY` even if it exists in the calling
shell. Explicitly pass `env=` where your network requires a proxy or custom CA
certificates. Other MCP clients have their own child-process environment settings.

The following Python MCP SDK example starts the installed server and lists its
tools **without making any CAL request**:

```python
import asyncio
import os

from mcp import Client, StdioServerParameters


async def main() -> None:
    parameters = StdioServerParameters(
        command="cal-mcp",
        env=os.environ.copy(),
    )
    async with Client(parameters) as client:
        tools = await client.list_tools()
        print(len(tools.tools))


asyncio.run(main())
```

Use this full-environment forwarding only for a trusted local executable and
review the inherited variables if they include secrets. A tightly restricted
launcher can instead supply the required proxy/CA variables together with
whatever basic environment (`PATH`, for example) the subprocess needs.
Do not print proxy URLs with embedded credentials.

If a required proxy is absent, CAL-backed calls can fail with
`upstream_http` / `CAL returned HTTP 403`; a 2026-09-24 egress-gateway
reproduction returned `Host not in allowlist`. **Not every 403 comes from
a proxy**: CAL may legitimately return a 403, and proxy or TLS failures can
present differently. Check the actual child environment and your network
administrator's policy before attributing the response to CAL.
See [Installation](../installation.md#proxy-and-ca-troubleshooting-for-mcp-clients).

## Network/data boundary

The MCP transport is local stdio, but CAL-MCP's data source is remote CAL. Tool calls that need CAL therefore require outbound HTTPS access to `cal.huc.edu`.

The process does not host a CAL proxy, expose a public network service, or maintain a local CAL database. Returned CAL data stays bounded by the explicit tool call and request policy.

See [Configuration](../configuration.md) and [Limitations](../limitations.md).

## Tool discovery

MCP clients should use the server's executable tool schemas rather than relying on hand-maintained parameter lists. Release 0.8.0 has 41 tools, grouped in the [user documentation index](../index.md).

CAL form field names and PHP endpoint names are not part of the MCP contract.

## Contract principles

The tool surface is task-oriented rather than a mirror of CAL's PHP forms. Endpoint names, form controls and HTML structure are private adapter details. Returned CAL identifiers are preserved where useful, but CAL-MCP does not decode opaque IDs into invented semantics. The local `cal_convert_to_code` and `cal_convert_script` tools are CAL-MCP's own deterministic conversions and do not claim to be CAL research endpoints.

A second research step is always an explicit call: the caller passes a returned identifier to a follow-up tool. CAL-MCP never follows result links, next pages, books, dialects, sources, text information, line comments, gloss fields, Syriac groups, citation context, KWIC context or bibliography archives by itself. The follow-ups that take a returned value are:

- `cal_lexicon_browse` with a returned `next_continuation`;
- `cal_lexicon_citation_context` with a returned citation's typed `full_coordinate`;
- `cal_text_line_comments` with a returned line coordinate;
- `cal_kwic_full_context` with a returned hit's typed selectors.

Successful CAL-backed results preserve an actual CAL source URL and retrieval timestamp. See [Provenance and citation](../concepts/provenance-and-citation.md) and [Errors and upstream drift](../concepts/errors-and-upstream-drift.md) for the cross-cutting result contract.

## Follow-ups and deliberate limits

Follow-ups such as the Targum concordance and Hebrew-reflex examples (`cal_targum_concordance_examples`, `cal_targum_reflex_examples`) take selectors from a previous explicit CAL-backed call; examples are never prefetched. Other CAL URLs are not automatically MCP-followable merely because they are preserved as provenance.

Only `cal_token_analysis_api`, `cal_kwic_api` and `cal_colloc_api` (the last two in 0.6.0 and later) need the user's own CAL API key. The unreleased `cal_greek_text_api` and `cal_line_analysis_api` need it too. `cal_convert_to_code` and `cal_convert_script` run locally and make no CAL request.

CAL's text-browser **show all** presentation is deliberately **not exposed** as a separate MCP operation because it removes the page bound. Use bounded `cal_text_page(..., page=...)` calls and explicit returned page navigation instead.

## Failure handling

Anticipated CAL-MCP failures return MCP tool results with `isError=true` and a machine-readable `structuredContent.error` object. Clients can inspect its `kind`, `retryable`, and `upstream_reached` fields instead of parsing the human-readable text block. For example, local invalid input is non-retryable with `upstream_reached=false`, while an exhausted network timeout is retryable with `upstream_reached=null` because CAL receipt cannot be known.

Successful empty/not-found results remain ordinary success results. Unexpected programming failures are deliberately different again: they remain on the MCP SDK's generic sanitized error path and do not receive a misleading CAL-MCP error classification.

For the complete public taxonomy and fields, see [Errors and upstream drift](../concepts/errors-and-upstream-drift.md). A parser-drift error should never be interpreted by the client as a legitimate empty CAL result.

## Shutdown

When the MCP session ends, the client should close or terminate the stdio server normally. CAL-MCP closes its owned HTTP client at server shutdown; its in-memory cache is not persisted.

## Release pin

Downstream coordinates are `cal-mcp==0.8.0`, `command: cal-mcp`, no arguments, and stdio transport. A release is published only after its tagged workflow has checked the exact built wheel over stdio, including bounded live CAL operations; a later repository merge never changes a published release.

CAL-MCP does not need Agora and does not import it. For the version Agora's registry pins and how it was checked, see [Agora integration](agora.md).

### Connected inventory

[Connected verification](../research/issue-383-connected-tool-inventory.md) compared the active Codex namespace with an independent stdio session and checked both title search and word analysis. Compare tool names on the same installed version before diagnosing a missing tool. The development build adds four tools to the 41 in 0.8.0: `cal_greek_text_api` and `cal_line_analysis_api`, which need a key, and `cal_bibliography_tags` and `cal_jla`, which do not.
