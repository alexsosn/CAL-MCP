# Architecture decisions

This file records durable project decisions. New evidence belongs first in `research.md`; a decision belongs here when it constrains future implementation.

## D-001 — CAL-MCP is a thin live adapter

**Status:** accepted — 2026-09-03

CAL-MCP will issue bounded live requests to CAL for explicit user/MCP operations. It will not reconstruct, mirror, pre-index, or bulk-download the CAL database.

Consequences:

- package contains software, not CAL data;
- no background corpus crawl or cache warming;
- result limits/pagination must remain bounded;
- caching exists only to suppress duplicate requests and is size/TTL bounded;
- offline functionality is not a goal for CAL-backed queries.

## D-002 — CAL is the scholarly authority

**Status:** accepted — 2026-09-03

CAL-MCP preserves CAL's analyses, labels, senses, citations, and text data. It does not silently fix or enrich CAL results.

Consequences:

- no LLM-generated morphology/lexicography is presented as CAL;
- potential CAL scholarly errors are reported upstream or documented as upstream limitations;
- adapter tests check fidelity, not linguistic truth.

## D-003 — Standalone operation is primary; Agora is optional downstream integration

**Status:** accepted — 2026-09-03

A released CAL-MCP package must install and run without Agora. Agora may discover, install, launch, and describe a released version but does not own CAL-specific behavior.

Consequences:

- CAL-specific parsers, tools, docs, examples, and skills remain in CAL-MCP;
- a stable package/entry point is published before Agora registration;
- Agora integration pins a release and performs smoke-level verification only;
- CAL-MCP source must not import Agora runtime code.

## D-004 — Public MCP schemas are separated from upstream HTML/forms

**Status:** accepted — 2026-09-03

CAL's current PHP handlers and HTML layout are undocumented implementation details. Public MCP models expose scholarly concepts instead of DOM/form structure.

Consequences:

- endpoint-specific parsers live behind services;
- markup-only changes should normally be absorbed without MCP schema changes;
- material semantic fields cannot be silently discarded;
- parser drift produces explicit errors when fidelity is uncertain.

## D-005 — Input normalization is deterministic

**Status:** accepted — 2026-09-03

Normalization/query encoding uses explicit deterministic rules and CAL-supported representations. It does not use an LLM to infer spellings, roots, or analyses.

Consequences:

- preserve original input;
- expose normalized query/strategy when useful for reproducibility;
- ambiguous/lossy conversions are explicit;
- prefer sending a script/representation directly when CAL supports it faithfully.

## D-006 — Provenance is part of the public result contract

**Status:** accepted — 2026-09-03

Successful CAL-backed results expose at least a CAL source URL and retrieval timestamp. CAL identifiers/coordinates and original/normalized query metadata are preserved when available/applicable.

Rationale: CAL is a live work in progress and explicitly asks scholarly users to cite retrieval dates.

## D-007 — Normal CI is offline; live tests only detect drift

**Status:** accepted — 2026-09-03

Deterministic tests use minimal fixtures and mocked HTTP. Live CAL tests are opt-in/scheduled/release smoke checks with strict request caps.

Consequences:

- CI is not coupled to CAL uptime;
- tests cannot accidentally create sustained automated load;
- live tests prove integration compatibility, not scholarly correctness.

## D-008 — Conservative request behavior until CAL publishes explicit machine guidance

**Status:** accepted — 2026-09-03; amended 2026-09-03. CAL published machine guidance on 2026-12-02; D-029 applies it.

No CAL-specific automated-access/API policy was found in the initial research snapshot. CAL-MCP therefore defaults to low concurrency, bounded retries, finite timeouts, bounded caching, and no prefetching.

For v0.1, caching is deliberately **process-local and in-memory only**. Its purpose is duplicate-request suppression during one CAL-MCP process/session, not offline access or accumulation of a CAL dataset.

Consequences:

- use a bounded LRU cache with finite TTL and size limits;
- cache keys represent the complete normalized upstream request identity;
- cache only successful, parseable CAL results/responses; optional short negative caching is allowed only for clean semantic not-found results with dedicated tests;
- never cache network failures, maintenance/error pages, parser failures, or other uncertain upstream states;
- preserve the original CAL retrieval timestamp across cache hits, with separate adapter cache-hit/age metadata if useful;
- expose a complete cache-disable mode for reproducibility/debugging;
- no disk/database persistence, cache warming, background refresh, or prefetch in v0.1.

This decision is operational caution, not a legal interpretation of CAL's terms.

Any persistent cache, background refresh, or material increase in automated request volume requires a new/updated decision citing current CAL guidance or concrete operational evidence.

## D-009 — stdio is the required v0.1 transport

**Status:** accepted — 2026-09-03

The first release will be a local MCP process with stdio support. A hosted/network transport is not required for v0.1.

Consequences:

- CAL-MCP avoids hosting/auth/abuse/rate-sharing complexity;
- clients and Agora can launch the same local package;
- application/core layers remain transport-agnostic so another MCP transport can be added later without rewriting CAL services.

## D-010 — Documentation is split by audience and ships with behavior

**Status:** accepted — 2026-09-03

- root docs provide project state and entry points;
- `wiki/` stores maintainer/agent architecture, testing, decisions, and process;
- `docs/` stores versioned user-facing documentation and is added incrementally with implemented capabilities;
- executable tool schemas remain the technical source of truth.

Consequences:

- feature PRs update user docs in the same change;
- no empty aspirational tool pages;
- diagrams use Mermaid in Markdown and change with architecture;
- examples should be test-backed.

## D-011 — Do not prematurely choose a static documentation generator

**Status:** accepted — 2026-09-03

The bootstrap uses repository Markdown and GitHub Mermaid rendering. A static documentation generator will be selected only when enough `docs/` content exists to justify it, using criteria in `documentation.md`.

Rationale: this avoids creating framework maintenance work before there is a stable public API to document.

## D-012 — Related CAL/Aramaic projects are prior art, not compatibility targets

**Status:** accepted — 2026-09-03

Projects such as PSHAT and Peshitta MCP may inform edge cases and agent-facing ergonomics, but CAL-MCP will not inherit their data models/interfaces by default.

Any copied/reused code requires an issue that verifies license compatibility and demonstrates that reuse is preferable to a small native implementation.


## D-013 — Anticipated CAL-MCP failures use structured MCP errors

**Status:** accepted — 2026-09-11

Known caller-validation, CAL network/HTTP, response-size/content-policy, and parser-drift failures cross the public MCP boundary as `isError=true` results with a stable machine-readable `error` object. Unexpected programming failures and unknown SDK/protocol errors remain on the MCP SDK's generic sanitized error path.

Consequences:

- public callers can distinguish correction/retry/drift actions without parsing human error strings;
- `upstream_reached` is false only for known local rejection, true only after a response is known, and null for ambiguous network receipt;
- retryability follows the existing bounded request policy rather than inventing a second retry taxonomy;
- URLs/status codes are exposed only from explicitly typed metadata, never scraped from arbitrary exception text;
- public diagnostics are one-line and bounded, and response bodies/HTML/tracebacks are never part of the error contract;
- successful empty/not-found states remain normal success results;
- adding a new public error class requires an explicit allowlist/classifier decision and contract coverage rather than a catch-all serializer.


## D-014 — Dialect KWIC reports CAL's per-form grouping instead of attributing hits to the requested key

**Status:** accepted — 2026-09-24 (issue #149; research R-028)

CAL's one-dialect KWIC now answers a lemma-key request per lemma form, and may include forms it groups with the requested key (for example `nqh N` hits for `n)qh N`). CAL-MCP keeps every hit CAL returns and labels it with CAL's own form key (`form_lemma_key`), exposes CAL's ordered per-form counts (`forms`), and reports `total` as their sum (CAL's grand total when rendered). An all-zero page reports the requested dialect in `empty_scope_ids`, derived from CAL's explicit per-form "No examples found" summaries.

Consequences:

- CAL-MCP neither decides which forms are related nor drops CAL's related-form hits; it never presents a related-form hit as a hit for the requested key;
- `total` for a requested key can count hits under other CAL forms, and callers filter by `form_lemma_key` if they need only the requested form;
- per-form counts, positions, dialect identity, canonical keys, requested-form presence, and any grand total are cross-checked, and disagreement fails closed as parser drift;
- the schema change is additive (`forms`, `form_lemma_key`, and the related `target_text` and concordance `label` fields); request counts and bounds are unchanged.

