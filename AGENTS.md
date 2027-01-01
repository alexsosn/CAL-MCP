# AGENTS.md

> **Autonomous-development policy:** Before selecting or inventing work, read [PRODUCT_GOALS.md](PRODUCT_GOALS.md) and [docs/agentic-development-policy.md](docs/agentic-development-policy.md). State the targeted researcher or downstream-consumer journey, observed blocker, minimal reuse-first solution and real-data/public-interface acceptance criterion. Follow proportional research → plan → TDD → test → logically independent adversarial review. Preserve all more specific source, editorial, security and release requirements below.

> **Product-goal gate:** Before selecting a task or expanding the backlog, read [PRODUCT_GOALS.md](PRODUCT_GOALS.md). Prioritize its researcher journeys and minimum usable release; require concrete evidence for infrastructure work. Keep all mandatory source, security, licensing, TDD and independent-review checks below.

This repository is designed for an automated, issue-driven development loop. This file is the mandatory entry point for coding agents.

## Read first

Before changing code, read in order:

1. `README.md`
2. `research.md`
3. `plan.md`
4. `wiki/README.md`
5. `wiki/architecture.md`
6. `wiki/testing.md`
7. `wiki/documentation.md`
8. `wiki/decisions.md`
9. `wiki/agentic-dev-loop.md`
10. the GitHub issue being implemented and any linked PR/discussion

If the issue depends on a CAL page or behavior, re-check the relevant live upstream page before changing an assumption. Record materially changed evidence in `research.md`.

## Non-negotiable rules

- Work from a GitHub issue with explicit acceptance criteria.
- Before starting, search for an open PR or active issue implementing the same scope. Do not create concurrent duplicate implementations.
- Use TDD for behavior changes: first establish a failing deterministic test or fixture, then implement the smallest correct change, then refactor.
- CAL is the authority for CAL data. Do not silently correct, enrich, infer, rank, or reinterpret upstream linguistic results.
- Do not crawl, mirror, bulk-download, or prefetch the CAL corpus. A request to CAL must be directly attributable to the current user/MCP operation, except for narrowly bounded cache revalidation or explicit opt-in live smoke tests.
- Do not vendor CAL lexicon entries, text corpora, dictionary content, or large captured pages. Test fixtures must be minimal and contain only the fragment needed to exercise parser behavior.
- Preserve provenance: public tool results must include the CAL source URL and retrieval timestamp; preserve CAL coordinates/identifiers when available.
- Input normalization must be deterministic. Never use an LLM to invent CAL query syntax or to choose a linguistic analysis while presenting the result as CAL.
- Treat CAL HTML and query endpoints as undocumented upstream interfaces unless CAL publishes a machine contract. Parsers must fail explicitly on material schema changes instead of silently dropping fields.
- Keep the public MCP contract independent of CAL HTML structure and independent of Agora.
- Agora integration is optional downstream discovery/install/launch metadata. CAL-specific behavior, documentation, skills, parsers, and tests belong here, not in Agora.
- Keep unrelated cleanup out of implementation PRs.

## Blocked issue references in PRs and merges

GitHub closing-keyword references require deliberate review. Write `Fixes #N` (or `Closes #N` / `Resolves #N`) **only when issue N is fully completed**, its acceptance criteria were checked, and closing it is intended. Do not use closing keywords adjacent to a blocked or only partially addressed issue reference, **even in negated statements** such as “this does not close #N”. Wording can be interpreted as a closure directive regardless of intended negation.

For a blocked prerequisite use the neutral form `Issue #N remains open`, followed by the specific unmet gate. Ordinary issue links without closing directives remain welcome. Review the PR description, final review text, and squash/merge-commit message before merging. Explicitly verify blocked issue states after merge; if an issue was closed contrary to its unmet acceptance criteria, reopen it immediately and record evidence. A partial protective stage must not close a release blocker.

## Request-policy rules

Until superseded by an explicit, documented CAL policy decision:

- default to low concurrency;
- use finite connect/read/total timeouts;
- identify the client honestly with a project User-Agent when practical;
- retry only transient failures, with bounded backoff;
- do not retry semantic/application errors;
- cache only to reduce duplicate live requests, with conservative TTLs and bounded storage;
- provide a way to disable caching for reproducibility/debugging;
- never use cache behavior to build a local corpus mirror.

Any change that materially increases request volume, concurrency, prefetching, or cache persistence requires an explicit architecture decision update.

### CAL maintainer agreement (2026-12-03)

