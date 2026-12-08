# Installation

**Version guide:** Published [`cal-mcp==0.1.0`](https://pypi.org/project/cal-mcp/0.1.0/) has 36 tools; [v0.2.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.0) has 37 and passed all 47 live scenarios in [release run 47001268962](https://github.com/alexsosn/CAL-MCP/actions/runs/47001268962). [v0.2.1](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1) retains those tools, adds the fixed six-request `getlex.php` ceiling, and passed the strict 47-scenario gate with a positive token analysis in [release run 47080434606](https://github.com/alexsosn/CAL-MCP/actions/runs/47080434606) before [PyPI](https://pypi.org/project/cal-mcp/0.2.1/) publication. [v0.2.2](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2) keeps the 37 tools and follows CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html): one request at a time, word-analysis, KWIC and concordance pages more than 10 seconds apart, and a pause after HTTP 403 or 429. It was published to [PyPI](https://pypi.org/project/cal-mcp/0.2.2/) after the same strict 47-scenario gate, with a positive token analysis, passed on the built wheel. Earlier releases do not fully follow that policy. [v0.3.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.3.0) adds `cal_token_analysis_api` (38 tools), CAL's structured word analysis through its JSON API with your own CAL API key. The release pipeline publishes it to [PyPI](https://pypi.org/project/cal-mcp/0.3.0/) only after the same 47 live scenarios, with a positive token analysis, and a keyless check of the new tool pass on the built wheel.

The v0.1 release coordinate is `cal-mcp==0.1.0`. The repository release workflow publishes that exact version from the `v0.1.0` tag after deterministic tests, built-artifact validation, and the bounded CAL live smoke pass.

The [v0.1.0 release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.1.0) is published. Its [tagged workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/38178217487) passed fresh wheel/sdist installation, fixed bounded CAL smoke and the PyPI publication step. The immutable release is distinct from later unreleased changes to `main`. The v0.2.0 code adds `cal_bibliography_recent`; the published `cal-mcp==0.1.0` still exposes exactly 36 tools.

## Requirements

- Python 3.11 or newer;
- network access to `https://cal.huc.edu/` when a CAL-backed tool is actually called.

Importing or introspecting the server does not contact CAL. Normal automated tests are offline.

Normal CI covers Python 3.11 and 3.14.
A clean installed wheel on Python 3.14.10 also passed a real, bounded CAL
bibliography lookup over MCP stdio. Python 3.15.2 passed a separate offline
wheel/sdist installation and tool-discovery probe; the full test suite and
live CAL operations were not tested on 3.15. See the
[compatibility evidence](research/issue-356-python-314.md#final-acceptance-evidence-2026-11-25).
These historical compatibility results concern their tested artifacts, not every later package.

## Install the released package

Install the exact current release:

```bash
python -m pip install "cal-mcp==0.3.0"
```

`cal-mcp==0.2.2` follows CAL's published access policy but lacks `cal_token_analysis_api`. Earlier releases do not fully follow that policy. If you must stay on `cal-mcp==0.2.1`, make one call at a time, leave at least 10 seconds between the end of one word-analysis, KWIC or concordance call and the start of the next, and stop after any HTTP 403 or 429.

Avoid an unpinned install when reproducible integration metadata is required. The older v0.1.0 and v0.2.0 coordinates do not follow that policy either, and they lack the fixed `getlex.php` ceiling that v0.2.1 added.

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

The v0.1 release pipeline builds one wheel and one source distribution. Before publication it validates the source archive's embedded package identity/required root metadata, then installs the exact wheel and exact source distribution independently in fresh virtual environments. Each installed artifact launches its `cal-mcp` executable over stdio and must expose the same release version and frozen 36-tool MCP surface. The release job then downloads the **exact wheel** produced by the preceding build job, installs it into a fresh environment without a source checkout, and executes the 12-case MCP stdio smoke through that installed executable. Its server enforces a hard **25-transport-attempt** cap, reports the measured number of attempts, and validates CAL provenance, output schemas, and structured error results. PyPI publication depends on that live job succeeding. The manual-only drift workflow uses the same suite against a wheel built from its checked-out revision. The installed-wheel release smoke and independent review for issue #157 have passed.

The v0.1.0 package was actually published through the linked tagged workflow. A later source merge alone never changes the already published release artifacts. The [v0.1.0 publication record](research/issue-15-publication.md) binds the immutable release to its validated distributions.

The **v0.2.0 release pipeline** upgrades the tag-triggered exact-wheel publication gate to **all 37 tools across 47 scenarios**: 21 dependent, 13 independent and 13 representative cases run sequentially on the same installed wheel. Each runner enforces its separate 25-CAL-attempt ceiling, no retries, and at least 60 seconds between CAL operations; the release job waits another minute between suites. The nonpublishing development-wheel full smoke passed with **49 measured CAL HTTP attempts** (22+13+14), distinct from the **46 CAL-backed tool invocations**. The historical v0.1.0 release behavior above remains unchanged. The actual v0.2.0 tagged pipeline passed all 47 scenarios, with token analysis explicitly successful (49 CAL starts), and the publishing jobs succeeded. The v0.2.1 tagged pipeline ([run 47080434606](https://github.com/alexsosn/CAL-MCP/actions/runs/47080434606)) passed the same strict gate on its exact wheel, 47/47 scenarios with 49 CAL starts (22+13+14) and a positive token analysis, before PyPI publication. Source metadata by itself does not establish publication.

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

CAL-MCP's [Agora registration PR #268](https://github.com/alexsosn/Agora/pull/268) **merged** into Agora main on 4 November 2026, completing upstream [issue #16](https://github.com/alexsosn/CAL-MCP/issues/16) and downstream [Agora#222](https://github.com/alexsosn/Agora/issues/222). Its registry entry is in **candidate v1.1**, **not yet published** as an Agora marketplace release. The generated **Codex** stdio launch path is **verified** by a bounded real CAL lookup and 36-tool discovery; the generated **Claude** manifest has deterministic checks only and remains **community** without a recorded live CAL lookup. CAL-MCP itself remains an independently installable local **stdio** server with the `cal-mcp` executable; it does not import or require Agora. Agora's existing published-package coordinate remains `cal-mcp==0.1.0` until downstream verification of an upgrade; that package lacks the new endpoint cap. See the [Agora integration handoff](integrations/agora.md) for the exact constraints, client evidence and limitations.

## Data boundary

Installing CAL-MCP installs software only. It does not install CAL lexical data, texts, citations, dictionaries, or bibliography. CAL-backed results are retrieved live for explicit tool calls and remain subject to CAL and underlying source rights/terms.

See [Limitations](limitations.md) and [Provenance and citation](concepts/provenance-and-citation.md).