**Amendment (2026-09-25, issue #176, R-043):** CAL may omit the requested form's summary altogether and list only the forms it groups with it in that dialect. For example, `n)qh N` in dialect 71 lists `n)qt) N` and `nqh N`. Such a page is accepted, and the result says so with the additive `requested_form_listed: false`: `true` when CAL lists the requested form, `null` where CAL renders no per-form summaries. CAL-MCP does not invent a zero summary for the omitted form, and it never attributes the related-form hits to the requested key.

**Amendment (2026-12-02, issue #367, R-094):** Use the exact submitted key for dialect
requests and `requested_form_listed` comparisons. CAL's Peshitta James concordance
returns `)sTl N` as a row key, and the dialect selector preserves both `T` and `+`.
In dialect 6, `)sTl N` and `)s+l N` have the same CAL heading and different form
groups and totals (45 and 47). The heading can use CAL's `T` spelling of a
requested `+` key. Form summaries, hit attribution, and requested-form presence
follow the exact keys in the response.


## D-015 — Targum concordance label rows are reported, not applied as groupings

**Status:** accepted — 2026-09-24 (issue #152; research R-031)

CAL's current Targum concordance page renders a single label row (`Torah`, with an `&nbsp;` filler cell) and then every Targum as a plain row, including Former and Writing Prophets, Psalms and Chronicles. Carrying that label forward would attribute rows to a grouping CAL does not apply. As chosen by the maintainer, CAL-MCP sets `section` only from CAL's explicit earlier-layout section headers (`<th colspan>`). Current-layout label rows are reported in an additive `section_labels` list of `{label, row_index}`.

Consequences:

- no row is attributed to a label CAL does not apply as a grouping; callers can see where CAL placed each label;
- the schema change is additive (`section_labels`); row, count and total semantics and request counts are unchanged;
- a label row must carry CAL's literal `&nbsp;` filler, so a damaged result row cannot be misread as a label.

## D-016 — Subtext IDs use a dedicated researched grammar

**Status:** accepted — 2026-09-26 (issue #170; research R-039)

CAL's current Christian Palestinian Aramaic catalogue disproves the earlier implicit assumption
that every subtext selector is decimal: CPA uses values such as `01001a`. For v0.1,
`subtext_id` therefore has its own shared grammar: one or more decimal digits followed by at most
one lowercase ASCII letter.

**Amended 2026-12-26 (issue #458; research R-133):** the grammar also admits the capital-letter
form of two Qumran texts, `7A` and `6Q8`: one or two digits, then one capital other than Q, or Q
with one to three digits. Coordinates of that form are admitted only in files 44000–44999.

**Amended 2026-12-26 (issue #462; research R-134):** in file 13200 only, the lines of a decimal
subtext may carry a face letter (`13200202a11`). Every coordinate on such a page must begin with
the requested `file_id + subtext_id`, followed by at most one lowercase letter and digits. Other
files stay strict, because a letter there can name another subtext (`01001a`).

Consequences:

- preserve leading zeroes and any lowercase suffix exactly;
- use the same grammar for text catalogue/page/information and KWIC/full-context subtext fields;
- do not widen generic file IDs, category IDs, text IDs, or KWIC target coordinates;
- current text/token machine coordinates may be decimal or use CAL's observed digits + one
  lowercase ASCII letter + decimal-tail form; suffix-bearing text pages additionally require the
  exact requested `file_id + subtext_id` prefix;
- `cal_token_analysis` accepts that same machine-coordinate grammar at its input boundary, so a
  coordinate returned by `cal_text_page` is not rejected locally; current linked and linkless
  CPA token-analysis response shapes are handled under the evidence-backed token-analysis
  contracts in R-040/R-041;
- current CPA text-page routing is selected by evidence-backed subdivided/direct file sets: all
  current CPA routes retain `cset=C`, including decimal and suffix-bearing subtexts and four
  direct texts; known direct files reject a caller-supplied subtext and known subdivided files
  require one; current paginated direct `55430` navigation may additionally carry the exact
  private `sub=&clen=5` returned-link variant, while subdivided routes remain strict; suffix
  presence and the generic `55` prefix are not treated as route classifiers; contradictory routes
  fail closed rather than being normalized;
- values with leading letters, multiple-letter suffixes, other uppercase letters, punctuation,
  whitespace, or arbitrary strings remain invalid;
- future CAL evidence requiring a wider or corpus-specific subtext grammar requires a new research
  amendment rather than silently broadening this rule.

**Amendment (2026-12-03, issue #382, R-100).** Tokens on Jerusalem Talmud pages
retain CAL’s folio-side coordinate. The text parser verifies the shape and checks the
coordinate against the requested file and tractate. The token-analysis tool consumes
the returned handle verbatim.

## D-017 — Linkless token-analysis success stays opaque and separate from linked candidates

**Status:** accepted — 2026-09-27 (issue #193; research R-041)

Current CAL can return a successful token-analysis result marker followed by one or more rendered
analysis-summary lines without any result table or lemma-entry link. The adapter cannot validate a
canonical lemma identity, candidate boundary, or redirect target from that shape.

Consequences:

- existing `candidates` remain reserved for analyses with a validated linked `LemmaRef`;
- linkless success is exposed additively as ordered `unlinked_summaries`;
- `status=found` when either linked candidates or unlinked summaries exist;
- `=`, `-->`, POS-looking text, and gloss-looking text inside unlinked summaries remain opaque
  rendered CAL text;
- no linked lemma key, entry URL, morphology, or redirect relation is synthesized;
- explicit CAL no-data/no-lemma states stay `not_found` with both collections empty;
- a current linkless-looking region that contains links, tables, or mixed linked/unlinked
  structure fails closed rather than falling back to the older loose candidate parser.

## D-018 — Plain text rows do not synthesize token identity

**Status:** accepted — 2026-09-28 (issue #185; research R-042)

Current CAL contains text rows whose scholarly text is rendered directly rather than as lexical
token links. A subset of those rows still has a comment link carrying a line coordinate.

Consequences:

- `TextLine.coordinate` is nullable;
- linked rows keep their validated token/machine coordinate semantics;
- plain rows return rendered `display_coordinate` and `text`, with `tokens=[]` and
  `empty_word_indexes=[]`;
- a plain row with no comment link uses `coordinate=null`;
- a plain row with one exact validated `comment.php?coord=...` link preserves that coordinate and
  `comment_url`; this is line/comment identity, not evidence of tokenization;
- callers use `cal_token_analysis` only from returned token objects carrying both `coordinate`
  and `word_index`;
- current text tables are classified as linked or plain as a whole; an observed mixed table is not
  assumed and therefore fails closed;
- an empty `text-display` shell is not represented as a successful empty line; when CAL also
  supplies its explicit `NO LINES FOR ... ARE CURRENTLY STORED` marker (current direct CPA
  `55002`), text retrieval uses the existing `not_found` / `page=null` semantics rather than
  inventing a line.

**Amendment (2026-12-03, issue #380, R-099).** On plain Mandaic KWIC context pages,
the marked target row can carry the CAL target coordinate when the response selectors,
file identity and displayed coordinate agree. Surrounding rows use only CAL’s validated
comment coordinates. All plain rows have empty token lists.

**Amendment (2026-12-03, issue #392, R-102).** A text-concordance page that carries
CAL’s heading for the requested text, then (after at most one unlinked line) exactly one
unlinked `no data found for <text_id>` line followed only by linked lines, with no
frequency rows and no `showkwic` text anywhere in the raw page, returns
`status: not_found` with no lemmas. CAL renders the same page for an unlemmatized
text and for an arbitrary ID, so the status does not assert whether the text exists. A
page-level no-data line for another ID, and any other empty or mixed page, stay parser
drift.

## D-019 — Mandaic subtext identity is distinct from pagination

**Status:** accepted — 2026-10-01 (issue #188; research R-056)

For current Mandaic collection 74, a `showsubtexts.php` file is a catalogue node. Its child
`sub` selector identifies a scholarly subtext and is preserved exactly. The public one-based
`page` argument selects a rendered page *within* that explicit subtext; it never synthesizes,
pads, increments, or otherwise derives `sub`.

Consequences:

- category 74 returns current subdivided files as `categories` and direct files as `texts`;
- following a subdivided category with `cal_text_catalogue(category_id=...)` returns child
  `TextRef` values carrying CAL's exact `subtext_id`;
- a known subdivided Mandaic `cal_text_page` call requires that returned `subtext_id`;
- direct Mandaic pagination is enabled per exact file evidence: current `74501` uses the public
  page axis without a public subtext, while every other current/legacy direct file remains
  page-1-only until its pagination semantics are independently observed;
- Mandaic child selectors preserve leading zeroes, sparse numbering, and the observed literal
  `col`; `col` does not widen the ordinary or CPA subtext grammar;
- `cal_text_information` accepts the same evidence-backed Mandaic selector so a returned child is
  followable without inventing a different identifier;
- each explicit catalogue/page/information operation remains bounded and does not perform hidden
  route discovery or prefetch.

## D-020 — Mandaic special machine coordinates are file-scoped

**Status:** accepted — 2026-10-02 (issue #218; research R-057)

CAL machine coordinates remain opaque upstream identifiers. Current direct Mandaic files
`74425` and `74429` expose coordinate forms outside the shared decimal / embedded-lowercase
grammar, and CAL's token-analysis endpoint accepts those exact observed forms.

Consequences:

- the shared generic machine-coordinate grammar is unchanged;
- `74425` additionally accepts its researched file-prefixed decimal tail with at most two
  trailing lowercase ASCII letters;
- `74429` additionally accepts its researched file-prefixed decimal tail with at most one
  trailing lowercase letter, or its uppercase `A` + decimal series;
- text-page parsing enables those rules only for the exact direct file identities `74425`
  and `74429`; foreign prefixes and nearby Mandaic files do not inherit them;
- `cal_token_analysis` accepts the same exact coordinate families so any token returned by
  those text pages remains followable without normalization;
- the adapter does not decode the letter components or infer line/subtext semantics from them;
- any broader coordinate family requires new upstream evidence rather than a generic
  alphanumeric fallback.

## D-021 — Mandaic special machine coordinates may be exact file/subtext families

**Status:** accepted — 2026-10-02 (issue #220; research R-058)

D-020's file-scoped exceptions remain unchanged for direct files `74425` and `74429`.
Current subdivided text `74421/col` adds one separately evidenced family whose opaque machine
coordinate begins with the exact selected file plus literal subtext:

`74421col[0-9]+`.

Consequences:

- the shared generic machine-coordinate grammar remains unchanged;
- the Mandaic-special predicate recognizes only explicitly researched exact families;
- text-page parsing enables `74421col...` only when the requested identity is exactly
  `file_id=74421, subtext_id=col`;
- numeric `74421` subtexts keep the existing decimal coordinate rules;
- `cal_token_analysis` accepts the same exact returned handle so page → token-analysis
  composition is lossless;
- arbitrary multi-letter selectors, other file ids, case variants, punctuation, missing decimal
  tails, and guessed coordinate families remain invalid;
- CAL-MCP preserves these handles verbatim and does not decode `col` or the decimal tail into an
  undocumented local coordinate model.

## D-022 — Installed-stdio release smoke has one hard total CAL transport budget

**Status:** accepted — 2026-10-10 after independent design review (issue #157; research `docs/research/issue-157-installed-stdio-live-smoke.md`)

The release/scheduled live drift smoke should exercise representative MCP tools through a
freshly installed `cal-mcp` stdio process, validate advertised output schemas and provenance,
and report each case as success, drift, unavailable, or harness failure.

**Accepted CAL load contract (implementation still requires independent review):**

- **25 total CAL transport attempts maximum per scheduled/release invocation**, not 25 calls
  *in addition* to the existing direct-service nine-request suite;
- no concurrent MCP calls; smoke server's CAL concurrency set to one; retries disabled;
- bounded completed-response cache shared across the one process;
- account for every attempted GET/POST at the server's transport boundary, including failures,
  **before** sending it; cached responses cost zero;
- run all fixed independent cases where budget permits, never follow arbitrary returned links
  or pages, and stop immediately rather than exceeding the cap;
- no change to CAL-MCP's default request behavior outside opt-in smoke mode;
- publish only if the exact installed-wheel stdio E2E suite passes; regular CI remains offline.

Do not enable this expanded smoke until the hard budget has deterministic RED/GREEN tests,
representative CAL calls have been trialed below the cap, and the implementation independently passes review. A failed smoke must not trigger automatic retry loops.

## D-023 — KWIC selectors accept CAL's letter-bearing subtexts and coordinates

**Status:** accepted — 2026-10-10 (issue #253; research R-074). Amends D-016 for KWIC only.

CAL's current KWIC hits disprove D-016's assumption that KWIC/full-context subtexts and target
coordinates follow the text-catalogue grammar. For the KWIC and full-context surfaces only:

- a returned or submitted `subtext_id` may be D-016's grammar or one to eight ASCII letters/digits;
- a `target_coordinate` (and a full-context row's lexical/comment coordinate) may be decimal or
  an ASCII alphanumeric string of at most 32 characters that starts with digits;
- a letter-bearing hit or requested target must start with its own `file_id + subtext_id`. A
  full-context row coordinate must start with the requested `file_id`, because neighbouring rows
  can belong to other line groups. A decimal target cannot sit under a D-023 letter subtext.
  D-016 subtexts keep their existing decimal-target behavior;
- coordinates stay opaque: never split, case-folded, or mapped to another form; anything else
  (punctuation, whitespace, non-ASCII, another file's prefix) fails closed.

Consequences:

- `cal_kwic_dialect`, `cal_kwic_texts` and `cal_kwic_full_context` work for Imperial and Old
  Aramaic hits; request counts are unchanged;
- text catalogue/page/information and token-analysis identifiers keep D-016. Following a KWIC
  letter selector into those tools needs its own research and decision.

## D-024 — Per-process CAL request pacing and fail-closed rate-limit handling

**Status:** accepted for implementation — 2026-10-10 (#262). Partly superseded by D-029 (2026-12-04): a CAL 403 or 429 is never retried, including the short-hint 429 retry below, and a 403 now starts the same pause.

The installed-wheel Peshitta John 1:1–4 check sent 37 sequential requests at roughly eight
attempts/second, eliciting six HTTP 429 responses. The old semaphore bounded parallelism but
did not limit *sequential* request starts. CAL's own rejection is direct empirical evidence that
this pace is too high.

- The MCP server configures a **3-second minimum interval between actual CAL transport
  attempt starts**, shared by all CAL-backed tools in that server process. A client-level
  monotonic scheduler enforces that interval even for concurrent requests and retries. The
  cached path, already-coalesced in-flight waiters and local input rejection do not wait.
- `CalClientConfig` permits a finite, bounded nonnegative interval; the **server** selects
  the conservative 3-second default. A direct `CalHttpClient()` using the real HTTP
  transport also selects 3 seconds. Injected/offline fake transports and an explicitly
  supplied `CalClientConfig()` preserve the configurable `0` default for test and
  programmatic use; callers overriding it must select safe pacing when contacting CAL. We do not imply a cross-process rate
  guarantee.
- A 429 is a typed `upstream_http` error, `retryable: true` to communicate *safe to retry
  later*, never permission to hammer the endpoint. Preserve only the `Retry-After` response
  header, not an arbitrary headers map. If an unambiguous small positive delta-seconds hint is
  within the capped retry/deadline budget, **at most one** automatic 429 retry is permitted;
  absent, malformed, too-large or unsafe hints fail with a typed 429 without retry.
  *(Superseded by D-029: no 429 is retried.)*
- The existing opt-in `SmokeAttemptBudget.before_attempt` hook continues to count **every
  real transport** (including retries), immediately before sending, but never cache hits.
  Scheduling cannot count a slot as an attempted CAL request.
- Preserve existing 5xx-only bounded retries, redirect refusal, safe URL provenance and
  parser-drift behavior. No automatic source traversal, batch fetch or corpus indexing.

A 37-token live acceptance requires a separate bounded explicit decision after full offline
tests and adversarial review: another burst before deploying pacing would itself violate
the evidence in this decision. A hard server-side request cap still applies to smoke.

**D-024 amendment — independently observed live backpressure (2026-10-10).** A separate #261 installed-wheel acceptance issued 21 sequential token calls around 1.2 seconds apart and still saw **3 HTTP 429s** (issue #262 comment 6101570708). Therefore the initially selected one-second installed-MCP rate is **superseded by three seconds** per actual transport attempt as a conservative starting limit, not a claim of CAL's official allowance. Cache, single-flight, retry hook and per-process boundaries remain unchanged. Live 37-token acceptance is mandatory before treating this as release-ready; a 429 at the new pace must halt acceptance without automatic repeated probes.

**D-024 second amendment — measured three-second pacing STILL encountered 429 (2026-10-10).** One clean installed-wheel MCP run (38083038703) made **10 actual CAL requests** with minimum 3.002 s monotonic start gap: nine succeeded, tenth received HTTP 429, then the harness stopped. The previous 1-s and 3-s fixed pacing designs do not demonstrate CAL's unknown rolling rate/window policy. The shared client must now **stop issuing fresh CAL requests after one 429**, for a minimum **60 seconds** of monotonic time, extended to a valid longer server Retry-After when supplied. Calls during cooldown must fail fast with a typed `upstream_http`/429 classification indicating `upstream_reached=false` (locally suppressed), zero transport use, no source URL falsely attributed to the new operation; cached responses remain available. A successfully completed short validated single retry must not latch a terminal cooldown *(superseded by D-029: no 429 is retried)*. The 37-token zero429 release acceptance is **still open**; do not repeat the load test automatically. This circuit breaker is a protective safety step, not a proof that an agent can finish a 37-token CAL workflow at the unknown sustainable rate.

**D-024 cancellation safety clarification — 2026-10-11 (#291).** *Superseded by D-029 (2026-12-04): a 429 is no longer retried, so this retry handling was removed.* A short validated `Retry-After` can permit one retry, but the observed 429 must not lose its safety consequence if the caller cancels before that retry succeeds. Cancellation while sleeping for the hint, waiting for a paced retry slot, awaiting that retry, or awaiting subsequent transient-error backoff extends the existing per-client circuit breaker to at least 60 seconds, then propagates cancellation normally. A successful permitted retry still clears its short hint delay without latching the terminal cooldown. This is an offline-discovered control-flow defect; no new CAL quota was inferred and no CAL requests were made to validate it.

**D-024 terminal retry failure clarification — 2026-10-11 (#293).** *Superseded by D-029 (2026-12-04): a 429 is no longer retried, so this retry handling was removed.* A prior CAL 429 remains a backpressure signal even when the one permitted short-hint retry returns a *different* terminal HTTP error transport failure, or a typed oversized/content rejection rather than a successful 2xx. Preserve that last response/error's honest classification for the original MCP operation while extending the shared local cooldown to at least 60 seconds before *subsequent* uncached requests. This also applies to a retry denied by its pacing/deadline guard. If a permitted retry succeeds, do not latch the terminal cooldown. No retry counts or upstream request rates change; this is offline request-policy hardening, not evidence of a safe live CAL quota.


**D-024 rolling-window protective amendment — 2026-10-11 (#297).** A **process-local limit of eight actual transport starts per rolling 60 seconds** was added for plain real `CalHttpClient()`, the normal MCP lifespan, and the bounded installed-wheel smoke client; explicit `CalClientConfig()` remains independently configurable for offline/programmatic uses. This conservative local cap would stop a burst *before* the observed tenth HTTP 429 from #262 but is **not** an estimate of CAL's official quota and cannot guarantee future CAL acceptance. Excess locally rejected calls produce a distinct typed `local_rate_limit` with no new upstream attempt, source URL, or 429 status; `upstream_reached` preserves whether an earlier HTTP response occurred during the same retried fetch. If a short-hint 429 was already received before local admission blocks its permitted retry, report the actual original 429 with the full >=60-second cooldown instead *(superseded by D-029: no 429 is retried)*. The cap counts retries but not caches/coalesced waiters or denied pre-transport hooks, and is serialized under the transport admission lock. The existing 25-hard-cap 11/12-case live smoke may now fail locally after eight calls; this is an explicit unresolved release orchestration problem, not a release gate bypass or proof of acceptance. No additional CAL requests were made to set the precaution.


**D-024 smoke scheduling clarification — 2026-10-11 (#299).** The installed-wheel smoke runner spaces completed CAL-backed tool cases by 60 seconds (at most ten waits for the 11 CAL-backed fixed cases), leaving the server's 8-start rolling limit, 3-second inter-transport pace, and total hard 25-attempt count unchanged. A single multi-request case may still locally reach the eight-start cap; all such non-OK results fail the release gate. The smoke runner recognizes locally exhausted `local_rate_limit` as a distinct sanitized nonpassing error; an actual HTTP 429 or a locally suppressed 429 also **immediately terminates the smoke**, without retrying later tools after a 60-second gap. Both bounded smoke CI jobs now have 30-minute timeouts. The old automatic weekly CAL smoke cron was disabled while the genuine 429/zero-429 acceptance in #262 is unresolved; explicit manual invocation and release-tag fail-closed gating remain. No new live CAL traffic was used to claim safety.


**D-024 slow acceptance clarification — 2026-10-11 UTC (#262).** Following a new independent source-supported invocation decision, one installed-wheel MCP run completed the 37-token Peshitta John 1:1–4 workflow with zero 429s and exactly 38 actual starts including its page. Concurrency one, retries zero, bounded caching, the three-second start interval and eight-start rolling ceiling remained intact; the caller additionally waited at least 60 seconds after every completed operation. The approximately 37.5-minute success meets the issue's live criterion under those waits only. It does not establish a CAL quota or safe passage completion at three seconds. The normal fixed smoke retains its 25-attempt cap; no passage runner ships and no automatic repeat is authorized. See `docs/research/issue-262-slow-acceptance.md` for measured provenance and artifact binding.


**D-025 endpoint path identity — 2026-10-11 (#301).** `CalHttpClient.fetch` now rejects path aliases before any CAL attempt: literal dot/dotdot components including trailing `/..`, internal empty segments, repeated leading slashes, raw whitespace (including leading spaces silently stripped by `urlsplit`), C0 controls, backslashes, percent escapes, and raw `?`/`#` URL delimiters (even with empty query or fragment) within the path. `urljoin` previously normalized some accepted paths (e.g. `foo/..` to CAL root, `foo//entry.php` to `foo/entry.php`), leaving request identity and actual endpoint inconsistent. A relative bare script, optional **single** leading slash, and well-formed multicomponent endpoint remain permitted; all user-provided CAL selectors, script text and encoded values belong in the typed query/form parameter tuples. This closes a demonstrated normalization ambiguity, **not** a documented cross-origin escape. Validations happen before cache, budget hook and outbound transport; no live CAL request was made in the investigation.

## D-026 — A post-release tool must not rewrite the frozen v0.1.0 manifest (2026-11-04, #39)

The `v0.1.0` tag and `cal-mcp==0.1.0` PyPI artifact expose exactly 36 MCP tools. Adding the separately researched `cal_bibliography_recent()` tool after publication creates an additive development-source schema, tracked by `CURRENT_PUBLIC_TOOLS` (37 tools), while `V01_PUBLIC_TOOLS` retains the released 36-tool invariant. Future built-artifact stdio verification uses the development/current manifest; v0.1-specific contract tests and historical changelog stay anchored to the immutable release. Source package metadata advances to `0.2.0.dev0`; no new release is claimed until the separately gated package is actually published.

The recent snapshot returns CAL's ordered `BibliographyRecord` sequence and existing link fields without local year fields or deduplication. CAL currently reports 2021–2025 in 2026; the server must not encode a moving year window, unknown pagination or invented empty state. Its one-GET boundary reuses shared caps/backpressure and no hidden request traversal. See `docs/research/issue-39-recent-bibliography.md`.

## D-027 — Report CAL's getlex.php policy refusal honestly and do not let it block releases (2026-12-02, #372)

**Context.** Since 2026-11-20 CAL's robots.txt disallows `/getlex.php` for agents it has not
listed, and CAL answers CAL-MCP there with HTTP 403 while browsers still get the page (R-096).
`cal_token_analysis` is the only affected tool. The `v0.2.0` release smoke requires a positive
token analysis, so CAL's policy blocked a release whose other 36 tools pass.

**Decision.**

1. CAL-MCP keeps identifying itself honestly. It never sends a listed agent's name (such as
   `Claude-User`), a browser User-Agent or other headers to get past the rule. The fix is for
   CAL to list CAL-MCP, and its maintainers have been asked.
2. The request is unchanged: one user-driven GET per call. A 403 from `getlex.php` keeps the
   public error kind `upstream_http` and status 403, with a message saying that CAL's
   robots.txt disallows the page for unlisted automated clients and that it may still open in a
   browser (`source_url`); the advice precedes the URL so the length cap cannot remove it. The
   error schema does not change.
3. The independent release-smoke batch accepts exactly this refusal for its `token_analysis`
   case: `upstream_http`, status 403, `upstream_reached: true`, the case's own `operation`,
   and a `source_url` exactly equal to that case's own request URL
   (`https://cal.huc.edu/getlex.php?coord=...&word=...`; no re-encoded, reordered or
   otherwise varied form). It is reported as category `upstream_policy`, "not verified
   live", and the release checklist and release record must say so. The batch continues, and every other
   failure of any case still fails the release.

**Consequences.** A release no longer depends on CAL's listing decision, and token analysis
starts working in the released version as soon as CAL lists CAL-MCP. A release made under this
rule has not verified token analysis live, and its notes must say so. Revisit when CAL answers:
if CAL lists CAL-MCP, restore the strict gate; if CAL declines, document the tool as
unavailable.

## D-028 — Maintainer-authorized CAL access, fixed getlex budget and attribution (#374, 2026-12-03)

*Partly superseded by D-029 (2026-12-04): the six-request `getlex.php` window below is replaced by fixed 10-second word-analysis spacing, which keeps the same ceiling.*

R-097 supersedes the active refusal assumption and release exception in D-027. Retain the honest User-Agent and the ordinary 3-second/8-start rolling policy. The existing transport admission lock also protects a separate fixed six-request rolling 60-second timestamp deque for normalized `getlex.php`, including retries and explicit configurations. Cached/coalesced results and denied transport hooks consume no slot. The policy is client-local and cannot guarantee a shared upstream quota; do not use separate clients to bypass it. A fresh 403 has an unknown cause and cannot pass the release gate. Require a successful positive token-analysis scenario on the exact candidate. Keep the maintainer informed about planned functionality additions and explicitly credit CAL in AI answers with source URL and retrieval time; access does not confer redistribution rights.

The already-published v0.2.0 artifact is historical and does not implement D-028. Its tagged live run verified token analysis positively; publish a new patch version after final-head review and installed-wheel acceptance rather than rewriting the existing tag.

**Amendment (2026-12-03, #374 review):** count the six `getlex.php` slots by when each request *returned*, not when it started. A slot is held while the request is in flight and freed only strictly more than 60 seconds after it returned. A request that returns normally reached CAL between its start and its return, so this bounds what CAL can see of such requests in any closed 60-second interval to six, regardless of network delay; start-based counting with an open boundary could let a seventh arrive within a minute. A failed, timed-out or cancelled request may still be in transit (e.g. via a proxy), so its slot is held for an extra `connect_timeout_seconds`; that margin is a heuristic. Any request path with a `getlex.php` segment, in any letter case, counts. The ordinary eight-start window is unchanged.

## D-029 — Follow CAL's published Automated Access Policy (#394, 2026-12-04)

*Extended by D-030 (2026-12-05): KWIC and concordance pages join the word-analysis queue of item 1, the limit of six counts them together, and item 5's interim ordinary policy for them no longer applies.*

**Context.** CAL now publishes an Automated Access Policy (R-103). It asks automated clients to send requests one at a time, to space "lexical display of parsing tags" pages no closer than 10 seconds apart "to avoid 403 responses", and to stop when CAL returns 403 or 429. Four gaps against `main` 087fda6: the live client allowed two requests in flight; `getlex.php` was count-limited (six per rolling minute, D-028) but could start 3 s apart; a 403 did not pause later requests; and a valid `Retry-After` of 1–2 s allowed one automatic retry after a 429 (D-024).

**Decision.**

1. **Word-analysis pages.** `getlex.php` and `bablex.php`, CAL's word-analysis pages (any path segment, any letter case), are sent one at a time, including retries. Each starts strictly more than 10 s after the previous one returned, plus `connect_timeout_seconds` if it failed, timed out or was cancelled. Because asyncio may fire a timer up to the monotonic clock's resolution early (15.625 ms on Windows before Python 3.13), the wait is padded by that resolution, so the default clock and sleep pass the boundary after one sleep. If an injected sleep still wakes at or before the boundary, the client sleeps again, at most twice. It stops at once if the clock did not advance. So an injected clock that is frozen or creeps forward, or a sleep that returns without waiting, makes at most three sleep calls and cannot hang or spin. Counting from the return, as D-028 did, means network delay cannot bring two of them closer than 10 s at CAL. The rule is fixed and applies to every configuration, including explicit `CalClientConfig` and injected transports. Cached and coalesced results do not wait. The wait comes before the per-attempt total timeout, so it never shortens the request's own time budget, and other endpoints are served meanwhile. At most six word analyses may wait or be in flight per client; a seventh fails at once with `local_rate_limit` and no CAL request, rather than queueing for over a minute. `bablex.php` is covered although no tool requests it today.
2. **The D-028 six-per-minute window is replaced, not weakened.** With strict return-based spacing, seven word analyses span more than 60 s at CAL, so no closed 60 s interval can contain seven. That is the guarantee D-028's window gave. The window could no longer trigger, so its code and tests are removed, and a fake-clock test checks the property directly. The ceiling now also covers `bablex.php`.
3. **Stop on 403 or 429.** Neither status is ever retried, whatever the retry budget or `Retry-After`. Either one starts the shared per-client pause of at least 60 s (longer for a longer valid 429 `Retry-After`), as D-024 did for 429. The short-hint 429 retry and its cancellation and failure handling (D-024 clarifications of #291 and #293) are removed. A call suppressed by the pause is reported as `upstream_http` with the status that started it (403 or 429) and `upstream_reached: false`. A 429 pause stays `retryable: true` (retry after it ends). A pause started by a 403 is `retryable: false` and gives no retry-after advice, because CAL asks clients to stop after a 403; the 403 response itself stays `retryable: false`. A 429 that arrives during a 403 pause, from a request already in flight, may lengthen the pause, but suppressed calls keep reporting the 403 until the 403's own pause ends. The 403 message says that all new CAL requests are paused, before the source URL; `bablex.php` 403s get the same word-analysis wording as `getlex.php`. Both smoke runners stop on a 403, real or suppressed, as they already did on 429.
4. **One request at a time.** The live default client (`CalHttpClient()` with the real transport, used by the MCP server) uses `max_concurrency=1`. Explicit configurations keep their own value, as with D-024's pacing; the documented example and both smoke clients already use 1.
5. **KWIC and other heavy pages: interpretation recorded, decision deferred to #396 (decided in D-030).** §3 says: "Heavy pages, such as KWIC concordances, need more spacing. Complicated pages requiring heavy database searching, in particular lexical display of parsing tags, should be spaced no closer than 10 seconds apart to avoid 403 responses." This PR reads that as three tiers: ordinary pages (a few seconds), heavy pages such as KWIC (more spacing, no figure) and complicated heavy-database pages, chiefly parsing tags (≥ 10 s). It applies the 10 s rule only to the word-analysis pages it is sure of. The text does not clearly exclude KWIC and concordance searches from the 10 s tier, since "in particular" introduces an example. Under either reading, KWIC's current 3 s spacing is less than CAL asks. Because any 403 now pauses every tool for 60 s, #396 must decide whether to extend the fixed 10 s spacing to KWIC and concordance endpoints, ask the maintainer, or both. Until then these calls keep the ordinary policy: one request at a time, at least 3 s between starts, at most eight starts per 60 s.
6. **Unchanged and compliant:** the User-Agent, the per-process in-memory cache (128 entries, 900 s TTL, no persistence, can be disabled; D-008) and the provenance and attribution instructions (D-028).

**Consequences.** Request load can only fall: word analyses go from ≥ 3 s apart to more than 10 s after the previous one returned, and nothing is retried after 403 or 429. A sequence of word analyses takes more than 10 s plus the request time per token. Calls fired together beyond six fail locally and must be repeated later. All limits stay per client process; they do not coordinate across separate CAL-MCP instances or IP addresses. The published v0.2.1 artifact does not implement this decision; a later release must pass its own gates. The CAL maintainer should hear about this change with the next planned-functionality notice (D-028).

## D-030 — Space KWIC and concordance pages like word analyses until CAL says otherwise (#396, 2026-12-05)

**Context.** CAL's Automated Access Policy §3 (R-103) says: "Heavy pages, such as KWIC concordances, need more spacing. Complicated pages requiring heavy database searching, in particular lexical display of parsing tags, should be spaced no closer than 10 seconds apart to avoid 403 responses." D-029 applied the 10 s rule only to word-analysis pages and left KWIC and concordance pages at the ordinary 3 s. Under either reading of the text that is less than CAL asks: reading A (KWIC is its own "heavy" tier) asks for "more spacing" with no figure; reading B (the 10 s rule covers every complicated heavy-database page, with parsing tags as the main example) asks for 10 s. Since D-029, any 403 pauses every tool for 60 s, so a KWIC refusal would also block lexicon and text lookups.

**Decision.** Option 3 of #396: adopt reading B now as the conservative interim rule, and change it only on CAL's word or evidence: relax it if the CAL maintainer says these pages need less, tighten it if CAL gives a longer figure or refuses these pages, and extend it if CAL refuses other pages.

1. **Covered pages.** The KWIC and concordance pages CAL-MCP requests join the word-analysis pages in the one fixed queue of D-029: `dKWIC.php` (`cal_kwic_dialects`), `showdialectKWIC.php` (`cal_kwic_texts`), `show1dialectKWIC.php` (`cal_kwic_dialect`, `cal_targum_concordance_examples`), `get_a_kwicchapter.php` (`cal_kwic_full_context`), `newconcord.php` (`cal_text_concordance`), `showtargumKWIC.php` (`cal_targum_concordance`), and `getOMT.php` and `getNMT.php` (`cal_targum_reflex_examples`). `showKWIC.php`, CAL's KWIC page behind `cal_text_concordance` rows' `kwic_url`, is covered although no tool requests it today, as D-029 did for `bablex.php`. `get_a_kwicchapter.php` is a chapter display rather than a search, but it is part of CAL's KWIC interface, reached only from a KWIC hit, so it is covered with the KWIC pages; the ordinary chapter displays `get_a_chapter.php` (`cal_text_page`) and `showachapter.php` (`cal_lexicon_citation_context`) are not. Matching is by path segment in any letter case, as in D-029. (#396 mapped `dKWIC.php` to `cal_kwic_texts`; the code shows it serves `cal_kwic_dialects`, and `showdialectKWIC.php` serves `cal_kwic_texts`.)
2. **One shared queue, not one per page type.** Each heavy page (word analysis, KWIC or concordance) starts strictly more than 10 s after the previous heavy page of any kind returned, one at a time, with D-029's failure margin, timer padding, bounded re-sleeps, 403/429 stop and limit of six waiting or in flight per client. The policy's concern is database load at CAL, which adds up across page types, so a KWIC page right after a word analysis also waits. Reusing the D-029 mechanism adds no new code path: only its path set grows. Seven heavy pages still span more than 60 s, so the six-per-minute `getlex.php` ceiling (R-097) holds whatever else is sent in between.
3. **Not covered.** Every other page keeps the ordinary policy, including citation-text search (`searchcits.php`), gloss and gloss-field search (`newsearchmngs.php`), text search (`newsearchtxts.php`), the Targum reflex lists and MT-lemma choosers (`getOmtlemma.php`, `getNmtlemma.php`, `Omtlemmas/…`, `mtlemmas/…`), Targum parallel (`showtargum.php`), text and chapter pages (`get_a_chapter.php`, `showachapter.php`, `comment.php`, `get_file_info.php`), lexicon pages, bibliography, dictionary collation, external-citation pages and Syriac pages (one at a time, ≥ 3 s, ≤ 8 starts per 60 s). The policy names KWIC and parsing tags, not these. The search pages may also count as "heavy database searching"; that question goes to the CAL maintainer with the KWIC one rather than being guessed here.
4. **Asking CAL (open; the project maintainer's action).** The project maintainer asks the CAL maintainer which pages the 10 s rule covers and what "more spacing" means for KWIC, together with the D-029 notice (D-028). Private correspondence is not published; an answer that changes this rule is recorded as new evidence in `research.md` and a decision here. No live probing of CAL's thresholds.

**Consequences.** Request load can only fall. A researcher who follows a KWIC search with its full context, a concordance or a word analysis now waits until more than 10 s have passed since the previous heavy page returned (15 s by default after a failed one); ordinary pages are served meanwhile. Seven KWIC, concordance or word-analysis calls fired together exceed the queue of six, and the seventh fails at once with `local_rate_limit`. The installed-wheel release smoke already spaces CAL-backed cases 60 s apart, so its budget and duration do not change. The published v0.2.1 artifact does not implement this decision.

## D-031 — CAL's JSON API as a separate key-required tool (#402, #403, 2026-12-07)

**Context.** CAL offers an authenticated JSON API that returns the data of its word-analysis page, structured (R-105). Keys are personal: each user asks the CAL project for one, and the guide forbids putting a key in a URL, code or a public repository. #403 first proposed that `cal_token_analysis` switch to the API when a key is configured. That would make one tool's result shape depend on the server's configuration, and the API's richer shape (variants, typed morphemes, the full sense hierarchy) does not fit the existing result without either dropping data or inventing a mapping.

**Decision.**

1. **A separate tool.** `cal_token_analysis_api(coordinate, word_index)` calls `getlex_api.php`; `cal_token_analysis` and its HTML parser are unchanged and need no key. Both take the same token handles from `cal_text_page`.
2. **CAL's JSON, passed on as CAL sends it** (revised 2026-12-08, before the 0.3.0 tag). CAL publishes this API's contract and is still changing it: its guide changed twice in two days (R-105, R-106). An exact shape check would fail every call until a CAL-MCP release caught up, and the tool returns CAL's JSON to an agent that can read a field CAL-MCP has never seen. So `analysis` is CAL's JSON object as CAL sends it, without the echoed `coord` and `word_num` (reported as `coordinate` and `word_index`): unknown fields, morpheme types, `senses_status` values and response types included, in CAL's key order. Nothing is dropped, so the no-silent-loss rule holds. What still fails, as `parser_drift`: a body that is not UTF-8 JSON (the morning-of-2026-12-07 `<meta …>` prefix is still tolerated, exactly; `NaN`, infinities and lone surrogates are refused because they cannot be passed on as JSON), not an object, with a repeated key or nested more than 64 levels; an answer whose `coord`/`word_num` does not match the request, so the tool never returns another word's analysis; and an answer that contains the user's API key in any string or object key, so a CAL-side echo can never put the key into a result. A 404 whose body has a string `error` is a `not_found` result whose `analysis` is CAL's 404 body, passed on whole. CAL-MCP adds `gloss_text` and `dialect_text` after every `gloss_html` and `dialect_html` string, wherever it appears, unless CAL sent a field of that name: the mechanical text with character references decoded, `<br>` as a space, adjacent `<dial>` elements kept apart and whitespace collapsed. Only the tags the guide documents or CAL was seen to send (`i`, `b`, `small`, `sup`, `dial`, `br`) are removed; with any other tag, an attribute other than `dnumber` or `title` on `<dial>` (a literal `<i and z>` would otherwise lose its words as attributes), a comment or an unterminated tag the text field is `null`, so it never silently loses words and does not depend on the Python version's error recovery, while the HTML field still has everything. **Noticing changes:** `tests/cal_api_documented_shape.py` holds the shape the guide documents (R-105, with R-106's `pos_description`): field names, value types, the guide's rules between fields (`no_match` against `entries`, `senses_status` against `senses`, `header` and the exclusion reason), and a non-null text for every markup field, since a null text means CAL uses a new tag. The opt-in keyed live test fails when CAL's answer differs from it, which means the docs and that shape need updating, not that users are affected. Offline tests run it on the fixtures.
3. **The key.** Read once at server start from the `CAL_API_KEY` environment variable only (no `.env` file, no lowercase name, no tool argument). A value must be 1–512 printable ASCII characters without spaces; otherwise the tool reports `api_key_invalid`. The key object renders as `<redacted>` and cannot be pickled. It is sent only in the `X-API-Key` header and only to the API path, never in a URL, cache key, result, error or log. Without a key the tool makes no request and returns `api_key_required` with `key_request`: CAL's guide, the contact address the guide names, a request email with placeholders, and how to configure the key (#402). CAL-MCP never sends the email.
4. **Requests.** One logical request per call, with `hasvariant=0` as in the word links of CAL's text pages (R-024) and the guide's examples, so `has_variant_note` is false. The guide asks for `hasvariant=1` for a word with an adjacent manuscript variant; taking that flag from a token link is a possible later change, which needs evidence of where CAL's pages set it. A transient 500, 502, 503 or 504 is retried once under the ordinary policy, which may use a second unit. The guide allows about 30 requests a minute per key, while the Automated Access Policy asks for 10 s between parsing-tag pages; until CAL says which applies, `getlex_api.php` joins the D-029/D-030 heavy-page queue. 401, 403 and 429 are never retried. 403 and 429 start the 60 s pause of D-029: the policy's "stop on 403 or 429" overrides the guide's "wait and retry" for 429. An API 429 is reported as `retryable: false`, because CAL does not distinguish a used-up daily quota, which lasts until 00:00 UTC, from its rate limit; so is a later API call suppressed by the pause it started, while other tools keep the ordinary 429 pause advice. A 400 is an ordinary `upstream_http` error.
5. **No silent fallback.** A rejected key, a used-up quota or a refusal is an error that says CAL-MCP did not switch to the HTML page. Falling back automatically would spend CAL's other limits to get around the key's, and would change the result shape. Only the 401 message, a configuration problem, mentions that `cal_token_analysis` works without a key; the 403 and 429 messages tell the assistant not to retry or work around them and to ask the user.
6. **Cache and quota.** The existing in-memory cache (D-008: 15 minutes, bounded, discarded on restart, can be disabled) keeps the parsed value, never the HTTP response, which `Cache-Control: no-store` addresses to HTTP caches; 15 minutes is well within the guide's "no more than one month" and the policy's session-only caching. Results are copies, so a caller cannot change the cached value. `quota` comes only from a live response's `X-Units-*` headers; a cache hit reports `quota: null` and uses no unit.
7. **Provenance.** `source_url` is the human-readable `getlex.php` page for the same token, which the guide says shows the same data; `api_url` is the API request (no key); `retrieved_via` is `cal_json_api`.
8. **Release surface.** `V02_PUBLIC_TOOLS` freezes the 37 tools published in 0.2.x. The tool was first merged as `UNRELEASED_PUBLIC_TOOLS`, which kept a tag from passing preflight; 0.3.0 moves it into `V03_PUBLIC_TOOLS` (38), the current surface. Normal CI needs no key and no CAL access.

**Maintainer informed.** The project maintainer confirmed on 2026-12-07, before merge, that the CAL maintainer knows CAL-MCP is adding this tool (AGENTS.md: before introducing it). No correspondence is quoted here.

**Release gate (0.3.0, 2026-12-08).** The tagged gate checks the tool on the installed wheel without a key: `cal_mcp.keyless_api_smoke` starts the server with `CAL_API_KEY` removed and requires `api_key_required`, the full `key_request` and zero CAL attempts. A keyed live check needs a key, which must not be placed anywhere public, so it stays an opt-in local run before tagging (`tests/test_token_analysis_api_live.py`) unless the CAL maintainer agrees otherwise.

**Amended.** D-041 replaces the pacing in item 4: the API has its own limit of 30 starts a minute instead of the heavy-page queue. That answers #403 issue 9.

**Consequences.** Request load does not grow: the tool is opt-in, needs the user's own key, sends one logical request per call and is paced (since D-041 by its own limit). A user with a key can read every sense, dialect, variant and proper-noun category of a word; a user without one sees how to ask CAL for a key. Data rights are unchanged: the data are CAL's, not stored beyond the session cache, and credited as for every tool.

## D-032 — A chosen script for text pages, and one script vocabulary (#409, 2026-12-09)

**Context.** CAL renders a text in the script its `cset` parameter names (R-108). `cal_text_page` sent no `cset` on ordinary routes, so CAL rendered them in CAL code, the Peshitta included; Mandaic routes were fixed to `M` and CPA routes to `C`. The `script` parameters of `cal_text_concordance` (`semitic` → `S`, `transliteration` → `R`) and `cal_kwic_texts` (`roman` → `R`, `hebrew` → `H`, `syriac` → `S`) offered no transliteration (`T`), and `transliteration` returns CAL code (#407).

**Decision.**

1. **One vocabulary.** Script values reuse the names CAL-MCP already gives these representations as input (`InputRepresentation`, `cal_convert_to_code`): `cal_code` → `R`, `unicode_transliteration` → `T`, `hebrew` → `H`, `syriac` → `S`, `mandaic` → `J`. The bare word `transliteration` names no new value, so one word never means `R` in one tool and `T` in another.
2. **`cal_text_page(…, script=None)`.** Omitted, the request is unchanged (no `cset` on ordinary routes, `M` on Mandaic routes, `C` on CPA routes) and so is the result, apart from an additive top-level `script: null`. Given, the mapped letter is sent as `cset`: in place of `M` on Mandaic routes, and before `page` on ordinary routes. Each route family accepts only the values R-108 or CAL's own links show CAL renders there:
   - ordinary texts: `cal_code`, `unicode_transliteration`, `hebrew`, `syriac`;
   - Mandaic texts (every collection-74 route): `cal_code` (CAL's Mandaic catalogue links use `R`, R-036), `unicode_transliteration`, `mandaic`, with `R`, `T` and `J` probed on subdivided `74401/12`, `J` on direct `74501`, and `J` and `T` on plain `74420` (R-108). `hebrew` is not offered: CAL accepts `H` on Mandaic texts but leaves CAL code's `D`, `H` and `J` in Roman letters and writes vowel letters as Hebrew points without a base letter (R-108);
   - CPA texts (the known CPA files): none. CAL replaced `R` and `T` with its CPA script, so any `script` fails locally.

   Any other value, or a value outside the route's list, is `invalid_input` with no CAL request. CAL answers every letter with HTTP 200, renders an unknown one (`Z`) as CAL code and gives `J` and `M` a mixed rendering on non-Mandaic texts, so offering only verified pairs is what keeps the label honest.
3. **Not offered.** `U` (Serto) and `C` (CPA font) give the same Unicode letters as `S`; only CAL's CSS font differs, which an MCP result does not carry. `M` is the Mandaic default, reached by omitting `script`.
4. **Echo check.** With `script`, every `cset` that the page's Ask-AI, manuscript-variants and previous/next links repeat must equal the requested letter, and there must be at least one; otherwise the page is `parser_drift`. This catches CAL substituting another script (as on CPA texts). It cannot prove that CAL knows a letter (it repeats `Z`), which is why rule 2 sends only verified letters. CAL's "View in …" links name the other scripts and are left out by their label, because on a text of several pages they carry `page` like the navigation links (R-147, #493). Without `script`, the existing checks are unchanged.
5. **Identity.** Each rendering keeps CAL's coordinates and word indexes. Hebrew script renders word dividers (`*`) as linked words and ends rows with an empty lexical slot, which other renderings omit; Mandaic `J` and `T` may likewise end a row with an empty slot that `R` omits. CAL-MCP returns them as CAL renders them (`tokens`, `empty_word_indexes`) and does not align or filter renderings. On a page requested in Hebrew script, an empty `bablex.php` slot with exactly `coord` and `word` is accepted like the `getlex.php` one (R-108, as in full context, R-049), but a row may not mix the two families; elsewhere it still fails closed.
6. **Concordance and KWIC.** `cal_text_concordance` also accepts `cal_code`, `unicode_transliteration`, `hebrew` and `syriac`; its `script` only sets the `charset` of each row's `kwic_url` (R-108). `cal_kwic_texts` also accepts `cal_code` and `unicode_transliteration`. Both keep echoing the caller's value in `script`.
7. **Migration of `transliteration`.** `cal_text_concordance(script="transliteration")` keeps requesting `R` (CAL code), as in every published release. It is deprecated, not repurposed: the docs and tool description call it an older name for `cal_code`, and it will never come to mean `T`, because a silent change would give existing clients different links under the same value. Removing it needs its own decision and a changelog entry in a release-preparation PR. `semitic` (`S`) and `roman` (`R`) and both defaults stay as they are; the docs now say which letter each requests.
8. **Requests.** Still one logical request per call. The cache key includes `cset`, so each rendering is cached separately and within the usual bounds (D-008).

**Consequences.** A researcher can read the Peshitta in Syriac, a Targum or the Talmud in Hebrew, a Mandaic text in Mandaic script and any ordinary or Mandaic text in CAL's transliteration, each with the same token handles for `cal_token_analysis`. Request load does not grow, and no CAL data are stored. CPA texts stay in CAL's CPA script. This is new functionality: the CAL maintainer hears about it before it is released (D-028).

## D-033 — Every aleph and ayin form, composed or not (#412, 2026-12-09)

**Context.** CAL's lexicon browser writes aleph and ayin as `ˀ ˁ`, its transliterated text pages as `ʾ ʿ`, and IPA as `ʔ ʕ` (R-109). Transliteration input accepted only `ˀ ˁ`, so a word copied from a CAL text page (`ʾby`) was rejected by `cal_convert_to_code` and `cal_lexicon_lookup`. So was decomposed input such as `s` + U+030C for `š`.

**Decision.**

1. `unicode_transliteration` accepts `ʔ ʾ ˀ` as aleph (`)`) and `ʕ ʿ ˁ` as ayin (`(`). Detection, explicit validation and conversion compose the input (NFC) first, so composed and decomposed spellings convert alike. A word's `original` stays the caller's own spelling. Only the Latin transliteration path is composed: Hebrew and other scripts are left as typed, because NFC can reorder Hebrew points.
2. `normalize_query`, which builds `cal_lexicon_lookup`'s request, writes transliteration the way CAL's browser documents it: composed, with `ˀ ˁ`. When that changes the input, the strategy is the new `unicode_transliteration_canonical`; otherwise it stays `pass_through`. Earlier accepted input therefore yields exactly the same request and strategy as before.
3. The vowel letters with an aleph or ayin mark listed in R-109 (`ả ỉ ủ e͗ o͗`, `a͑ i͑ u͑ e͑ o͑`, composed or decomposed) fail closed with an error that names the form, its code points, the vowel and the mark, and how to write the consonant alone. The converter is consonantal and does not drop vowels. Similar-looking forms that no source or request names stay unsupported, such as `ẻ`, `ỏ` and the modifier apostrophes U+02BC and U+02BB.

**Consequences.** Copying CAL's own transliteration into the converter or the lexicon now works, with no extra CAL request. Results for previously accepted input are unchanged. Vowel conversion, including the vowel-mark forms, is left to #414.

## D-034 — Local conversion between any two of CAL's scripts (#413, 2026-12-09)

**Context.** Researchers meet one Aramaic word in several scripts: Hebrew in a Targum, Syriac in the Peshitta, Mandaic, Paleo-Hebrew or Nabataean in an inscription, and CAL code or transliteration in CAL itself. `cal_convert_to_code` turned these into CAL code only. CAL's text pages render whole texts in a few scripts (D-032), but not an arbitrary word into an arbitrary script.

**Decision.**

1. *One pivot.* A new local tool, `cal_convert_script(value, target, source=None, transliteration_style=None)`, reads every input into CAL-code letters and writes those letters in the target. Each script needs one reader and one writer, not a table for every pair. The readers are `convert_to_cal_code`'s existing tables, plus new ones for Paleo-Hebrew, CAL's Mandaic code and CAL's Mandaic transliteration. Mandaic's own letters (halqa, ushenna, aksa, it, asz, dushenna) are separate pivot letters, so a Mandaic word written in CAL code or transliteration keeps CAL's Mandaic spelling. Each writer may only output characters that its own script reads back as the same letter, and a test checks this for every writer.
2. *Syriac.* Estrangela, Serto and East Syriac are one target, `syriac`, because they share Unicode letters (R-108, R-110). Switching between them means switching fonts. CPA is written in Syriac letters plus ܧ for `P`, as CAL's browser table shows.
3. *Paleo-Hebrew.* It is encoded with the 22 Phoenician letters U+10900–U+10915, as the Unicode Standard does (R-110). There is no separate encoding.
4. *Positional forms.* Hebrew requires final letters at the end of a word and before a compound's space; a word or part of one letter keeps the ordinary form (R-113). In Palmyrene and Nabataean, final forms are optional: both forms are candidates, the ordinary one first. For Mandaic `kD`, the two letters and the KAD ligature are both candidates. Readers accept any form.
5. *Mandaic.* The other scripts write halqa, ushenna, aksa, it and asz with the counterparts in Wikipedia's Mandaic table. Dushenna and KAD have no counterpart and fail outside Mandaic. CAL's Mandaic code and Mandaic transliteration look like ordinary CAL code and transliteration. They are read only when named as `mandaic_cal_code` or `mandaic_transliteration`, and are never written. Mandaic transliteration writes prova's `ḏ ẖ ṣ` and reads CAL's Roman `D H S` too.
6. *Consonants only.* Vowels, Syriac diacritics, cantillation and editorial signs fail with a message naming the character. Vowel conversion is left to #414. Marks and ASCII codes found in other sources (R-113) are left to #420–#423.
7. *No guessing.* When the source allows several readings, each is kept as a CAL-code candidate and written. When the target has two forms of a letter, both are given in order. A reading the target cannot write is listed under `unconvertible` with its reason. If no reading of a word can be written, the call fails. A word has at most 32 candidates. Sin is written only in transliteration, CAL code, Hebrew (שׂ), Paleo-Hebrew and Samaritan (whose shin serves for both). Emphatic p is written only in transliteration, CAL code and Syriac.
8. *Labelling.* Every result carries `local_conversion: true` and a notice that it is CAL-MCP's conversion, not CAL's rendering, and that no CAL request was made.
9. *Compatibility.* `cal_convert_to_code` and the lexicon's input handling are unchanged. The new tool is listed in `UNRELEASED_PUBLIC_TOOLS` until a release covers it. Release preparation adds it to the release smoke, which already checks `cal_convert_to_code` without a CAL request.

**Consequences.** A word can be moved between any two of CAL's scripts in one call, with no CAL request, no stored CAL data and no change to request load. Where a script cannot write a letter, the tool says so instead of approximating. The Imperial Aramaic, Palmyrene, Nabataean, Hatran and Mandaic readers still read shin as `$` only, so those writers cannot write sin. Changing that would change `cal_convert_to_code`'s output. This is new functionality: the CAL maintainer hears about it before it is released (D-028).

**Release gate (0.4.0, 2026-12-11).** The tool makes no CAL request, so the live batches do not cover it. `cal_mcp.script_conversion_smoke` starts the installed wheel's server, converts the fixed word מלכא to Syriac and requires exactly the documented result (ܡܠܟܐ, CAL code `mlk)`, `complete`, `local_conversion: true`, the notice, and no other or missing field) with zero CAL attempts. It runs once in the tagged release job, after the keyless `cal_token_analysis_api` check and before the live batches, and not in the weekly drift smoke. The preflight then pins 39 tools and 49 named cases.

## D-035 — Vowels between CAL code and Hebrew points (#414, 2026-12-09)

**Context.** `cal_convert_script` (D-034) converted consonants only. A researcher with a pointed Targum word, or vocalized CAL code, lost the vowels. R-111 shows that eleven of CAL's Jewish Aramaic vowel codes have exactly one Hebrew point each, and that nothing else in CAL's sources maps a vowel one-to-one.

**Decision.**

1. *Mapping.* The codes `a A e E i u o : :a :e :o` convert to and from the Hebrew points of the same names (R-111), as vowel tokens in the pivot. CAL code and Hebrew are the only scripts that write them. A reading that has a vowel is listed under `unconvertible` for any other target.
2. *Placement.* In CAL code, a vowel follows its consonant, and a consonant takes at most one vowel; otherwise the input fails. Hebrew points are read in any order, written in Unicode's canonical order, and never count as letters for the final-form rule.
3. *`:`.* prova lists `:` as shewa and as Syriac syame. A bare `:` is read both ways, up to 32 readings per word. Hebrew writes the shewa reading. The syame reading is listed as one Hebrew cannot write. Pointed Hebrew's sheva reads as shewa only.
4. *Refused.*
   - `U` (šureq) and `O` (plene holem), and waw with holam in either direction, because CAL's spelling of their waw is not documented.
   - Dagesh or mapiq, qameṣ qaṭan, holam haser for vav, meteg, rafe, cantillation and Hebrew punctuation.
   - CAL's Syriac diacritics and all Syriac vowel signs (#422).
   - Transliteration vowels, and therefore the vowel-mark forms of D-033.
   
   Each refusal names the character, and none is dropped silently.
5. *Mandaic code.* CAL code read with `source` left out that has vowels and is also valid Mandaic code, such as `malka`, fails until `source` is named. Its `a`, `u` and `i` would otherwise be read as vowels when they may be Mandaic letters.
6. *Compatibility.* `cal_convert_to_code` and lexicon input are unchanged; `cal_convert_to_code` still refuses pointed Hebrew. Consonant-only conversion gives the same results as before.

**Consequences.** Vocalized CAL code and pointed Hebrew convert into each other locally, with no CAL request. Whatever the sources do not fix is refused, with a message that says why. Syriac and transliteration vowels need evidence that CAL-MCP does not have yet.

## D-036 — Dagesh, šureq, plene holem and CAL's final letters (#418, 2026-12-09)

**Context.** After D-035 most fully pointed words still failed: dagesh, `U`, `O`, CAL's `K M N` and the precomposed shin of CAL's own Hebrew were refused. R-112 pairs CAL's code and Hebrew for the same verses.

**Decision.**
1. `.` after a consonant is dagesh (U+05BC), between CAL code and Hebrew only. `U` and `O` are waw with dagesh and waw with holam, after a consonant without a vowel. `U` also stands at a word's start; CAL's pages show no `O` there (R-112), so it is refused in both directions.
2. A CAL-code word has two readings, not one per sign: Jewish Aramaic pointing throughout (shewa, dagesh) and Syriac diacritics throughout (syame, supralinear point). This replaces D-035's per-sign product and keeps its results.
3. `K M N` are read at the end of a word or compound part as `k m n`; CAL-code output keeps the capital it was given, output from other scripts is lower case. A capital inside a word fails. `cal_convert_to_code` is unchanged, because proper-noun lexicon keys keep CAL's capitals.
4. Pointed Hebrew output writes shin with its dot, as CAL's pointed Hebrew does; Hebrew presentation forms are read by canonical decomposition.
5. A holam on the letter before a bare waw is plene holem too, because ETCBC's texts encode it so (R-113). Both spellings read as `O`; Hebrew output uses CAL's. הוֹו, which has two readings, is refused. Hebrew output is written only if it reads back as the same code: `ow` and `Ow` before a bare waw would become `O`, and `w.` without a vowel would become `U`, so they are refused.
6. Still refused: a consonantal waw with holam, a waw with dagesh and no vowel after a vowel, `C`/`P` as finals, maqaf, sof pasuq and `:A` (#421), qameṣ qaṭan.

**Consequences.** CAL's pointed BA words convert both ways, except words with maqaf or sof pasuq. No CAL request at run time.

## D-037 — Script conversion converts running text and reports what it leaves out; refusal is an option (#420, #421, 2026-12-10)

**Context.** D-034 to D-036 refused the whole input when one sign had no rule. A verse with accents, or a sentence with a comma, gave nothing. The rule behind the refusals was that nothing is lost silently. A report keeps that rule and still gives the reader a result. The maintainer decided on 2026-12-10 that conversion is the default and refusal a strict option.

**Decision.**
1. *Convert what has a code, in both modes.* R-114 adds maqaf (`+`), sof pasuq and the Syriac end of paragraph (`%`), U+0702 (`,`), U+0703 (`;`) and syame (`:`, Syriac only). `:A` is read as ḥaṭef qameṣ; `:o` is written. Maqaf converts only in a word with a vowel code, because `+` is ṭeth in CAL's lexicon links.
2. *Leave out and report a sign without a form in the target.* `omitted_signs` describes each kind once, with character, name, reason and count; each word's `omitted` gives the places. Repeating the description in every word made the report of ten pointed verses written to Syriac 230 KB for 3 KB of text. `complete` is the summary a client checks.
3. *Never leave out a letter.* A word with a letter that cannot be read or written gets an `error` and no candidates; the others are converted. A sign that may stand for a letter makes the word unreadable too: an apostrophe in Roman text; `?`, `#`, `/` or a digit between letters; a parenthesis in transliteration, where a text that also has CAL code may mean `)` or `(`. A named transliteration source settles the last one if the parentheses are paired. If no word converts, the call fails.
4. *Never join two words.* Separators and quotation marks between letters, maqaf and the final punctuation end a word. Brackets and gershayim do not, because editions write them inside words. In CAL code `.` and `:` are points, so a full stop cannot be told from a dagesh; the docs say so.
5. *`strict=True` is the old behaviour.* The strict conversion is tried first in both modes, so a complete result is the same by construction, and word-by-word reading starts only where strict mode would refuse.
6. *Do not guess the code.* Roman text with a word in capitals only, as ETCBC and SEDRA write, needs `source`. `&` does not make such a word CAL code unless it stands first, because it is ETCBC's maqaf. Text that may be Mandaic code needs `source` too, whatever signs stand around it, and so does text in two scripts other than Roman.
7. *A point that Hebrew would read differently is left out, not written* (`hw.`, `kwol`), and so is the maqaf of a word that loses its only vowel that way (`wo+`). What is written reads back as the code without the reported signs.
8. *A sign that only some candidates have is reported*, with a reason that says which: `:` in `b:nay`, read as shewa or as syame.

**Rejected.** An argument that names the signs to drop: the caller would have to know them before the call. Passing unknown signs through into the output: CAL code gives `,`, `;`, `+` and `.` their own meanings.

**Consequences.** This replaces the refusals in D-034 (point 6), D-035 and D-036 (point 6) in the default mode; they hold in strict mode, except for the signs in point 1. `cal_convert_to_code` and the lexicon's input are unchanged and still refuse, because a query with a lost sign would ask CAL for another word. No CAL request at run time.

## D-038 — ETCBC's and SEDRA's ASCII codes are named sources, read through Unicode (#423, 2026-12-11)

**Context.** Researchers get words from ETCBC's corpora in an ASCII code whose characters also exist in CAL code with other values. D-037 refuses such text and offers nothing in its place. R-115 has the tables and the comparison with the corpora.

**Decision.**
1. *Three values of `source`*: `etcbc_hebrew`, `etcbc_syriac`, `sedra_ascii`. ETCBC's code has two because its points mean different things in Hebrew and Syriac.
2. *Named, never detected, never written.* `TPT` is a word in CAL code and in ETCBC's code, and nothing in the text decides. The refusal of capitals names the three values. It now also covers words split by `;`, words with ETCBC's maqaf `&`, and text of single capitals that CAL code does not have.
3. *Read through Unicode.* The code is transcribed with the corpus's own table, and the existing readers of Hebrew and Syriac text do the rest. So there is one set of rules for vowels, maqaf, omitted signs and strict mode, and the corpora's Unicode text is a complete test.
4. *The result speaks of the typed text.* `original` and every `index` refer to the ASCII code, and an omitted sign is shown as typed, with its Unicode name. A sign that the corpus's Unicode text lacks is named as a sign of the code. The markers that end a lexeme are refused before a letter, because two words would be joined.
5. *A sign that shows another code refuses the whole text*: Hebrew or Syriac characters, and ETCBC's `>` and `<` in SEDRA's code.
6. *`cal_convert_to_code` and the lexicon lookup do not read these codes.* Their input is CAL code, and a guess there would ask CAL for another word.

**Rejected.** One `etcbc` value that looks for a sign only one table has: most words have none. A `source` for the scrolls' `glypho` code: the DSS corpus has the same text in Unicode (`glyph`), and no need was shown. Direct tables from each code to CAL code: they would repeat the rules for vowels and punctuation.

**Consequences.** The result cannot show that the wrong one of the two ETCBC values was named; the tool page says so. No CAL request at run time. The tables are facts about the codes; no corpus text is kept beyond single words in tests.

## D-039 — Separate lexical identity from discovery (#428–431, 2026-12-23)

A known key selects exactly one entry through the existing cached client. When a query accompanies it, a matching converted spelling can bypass discovery. A different spelling needs browse evidence for the alias. Discovery remains bounded and exposes incompleteness independently of the result status. Continuations validate the original lookup prefix and use only the explicit cursor for navigation. Preserve the actual linked target separately from a numbered Targum analysis label. Shared key validation admits attested capital spellings only where the operation supports them. No additional request, paging, cache or persistence policy is introduced.

## D-040 — Read pointed Syriac CAL code as an explicit source (#422, 2026-12-23)

Use `syriac_cal_code` to resolve collisions with Jewish pointing. Read syame plus a verified vowel separately, reserve the soft point for stops, and distinguish internal vowel w_ from ambiguous standalone bound forms. Normalize dedicated hard and soft marks to CAL's Unicode spellings. Keep character positions for omission reports and reject a medial yodh reading if the point would silently move. Other targets continue to report unsupported points. No network use or change to Hebrew parsing.

## D-041 — Separate CAL JSON and HTML traffic (#442, 2026-12-25)

R-125 supersedes the provisional shared word-analysis spacing for the JSON API. Each client owns one key and allows at most 30 API starts per rolling 60 seconds with a two-second pacing target. Count actual starts including retries. Cache hits consume no slots. A request waits for the next slot, at most about two seconds behind the previous one; when 30 are already waiting or in flight, another fails locally. API requests of one client go one at a time. The wait precedes the shared concurrency slot and the per-attempt timeout, so waiting API calls do not hold up HTML pages. Keep HTML pacing and its rolling budget separate. Preserve shared concurrency, smoke budgets, HTTP 403/429 cooldown and key isolation. CAL applies limits per key across processes.

## D-042 — Preserve lexical and parsing identities (#439–441, 2026-12-25)

Validate KWIC headings against the requested scope and the corresponding lexical or parsing spelling. Do not substitute parsing keys in the outgoing form. Keep exact form summaries literal. Expose a dated local hint only for the token redirect verified in R-124, and omit it when a dialect result's forms already list that key, since the total includes it. Preserve all three spaced concordance selectors as link-only values. Never silently omit malformed rows.

## D-043 — CAL's KWIC JSON API as a separate key-required tool (#448, 2026-12-25)

`cal_kwic_api` calls `kwic_api.php` (R-127) and follows D-031: a separate tool, the user's own key, CAL's JSON passed on whole, no automatic fallback. Pacing is D-041's. The keyless KWIC tools stay as they are. What differs from word analysis:

- **What is checked.** The answer must name the requested lemma (CAL's `T`/`+` and `P`/`R`, `a`/`X`, `n`/`b` spellings count as the same key), the requested dialect or no text that was not asked for, the requested page with a list of `hits`, and a non-negative integer `total` that the hits do not contradict. An empty `scope` is accepted only for texts with a total of 0. Everything else is passed on, and `kwic` is never reinterpreted: `counts` are not summed, and `searched` keys are not declared synonyms.
- **One page per call.** Paging is always the caller's explicit choice, and the tool description tells the assistant to count first and ask before reading many pages. This keeps the no-bulk boundary.
- **Slow searches.** This path alone has a 30 s read and 35 s total timeout. A search that times out or loses its connection after it was sent is not retried and is reported as not retryable: it may still be running at CAL, and each one costs a unit. The same holds for HTTP 500, 502 and 504. Only a failed connection or HTTP 503 is retried once. Requests go one at a time, so a slow search holds up other CAL requests until it returns. After a cancelled or timed-out search CAL may still be working while the next request starts; API pacing is the only gap between them.
- **HTTP 400.** This path alone reads the body, because CAL's text says what was wrong with the search. It becomes an `invalid_input` error.
- **Scope refusal.** A key without the `kwic` scope gets 403. The D-029 pause applies unchanged, since the status does not tell a missing scope from a revoked key.
- **`source_url`** is CAL's concordance page for the lemma (`dKWIC.php`), where a person can start the search; `api_url` is the actual request.

0.6.0 releases the tool in `V06_PUBLIC_TOOLS`. The installed-wheel gate covers its no-key path; the keyed live check (`tests/test_kwic_api_live.py`) is repeated locally before each release.

- **Dialect codes.** The API refuses the one-digit ids `1`, `2` and `3` of `cal_kwic_dialects` (R-130). CAL-MCP explains this and does not translate them, because one such id covers several API codes.
- **Cancelled searches.** If a caller cancels a search, another caller waiting for the same one gets a non-retryable error instead of a second search.

## D-044 — CAL's collocation JSON API as a separate key-required tool (#454, 2026-12-25)

`cal_colloc_api` calls `colloc_api.php` (R-131), which finds two or three lemmas near one another. It follows D-043 in everything not named here; the shared part is `cal_mcp.api_search`, used by both tools.

- **Positions are lists.** `words` is a list of two or three lists of lemma keys. CAL-MCP checks each key and joins the alternatives with `|`, so callers do not write CAL's separator. A key repeated within one position is refused; the same key in two positions is allowed.
- **What is checked.** The answer must name the same lemmas in the same positions, in any order within a position, and the requested distance, word order, scope and page. The hits are passed on unchecked, including matches that join two verses.
- **No choice of words.** CAL-MCP does not turn an English word into lemmas. The tool description tells the assistant to find them with `cal_gloss_search` and to name the ones it used.
- **Longer timeout.** 50 s read and 55 s in total, because one search over all Syriac took 32 s. Other CAL requests wait meanwhile, as for D-043.
- **Scope.** The key needs `colloc`; the 403 message names it, and the key-request email asks for it.

0.6.0 releases the tool in `V06_PUBLIC_TOOLS`. The installed-wheel gate covers its no-key path, and `tests/test_colloc_api_live.py` is run locally before each release.

## D-045 — Shorter answers, and no silent arguments (#456, #460, 2026-12-26)

**Text pages.** On 15 pages already fetched, a token's `lexical_url` and `coordinate` took 60 to 78 % of the JSON. 4Q204 has 4,251 characters of text; the JSON had 123,306, and the SDK's indented text copy 186,548. `cal_text_page` now returns only `word_index` and `text` for a token: 43,953 characters. Nothing is lost, because the parser refuses a line whose tokens have different coordinates, so the line's `coordinate` holds for each of them. The short form is the default, since an assistant does not know in advance that it needs one. `include_token_links` returns the earlier form for existing consumers. `comment_url` stays: its presence tells which lines have comments. Full context and citation context are a few lines long and keep their links.

**Text copy.** The SDK writes a successful structured result a second time as indented JSON text. CAL-MCP writes that copy without whitespace. Both copies hold the same data. An error keeps its one readable line.

**Unknown arguments.** The SDK drops arguments a tool does not have and has no setting against it. `CalMCPServer` compares the names with the published schema before the SDK sees them, and sets `additionalProperties: false` in every input schema. The message names the unknown argument (cut to 40 characters, five names at most) and never its value.

## D-046 — The assistant chooses synonyms, not CAL-MCP (#470, 2026-12-26)

CAL often glosses a meaning with an older or broader word (R-138). `cal_gloss_search` says so in its description and, when five rows or fewer match, in `search_hint`. The advice is limited to two or three further searches.

CAL-MCP does not expand a query: a built-in thesaurus knows neither the question nor old dictionary English, and its choices could pass for CAL's. A semantic index would need a local copy of CAL's glosses, which the agreement with CAL excludes. A call with several words was considered and not added, because each word still costs one CAL request.

## D-047 — A text CAL could not search is not a text without the word (#478, 2026-12-27)

CAL now says for each requested text whether it was searched (R-140). In `cal_kwic_api` and `cal_colloc_api` the `status` is `not_searched` when the total is 0 and CAL gives a state for every requested text, none of them `searched`. A state CAL may add later counts as not searched. If at least one text was searched the status stays `no_hits`, and `text_status` in CAL's JSON shows which texts it covers. Without a usable `text_status`, as in dialect searches, nothing changes. This refines D-043 and D-044: CAL's JSON is still passed on whole.

`include_variants` is now `include_xrefs`, because the option concerns lemmas cross-referenced in the lexicon and not textual variants. CAL's parameter is `xrefs`. The old name is not kept as an alias: assistants read the schema on connecting, and the unknown-argument check (D-045) answers an old call with the accepted names.

## D-048 — Line analysis, tag browsing and the JLA dictionary (#474, #475, #476; 2026-12-31, revised 2027-01-01)

- **A line is a tool of its own.** `cal_line_analysis_api` calls `getlex_line_api.php` and follows D-031: the user's own key, CAL's JSON passed on whole with text beside the markup, no fallback. Only the line, the number of words and the order of the positions that words state are checked, and a gap in the numbers is allowed. A word of an unknown type, a `prose_comment` or an error must not fail the line, because CAL has charged for it. The opt-in live test checks the documented shape.
- **No repeat.** A line costs one unit per word, so it has the timeouts and the no-repeat rule of D-043. Pacing is D-041's.
- **`source_url`** is the public page of the line's first word, because the API address needs a key.
- **One page per call.** `cal_jla` and `cal_bibliography_tags` never follow a link. A further JLA page is returned as `next_continuation`, as in `cal_lexicon_browse`, with the same checks.
- **Strict HTML.** Between a page's header and footer, text or a link that fits none of the known places is `parser_drift`, so nothing is dropped silently.
- **JLA entries stay text.** They are returned as CAL's ordered lines. Structured senses would imply a correspondence with the full dictionary that CAL does not give.

The three tools are in `UNRELEASED_PUBLIC_TOOLS`. A release preparation must add them to the installed-wheel gate and run `tests/test_line_analysis_api_live.py` (five units).

## D-049 — CAL's Greek Bible as a separate key-required tool (#491, 2027-01-01)

`cal_greek_text_api` calls `text_api.php` (R-146) and follows D-031: the user's own key, CAL's JSON passed on whole, no fallback. Pacing is D-041's.

- **A reference, not a coordinate.** The caller gives a book, a chapter and an optional verse. CAL matches coordinates by prefix, so a short chapter number silently selects other chapters, and the layout differs by book. One table in `cal_mcp.greek_text_api` holds the layouts. Its numbers are Peshitta file numbers and not the Targum selector numbers of `cal_mcp.biblical`.
- **References CAL numbers otherwise.** Daniel 13, 14 and 3:91–100, Baruch 6, Malachi 4 and Esther 10:4–16:24 are refused before any request, with the place where CAL has the text, because CAL's 404 would look like a missing text.
- **At most a chapter per call.** The Letter of Jeremiah has no chapters and is read by verse. Whole books are not offered. CAL refuses most of them, and this keeps the no-bulk boundary.
- **What is checked.** The answer must name the requested coordinate, say whether it is truncated, and contain only lines of that coordinate. Everything else is passed on.
- **No alignment by CAL-MCP.** It does not pair, reorder or correct verses. The description and the guide warn that a shared coordinate does not prove correspondence.
- **Ordinary retries.** The reads took about a second, so the long timeout and the no-repeat rule of D-043 do not apply. A retry may use a second unit, as for word analysis.
- **`source_url`** is the API request, because CAL has no public page of the Greek. `greek_source` names the edition CAL used.

The tool is in `UNRELEASED_PUBLIC_TOOLS`. A release preparation must add its no-key case to the installed-wheel gate and run `tests/test_greek_text_api_live.py` (six units).

## D-050 — CAL's comparison of texts as a separate key-required tool (#497, 2027-01-02)

`cal_compare_api` calls `compare_api.php` (R-149) and follows D-031: the user's own key, CAL's JSON passed on whole, no fallback. Pacing is D-041's. `cal_targum_parallel` and `cal_syriac_peshitta_parallel` keep reading CAL's public pages, so they still work without a key.

- **CAL's coordinates, not book names.** The endpoint serves any related texts, so the caller gives coordinate beginnings taken from `cal_text_page`.
- **What is checked.** The texts and their order, the number of passages, each line's coordinate (with at most one further character) the order of the comparisons, and that each has `pairs` or `not_comparable`. Other fields and names are passed on, so that a renamed field does not lose an answer that used a unit; the opt-in live test checks the names.
- **`status`.** CAL answers a wrong text number with `missing` lines and HTTP 200. `not_compared` keeps that from reading as a result.
- **No repeat.** A large comparison takes several seconds, so it has the timeouts and the no-repeat rule of D-043, and CAL's reason for a 400 is quoted.
- **`source_url`** is the API request, because no public page shows the comparison.