- CAL-MCP is authorized to access CAL within agreed limits. Use the honest project User-Agent, at least three seconds between ordinary HTML requests, at most eight actual HTML starts per rolling 60 seconds per running client, and at most six actual `getlex.php` starts in that window (including retries). The keyed JSON API has a separate ceiling of 30 actual starts per rolling 60 seconds per client, including retries (R-125, D-041). Never distribute requests to circumvent upstream limits; honor stricter upstream feedback and stop on refusal or backpressure.
- Keep the CAL maintainer informed of planned functionality additions before introducing them. Do not publish private correspondence or imply endorsement or redistribution rights.
- Explicitly instruct AI clients to credit the Comprehensive Aramaic Lexicon, link actual CAL sources, include retrieval dates, and distinguish CAL evidence from generated interpretations. Keep provenance fields in tool results; do not claim the host is guaranteed to follow instructions.
- Preserve no-crawling, no-prefetch and no-mirroring boundaries. Require a positive live token-analysis result for new release candidates; the previous D-027 exception is superseded.

## Definition of done

An implementation PR is complete only when:

- all issue acceptance criteria are met;
- changed behavior has deterministic tests;
- malformed/upstream-change/error cases have tests where relevant;
- normal CI does not require CAL network access;
- public MCP schemas and examples are updated when the interface changes;
- `research.md` is updated when new upstream evidence changes an assumption;
- `wiki/decisions.md` is updated for durable architecture changes;
- user-facing docs are updated in the same PR as the capability they describe;
- provenance, request-load, and data-rights implications are stated in the PR;
- the repository state is sufficient for a different agent to resume the work without chat history;
- for code changes, a subagent has reviewed the final code and its findings are settled (see "Automatic subagent review").

## Preferred issue decomposition

Keep issues independently reviewable. Separate:

- transport/server scaffolding from CAL domain behavior;
- HTTP request policy from HTML parsing;
- input normalization from lexical lookup;
- each CAL research surface (lexicon, concordance, texts, citations, bibliography, Targum, Syriac) from the others where practical;
- standalone packaging from Agora registration;
- documentation infrastructure from individual tool reference pages.

Do not implement multiple unrelated CAL forms in one PR merely because they share HTML parsing utilities.

## Repository map

- `src/cal_mcp/` — server, client, normalization, models, parsers, and application services once implementation begins.
- `tests/` — unit, parser-contract, MCP-contract, and opt-in live-smoke tests.
- `tests/fixtures/` — minimal upstream HTML/response fragments with provenance metadata.
- `docs/` — versioned user-facing documentation introduced with implemented capabilities.
- `research.md` — dated upstream evidence and prior-art notes.
- `plan.md` — staged delivery plan and issue dependency graph.
- `wiki/architecture.md` — intended component/data-flow architecture.
- `wiki/documentation.md` — documentation architecture and maintenance rules.
- `wiki/decisions.md` — durable architecture decisions.
- `wiki/backlog.md` — staged issue map and release gates.
- `wiki/testing.md` — TDD and validation requirements.
- `wiki/agentic-dev-loop.md` — exact automated development/review loop.

## Automatic subagent review

The repository owner asks for this on every code change, so start the review yourself. This section is the owner's explicit, standing request to use a subagent for it: do not wait to be asked and do not ask for permission.

- **When:** once the change is complete and its tests pass, before you report it as done. Open the PR before or after the review, but do not call it ready to merge until the review is settled. This covers any change to `src/`, `tests/`, scripts, packaging or CI. Changes only to prose do not need it.
- **Who:** one fresh subagent that does not inherit your conversation. Give it the issue, the branch or diff, this file and the review posture below, not your own conclusions about the change. Use more than one only if the owner asks.
- **Limits:** the reviewer does not edit, commit, push or post, and makes no CAL requests unless the change cannot be judged without one; then the request-policy rules apply.
- **Findings:** check each one yourself. Fix the real ones with a failing test first, rerun the checks, and send material fixes back to the same reviewer. If you reject a finding, say why.
- **Report:** put the outcome in the PR description and tell the owner what was found, what was fixed and what remains open.

If the client has no subagents, or the review fails to run, say so plainly. Rereading your own diff is not this review.

## Review posture

Review independently and skeptically. A passing happy-path fixture is insufficient evidence for a parser. Check ambiguous/missing elements, Unicode/script handling, upstream error pages, pagination where relevant, provenance, and whether the tool contract accidentally promises semantics CAL does not provide.
