# Installation

The current release is [v0.4.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.4.0), with 39 tools, published on [PyPI](https://pypi.org/project/cal-mcp/0.4.0/). The [changelog](../CHANGELOG.md) lists what each version added.

## Requirements

- Python 3.11 or newer;
- network access to `https://cal.huc.edu/` when a CAL-backed tool is actually called.

Importing or introspecting the server does not contact CAL. Normal automated tests are offline.

Normal CI covers Python 3.11 and 3.14.

## Install the released package

Install the exact current release:

```bash
python -m pip install "cal-mcp==0.4.0"
```

Avoid an unpinned install when reproducible integration metadata is required.

Do not use a release before 0.2.2: earlier releases do not fully follow CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html). If you must stay on one, make one call at a time, leave at least 10 seconds between the end of one word-analysis, KWIC or concordance call and the start of the next, and stop after any HTTP 403 or 429.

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

The `dev` extra installs Ruff, mypy, pytest, and the release build tooling used by repository validation. Runtime dependencies are declared separately in `pyproject.toml`.

## Start the stdio server

The installed command is:

```bash
cal-mcp
```

The equivalent module entry point is:

```bash
python -m cal_mcp
```

Both start the same local MCP server over stdio. Run without arguments, the command waits silently for an MCP client on stdin; it is normally launched by your MCP client rather than typed into a terminal. CAL-MCP does not require Agora to run.

To check an installation without starting the server:

```bash
cal-mcp --version   # prints "cal-mcp <version>" and exits
cal-mcp --help      # prints usage and exits
```

Any other argument, including one combined with `--help` or `--version` and abbreviations such as `--vers`, prints the usage to stderr and exits with status 2 without starting the server.

See [Standalone MCP](integrations/standalone-mcp.md) for the client/process boundary and [Configuration](configuration.md) for request-policy defaults.

### Optional: your CAL API key

No key is needed to install or run CAL-MCP, and every tool except `cal_token_analysis_api` works without one. That tool uses CAL's JSON API with a personal key that you request from the CAL project; called without a key, it makes no CAL request and returns a request email you can send. Set the key as the `CAL_API_KEY` environment variable of the `cal-mcp` server in your MCP client's settings and restart the server. Do not paste the key into a chat, a URL or a shared file. See [Configuration](configuration.md#cal-api-key-optional) for an example, how to request a key and how the key is protected.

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

## Release validation

A release is published to PyPI only from its tag, after the release pipeline passes. It builds one wheel and one source distribution, installs each in a fresh environment and checks that the installed `cal-mcp` reports the release version and the 39-tool MCP surface. The exact wheel is then installed again without a source checkout and must pass two offline checks (`cal_token_analysis_api` without a key, and one `cal_convert_script` conversion, neither contacting CAL) and 47 bounded live scenarios that cover every other tool against CAL. The [release checklist](../wiki/release-checklist.md) records each release's evidence.

## Development checks

Run the deterministic repository gates with:

```bash
ruff check .
ruff format --check .
mypy
pytest
```

The normal suite uses reduced fixtures and mocked transports; it must not rely on CAL availability.

## Agora status

CAL-MCP's [Agora registration](https://github.com/alexsosn/Agora/pull/268) is **merged** into Agora main, in its **candidate v1.1** marketplace release, which is **not yet published**. Agora's registry still pins `cal-mcp==0.1.0` until an upgrade is verified downstream. CAL-MCP does not need Agora: it runs on its own as a local stdio server. See the [Agora integration handoff](integrations/agora.md).

## Data boundary

Installing CAL-MCP installs software only. It does not install CAL lexical data, texts, citations, dictionaries, or bibliography. CAL-backed results are retrieved live for explicit tool calls and remain subject to CAL and underlying source rights/terms.

See [Limitations](limitations.md) and [Provenance and citation](concepts/provenance-and-citation.md).
