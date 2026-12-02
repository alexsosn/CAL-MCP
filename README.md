# CAL-MCP

An independent, read-only Model Context Protocol (MCP) adapter for the [Comprehensive Aramaic Lexicon (CAL)](https://cal.huc.edu/).

> **Version guide:** [v0.1.0](https://pypi.org/project/cal-mcp/0.1.0/) contains 36 public tools. **v0.2.0** contains 37, adding `cal_bibliography_recent()`. The **release candidate** is published only after the tag-triggered release pipeline checks all 37 tools against live CAL on the exact built wheel. Verify current distribution availability on [PyPI](https://pypi.org/project/cal-mcp/) and [GitHub Releases](https://github.com/alexsosn/CAL-MCP/releases), then pin a version that is actually published. A merged source commit does not itself publish a package.

**User documentation:** start at [`docs/index.md`](docs/index.md) for the dated capability matrix, getting started, tool reference, workflows, provenance/error semantics, and limitations.

CAL-MCP makes CAL's existing scholarly interfaces easier to use from agents and MCP clients without copying, mirroring, or redistributing the CAL database. Queries remain live, user-initiated requests to CAL; CAL remains the authority for lexical data, texts, citations, bibliography, dictionary collation, Targum data, Syriac data, and scholarly interpretation.

This project is not affiliated with or endorsed by the Comprehensive Aramaic Lexicon Project or Hebrew Union College.

## Goals

- Provide a small, stable, typed MCP interface over CAL's public research functions.
- Preserve CAL semantics rather than reinterpret or repair CAL data.
- Accept practical Aramaic inputs using deterministic CAL-supported representation handling.
- Return CAL source URLs, retrieval timestamps, identifiers/coordinates when available, and enough provenance for reproducible scholarly use.
- Work as a standalone stdio MCP server with no dependency on Agora.
- Keep automated access conservative: bounded concurrency/retries/responses, no corpus crawl, no background extraction, no bundled CAL data.

## Non-goals

- Reconstructing, mirroring, or bulk harvesting the CAL database.
- Correcting CAL lexical analyses, morphology, citations, or textual data.
- Adding AI-generated linguistic analyses and presenting them as CAL results.
- Hiding multi-stage research behind automatic result/link traversal.
- Making Agora responsible for CAL-specific behavior or depending on Agora at runtime.

## v0.1 public surface

The executable tool schemas are the technical source of truth. The immutable v0.1 contract contains a 36-tool surface: the issue-#12 audit's 26 CAL-backed tools, the release-blocking deterministic conversion tool added by issue #52, the specialized CAL indexed gloss-field search added by issue #107, the explicit CAL text-information metadata follow-up added by issue #106, the explicit Syriac GROUP follow-up added by issue #105, the typed KWIC full-context follow-up added by issue #113, the explicit text-line comments/translations follow-up added by issue #108, the explicit linked-lexicon-citation context follow-up added by issue #127, the bounded lexicon prefix browser added by issue #112, the explicit MT/Targum reflex-example follow-up added by issue #247, and the source-group Targum concordance example follow-up added by issue #246.

| Area | Public tools |
| --- | --- |
| Input conversion | `cal_convert_to_code` |
| Lexicon | `cal_lexicon_lookup`, `cal_lexicon_browse`, `cal_lexicon_citation_context` |
| English search | `cal_gloss_search`, `cal_gloss_field`, `cal_citation_text_search` |
| Texts | `cal_text_catalogue`, `cal_text_search`, `cal_text_page`, `cal_text_information`, `cal_text_line_comments` |
| Token analysis | `cal_token_analysis` |
| Concordance/KWIC | `cal_text_concordance`, `cal_kwic_texts`, `cal_kwic_dialects`, `cal_kwic_dialect`, `cal_kwic_full_context` |
| Bibliography | `cal_bibliography_authors`, `cal_bibliography_author`, `cal_bibliography_keyword`, `cal_bibliography_lemma` (plus v0.2.0-only `cal_bibliography_recent`) |
| Dictionary collation | `cal_dictionary_collation` |
| External citations | `cal_external_citation_dialects`, `cal_external_citation_sources`, `cal_external_citations` |
| Targum Studies | `cal_targum_parallel`, `cal_targum_concordance`, `cal_targum_concordance_examples`, `cal_targum_hebrew_lemmas`, `cal_targum_hebrew_reflexes`, `cal_targum_reflex_examples` |
| Syriac Studies | `cal_syriac_texts`, `cal_syriac_group`, `cal_syriac_missing_words`, `cal_syriac_peshitta_parallel` |

Both Targum example follow-up tools above are part of the **published v0.1.0** set. The additional `cal_bibliography_recent()` operation belongs to the **v0.2.0** tool set, not the immutable v0.1.0 distribution; check published version availability on PyPI before using it.

See the [dated capability matrix](docs/index.md#public-capability-matrix) for which current CAL functions are implemented directly, intentionally composed from these tools, or explicitly deferred.

## System boundary

```mermaid
flowchart LR
    U[Researcher / agent] --> C[MCP client]
    C --> M[CAL-MCP local stdio process]
    M -->|bounded live requests| CAL[cal.huc.edu]
    CAL -->|upstream responses| M
    M -->|typed CAL results + adapter provenance| C

    A[Agora registry candidate v1.1] -. optional client install / launch .-> M
    M -. no corpus mirror .-> X[(No local CAL database)]
```

CAL-MCP is independently runnable. Agora registration **merged** into the downstream registry in November 2026. Its **candidate v1.1** marketplace release is **not yet published**. Agora is optional and is not a CAL-MCP runtime dependency. The generated Codex stdio launch has bounded real-CAL verification; the generated Claude manifest has deterministic checks only and remains community-status. See the [Agora integration handoff](docs/integrations/agora.md).

## Request and data policy

The shared CAL client enforces finite timeouts, low bounded concurrency, transient-only bounded retries, redirect/origin boundaries, streaming response-size limits, duplicate in-flight request suppression, and a bounded process-local cache. Starting/importing the server does not contact CAL; live traffic begins only when a CAL-backed tool is explicitly called. The deterministic conversion tool performs no CAL network request.

Normal CI is offline and uses reduced semantic fixtures. CAL-MCP does not expose cache warming, background refresh, persistent storage, automatic corpus traversal, or a generic invented pagination layer. `cal_lexicon_browse` returns at most one CAL browse page per call and exposes a validated `next_continuation` for a later explicit call rather than traversing automatically. Lexicon citation context, KWIC full context, and text-line comments/translations are likewise available only as separate explicit calls over typed selectors/coordinates returned by prior operations; parent lexicon/text/KWIC calls do not prefetch them.

See [`docs/configuration.md`](docs/configuration.md), [`docs/concepts/errors-and-upstream-drift.md`](docs/concepts/errors-and-upstream-drift.md), and [`docs/limitations.md`](docs/limitations.md).

## Standalone installation

Requirements: Python 3.11+. Normal CI runs the full offline test suite on Python 3.11 and 3.14.

From a repository checkout:

```bash
python -m pip install -e ".[dev]"
```

Run the stdio server:

```bash
cal-mcp
```

Equivalent module entry point:

```bash
python -m cal_mcp
```

Install the published release with `python -m pip install "cal-mcp==0.1.0"`, then launch `cal-mcp` over stdio. See [`docs/installation.md`](docs/installation.md) and [`docs/integrations/standalone-mcp.md`](docs/integrations/standalone-mcp.md). The [publication record](docs/research/issue-15-publication.md) binds the immutable release to its validated distributions; later changes on `main` do not alter those files.

## Development checks

```bash
ruff check .
ruff format --check .
mypy
pytest
```

Development is issue-driven and test-driven. New behavior requires current-source research where relevant, a committed plan, deterministic RED before implementation, full offline GREEN, user/architecture documentation, and a logically independent adversarial review of the exact final PR head before guarded merge.

See [`AGENTS.md`](AGENTS.md), [`PRODUCT_GOALS.md`](PRODUCT_GOALS.md), and [`wiki/agentic-dev-loop.md`](wiki/agentic-dev-loop.md).

## Maintainer documentation

- [`PRODUCT_GOALS.md`](PRODUCT_GOALS.md) — researcher journeys, minimum usable release, and scope/priority rules.
- [`docs/agentic-development-policy.md`](docs/agentic-development-policy.md) — how autonomous agents select and scope work against those goals.
- [`research.md`](research.md) — dated cross-project upstream evidence.
- [`plan.md`](plan.md) — staged implementation/release plan.
- [`wiki/README.md`](wiki/README.md) — maintainer documentation index.
- [`wiki/architecture.md`](wiki/architecture.md) — actual system/component/request architecture.
- [`wiki/testing.md`](wiki/testing.md) — TDD, fixtures, CI, and live-smoke policy.
- [`wiki/release-checklist.md`](wiki/release-checklist.md) — v0.2.0 documentation, tagged-wheel live-smoke and publication gates.
- [`wiki/documentation.md`](wiki/documentation.md) — user/maintainer documentation ownership and executable docs contract.
- [`wiki/decisions.md`](wiki/decisions.md) — durable architecture decisions.
- [`wiki/backlog.md`](wiki/backlog.md) — issue/release map.

Focused issue research/plans live under `docs/research/` and `docs/plans/` when a ticket requires a frozen evidence/execution artifact.

## Upstream and access policy

CAL describes itself as a live work in progress and asks scholarly users to cite retrieval dates. CAL exposes public research forms and server-side query handlers, but the project has not found a published CAL machine API contract or CAL-specific automated-access policy.

CAL-MCP therefore follows a deliberately narrow engineering policy: only bounded requests attributable to the current user/MCP operation; no crawl, mirror, prefetch, corpus extraction, or data redistribution. If CAL publishes explicit machine guidance, the research/architecture decisions must be updated before request behavior changes materially.

## License

CAL-MCP software and repository documentation are licensed under the MIT License. This license does **not** grant rights to CAL data, CAL website content, underlying text editions, or third-party dictionaries. Those remain governed by their respective owners and upstream terms.
