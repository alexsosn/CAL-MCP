# Installation

The current release is [v0.10.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.10.0), with 46 tools, available from [PyPI](https://pypi.org/project/cal-mcp/0.10.0/). The [changelog](../CHANGELOG.md) lists what each version added.

## Requirements

- Python 3.11 or newer;
- network access to `https://cal.huc.edu/` when a CAL-backed tool is actually called.

Installing or starting CAL-MCP does not contact CAL.

## Install the released package

Install the exact current release:

```bash
python -m pip install "cal-mcp==0.10.0"
```

If pip refuses with an "externally managed environment" error, install it with [pipx](https://pipx.pypa.io/) instead: `pipx install "cal-mcp==0.10.0"`.

Do not use a release before 0.2.2: earlier releases do not fully follow CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html). If you must stay on one, make one call at a time, leave at least 10 seconds between the end of one word-analysis, KWIC or concordance call and the start of the next, and stop after any HTTP 403 or 429.

**On a Mac with an Intel processor**, the newest versions of `cryptography`, a library CAL-MCP's MCP SDK depends on, have no ready-made package. The installation then tries to compile it and fails unless Rust is installed. Without Rust, install the last series that has one:

```bash
python -m pip install "cal-mcp==0.10.0" "cryptography<49"
```

With pipx: `pipx install "cal-mcp==0.10.0" --preinstall "cryptography<49"`.

That series no longer gets the newest fixes, so prefer a newer version where you can.

For periodic updates use `python -m pip install --upgrade cal-mcp` in the same environment or `pipx upgrade cal-mcp` for pipx. Restart your assistant and check `cal-mcp --version`.

## Add CAL-MCP to your assistant

You can ask your assistant to read this guide and help edit the settings for your app. Never paste secrets into chat. [CAL’s AI guide](https://cal.huc.edu/AI_assistant_help.html) also covers setup and sample research questions.

Your assistant starts CAL-MCP itself whenever it needs it, with the command `cal-mcp` and no arguments. Client settings that ask for a server type call this `stdio`.

- Claude Code: `claude mcp add --scope user cal-mcp -- cal-mcp`
- Codex: `codex mcp add cal-mcp -- cal-mcp`
- Claude Desktop, Cursor and other clients configured with JSON: add this to the client's MCP settings file.

  ```json
  {
    "mcpServers": {
      "cal-mcp": { "command": "cal-mcp" }
    }
  }
  ```

Desktop apps often cannot find commands installed by pip. If the client reports that `cal-mcp` was not found, use its full path, which `which cal-mcp` (macOS, Linux) or `where.exe cal-mcp` (Windows) prints. Restart the client afterwards.

To check the installation without starting the server:

```bash
cal-mcp --version   # prints "cal-mcp 0.10.0" and exits
cal-mcp --help      # prints usage and exits
```

Run on its own, `cal-mcp` waits silently for an assistant to connect; you do not normally start it yourself. `python -m cal_mcp` starts the same server. CAL-MCP does not need Agora; see [Agora integration](integrations/agora.md) if you meet it there.

See [Standalone MCP](integrations/standalone-mcp.md) for the launch contract and [Configuration](configuration.md) for request-policy defaults.

### Optional: your CAL API key

No key is needed to install or run CAL-MCP, and every tool except `cal_token_analysis_api`, `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api`, `cal_greek_text_api` and `cal_compare_api` works without one. Those six use CAL's JSON API with a personal key that you request from the CAL project; called without a key, they make no CAL request and return a request email you can send. Set the key as the `CAL_API_KEY` environment variable of the `cal-mcp` server in your MCP client's settings and restart the server. Do not paste the key into a chat, a URL or a shared file. See [Configuration](configuration.md#cal-api-key-optional) for an example, how to request a key and how the key is protected.

## Proxy and CA troubleshooting for MCP clients

An MCP client starts `cal-mcp` as a **child process**. The server's HTTP client
uses the process environment for proxy and CA trust settings; a proxy configured
in your terminal or desktop session may **not** be passed through by your MCP
launcher. In particular, pass the required `HTTPS_PROXY`, `HTTP_PROXY`,
`NO_PROXY`, `SSL_CERT_FILE`, and `SSL_CERT_DIR` variables to the child
process where applicable. These are environment variables, not CAL-MCP
command-line flags.

If your network requires a proxy but the child process lacks that configuration,
every CAL-backed tool may fail. One observed egress-gateway symptom was
`upstream_http` / `CAL returned HTTP 403` with a gateway message
`Host not in allowlist`. **Not every 403 is a proxy error**; inspect the
launcher environment and network policy before deciding whether it came from
CAL or an intermediate gateway. An unconfigured CA bundle can instead produce
a TLS verification failure.

For a Python MCP SDK launcher, set `StdioServerParameters(env=...)` explicitly.
See the runnable [standalone MCP proxy example](integrations/standalone-mcp.md#proxy-and-certificate-environments)
for `env=os.environ.copy()` and the security considerations when forwarding
the parent environment. Avoid placing proxy credentials in logs or issue reports.

## Install from a repository checkout

To use source that is not on PyPI yet, clone the repository and install it:

```bash
git clone https://github.com/alexsosn/CAL-MCP.git
cd CAL-MCP
python -m pip install .
```

For development, install it editable with the development tools instead:

```bash
python -m pip install -e ".[dev]"
```

The `dev` extra installs Ruff, mypy, pytest and the release build tools. [Testing](../wiki/testing.md#running-the-checks) lists the checks to run.

## Data boundary

Installing CAL-MCP installs software only. It does not install CAL lexical data, texts, citations, dictionaries, or bibliography. CAL-backed results are retrieved live for explicit tool calls and remain subject to CAL and underlying source rights/terms.

See [Limitations](limitations.md) and [Provenance and citation](concepts/provenance-and-citation.md).
