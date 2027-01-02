# Research: CAL-MCP feasibility and upstream interface

**Research snapshot:** 2026-09-03

This document records evidence used to design CAL-MCP. It is intentionally evidence-oriented rather than a product specification. When CAL changes materially, append a dated update instead of silently rewriting historical assumptions.

## R-001 — CAL's scholarly scope and live-data model

CAL describes itself as a text base covering Aramaic dialects from the 9th century BCE through the 13th century CE, with almost four million lexically parsed words, more than 40,000 headwords, more than 100,000 lexical citations, and electronic tools for analysis. CAL explicitly says the lexicon is a work in progress and asks scholarly citations to include the date on which data were retrieved.

Sources:

- https://cal.huc.edu/
- https://cal.huc.edu/info.html
- https://cal.huc.edu/main_index.html

**Implication:** CAL-MCP responses should expose retrieval timestamps and CAL source URLs. A local static mirror would also age differently from CAL's intended live-data model, which is another reason not to build one.

## R-002 — The public CAL surface is much broader than lemma lookup

CAL's current search page exposes:

- lexicon browsing;
- English gloss search;
- searching combinations of English words in citations;
- searching citations from texts not present in the online database;
- text browsing;
- text search by topic;
- Targum studies tools;
- Syriac studies tools;
- dictionary spelling collation;
- basic concordance for a single text;
- multi-text KWIC/concordance tools.

Sources:

- https://cal.huc.edu/searching/CAL_search_page.html
- https://cal.huc.edu/faq.html
- https://cal.huc.edu/cal_new_user_guide.html

**Implication:** a useful first release can focus on lexicon/text/concordance primitives, but “fully functional” should eventually cover the specialist Targum, Syriac, citation, and bibliography surfaces where they can be represented faithfully.

## R-003 — CAL already accepts multiple scholarly input representations

CAL documents access by root, canonical form, or complete inflected form. It also states that searches may use Roman transliteration, Unicode, Hebrew square script, or Syriac keyboards.

Source:

- https://cal.huc.edu/advantages.htm

**Implication:** CAL-MCP should not force agents to know one brittle ASCII syntax. It should expose deterministic input normalization and should preserve the original query alongside the normalized CAL query. The adapter must not invent linguistic normalization not supported by CAL.

## R-004 — Public server-side endpoints are observable, but no stable API contract has been found

Observed public interfaces include, among others:

- `browseSKEYheaders.php` — lexicon browsing;
- `cal_entry_web.php?lemma=...` — lexicon entry rendering;
- `oneentry.php?lemma=...` — full-entry/citation rendering;
- `getlex.php?coord=...&word=...` — lexical analysis from a text coordinate;
- `get_a_chapter.php?file=...` — text browser;
- concordance/KWIC handlers linked from entries and search pages.

Representative live pages:

- https://cal.huc.edu/browseSKEYheaders.php
- https://cal.huc.edu/cal_entry_web.php?lemma=br+N
- https://cal.huc.edu/getlex.php?coord=4400137054005&word=0
- https://cal.huc.edu/get_a_chapter.php?file=71026

The HTML pages expose rich structured relationships, but we have not found a published JSON/REST API specification, versioned schema, or compatibility promise for these endpoints.

**Implication:** endpoint URLs and HTML structure are adapter internals, not the public MCP contract. Each endpoint needs a parser behind typed models and fixture-based contract tests. Material upstream markup/schema changes should fail explicitly rather than produce silently incomplete results.

## R-005 — Automated-access policy is not explicitly documented

**Superseded 2026-12-04 by R-103:** CAL now publishes an Automated Access Policy.

As of this snapshot, review of CAL's current project pages, FAQ, search documentation, and public interface did not reveal a CAL-specific API policy, crawler policy, rate-limit policy, or explicit permission/prohibition for automated requests.

CAL does clearly intend broad scholarly use of its online tools and describes them as electronic tools for analyzing/manipulating the data. That does not by itself establish permission for corpus-wide harvesting or redistribution.

Sources reviewed:

- https://cal.huc.edu/
- https://cal.huc.edu/faq.html
- https://cal.huc.edu/info.html
- https://cal.huc.edu/advantages.htm

**Project policy derived from the current uncertainty:**

1. CAL-MCP performs user-initiated, bounded live queries only.
2. No corpus crawl, mirror, background indexing, or bulk extraction.
3. No CAL data is bundled with the package.
4. Caching may only reduce repeated identical/near-identical live requests and must remain bounded.
5. Concurrency and retries remain conservative.
6. If CAL publishes explicit machine-access guidance, update this research record and architecture decision before changing behavior.

This is an engineering policy for CAL-MCP, not a claim about CAL's legal rights or terms.

## R-006 — Provenance must be part of the public data model

CAL's request that scholarly citations include retrieval dates means provenance is user-visible functionality, not merely logging.

Every result type should be able to carry, when applicable:

- `source = "CAL"`;
- canonical/source URL used for the result;
- retrieval timestamp in an unambiguous timezone-aware format;
- CAL lemma key, coordinate, text/file identifier, or other upstream identifier;
- original query and normalized CAL query when normalization occurred;
- optional warnings when an upstream field could not be represented losslessly.

## R-007 — CAL's current UI links lexicon, corpus, and concordance concepts

The text browser lets a user click a word for lexical analysis, and CAL lexical entries link citations/context and concordance operations. This means the domain model should share stable concepts rather than expose each HTML form as an unrelated MCP tool.

Candidate shared models:

- `LemmaRef`
- `LexiconEntry`
- `Sense`
- `Citation`
- `TextRef`
- `Passage`
- `TokenAnalysis`
- `ConcordanceHit`
- `BibliographyRef`
- `Provenance`

These are adapter models only. They must preserve CAL distinctions and must not merge senses, dialect labels, or analyses merely for convenience.

## R-008 — Prior art: PSHAT contains CAL-oriented parsing utilities

The public `nsantacruz/PSHAT` repository contains `cal_tools.py` and code designed around CAL-format material. It is useful as historical prior art for CAL transliteration/record conventions and edge cases.

Repository:

- https://github.com/nsantacruz/PSHAT
- https://github.com/nsantacruz/PSHAT/blob/master/cal_tools.py

**Decision:** use it for research and test-case discovery only unless a later issue verifies license compatibility and identifies specific code worth reusing. Do not couple CAL-MCP to PSHAT or assume its corpus-dump workflow matches CAL's current website.

## R-009 — Prior art: Peshitta MCP demonstrates a nearby MCP interaction pattern

`Jossifresben/peshitta` provides an Aramaic/Syriac research application with MCP-facing operations such as root search, concordance, passage analysis, and citations.

Repository:

- https://github.com/Jossifresben/peshitta

It is useful for studying agent-facing granularity and MCP ergonomics in a nearby scholarly domain. Its data model and linguistic semantics are not CAL's and must not be imported as if they were.

## R-010 — Agora is downstream integration, not an architectural dependency

Agora's current contribution rules define Agora as a thin marketplace responsible for discovery, description, installation, launch/integration, compatibility metadata, and marketplace UX. Third-party domain behavior belongs upstream.

Relevant Agora files:

- https://github.com/alexsosn/Agora/blob/main/CONTRIBUTING.md
- https://github.com/alexsosn/Agora/blob/main/registry/plugins.yaml

Agora already represents remote-data MCP integrations such as Perseus, Sefaria, and SEDRA. The current registry supports local Python servers that query remote scholarly services as well as hosted MCP endpoints.

**Implication:** CAL-MCP should publish a normal standalone package/entry point and its own CAL-specific docs/skills/tests. After a stable release exists, Agora should only register how to discover/install/launch it and perform smoke-level integration verification.

## R-011 — Recommended transport posture

The core server should be transport-agnostic internally. For the first release:

- **stdio** is the required standalone transport because it is simple, local, and directly compatible with agent clients and Agora launch metadata;
- a network transport may be added later only if there is a concrete deployment/client requirement;
- CAL-MCP itself remains a local adapter even though its data source is remote;
- no hosted CAL-MCP service is required for v0.1.

This avoids introducing hosting, authentication, abuse prevention, and shared rate-limit concerns before they are necessary.

## R-012 — Parsing risk is the dominant implementation risk

The MCP protocol layer is conventional. The harder engineering problem is preserving CAL semantics while adapting undocumented, server-rendered pages that can evolve.

Risk controls:

- isolate each upstream surface in an endpoint adapter/parser;
- parse semantic anchors/relationships instead of relying only on layout position;
- retain small versioned fixtures with source URL and capture date;
- include malformed/missing/changed-element tests;
- fail explicitly on unexpected pages such as maintenance/error/login responses;
- keep normal CI offline;
- run very small opt-in/scheduled live smoke tests after release to detect drift.

## R-013 — Lexicon entries use recursive outline numbering and multi-link citation rows

**Rechecked:** 2026-09-04.

The current `br N` lexicon entry demonstrates two parser-relevant structures that are not safely representable by a one-level parenthetical model or by splitting a rendered citation line independently for each link.

The sense outline includes a top-level sense followed by repeated parenthetical numbering at several nested levels. In the current entry, the sequence under top-level sense 2 includes `(1)` → `(1)` → `(1)`, followed by sibling `(2)` at the deepest active level. The semantic hierarchy therefore has paths equivalent to `2`, `2.1`, `2.1.1`, `2.1.1.1`, then `2.1.1.2`; repeated `(1)` labels cannot be flattened without losing CAL's distinctions.

The same entry also renders more than one linked citation reference on a single semantic row. Citation text must therefore be segmented between the positions of adjacent citation anchors. Taking the entire suffix after each link causes the first citation to absorb later references and their text.

Source:

- https://cal.huc.edu/cal_entry_web.php?lemma=br+N

A deliberately reduced fixture recording these relationships is kept as `tests/fixtures/cal/entry_br_nested.html`; it is not an archived CAL page.

**Implication:** the lexicon parser maintains recursive sense paths from the observed outline sequence, treats inconsistent parenthetical numbering as parser drift rather than guessing, and partitions multi-link citation rows by ordered anchor boundaries.

## R-014 — Current lexicon display shapes are broader than the first fixtures

**Rechecked:** 2026-09-04.

A second review against current CAL pages found several structures that a faithful lexicon adapter cannot reduce to the narrow vocabulary present in the initial `br`/`nmy` fixtures.

CAL's full lexicon browser explicitly accepts CAL code, Unicode transliteration, Unicode Hebrew, and Unicode Syriac. Its character table distinguishes Hebrew shin/sin (`ש` / `שׂ`) and maps Syriac `ܧ` to transliterated `ṗ`; it also documents the space-bar equivalent of CAL `@` in combinations.

CAL's lexical display uses an open set of part-of-speech abbreviations. Current pages/search results include forms such as `interj.`, `adv./conj.`, `nom.ag.`, `v.n.`, and stem-qualified variants rather than only the noun/verb/adverb labels present in the first fixtures. Treating POS as a small closed local enum would reject valid current entries.

CAL publishes dialect codes including subcodes such as `BA-Da`, `BA-Ez`, `OfA-Egypt`, `OfA-Pers`, and `OfA-West`; current entry pages also render human-readable names such as `Common Aramaic`, `Nabatean`, `Palmyrene`, and `Qumran`. Dialect recognition therefore must preserve documented codes/display labels without using capitalization as a generic dialect heuristic.

Finally, current `br N` citation rows can mix plain, unlinked citation fragments with linked citation anchors. The rendered citation-count marker counts both forms. When CAL does not provide a link or a safely separable structured reference for a fragment, the adapter can preserve the rendered fragment as citation text but must not invent a reference or URL. The count marker provides a fail-safe check against silently losing such fragments.

Sources:

- https://cal.huc.edu/searching/fullbrowser.html
- https://cal.huc.edu/Cal_dialect_codes.html
- https://cal.huc.edu/lexical.help.html
- https://cal.huc.edu/cal_entry_web.php?lemma=br+N

**Implication:** the lexicon parser does not use a closed POS whitelist; it recognizes CAL-style abbreviation tokens while preserving their exact text. Dialect matching is based on documented CAL codes/display labels and only after a sense definition has been established. Script comparison preserves the browser's shin/sin and Syriac `ܧ` distinctions. Mixed linked/plain citation rows retain all counted fragments, using nullable adapter `reference`/`url` fields when upstream markup does not supply them.

## R-015 — English gloss and citation-text searches are distinct bounded POST surfaces

**Rechecked:** 2026-09-04.

A bounded form audit confirmed the current request contracts instead of inferring them from result URLs. English gloss search submits `POST /newsearchmngs.php` with the English search string in `English` and CAL's primary/all-glosses radio value in `secondary` (`""` or `"true"`). English citation-text search submits `POST /searchcits.php` with the search string in `English`.

The current gloss result surface renders ordered linked CAL lemma headers followed by gloss text. A bounded `camel#` all-glosses probe produced 10 parsed matches; the production parser identified `bwkty N` / `bactrian camel` as the first result. The current citation-text result surface renders repeated lemma header → lexical context → citation rows, with citation reference, source-language text, and English translation separated in the rendered row. A bounded `camel` probe produced 154 parsed hits; the production parser identified the first as lemma `)w c`, reference `OS MkSin10:25`, with both source text and English translation present.

The same audit established CAL's explicit empty-result messages: `There are no glosses with the word: ...` and `There are no citations with the word: ...`. CAL's citation-search instructions accept one to three English words. They also describe upstream exceptions/behavior for very common short words; that behavior should remain CAL's responsibility rather than becoming an independently maintained CAL-MCP stop-word list.

No page number, next-page link, continuation token, or other stable continuation control was exposed by the representative current gloss or citation result pages inspected in this audit. The citation example was still a single response of roughly 80 KB. Absence from these representative pages is not proof that CAL can never paginate; it is evidence that CAL-MCP must not invent a continuation contract before one is actually observed and tested.

Sources:

- https://cal.huc.edu/searching/englishnew.html
- https://cal.huc.edu/searching/srchcits.html
- https://cal.huc.edu/searching/CAL_search_page.html

The form/result inspection and production-parser smoke were deliberately tiny, branch-only live checks. The temporary workflows were deleted after use; normal CI remains offline and fixture-driven.

**Implication:** CAL-MCP exposes gloss search and citation-text search as two typed tools, each performing exactly one bounded CAL POST per call. It preserves CAL order and distinctions, does not fetch returned lexicon entries automatically, does not rerank/deduplicate citation hits, and does not invent pagination. Response size remains bounded by the shared HTTP safety limit. Endpoint/form names remain adapter internals rather than MCP parameters.

## R-016 — Current text discovery and page navigation are explicit bounded surfaces

**Rechecked:** 2026-09-04.

A bounded live audit of CAL's current text interfaces confirmed three distinct operations rather than one implicit corpus browser.

The topic-search form at `searching/searchtopic.html` submits `POST /newsearchtxts.php` with the query in form field `search`. A `Tel Dan` probe returned a text link to `get_a_chapter.php` carrying CAL file identifier `13250`; the rendered row also supplied the text label/description. CAL currently renders the explicit empty-search message `There are no files associated with the search term ...`, so an intro/result page lacking both a text link and that marker is parser drift rather than a safe empty result.

Text browsing uses CAL file identifiers and, where CAL exposes subdivisions, separate subtext/category navigation identifiers. The root text menu and `showsubtexts.php?subtext=...` surface expose those identifiers in links; CAL-MCP should preserve them as opaque strings, not decode their digits into a locally invented taxonomy.

The current `get_a_chapter.php` text browser uses a zero-based internal `page` parameter even though the page displayed to the researcher is one-based. In a bounded check of file `71026`, upstream `page=0` rendered `Page 1 of 50 (2413 lines total)` and upstream `page=1` rendered Page 2. The page also exposed explicit next-page links plus a `page=all` “show all” link. `show all` is unsuitable for the adapter's bounded-request policy and therefore must not become a public MCP option.

CAL text rows expose lexical-analysis links such as `bablex.php?coord=...&word=...`. These provide a machine line coordinate plus a zero-based word position. Some rows additionally expose a `comment.php?coord=...` anchor whose rendered text is a human-readable manuscript/page/side/line locator. Those relationships can be preserved without calling the lexical-analysis endpoint; token analysis remains a separate explicit operation.

Not every valid text is paginated. The current Tel Dan page for file `13250` renders text lines and lexical links without a `Page X of Y` marker. CAL-MCP must therefore leave page-count/total/previous/next metadata nullable instead of fabricating values. Conversely, a nonexistent file/subtext selection currently returns HTTP 200 with the explicit message `NO LINES FOR ... ARE CURRENTLY STORED`; that is a recognizable missing-text state, distinct from network/content failure and from unknown successful markup.

Sources:

- https://cal.huc.edu/newtextmenu.html
- https://cal.huc.edu/searching/searchtopic.html
- https://cal.huc.edu/newsearchtxts.php
- https://cal.huc.edu/showsubtexts.php?subtext=3
- https://cal.huc.edu/get_a_chapter.php?file=71026
- https://cal.huc.edu/get_a_chapter.php?file=13250

The form, pagination, missing-text, and empty-search inspections were deliberately tiny branch-only live probes. The temporary workflows were deleted immediately after the evidence was recorded; normal CI remains offline and uses reduced fixtures.

**Implication:** CAL-MCP exposes three text primitives: one explicit catalogue level, one topic-search request, and one normal text page. Each public call performs exactly one CAL request. Category expansion and page traversal are caller-controlled; no recursive catalogue walk, automatic next-page request, `show all`, token lookup, background indexing, or local corpus mirror is introduced. Public pages are one-based, while CAL's current internal page parameter remains adapter-private. CAL file/subtext/category identifiers and machine/display coordinates are preserved with provenance but are not advertised as permanent CAL-MCP identifiers.

## R-017 — Current Targum Studies surface mixes specialist comparison with existing text/KWIC primitives

**Rechecked:** 2026-09-05.

A bounded live audit of CAL's Targum Studies module established three specialist result families plus one navigation path that already composes with CAL-MCP's general text browser.

The parallel verse form submits one biblical book/chapter/verse to `showtargum.php`, with optional Peshitta and Samaritan checkboxes. The current selector contains 36 exact CAL book labels/values. A Gen 1:1 request returned MT plus ordered CAL-labelled readings including Onqelos, Pseudo Jonathan, Neofiti, Fragment Targum material, and optional Peshitta. Source-name links lead directly to CAL's ordinary `get_a_chapter.php` text pages, so a separate single-Targum MCP browser would duplicate the already implemented text interface. A nonexistent coordinate such as Gen 1:99 returns HTTP 200 with CAL's explicit `error in coordinate` marker; this is a passage-not-found state.

The Targum concordance submits one CAL lemma/POS to `showtargumKWIC.php`. `klb N` returned an ordered source/count table totaling 59 examples across named Targum groups. A nonexistent structurally valid lemma returned the same complete table with every count zero and `total examples: 0`, establishing a valid empty-result shape rather than an error page. Source rows link to the existing CAL KWIC family and should remain explicit navigation metadata rather than trigger hidden follow-up requests.

The Hebrew-reflex module studies which Aramaic lemmas translate a selected MT Hebrew lemma. CAL currently exposes usable Onqelos and Neofiti workflows while Pseudo-Jonathan is explicitly marked `(under development)`. The source-specific letter pages expose vocalized Hebrew lemma labels plus opaque numeric `R1` identifiers. MT ID `1751` (`מַעֲקֶה`) returned Onqelos `תיק #2 N` with frequency 2 and Neofiti `גיפוף N` / `סייג N` with frequency 1 each. A deliberately invalid MT ID returned a broad frequency list under an empty `Onkelos correspondences to` heading, so a faithful adapter must validate the semantic heading instead of trusting apparently well-formed rows.

Sources:

- https://cal.huc.edu/searching/targumsearch.html
- https://cal.huc.edu/searching/targum_concordance.html
- https://cal.huc.edu/targumicpairsearch.htm
- https://cal.huc.edu/Olemmaselect.htm
- https://cal.huc.edu/Omtlemmas/memMTlemma.html
- https://cal.huc.edu/mtlemmas/memMTlemma.html
- bounded branch-only form/result/edge-case probes recorded in `docs/research/issue-10-targum.md`

**Implication:** issue #10 should add specialist one-request operations for parallel verse comparison, Targum-specific concordance counts, MT Hebrew lemma discovery, and Onqelos/Neofiti reflex lookup. Full source browsing and detailed KWIC remain compositions through existing tools. Version labels/order, Unicode text, opaque MT IDs, zero-count results, and explicit coordinate errors must be preserved without harmonization or hidden traversal.

## Open research questions

These should be answered by implementation tickets rather than guessed globally:

1. What is the canonical endpoint and parameter model for basic and advanced KWIC/concordance?
2. Which dialect identifiers are stable machine values versus display labels?
3. Do specialist text/module surfaces use pagination or coordinate shapes that differ materially from the general text browser?
4. Does CAL document any stronger stability guarantee for file/subtext/category identifiers than is observable from the current public links?
5. Which Syriac operations compose cleanly into general tools and which deserve specialist tools?
6. Does the bibliography interface expose stable query parameters suitable for typed search?
7. What minimal cache policy gives useful duplicate-request suppression without retaining a meaningful CAL dataset?
8. Does CAL expose `robots.txt` or future machine-access guidance that should alter request policy?
9. What subset of upstream HTML can be kept as test fixtures while respecting copyright and avoiding unnecessary CAL content retention?

## Research update procedure

When new evidence changes an assumption:

1. add a dated `R-xxx` entry or dated amendment;
2. link the exact upstream page, captured fixture provenance, or upstream communication;
3. state the implementation/architecture consequence;
4. update `wiki/decisions.md` if a durable project decision changes;
5. update affected tickets/acceptance criteria before implementation continues.

## R-060 — Lexicon browse cross-references are rows, not target-entry aliases

**Rechecked:** 2026-10-04; issue #175. Final installed-stdio acceptance: run `37220555515`.

Current CAL browse pages interleave ordinary lemma rows with arrow cross-references. Bounded live
probes confirmed independent redirect families under `$l` and `by`. The browse page already
contains the rendered left-hand source text and an exact linked target lemma key; no entry fetch is
needed. At the pre-#175 research base, the parser converted the left-hand text into `LemmaRef.aliases`
and returned the target as an ordinary browse entry, erasing the row type.

The same research also isolated a separate current parser drift: `$lh N` is rendered as
`šlh n.f.?`, and the shared lemma-header parser rejects the uncertainty marker even on a
non-arrow row. That blocker was repaired separately in #222 and is present on this branch.

**Implication:** the public browse result uses an ordered typed row model that preserves the
displayed source plus validated target lemma key without fetching or merging the target. Final
`$l` / Syriac / `by` acceptance passed on top of merged #222. Detailed evidence:
`docs/research/issue-175-lexicon-browse-crossrefs.md`.


## R-069 — CAL shows verb roots in uppercase on browse and gloss rows

**Rechecked:** 2026-10-09; issue #240. One bounded GET (browse `ktb`), plus 1587 earlier browse and
gloss rows.

Every verb row (lemma key ending ` V`) has an all-uppercase headword (`KTB`, `ˁHR, ˀHR`, `ḤŠL`);
no other row does, although some non-verb headwords contain a case-significant uppercase letter
(`qmPy`). The exact entry shows the verb in lowercase. Lookup's case-sensitive matching therefore
never offered verbs (`)mr` → nouns only).

**Implication:** for verb rows only, also match the lowercase form of an all-uppercase headword;
keep CAL's display form in output. Detailed evidence: `docs/research/issue-240-verb-lookup-case.md`.

## R-084 — CAL's primary-gloss index omits lemmas whose displayed gloss starts with the word

**Rechecked:** 2026-10-10; issue #268.

`newsearchmngs.php` for `word#` returns 10 rows on the primary index, none of them `mlh N`
("word, speech; thing"); with all glosses it returns 41 rows, `mlh N` at row 20. The
reverse-gloss smoke for Peshitta John 1:1–4 found the same for `hand#` (`yd N`), `without#`
(`bl(d p`), `all#` (`kl N`) and `with#` (`lwt p`, row 70 of 167). `also#` misses `)p c` in both
modes; `even#` finds it. The adapter output matched CAL's raw pages, so this is CAL's index
semantics. Rows follow the Aramaic alphabetical order of lemma keys (`)`, `b`, `d`, `x`, `+`, `y`, …), not a ranking. Evidence: 2 POSTs on 2026-10-10
(project User-Agent) plus the earlier smoke run.

**Implication:** documentation only. Recommend `all_glosses=true` for English-to-lemma lookup and
say results are unranked. Keep the default, add no reranking and no automatic second request.
## R-085 — A text-search label can contain ": " inside parentheses

**Rechecked:** 2026-10-10; issue #284.

The `John` text search renders file `64550` as `JElet (Jacob of Edessa: Letter to John the
Stylite of Litarab): Text as per Karl-Erik Rignell, …`. The label/description separator is the
first `": "` outside parentheses; the one inside the parenthesised title belongs to the label.
Across every text-search fixture and the captured live pages (John, Hebrew, Palmyrene and
probes), this is the only row whose split changes. Evidence: the 2026-10-10 `John` search
captured for R-083 (no new request).

**Implication:** split at the first `": "` at parenthesis depth zero. If the row's parentheses
do not balance, in count or in order, keep the first-`": "` split rather than guess. Reduced
fixture: `text_search_john_parenthesized_label_current.html`.

## R-083 — Text search returns CPA catalogue nodes with `cset=C` and letter-suffixed ids

**Rechecked:** 2026-10-10; issue #263.

`newsearchtxts.php` (search `John`) returns 34 rows. Fifteen are CPA catalogue nodes linked as
`showsubtexts.php?subtext=<id>&cset=C`: 13 letter-suffixed (`5500056125a` … `5500056233a`) and
two decimal (`55400122`, `55422056`). `cset=C` appears on no other row. Every id is an observed
subdivided CPA file (`55000`, `55400`, `55422`) followed by a subtext: `showsubtexts.php?subtext=5500056125a`
lists exactly one text, `get_a_chapter.php?file=55000&sub=56125a&cset=C` ("John 13:15-16:9
Cambridge TS"), and its "View in" toggle names the suffix-less `5500056125`. CAL-MCP rejected
`cset=C`, so the whole search failed as parser drift, and `cal_text_catalogue` rejected the
suffixed id. The search row label/description separator is `": "`; labels such as `John
13:15-16:9 Cambridge TS` contain bare colons and were truncated to `John 13`. Evidence: 4 GETs/POSTs
(2026-10-10, project User-Agent).

**Implication:** accept `cset=C` only on identifiers formed from an observed subdivided CPA file
plus a subtext in the D-016 grammar; return them whole as `category_id` for
`cal_text_catalogue`, which accepts the same shape and treats the suffix-less toggle as the
page's own. Never split the id. Split search labels only at a colon followed by whitespace or
the end of the row. Reduced fixtures: `text_search_john_cpa_nodes_current.html`,
`text_catalogue_cpa_5500056125a_node_current.html`.

## R-082 — Catalogue pages render a script toggle that names the same node

**Rechecked:** 2026-10-10; issue #264.

`showsubtexts.php?subtext=62043` (P Jn) and `…?subtext=55400122` (a CPA node returned by
text search) open with `div.script-toggle`, whose links are `showsubtexts.php?subtext=<same
node>&script=<S|R|U|C>`, labelled `Syriac`/`Roman` and `Serto`/`CPA`. `cal_text_catalogue`
returned them as self-referential `categories`, which invited a wasted, looping follow-up.
Evidence: 2 GETs (2026-10-10, project User-Agent) plus the earlier P Mt catalogue in the E2E
smoke.

**Implication:** a catalogue link to the page's own node with exactly `subtext` and a
single-capital `script` selector is navigation and is not returned. Other `showsubtexts.php`
links keep their existing handling. Reduced fixtures: `text_catalogue_62043_script_toggle_current.html`,
`text_catalogue_cpa_55400122_script_toggle_current.html`.

## R-079 — Numeral pronunciations carry gender labels inside the parentheses

**Rechecked:** 2026-10-10; issue #267.

CAL renders numerals' pronunciation with gender labels: `ḥd ˁsr (m. ḥəḏaˁsar, f. ḥəḏaˁesrē)
<pos>num.</pos>` ("eleven", `xd@(sr b`) and `try ˁsr, trty ˁsry (m. təre(n)ˁsar, f. tartaˁesrē)
<pos>num.</pos>` ("twelve", `try@(sr b`, with a nested `(n)`). The header grammar took the first
POS-shaped token, `f.` inside the parentheses, as the part of speech, so the marked `num.`
contradicted it. Every page listing such a row failed: `cal_gloss_search("even#",
all_glosses=true)`, and `cal_lexicon_browse("xd")` together with every lookup that browses `xd`.
Evidence: 5 GETs/POSTs (2026-10-10, project User-Agent).

**Implication:** a POS token may not start inside a parenthesized group. The pronunciation splits
off as before and is kept verbatim (`m. ḥəḏaˁsar, f. ḥəḏaˁesrē`), with no gendered fields.
Tokens that merely contain a group (`n.m.(f.)`, R-062) are unaffected. An unclosed group yields
no POS, and a header POS contradicting CAL's `<pos>` still fails closed. Reduced fixtures:
`search_gloss_even_numeral_current.html`, `browse_xd_numeral_current.html`.

## R-078 — CAL's biblical book selector still lists the same 36 labels

**Rechecked:** 2026-10-10; issue #260.

One GET of `searching/peshsearch.html` found 36 `bookname` options. Their labels and two-digit
values equal `_BOOK_IDS` exactly, in CAL's order (`Gen`, `Exod`, `Levit`, `Numb`, `Deut`, …,
`Esther`), and they are the same labels `cal_targum_parallel` uses (R-044). The E2E smoke showed
that callers guess full names (`Genesis`) or New Testament books (`Matthew`).

**Implication:** both parallel tools publish the labels as a JSON-schema `enum` generated from the
same table. The local error lists every accepted label. Runtime validation is unchanged.

## R-077 — CAL text search rejects or rewrites some query characters and echoes its real term

**Rechecked:** 2026-10-10; issue #259.

`POST newsearchtxts.php` drops characters it does not search on, then echoes the term it used:
`Aḥiqar` → `CAL search for texts like: Aiqar.` (no files); `Tel-Dan` → `TelDan` (no files).
`Tel Dan` echoes unchanged, so the echo preserves case and spaces. When nothing searchable
remains (`מלכא`, `!!!`), CAL renders only `"" is not a valid search string`. Before this change,
CAL-MCP reported that rejection as `parser_drift` and returned rewritten terms' (empty) results
under the caller's original query. Evidence: 3 bounded POSTs (2026-10-10, project User-Agent)
plus the E2E smoke's Hebrew query.

**Implication:** the text-search parser requires CAL's heading echo (and the no-files echo, when
present) to equal the submitted query. A differing echo or CAL's explicit rejection is a typed
`invalid_input` error (`upstream_reached: true`) naming CAL's term. No local character-class rule is invented, because
CAL's accepted set is undocumented. Reduced fixtures: `text_search_rejected_non_ascii_current.html`,
`text_search_stripped_echo_current.html`.

## R-076 — Ginza Rabba subtext rows link the parent file's information

**Rechecked:** 2026-10-10; issue #256.

`showsubtexts.php?subtext=74410` (Ginza Rabba, Right Side) renders one group with 395 rows,
`page 1`…`page 395`, each routed `get_a_chapter.php?file=74410&sub=NNN&cset=J`. Every row's
info link, and the group header's, is `get_file_info.php?coord=74410&return=…`, naming the
parent file. The subdivided controls `74401`, `74421` and `74430` use per-row coordinates
(`7440111`, `74421103`, `744301`). The info link is validated metadata and is not part of
`TextRef`. Evidence: the page captured once during the 2026-10-10 E2E smoke.

**Implication:** a Mandaic subtext row's info coordinate may be `file_id + subtext_id` or exactly
`file_id`. Anything else still fails closed. Reduced fixture:
`text_catalogue_mandaic_74410_parent_info_current.html`.

## R-075 — Bibliography-by-lemma echoes `$` and `(` backslash-escaped

**Rechecked:** 2026-10-10; issue #257.

`getbiblemma.php?myauthor=<key>` renders `<h1>CAL Bibliography for <echo></h1>`. When there is
no data it also renders `NO data FOR <echo> ARE CURRENTLY STORED`. In the echo, CAL prefixes
every `$` and `(` with a backslash and leaves other key characters unchanged. Observed:
`$lm N` → `\$lm N`, `y$b V` → `y\$b V`, `(bd V` → `\(bd V` (2 records, each linking back to
the unescaped `(bd V`), `b(l N` → `b\(l N`, `&b( V` → `&amp;b\( V`. Unchanged: `)b N`,
`ml#2 N`, `byt@mlkw N`, `mlk N`. CAL's lookup itself is unaffected (escaped `(bd V` still
returns records). Before this fix, every lemma key with shin or ʿayin failed as `parser_drift`.
Evidence: 9 single GETs (2026-10-10, project User-Agent), plus the E2E smoke observation.

**Implication:** for lemma queries only, the heading may equal the submitted key or that key
with exactly `$`→`\$` and `(`→`\(` applied. `query` and provenance keep the canonical key, and
`heading` stays CAL's literal text. Author and keyword routes keep the exact-echo check
(no escaping evidence). Reduced fixtures: `bibliography_lemma_ayin_escaped_current.html`,
`bibliography_lemma_shin_escaped_empty_current.html`.

## R-074 — KWIC hits use letter-bearing subtexts and target coordinates

**Rechecked:** 2026-10-10; issue #253.

Current one-dialect KWIC pages link many hits with letters in their selectors. For `mlk N`, all
357 Imperial Aramaic hits (`texts=2`) and all 92 Old Aramaic hits (`texts=1`) satisfy
`target.startswith(file + sub)`. Observed shapes are `sub` letters-only (`AR`), letters+digits
(`C01`), digits+letter (`9A`), digits, or empty. Tails are digits, digits+letters+digits, or
letters+digits. Examples: `file=23350&sub=AR&target=23350AR201`,
`file=27351&sub=C01&target=27351C01R101`, `file=22352&sub=12&target=2235212A1`,
`file=13200&sub=202&target=13200202a01`. More than half of the Old Aramaic hits use a
letter-bearing target. JBA (`texts=71`) also failed on non-decimal targets but was not captured.

Two bounded full-context GETs confirmed that CAL serves these selectors exactly as linked
(`23350/AR/23350AR201` and `22352/12/2235212A1`). Rows carry letter-bearing `getlex.php` and
`comment.php` coordinates, display labels such as `A.R2:01` and `12A1`, and the bare-file
info link (as in R-047). Rows around the target can belong to other line groups of the same
file (`2235201A1` beside target `2235212A1`), so they share only the file-id prefix with it.
Evidence came from the 2026-10-10 E2E smoke plus those two requests (project User-Agent).

An independent review of the change made one more bounded GET: for a missing letter-bearing target, CAL prints its usual
not-found paragraph, `Target coordinate <b>23350AR999</b> not found.`, so the not-found marker
accepts the same opaque coordinate shape.

**Implication:** see D-023. Reduced fixtures: `kwic_dialect_mlk_2_alphanumeric_current.html`,
`kwic_full_context_22352_12_alphanumeric_current.html`, `kwic_full_context_23350_ar_letter_subtext_current.html`.

## R-073 — CAL uses charset `T` (Unicode transliteration) on KWIC and text-search links

**Rechecked:** 2026-10-10; issue #254.

Current CAL emits a fifth charset selector, `T`, alongside `R`, `H`, `S` and `U`. On
`show1dialectKWIC.php?lemma=mlk&pos=N&texts=1` (Old Aramaic), all 92 hit links carry `cset=T`
(for example `get_a_kwicchapter.php?file=11200&sub=2&cset=T&target=11200206`). The Palmyrene
text-search results (`newsearchtxts.php`, search `Palmyr`) link `showsubtexts.php?subtext=41201&cset=T`.
One full-context GET with `cset=T` returned HTTP 200 with ordinary file-info, comment and
`getlex.php` token rows, rendered in Unicode transliteration (`mrʾ`, `hdysʿy`, `ḥ`, `ṭ`). The
page offers "View in Cal Code" (`R`), Syriac and Hebrew alternatives, so `T` is a distinct
rendering, not an alias. Evidence came from the 2026-10-10 E2E smoke plus that one bounded
full-context request (project User-Agent).

**Implication:** `T` joins the accepted KWIC hit, full-context and non-Mandaic text-search
`cset` values and is preserved exactly. It is never mapped to `R`. Other unknown letters
still fail closed. Reduced fixtures: `kwic_dialect_mlk_1_charset_t_current.html`,
`kwic_full_context_fakh_11200_2_charset_t_current.html`, `text_search_palmyr_charset_t_current.html`.
Old Aramaic dialect KWIC also needs alphanumeric target coordinates (#253).

## R-072 — Peshitta Matthew's concordance links a key with capital `C`

**Rechecked:** 2026-10-10; issue #255.

`newconcord.php?text=62040&cset=S` (P Mt) has 1375 lemma rows. Exactly one key fails CAL-MCP's
returned-key check: the proper noun `prC PN` (Perez), which carries an undocumented capital `C`.
Because of that one row, `cal_text_concordance("62040")` failed as `parser_drift`. The earlier
report in #255 named keys with a trailing `_` (`b_ p`, `dyl_ P`, `l_ p`). Those were a regex
artefact of the E2E smoke: such keys already validate. One concordance GET (2026-10-10, project
User-Agent), made during the E2E smoke, is the evidence.

**Implication:** extend R-045's observed returned-key capitals from `K`/`M` to `C`/`K`/`M`.
The key is kept verbatim. As with `bwlbrK PN`, the KWIC tools still reject it as input and point
to the row's `kwic_url`, and any other undocumented capital still fails closed. Reduced fixture:
`text_concordance_62040_capital_c_current.html`.

## R-071 — Current lexicon browse reports an empty prefix as "There are no headwords beginning with"

**Rechecked:** 2026-10-10; issue #252.

For a `first3` prefix with no headwords, `browseSKEYheaders.php` now answers HTTP 200 with its
normal JUMP TO chrome and a results table whose only text is `There are no headwords beginning
with: <prefix>`. None of the older no-match phrases appears. The echo is CAL code even when the
submitted prefix was Hebrew or Syriac: `first3="קקק"` and `first3="ܩܩܩ"` both echo `qqq`, and
`first3="&lm"` echoes the raw `&lm`. Because bare Hebrew `ש` expands to both `$` and `&`, and
most `&` prefixes are empty, every ש-initial Hebrew lookup used to fail as `parser_drift`
(found by the 2026-10-10 E2E smoke, `docs/research/release-e2e-smoke-2026-10-10.md`).

Five single browse GETs, made through `CalHttpClient` with the project User-Agent, established
this (`qqq`, `&lm` twice, `קקק`, `ܩܩܩ`). Reduced fixtures: `browse_no_headwords_*_current.html`.

The base recognition of the marker landed separately in #265 (`docs/research/issue-252-lexicon-explicit-empty.md`).
That version required the echo to equal the submitted `first3` exactly, so Hebrew/Syriac prefixes
still failed. This entry adds the CAL-code echo evidence.

**Implication:** both lexicon browse parsers treat the marker as an explicit no-match only when it
is the sole text of its line, appears once, accompanies no browse rows, and echoes the submitted
prefix or that prefix's single deterministic CAL-code conversion. Any other shape remains
`parser_drift`. Lookup then returns `not_found` (or resolves via another candidate prefix), and
`cal_lexicon_browse` returns an empty page with no continuation. Request counts are unchanged.

## R-070 — Release smoke must validate stdio MCP and enforce actual transport attempts

**Rechecked:** 2026-10-10; issue #157.

`release.yml` and the weekly `live-smoke.yml` currently run eight representative Python
service calls through `cal_mcp.live_smoke`, not the installed `cal-mcp` stdio endpoint.
The current nine-request limiter wraps `CalHttpClient.fetch` in that direct-service process;
it does not cover public tool schemas, structured MCP errors or result serialization. The
artifact verifier lists tools over stdio but does not invoke representative live operations.

An MCP driver in a *separate* process cannot safely equate a tool call to one CAL request:
services can use multiple requests, retries are attempts, and cache hits make none. Therefore
the replacement smoke needs an opt-in **server-side hard cap on actual transport attempts**,
configured at startup and enforced before each outbound request, along with sequential
MCP calls, schema/provenance validation, and aggregated failure classification.

The same single suite must serve tag release and scheduled/manual smoke; stacking its proposed
25-attempt budget on top of the old nine-request suite would exceed the intended CAL load.
The proposed D-022 decision must be reviewed before this policy is implemented.

Detailed offline research: `docs/research/issue-157-installed-stdio-live-smoke.md`.
No CAL requests were made during this repository audit.

## R-068 — Current verb entries mark stem headings in `div.stem-header` and stem summaries in `span.stem-tag`

**Rechecked:** 2026-10-09; issue #237. One bounded GET (`ktb V`), plus the #224 `)mr V` and #228
`(hr V` captures.

Each stem begins with a `div.stem-header` made of `span.stem-label`, `span.stem-name`,
`span.stem-gloss` (which may contain `<small>`/`<i>`), `span.stem-count` (`N sense(s)`, the number
of top-level senses) and `span.stem-chevron`, with no whitespace between them. The entry's stem
summary is a `div.summary-meta` of adjacent `span.stem-tag`s. Flattened, these read
`Gtˀeṯpəˁelto be said2 senses▶` and `GDCGt`. The older-layout pattern missed both, so every current
verb entry gained fabricated senses and lost its stem headings, and multi-stem entries (`)mr V`,
`ktb V`) failed on a citation count.

**Implication:** read stem headers from their spans. Every sense of a stem carries the heading
`label name gloss` (the older layout's form), and the declared count must match. Stem tags are
separated so the summary stays `grammar`. Detailed evidence: `docs/research/issue-237-stem-headings.md`.

## R-067 — Current exact entries mark every header field in `div.lemma-header`

**Rechecked:** 2026-10-09; issue #224. Six bounded GETs of `cal_entry_web.php` (`mlk N`, `)mr V`,
`(hr A`, `tly N`, `$lh N`, `$yp#2 N`).

Every page has exactly one `div.lemma-header`, whose only children are whitespace-separated spans:
`lemma-formal` (headwords) and `lemma-gloss`, always present; `lemma-vocalized`, an optional single
parenthesized group (a pronunciation, or a verb's vowel class); and `lemma-pos`, optional and
absent only for `$yp#2 N`. The flattened-text grammar recovered the same values for the five
POS-bearing headers but cannot represent a header without a POS. The older unbounded scan could
take later prose as the header (R-061).

**Implication:** read the header from the spans, with `part_of_speech: null` when `lemma-pos` is
absent, and fail closed on any other shape. Pages without the block must start with the header
line (after the document title). Detailed evidence: `docs/research/issue-224-entry-header-structure.md`.
The same research found that multi-stem entries such as `)mr V` fail on unspaced stem headings
(#237), separately from the header.

## R-065 — Targum/Peshitta MT spans repeat the requested verse coordinate per display line

**Rechecked:** 2026-10-08; issue #155.

Current CAL renderings of both MT/Targum and MT/Peshitta parallels append the displayed biblical
coordinate to every Masoretic Text display line. Current public examples include `Gen 1:1` on the
Peshitta surface and `Sam1 1:10` on the ordinary Targum surface. Reduced current DOM fixtures
captured on 2026-09-25 place that repeated coordinate inside `span.heb`, with `<br>` separating
display lines.

The pre-#155 parsers treat all data inside the Hebrew span as MT content. The Targum parser also
drops the `<br>` boundary entirely, which can glue `Gen 1:1` directly to the first Hebrew word
of the next display line.

The page heading already supplies CAL's coordinate label and is independently validated against the
requested book/chapter/verse. Each current labeled MT line ends with exactly that validated label.
Older reduced Targum markup without repeated labels remains part of the compatibility contract.

**Implication:** preserve `<br>` boundaries internally, remove only the exact validated page-heading
coordinate from the end of complete MT display lines, and fail closed on mixed or contradictory
coordinate-like suffixes. Keep the public result as one `mt_text` string: the observed line breaks
are display segmentation of the same verse, not separate scholarly records. Detailed evidence:
`docs/research/issue-155-mt-verse-labels.md`.

## R-064 — CAL renders an explicitly empty POS; the current entry header is a `lemma-header` block

**Rechecked:** 2026-10-08; issue #227. Two bounded GETs (browse `$yp`, entry `$yp#2 N`), plus the
R-062 botany capture.

The `$yp#2 N` browse and gloss-field rows carry `<pos></pos>` followed by `#2`. The header grammar
requires a POS token, so `cal_gloss_field("botany")` and `cal_lexicon_browse("$yp")` failed on
the whole page. The exact entry renders
`<div class="lemma-header"><span class="lemma-formal">…</span> <span class="lemma-gloss">…</span></div>`
with no POS span. The older header scan skipped it and silently accepted the later `dict-refs`
line as the header (`Page` / `refs.`), which is the failure mode described in #224.

**Implication:** on result rows, exactly one closed empty `<pos>` with no POS-looking header token,
followed by at most `#N`, gives `part_of_speech: null`. The entry parser reads only the
`lemma-header` block when the page has one and fails closed if it cannot parse it; a null POS on
exact entries is left to #224. Detailed evidence: `docs/research/issue-227-empty-pos.md`.

## R-063 — Result rows mark a verb's vowel class inside `<pos>`; the exact entry shows it as the vocalized form

**Rechecked:** 2026-10-08; issue #228. Two bounded GETs (browse `(hr`, entry `(hr V`), plus the
R-062 captures.

Browse and gloss-search rows render the full POS in a `<pos>` element inside the lemma link, for
example `<pos>vb. a/u</pos>`, `vb. a(i)/u` (then `#2`) and `vb. a/u, e/a`. The flattened header
grammar stopped at `vb.`, and the row parsers then overwrote the remainder, so the vowel class was
silently dropped. The exact entry page instead renders
`<span class="lemma-vocalized">(a/u)</span> <span class="lemma-pos">vb.</span>`, which CAL-MCP
already keeps as `pronunciation: "a/u"`, `part_of_speech: "vb."`.

**Implication:** row parsers use the `<pos>` element text when present. The grammar's POS token
must be its prefix, and only a `#N` homograph marker may follow it in the link; otherwise the row
fails closed. The exact entry is unchanged. Detailed evidence:
`docs/research/issue-228-verb-vowel-class.md`.

## R-062 — Gloss-field pages use secondary-gender POS; gloss search repeats lemmas behind `⟹` redirects

**Rechecked:** 2026-10-08; issue #154. Four bounded GETs/POSTs, with no link traversal.

`cal_gloss_field("medicine")` failed because CAL renders a parenthesized secondary gender inside
`<pos>`: `n.m.(f.)` (`xyl N`, `$wrnq N`, and zoology `gl#3 N` before `#3`) and `n.f./(m.)`
(`qlyd N`). The shared lemma-header grammar rejected those headers, and the field page markup
itself was unchanged. The botany control also has one row with an empty `<pos></pos>`
(`$yp#2 N`). Verb rows render a vowel class after `vb.` (`vb. a/u`), which the gloss/browse
paths do not keep. They are tracked in #227 and #228. On exact entry pages an unrecognized real header can fall through to a later line (#229).

The `camel#` "duplicate" is real CAL output. CAL lists `n)qh N` once as an ordinary row and again
behind `<span class="uni">nqh N </span>⟹`, a redirect from the alternate key `nqh N`. The earlier
parser recognized only `→` and silently dropped the redirect source.

**Implication:** accept exactly one trailing `(x.)` group, optionally after `/`, and keep the
literal POS. Keep CAL's repeated rows and expose the redirect source verbatim as
`cross_reference_from`. Any other text before a gloss-row link fails closed. Detailed evidence:
`docs/research/issue-154-gloss-field-drift.md`.

## R-061 — CAL lemma headers use a trailing question mark for uncertain POS

**Rechecked:** 2026-10-04; issue #222. Final installed-stdio acceptance: run `37218694925`.

Current lemma `$lh N` is rendered as `šlh n.f.?` on the `$l` browse page and as
`šlh n.f.? watering(?)` on its exact entry. On the exact page, DOM evidence places `n.f.?`
inside `div.lemma-header > span.lemma-pos`, so the question mark is part of CAL's displayed POS,
not gloss punctuation.

At the pre-#222 research base, the shared parser rejected that real header and the exact-entry path
then silently accepted later prose containing `suggestions.` as a false lemma header, corrupting
headword/POS/gloss fields.

**Implication:** allow exactly one trailing uncertainty marker only when removing it leaves a token
that already satisfies the existing POS grammar, and preserve the literal marked token in
`part_of_speech`. Do not widen other punctuation. Detailed evidence:
`docs/research/issue-222-uncertain-lexicon-pos.md`.

## R-059 — KWIC full-context rows use the same fail-closed scholarly-text boundary

**Rechecked:** 2026-10-03 from retained fixtures plus bounded live acceptance; issue #208.

Current full-context captures cover `getlex.php` and `bablex.php` rows in Roman, Hebrew and
Unicode Syriac renderings. The earlier full-context table parser flattened unlinked text between
token anchors into `TextLine.text`, ignored unknown tags inside cells, and treated a same-origin
nested path such as `/evil/bablex.php` as the lexical endpoint because route checks compared only
the basename. Detailed analysis and TDD boundary:
`docs/research/issue-208-full-context-row-strictness.md`.

**Implication:** full-context scholarly rows retain structural evidence until row validation:
non-whitespace loose text and unknown cell elements fail closed, and lexical/comment links must use
the exact CAL-root endpoint with no fragment. Other concordance parsers keep their separately
researched route rules.


## R-058 — Mandaic 74421/col embeds the literal subtext selector in machine coordinates

**Rechecked:** 2026-10-02; issue #220.

A bounded three-request probe of the current `74421/col` page found 147 unique lexical-token
machine coordinates, all of the exact form `74421col` followed by a non-empty decimal tail.
Representative current coordinates include `74421col13614`; current comment coordinates use
the same prefix. Numeric control `74421/103` remains on the ordinary decimal coordinate path.

CAL's token-analysis endpoint accepted `getlex.php?coord=74421col13614&word=0` and returned its
normal linked-analysis shape. Detailed evidence and request accounting are in
`docs/research/issue-220-mandaic-col-machine-coordinates.md`.

**Implication:** the literal `col` segment is preserved as opaque CAL machine-coordinate content.
The shared generic coordinate grammar is not widened. CAL-MCP recognizes exactly
`74421col[0-9]+` through the dedicated Mandaic special-coordinate predicate and enables it only
for the exact selected text `file_id=74421, subtext_id=col`.

## R-057 — Current direct Mandaic token coordinates include file-scoped letter forms

**Rechecked:** 2026-10-02; issue #218.

Bounded live probes of the current direct Mandaic catalogue texts found that token machine
coordinates are not uniformly decimal. File `74425` uses decimal coordinates plus forms ending
in one or two lowercase ASCII letters (for example `7442500a` and `74425231aa`). File `74429`
uses decimal coordinates, forms ending in one lowercase letter, and an uppercase `A` series
`74429A01`–`74429A32`. Other sampled direct Mandaic files and subdivided control `74401/12`
used decimal token-coordinate tails.

Direct `getlex.php` probes confirmed that CAL accepts `74425231aa` as a normal linked-analysis
coordinate and accepts `74429A01` as a token-analysis selector yielding CAL's normal current
no-lemma state. Detailed evidence and request accounting are in
`docs/research/issue-218-mandaic-machine-coordinates.md`.

**Implication:** these letters are preserved as opaque CAL coordinate content. The generic
machine-coordinate grammar is not widened. CAL-MCP recognizes only the evidence-backed exact
`74425` and `74429` coordinate families at the text-page and token-analysis boundaries;
unrelated files retain their existing validation contracts.

## R-056 — Current Mandaic subtext identity and pagination are separate axes

**Rechecked:** 2026-10-01; issue #188.

The current category-74 catalogue exposes 20 routed texts: eight direct `get_a_chapter.php`
files and twelve subdivided `showsubtexts.php` files. The subdivided files do not share one
page-number grammar: examples include sparse selectors (`74401`: `11`, `12`, `23`–`27`),
one-digit selectors (`74430`: `1`–`5`), ranges beginning above one (`74422`: `106`–`170`),
and the literal Mandaic selector `74421/col`.

A selected Mandaic subtext may itself be paginated. Current `74401/12` page 2 keeps `sub=12`
and changes CAL's private zero-based `page`; current direct `74501` page 2 changes the same
private page axis while keeping an empty private sub selector in returned navigation. Detailed
request/selector evidence is recorded in `docs/research/issue-188-mandaic-routing.md`.

**Implication:** CAL-MCP exposes subdivided Mandaic files as catalogue nodes, preserves their exact
returned `subtext_id`, and treats public one-based `page` as pagination within that selected
subtext. It never derives a Mandaic subtext from the page number. Direct pagination is also
file-evidenced rather than inferred from catalogue membership: current evidence supports
`page>1` only for direct `74501`; the other current direct files remain page-1-only. The literal
`col` extension is accepted only for known Mandaic subdivided files; ordinary/CPA subtext grammar
is unchanged.

**Additional current-Ginza evidence (2026-10-10, #272):** the selected file
`74410` subtext `001` is itself a Petermann page and its CAL `next page`
link explicitly targets **`sub=002` with private `page=0`**, not another
private page of `001`. This is distinct from `74401/12`. The adapter exposes
this exact adjacent, same-file and cset=M target under `next_subtext_id`,
not `next_page`, and still never automatically follows it. Foreign,
nonadjacent or wrong-private-page links fail closed. All other Mandaic
same-subtext paging rules are unchanged. Grounding:
`tests/fixtures/cal/text_page_ginza_right_001_current.html`
and `docs/research/issue-272-ginza-cross-subtext-page-links.md`.

## R-055 — Syriac group pages use CAL's card layout

**Rechecked:** 2026-09-30, with two bounded GETs; issue #172.

`showsubtexts.php?keyword=<group>` (for example `60420`, `61000`) renders a script toggle, one
`details.dialect-group` whose summary carries the group label and info link, and one `li` card
per child: a `book-link` to `get_a_chapter.php?file=<file>&sub=<sub>&cset=S` and an
`info-link` whose coordinate is the file or file + sub. Detailed evidence:
`docs/research/issue-172-syriac-group-cards.md`.

**Implication:** group children are parsed from the card structure, with explicit link classes, and
carry `subtext_id`.

## R-054 — Current direct CPA 55002 explicitly reports no stored lines

**Rechecked:** 2026-09-29 against current CAL; issue #196.

The category-55 catalogue still exposes direct CPA file `55002` (“CCR NT Stuff”) via
`get_a_chapter.php?file=55002&cset=C`. Default, `page=0`, and `page=1` forms all return HTTP
200 but explicitly render `NO LINES FOR 55002 ARE CURRENTLY STORED` and no scholarly text.

The shared semantic-line parser currently places CAL's inline “Hide manuscript variants” link
label immediately before that marker. The exact current toggle route is
`get_a_chapter.php?file=55002&sub=&cset=C&variants=0`, so the old whole-page word-boundary regex
misses the marker and incorrectly reports parser drift.

Detailed evidence and request bounds:
`docs/research/issue-196-empty-cpa-55002.md`.

Sources:

- https://cal.huc.edu/showsubtexts.php?subtext=55
- https://cal.huc.edu/get_a_chapter.php?file=55002&cset=C&page=0
- https://cal.huc.edu/get_file_info.php?coord=55002

**Implication:** the existing text-page `not_found` state also covers a catalogued text for which
CAL explicitly stores no lines. Marker recognition is structural: validated rendered link labels
may be removed from the semantic line, after which the remaining marker must full-match the
requested file identity. Arbitrary prefixes, malformed/repeated markers, and another file id fail
closed.

## R-053 — Text search links subdivided non-Mandaic sources through `showsubtexts.php`

**Rechecked:** 2026-09-30, with two bounded searches and two catalogue follow-ups; issue #171.

`newsearchtxts.php` links some results as `showsubtexts.php?subtext=<id>&cset=H` (for example Neofiti `54001` and `70703012` HS 3030). These are catalogue nodes, and `cal_text_catalogue(category_id=<id>)` lists their texts. Detailed evidence: `docs/research/issue-171-text-search-subtext-links.md`.

A `Peshitta` search returns 59 such nodes with `cset=U`. **Implication at the time:** search matches state which tool follows them (`follow_up_tool`), and catalogue nodes report `category_id`. The original #171 conclusion treated Mandaic `74…` `showsubtexts.php` links as text-page follow-ups. **Superseded for Mandaic by R-056 / #188:** those links are now known to be real catalogue nodes and compose through `cal_text_catalogue`; direct `get_a_chapter.php` search hits remain page follow-ups.

## R-052 — Citation search explicitly rejects some single common words

**Rechecked:** 2026-09-29, with four bounded POSTs; issue #207.

`searchcits.php` answers `English=god`, `English=the` and `English=a` with `"<query>" is not a valid search string` and no result container, echoing the query lowercased (`God` → `"god"`). `king god` returns results, and gloss search accepts `god`. Detailed evidence: `docs/research/issue-207-invalid-search-string.md`.

**Implication:** that exact marker naming the submitted query becomes an `invalid_input` error with `upstream_reached: true` and CAL's message. CAL-MCP keeps no local stop-word list.


## R-051 — Text-scoped KWIC writes Hebrew- and Syriac-script coordinates reversed inside `<BDO dir="rtl">`

**Rechecked:** 2026-09-29, with two bounded POSTs; issue #206.

With `charset=H`, `showdialectKWIC.php` renders each target link's coordinate in reverse digit order inside `<BDO dir="rtl">`: `5227701020017` for target `7100201077225` (BT Shabbat), and `3005231` for `1325003` (Tel Dan, both `charset=H` and `charset=S`). The one-dialect endpoint renders its coordinates plainly. Detailed evidence: `docs/research/issue-206-bdo-reversed-coordinate.md`.

**Implication:** a reversed link text is accepted only when it is exactly the reversed `target` and sits entirely inside `<BDO dir="rtl">`. The coordinate returned is always the link's `target`.


## R-050 — CAL's KWIC highlight can mark a neighbouring word or nothing

**Rechecked:** 2026-09-29, with two bounded requests; issue #204.

In `mlk N` KWIC over Samaritan Targum `56000`, 30 of 106 hits have a highlight that is not a form of `mlk` (25 other words, including a two-word highlight, on 16+ lines across chapters 114–529), and 5 of those are empty. In Hebrew-script `mlk N` KWIC over Biblical Aramaic `31000`, 7 of 45 target lines have no highlight at all (2026-09-30). A page with at least two hits and no highlight on any of them still fails closed, because every captured multi-hit page highlights most lines (101/106 and 38/45); the threshold of two is a judgement that keeps a genuine single unhighlighted hit. On line `56000114010`, whose full-context tokens show the lemma at words 3, 6, 9 and 12 and a two-word token at word 8, the four hits are highlighted `mlK`, `w)rywK`, `)l)sr` and nothing. Detailed evidence: `docs/research/issue-204-empty-kwic-highlight.md`.

**Implication:** `target_text` is CAL's highlight as rendered, and is `null` when CAL's highlight is empty or missing. It is documented as unverified; CAL-MCP does not correct it.


## R-049 — Babylonian Talmud full-context rows use `bablex.php` token links

**Rechecked:** 2026-09-29 (a capture from #181's research); issue #203.

The full-context page for BT Shabbat (`get_a_kwicchapter.php?file=71002&sub=01051&cset=H&target=7100201051217`) links all 204 tokens through `bablex.php?coord=…&word=…`, with no `hasvariant`, and shows the same terminal empty anchor as other Hebrew-script rows. Detailed evidence: `docs/research/issue-203-bablex-full-context.md`.

**Implication:** full-context rows accept the `bablex.php` family with exactly `{coord, word}`, alongside `getlex.php` with `{coord, word, hasvariant}`; a row mixing them fails closed.


## R-048 — Citation search wraps results in rows; one row can hold a headerless citation

**Rechecked:** 2026-09-29, with two bounded POSTs; issue #178.

`searchcits.php` wraps each result in `<div class="citation-row …">`, holding one `oneentry.php` header with an explicit `<pos>` element, one context and one citation. CAL repeats the header per sense. For `king`, 1067 of 1068 rows have that shape. One row (`brt ym`) carries a second (context, citation) pair with no header, and that pair belongs to another lemma. Eleven headers have POS forms such as `n.(pr.)` that the earlier heuristic header split cannot parse. Detailed evidence: `docs/research/issue-178-headerless-citation.md`.

Source:

- POST https://cal.huc.edu/searchcits.php (`English=king`, `English=camel`)

**Implication:** results are parsed per row container, and the POS is taken from `<pos>`. A headerless pair is returned with `lemma: null`, never attributed to the row's header.

## R-047 — KWIC full-context pages use the text-page file-info coordinate rule

**Rechecked:** 2026-09-29, with four bounded GETs; issue #181.

`get_a_kwicchapter.php` renders its file-information coordinate as the file id plus the submitted `sub` (`56000112` for `56000`/`112`; `310004` for `31000`/`4`) or as the bare file id (`71002` for BT Shabbat `01051`). The label prefix is always the file id. Detailed evidence: `docs/research/issue-181-full-context-subtext.md`.

Source:

- https://cal.huc.edu/get_a_kwicchapter.php?file=56000&sub=112&cset=R&target=56000112010

**Implication:** the full-context parser accepts exactly those two coordinates, with a label naming the file, and fails closed on anything else.


## R-046 — Six-digit Syriac text ids are CAL file plus subtext

**Rechecked:** 2026-09-29, with four bounded GETs; issue #186.

`get_a_chapter.php?file=634081` (listed by the Syriac catalogue) renders file-info `coord=634081` with the label `63408: Tamar and Judah`, and its own links use `file=63408&sub=1`. The group `showsubtexts.php?keyword=63408` lists subtexts `sub=1` and `sub=2` with info coords `634081` and `634082`. Detailed evidence: `docs/research/issue-186-six-digit-syriac-id.md`.

Source:

- https://cal.huc.edu/get_a_chapter.php?file=634081&page=0
- https://cal.huc.edu/showsubtexts.php?keyword=63408

**Implication:** a label prefix that is the requested id minus a trailing sub is accepted only when the page's own links name that file and sub; any other label fails closed.


## R-045 — Text concordances contain CAL's "no data found" rows with non-canonical keys

**Rechecked:** 2026-09-29.

`newconcord.php` for text 41201 has six rows glossed "no data found for …". Their KWIC keys can be invalid, for example `+snqlyTws+N` (a leading space) or `qrb ` (no suffix). Detailed evidence: `docs/research/issue-177-concordance-no-data-rows.md`.

Source:

- https://cal.huc.edu/newconcord.php?text=41201&cset=S

The same page has ordinary proper-noun rows whose keys use undocumented capitals (`bwlbrK PN`, `$lMn) PN`). CAL's own `showKWIC.php` link finds their hit, but the `showdialectKWIC.php` form used by `cal_kwic_texts` drops the capital and reports 0 examples (four bounded requests, 2026-09-29).

**Implication:** "no data found" rows are kept with `cal_reports_no_data: true`, and `lemma_key` is null when CAL's key is invalid. Capital-letter keys are kept verbatim in concordance rows, but the KWIC tools reject them as input and point to the row's `kwic_url`. Other rows keep the strict key check.


## R-044 — Biblical verse headings use CAL's own book labels

**Rechecked:** 2026-09-29.

`showpesh.php` and `showtargum.php` head the verse with CAL's own book abbreviations: Gen, Lev, Num, Sam1, Kings1, Jer, Ezek, Obad, Zech, Mal, Ps, Song, Lam, Prov, Chron1, Chron2 and so on. All 36 were recorded. The adapter's 2-digit coordinates (as in CAL's own links) return the right verse. A 3-digit chapter, which the adapter never sends, shifts CAL's coordinate into another book: `chapter=001` for Genesis returns 1 Kings 1:1. Detailed evidence: `docs/research/issue-173-biblical-headings.md`.

Sources:

- https://cal.huc.edu/showpesh.php (POST `bookname=27`, `chapter=23`, `verse=01`)
- https://cal.huc.edu/showtargum.php (POST `bookname=01`, `chapter=01`, `verse=01`)

**Implication:** the heading must name the requested chapter:verse with CAL's reviewed label for the requested book (or the exact selector label); any other label fails closed. The 2-digit request format is pinned.

## R-043 — Dialect KWIC can omit the requested form and list only other forms

**Rechecked:** 2026-09-25.

`show1dialectKWIC.php` for `n)qh N` in dialect 71 lists `n)qt) N` (1 example) and `nqh N` (0), with no summary for `n)qh N`; in dialects 6, 51, 53 and 3 the requested form is listed. Detailed evidence: `docs/research/issue-176-kwic-omitted-form.md`.

Source:

- https://cal.huc.edu/show1dialectKWIC.php?lemma=n%29qh&pos=N&texts=71

**Implication:** D-014 is amended: an omitted requested form is reported as `requested_form_listed: false` instead of failing.

## R-042 — Current CAL has two-cell plain/unlemmatized text rows

**Rechecked:** 2026-09-28 against current CAL; issue #185.

Bounded structural checks confirmed the same plain-row semantics on Mandaic `74420` and direct
Christian Palestinian Aramaic `55430`: each actual text row has two cells, the first carrying a
rendered display coordinate and the second rendered scholarly text, with no lexical token links.
Mandaic `74501` and Peshitta `62057` were linked controls; no sampled actual text table mixed
linked and plain rows.

Some plain rows still expose a CAL line identity through the first cell's exact
`comment.php?coord=...` link. Current `74420` has 3 such rows among 46; current `55430` has
4 among 50. Other plain rows have no machine/line coordinate at all. This means the original #185
assumption that every plain row has `coordinate: null` was too strong.

The direct CPA audit also found that current `55002` is now an empty `text-display` shell rather
than a plain-text page; its classification is tracked separately by #196.

Detailed request bounds and row evidence:
`docs/research/issue-185-unlemmatized-text.md`.

Sources:

- https://cal.huc.edu/get_a_chapter.php?cset=M&file=74420&page=0
- https://cal.huc.edu/get_a_chapter.php?file=55430&cset=C&page=0
- https://cal.huc.edu/get_a_chapter.php?file=55002&cset=C&page=0

**Implication:** plain rows preserve rendered text and display coordinates with empty token
collections. `TextLine.coordinate` is nullable; a strict comment link supplies a line/comment
coordinate when CAL exposes one. Token analysis remains composable only from returned token
objects, which carry both a token coordinate and word index. Mixed linked/plain tables and empty
text shells fail closed.

## R-041 — Current token analysis can succeed without a linked lemma entry

**Rechecked:** 2026-09-27 against current CAL; issue #193.

A bounded three-request recheck of current Peshitta and Christian Palestinian Aramaic token
analysis confirmed a success shape distinct from R-040's linked `lexlink` table. These pages have
the normal token-analysis result marker, no result table, and zero lemma-entry links.

Observed rendered summary regions:

- Peshitta `620570101`, word 0: one line, `pwlws PN Personal name`;
- Peshitta `620570101`, word 2: two ordered lines,
  `d_ p = d_ p --> dy p` and `y$w( PN Personal name`;
- CPA `5500001001a019001`, word 0: one line, `lwT PN Personal name`.

The two-line example provides no linked key or structural candidate delimiter that would justify
interpreting `=` / `-->` as the same verified redirect relation used by R-040.

Detailed evidence and request bounds:
`docs/research/issue-193-linkless-token-analysis.md`.

Sources:

- https://cal.huc.edu/getlex.php?coord=620570101&word=0
- https://cal.huc.edu/getlex.php?coord=620570101&word=2
- https://cal.huc.edu/getlex.php?coord=5500001001a019001&word=0

**Implication:** CAL-MCP preserves these ordered rendered lines as additive
`unlinked_summaries`, keeps linked `candidates` empty, and reports the operation as `found`.
It does not synthesize `LemmaRef` data or decode free-form relation/POS/gloss text. Explicit
no-data/no-lemma states remain `not_found` with both collections empty.

## R-040 — Current linked Syriac token analysis can redirect to another lemma entry

**Rechecked:** 2026-09-27 against current CAL; issue #179.

Peshitta Philemon 1:1 token `620570101`, word 1 currently renders the analysis label
`)syr noun sg. emphatic= )syr N --> )syr A` and links one malformed-nesting
`a.lexlink` header to `oneentry.php?lemma=)syr A&cits=all`. CAL therefore distinguishes the
analysed/source key `)syr N` from the linked target key `)syr A`.

The same page appends the target entry's sense outline after the one-row result table. The legacy
alternating-line parser correctly read the first candidate, then mistook two following sense lines
for a second candidate and failed because a line containing `s.v.` looked lemma-like but had no
link. The current result-table close is therefore the reliable candidate boundary for this
researched shape.

Bounded research also found valid successful token-analysis pages with no `oneentry.php` link at
all: Peshitta words 0 and 2 on the same line and CPA
`5500001001a019001`, word 0. Their semantics are structurally different and are tracked by #193
instead of being guessed into the linked-candidate model.

Detailed evidence, request counts and parser contract:
`docs/research/issue-179-syriac-token-redirects.md`.

Source:

- https://cal.huc.edu/getlex.php?coord=620570101&word=1

**Implication:** linked current redirects expose additive `analyzed_lemma_key` while
`lemma.lemma_key` remains the validated linked target. The parser bounds the current candidate by
its result table and ignores the following sense outline for token-analysis purposes. Linkless
successful summaries remain explicit parser drift pending #193.

## R-039 — Christian Palestinian Aramaic uses suffix-bearing subtext IDs

**Rechecked:** 2026-09-26 against current CAL; issue #170.

The current Christian Palestinian Aramaic catalogue at
`showsubtexts.php?subtext=55` exposes ordinary text links such as
`get_a_chapter.php?file=55000&sub=01001a&cset=C`. Current observed selectors include
`01001a`, `01001b`, `01001c`, `01002a`, `02003a`, and `03007a`. The first route was
opened successfully, and its Text Information selector is the composed
`get_file_info.php?coord=5500001001a`.

Detailed evidence and the code-impact audit are in
`docs/research/issue-170-cpa-subtext-ids.md`.

Sources:

- https://cal.huc.edu/showsubtexts.php?subtext=55
- https://cal.huc.edu/get_a_chapter.php?file=55000&sub=01001a&cset=C
- https://cal.huc.edu/get_file_info.php?coord=5500001001a

A subsequent installed-stdio acceptance run reached the CPA page but exposed one more related
assumption: CPA token and comment machine coordinates also embed the suffix, for example
`5500001001a019001`. A one-request structural probe confirmed the pattern without retaining
scholarly text.

**Implication:** `subtext_id` is not globally decimal. CAL-MCP preserves the currently observed
grammar of decimal digits plus an optional single lowercase ASCII suffix and shares that grammar
between text and KWIC/full-context workflows. Current text/token machine coordinates are accepted
only as decimal strings or the observed digits + one lowercase ASCII letter + decimal-tail form.
On a suffix-bearing page, returned coordinates must begin with the exact requested
`file_id + subtext_id`. `cal_token_analysis` accepts the same narrow coordinate grammar at the
input boundary, so a returned CPA coordinate reaches CAL rather than being rejected locally.
Current CPA token-analysis response parsing still fails closed and is tracked separately in
release blocker #179. File/category IDs and KWIC target coordinates remain decimal-only.
A complete category-55 route audit accounted for all 555 current CPA text references: 551
subdivided routes (150 suffix-bearing and 401 decimal-subtext) plus four direct routes
(`55002`, `55406`, `55407`, `55430`). Every current route uses `cset=C`. CAL-MCP
therefore keeps separate evidence-backed CPA subdivided/direct file sets rather than inferring
routing from suffix presence or a generic `55` prefix. Malformed near-misses and contradictory
returned routes fail closed. Representative direct file `55002` reaches the exact
`file=55002&cset=C&page=0` route successfully but its current linkless `text-display` content
still fails in the independent unlemmatized/plain-text parser class tracked by release blocker
#185.

## R-038 — Syriac text rows can contain empty lexical word slots

**Rechecked:** 2026-09-26 against current CAL from a bounded GitHub-runner probe.

The original 2026-09-25 E2E observation captured an all-empty row in Ephrem text `60424`:

```html
<tr><td valign="top">1.005:08 </td><td><a href="getlex.php?coord=60424100508&word=0&hasvariant=0"></a> </td></tr>
```

A 2026-09-26 live structural recheck corrected the initial interpretation. The structural probe counted 314 `<tr>` elements in the current text-display region; 10 contain
29 empty `getlex.php` anchors. A later installed-stdio verification returned 313 parsed two-cell
lines while preserving the same 29 slots and nine mixed rows, so raw row count is not treated as
an invariant. Only one affected row is all-empty. The other nine
mix empty word slots with rendered lexical links, and empty slots occur at word indexes 0–11.
All lexical links within each affected row share one machine coordinate. Detailed evidence and
the revised representation are in `docs/research/issue-168-blank-text-lines.md`.

Source:

- https://cal.huc.edu/get_a_chapter.php?file=60424&page=0

**Implication:** rendered tokens remain `tokens`; exact current empty lexical slots are preserved
separately as additive `empty_word_indexes`. Mixed and word>0 empty slots are valid current CAL
data. Altered routes/selectors, coordinate disagreement, duplicate slots, or collisions with
rendered word indexes fail closed.


## R-037 — Dictionary-collation result headings use shorter titles for four sources

**Rechecked:** 2026-09-25.

`searchdicts.php` result headings now read "Dictionary of Jewish Babylonian Aramaic", "Dictionary of Jewish Palestinian Aramaic", "Levy Chaldäisches Wörterbuch" and "Schulthess". The form (`searchdicts.html`) keeps the full titles and codes; the other 11 sources are unchanged. Detailed evidence: `docs/research/issue-174-dictionary-labels.md`.

Sources:

- https://cal.huc.edu/searchdicts.html
- https://cal.huc.edu/searchdicts.php (POST `dict=B`, `page=100`)

**Implication:** each source accepts its form label or its current heading label; any other dictionary label fails closed.


## R-036 — The Mandaic catalogue links texts with the Roman script selector and title-text rows

**Rechecked:** 2026-09-25.

`show_Mandaic.php?R1=74` now renders a Roman/Mandaic-script toggle and grouped list items. Each item is `<a href="/showsubtexts.php?subtext=<file>&cset=R">Title</a>` (or `get_a_chapter.php?file=<file>&cset=R`) followed by an information link. `cset` selects the rendering script only: `R` is CAL code, `M` is Standard Transliteration and `J` is Mandaic script. The `cset=M` page route still works. Detailed evidence: `docs/research/issue-169-mandaic-catalogue.md`.

Sources:

- https://cal.huc.edu/show_Mandaic.php?R1=74
- https://cal.huc.edu/showsubtexts.php?subtext=74410&cset=R

**Implication at the time:** Mandaic catalogue children accept `cset=R` or `M`, and titles come from the link text. **Superseded routing detail:** R-056 / #188 later established that current `showsubtexts.php` entries are catalogue nodes whose exact child `subtext_id` must be discovered explicitly before page retrieval.

## R-035 — Text pages render each line as a two-cell table row

**Rechecked:** 2026-09-25.

Current `get_a_chapter.php` pages render lines in `<table class="text-display">`, one row per line. The first cell holds the display coordinate, either as a `comment.php` link or as plain text with an optional "[ai]" `ask_ai_prompt.php` link. The second cell holds only lexical token links. The text-page line splitter breaks at every cell, so the coordinate and comment link were silently lost. Detailed evidence: `docs/research/issue-182-text-row-coordinates.md`.

Sources:

- https://cal.huc.edu/get_a_chapter.php?file=56000&sub=112&page=0
- https://cal.huc.edu/get_a_chapter.php?file=62057&page=0

**Implication:** table-layout pages are read per row, with `display_coordinate` and `comment_url` taken from the coordinate cell; any unexpected row shape fails closed.


## R-034 — Paginated text pages share the pagination marker line with navigation links

**Rechecked:** 2026-09-25.

Current paginated `get_a_chapter.php` pages (BT Berakhot `71001`, BT Avodah Zarah `71026`) render `Page N of M (T lines total)` in a `<center>` together with the `previous page` / `next page` / `show all` links, directly after the "Hide manuscript variants" toggle. A second, bottom copy omits the line total. No line consists of the marker alone. Detailed evidence: `docs/research/issue-167-talmud-pagination.md`.

Sources:

- https://cal.huc.edu/get_a_chapter.php?file=71001&page=1
- https://cal.huc.edu/get_a_chapter.php?file=71001&page=49

CAL also clamps a page beyond the last page to its last page (`71001` with `page=50` renders `Page 50 of 50`; a one-page text renders its only page), so a page mismatch is no longer always upstream drift.

- https://cal.huc.edu/get_a_chapter.php?file=71001&page=50

**Implication:** a marker is the leftover text of a non-token line after its link texts are removed, and it must be exactly `Page N of M` with an optional line total; every marker on a page must agree. A clamp to CAL's last page is reported as an `invalid_input` range error.


## R-033 — Subdivided text pages put file plus subtext in the file-info coordinate

**Rechecked:** 2026-09-25.

On pages requested with `sub`, `get_a_chapter.php` now renders the file-information link as `get_file_info.php?coord=<file_id><sub>`, with the submitted `sub` value verbatim (`coord=56000112`, `coord=74410001`). The earlier layout used the bare file identifier. CAL matches an unpadded `sub` as a prefix (`70700` with `sub=1` returns bowls 100–125). Detailed evidence: `docs/research/issue-166-subtext-file-info.md`.

Sources:

- https://cal.huc.edu/get_a_chapter.php?file=56000&sub=112&page=0
- https://cal.huc.edu/get_a_chapter.php?cset=M&file=74410&sub=001
- https://cal.huc.edu/get_a_chapter.php?file=70700&sub=1&page=0

**Implication:** the text-page parser accepts the bare file identifier or the file identifier followed by the exact submitted `sub`; anything else fails closed. Callers must pass `subtext_id` exactly as CAL returned it.


## R-032 — External-citation source lists repeat abbreviations for distinct works

**Rechecked:** 2026-09-24.

The Syriac external-source list (`display.notext.abbrevs.php?dial1=6&dial=6`, 702 rows) lists five abbreviations (`EbPar`, `JS`, `Lag,`, `PO`, `Th`) in two adjacent rows each. The descriptions differ (different editions or works) and the citations link is identical. This is CAL's own data, and abbreviations are not unique keys. Detailed evidence: `docs/research/issue-153-external-sources-repeated-abbreviations.md`.

Source:

- https://cal.huc.edu/display.notext.abbrevs.php?dial1=6&dial=6

**Implication:** source rows are returned exactly as listed, repeats included; the existing link/label check guarantees shared abbreviations share one citation list. Public schema and request counts are unchanged.

## R-031 — Current Targum concordance and Hebrew-reflex pages moved their headings

**Rechecked:** 2026-09-24.

Two bounded POSTs showed that `showtargumKWIC.php` now identifies itself (`CAL: Targum KWIC counts for <key>`) only in the page `<title>`, with an `<h3>` statement in the body, a `<td>` label row (`Torah` plus an `&nbsp;` filler cell), and the total as a single-cell row inside the table. `getOmtlemma.php` moved its `<source> correspondences to <Hebrew lemma>` heading from `<h1>` to `<h3>`, and its header row uses `<td>` cells. Row, link, count and selector semantics are unchanged. Detailed evidence: `docs/research/issue-152-targum-concordance-reflex-drift.md`.

Sources:

- https://cal.huc.edu/showtargumKWIC.php (POST `lemma=klb&pos=N`)
- https://cal.huc.edu/getOmtlemma.php (POST `R1=1751`)

**Implication:** result headings are read from `h1`, `h3` and `title`, and every identifying heading must name the submitted key; the body statement must name the submitted key; the in-table total form is accepted; header rows may be all-`th` or all-`td`. The current page's `Torah` label row (with CAL's literal `&nbsp;` filler) is not applied as a grouping to later rows, because the rows after it include Prophets and Writings. Rows carry `section: null`, and the result gains an additive `section_labels` field (decision D-015). Request counts are unchanged.

## R-030 — Citation context for Babylonian Talmud texts uses the bablex.php token family

**Rechecked:** 2026-09-24.

A lexicon citation `BT Git 48a(50)` (`full_coordinate` `7101801048150`) led to a complete, well-formed `showachapter.php` context page. Its target row is present, bold and comment-linked, but every lexical token uses `bablex.php?coord=…&word=…`, the second token family already recorded for text pages in R-024. The citation-context parser recognized only `getlex.php`, so it found no text rows. This is a long-standing gap for Babylonian Talmud citations, not new drift. Detailed evidence: `docs/research/issue-151-citation-context-bablex.md`.

Source:

- https://cal.huc.edu/showachapter.php?fullcoord=7101801048150

**Implication:** citation-context rows accept both token families with identical validation; a row mixing families fails closed. Public schema and request counts are unchanged.
## R-029 — Current bibliography result pages embed legacy `<p>` records in one card

**Rechecked:** 2026-09-24.

Four bounded requests (lemma `br N`, author `Sokoloff, Michael`, keyword `Vocab`, and one no-data lemma) showed that bibliography result pages now wrap CAL's whole legacy result document, including `<TITLE>CAL BIBLIOGRAPHY SEARCH</TITLE>`, in a single `div.card`, with one `<p>` per bibliographic record. Author and keyword pages include empty placeholder links (`getbiblemma.php?myauthor=` with no label), and the explicit no-data marker now sits inside the card. The one-record-per-card parser merged every work into one record (silent wrong data), rejected the placeholders, and broke empty results.

Detailed evidence: `docs/research/issue-150-bibliography-drift.md`.

Sources:

- https://cal.huc.edu/getbiblemma.php?myauthor=br+N
- https://cal.huc.edu/getbibauthor.php?myauthor=Sokoloff%2C+Michael
- https://cal.huc.edu/getbibsigla.php?myauthor=Vocab

**Implication:** records are parsed per `<p>` within result cards, with fail-closed checks against text outside records; title metadata is ignored; links with both an empty label and an empty target are omitted as CAL placeholders; a marker-only card is the no-data container. The earlier one-card-per-record shape remains a strict fallback. Public schema and request counts are unchanged.

## R-028 — Current concordance/KWIC pages use display labels, BR-line hits, and per-form dialect summaries

**Rechecked:** 2026-09-24.

A user-level MCP end-to-end run found `cal_text_concordance`, `cal_kwic_texts`, and `cal_kwic_dialect` failing live with parser drift, and the fixed `live_smoke` release gate failing at `text_concordance`. Six bounded research requests established three upstream changes:

- `newconcord.php` lemma links now display CAL's label (for example `ˀb, ˀbˀ n.m.`) instead of the lemma key; the key remains in the validated `showKWIC.php` link;
- `showdialectKWIC.php` and `show1dialectKWIC.php` render each hit as BR-delimited before/target/after lines rather than table rows;
- `show1dialectKWIC.php` reports results per lemma form (`N example(s) found for <form> in dialect <id>` / `No examples found for <form> in dialect <id>`, optional `Grand total … across all forms`), may include related-form hits (for example `nqh N` when `n)qh N` was requested), and uses a new `U` hit charset for Syriac.

Detailed evidence: `docs/research/issue-149-concordance-kwic-drift.md`.

Sources:

- https://cal.huc.edu/newconcord.php?text=13250&cset=S
- https://cal.huc.edu/showdialectKWIC.php (POST)
- https://cal.huc.edu/show1dialectKWIC.php?lemma=n%29qh&pos=N&texts=6

**Implication:** concordance rows gain an additive `label`; KWIC hits are parsed from BR lines with the table parser kept as a strict compatibility fallback; KWIC `context` is CAL's rendered target line and additive `target_text` is CAL's highlighted token; dialect KWIC results gain additive `forms` and per-hit `form_lemma_key`, preserving every CAL hit under CAL's own form key; `U` becomes an accepted KWIC charset. Request counts and bounds do not change.

## R-027 — CAL full lexicon entries now inline non-content stylesheet text

**Rechecked:** 2026-09-05.

Bounded live evidence recorded in issue #32 shows that `cal_entry_web.php?lemma=b+s` now emits `fullentry.css` inside a `<style>` element in the page head. CAL-MCP's shared semantic HTML parser previously collected text from every element, so CSS tokens such as `fullentry.css` could satisfy the generic lemma-header grammar before the rendered lexical header and silently replace `entry.lemma` with stylesheet text. The same contamination was observed on unrelated full entries, while existing reduced pre-drift fixtures did not contain head-level style/script content.

Source: https://cal.huc.edu/cal_entry_web.php?lemma=b+s and issue #32, captured 2026-09-05. The reduced regression fixture `tests/fixtures/cal/entry_b_s_inline_style.html` preserves only the semantic shape needed to reproduce this drift.

**Implication:** semantic HTML extraction excludes non-rendered `style` and `script` subtrees before lexicon parsing. Public lexicon models, request behavior, and lemma-header heuristics remain unchanged.

## R-018 — CAL entries may begin with parenthetical senses at depth 1

**Rechecked:** 2026-09-05.

Issue #31 records a bounded live check of `oneentry.php?lemma=)lh N`: the current CAL entry begins its sense outline `(1) (2) (3) (4)` without a preceding plain-numbered enclosing sense. The same parser failure class was observed for `)r( N`. CAL-MCP previously excluded path index 0 when placing parenthetical siblings, so the first `(1)` produced `(1,)` but `(2)` then raised instead of becoming sibling path `(2,)`.

Source: https://cal.huc.edu/oneentry.php?lemma=)lh%20N and issue #31, captured 2026-09-05. Offline regression coverage uses a reduced semantic fixture rather than an archived full CAL page.

**Implication:** parenthetical numbering is placed using the deepest matching predecessor across every existing path depth, including depth 1. Non-consecutive/unplaceable jumps still fail closed; no enclosing level is invented when CAL omits one. Trailing plain-number tokens observed on the live page remain a separate unresolved parsing question and are outside this correction.

## R-019 — Current Syriac Studies module composes specialist and general CAL surfaces

**Rechecked:** 2026-09-05.

A bounded live audit of CAL's current Syriac Studies module found four public entry points: available Syriac texts by category, citations from texts absent from the online CAL database, CAL headwords occurring in Syriac but absent from *A Syriac Lexicon*, and MT/Peshitta verse comparison.

The Peshitta comparison form currently submits one biblical `bookname`/chapter/verse POST to `showpesh.php`. Gen 1:1 returned the exact heading `MT and Peshitta for Gen 1:1`, Hebrew MT text, a CAL-owned `Peshitta:` link to the ordinary text browser, and Syriac Peshitta text. Gen 1:99 returned HTTP 200 with the matching heading plus CAL's explicit `error in coord` marker. Result HTML contains inline styles, so non-rendered `style`/`script` subtrees cannot participate in semantic marker detection.

`AvailSyr.html` currently exposes four Bible-oriented static lists plus dynamic Syriac categories. A representative dynamic category returned both direct `get_a_chapter.php` text links and grouped `showsubtexts.php?keyword=...` navigation, together with file-information links. These are one-level discovery results; group expansion and text browsing remain explicit caller actions.

`NotInSL.html` currently exposes nine CAL-curated lists (adjectives, adverbs, miscellaneous, nomina agentis, abstracts, verbal nouns, verbs, masculine nouns, feminine nouns) for Syriac headwords not listed in the Brockelmann/Sokoloff *A Syriac Lexicon*. Individual list pages expose ordered CAL lexicon links plus rendered notes/glosses. This is CAL's own research comparison surface and must not be represented as a SEDRA query or as adapter-inferred dictionary equivalence.

The module's “citations from texts not in the CAL database” link is the Syriac-filtered entry to the same external/non-online-text citation family tracked by issue #13, so issue #11 should not duplicate that public operation. General Syriac-script lexical lookup likewise remains the existing CAL-MCP lexicon surface.

Sources and bounded probe details are recorded in `docs/research/issue-11-syriac.md`. Two temporary branch-only probes made eight CAL requests total and were removed before planning; normal CI remains offline.

**Implication:** issue #11 should expose three bounded task-level specialist operations: Syriac text-category discovery, CAL's curated missing-from-*A Syriac Lexicon* lists, and MT/Peshitta verse comparison. Each public operation performs exactly one CAL request and returns CAL provenance. External citations, direct text reading, grouped text expansion, lexicon-entry fetching, and verse traversal remain separate caller-controlled operations.

## R-020 — Current external-text citation finder is an explicit dialect → source → citation workflow

**Rechecked:** 2026-09-05.

CAL's current search page exposes citations from texts not present in the online database as a separate Citation Finder. The live UI is an explicit three-stage workflow: `citfinder.html` lists 19 ordered CAL dialect IDs/labels; choosing one dialect opens a source-abbreviation list headed as texts with citations but no full text yet; choosing one exact source abbreviation opens that source's ordered lexical citations. A bounded Syriac probe returned 703 source rows in one approximately 317 KB response, and `1CorH` returned three citation rows. No pagination/continuation control was observed on these representative pages.

Current source rows preserve a CAL source abbreviation plus rendered bibliographic/source description. Current citation rows expose a same-origin CAL lexical-entry link with canonical lemma key, rendered lemma/POS, external-source citation string, lexical gloss, source-language citation text when present, and optional English translation. The lexical link is an explicit follow-up into entry context; the absent source is not thereby available through CAL's ordinary online text browser. A source abbreviation such as `1CorH` must therefore not be represented as a CAL online `file_id` or guessed passage coordinate.

CAL currently returns explicit HTTP-200 empty markers for both stages: `No extra citations for that dialect are currently found.` and `No citations for "…" are currently stored.` A successful-looking page with neither recognized semantic rows nor the corresponding marker is parser drift rather than an empty result.

Branch-only research made seven fixed, bounded CAL GETs across three runs (three structural pages, two negative pages, and one repeat of those same two negative pages after correcting a local visible-text extractor). All requests had hard time/size caps; no dialect/source/citation enumeration or lexical-entry traversal occurred. Detailed evidence and raw semantic shapes are recorded in `docs/research/issue-13-external-citations.md`.

**Implication:** expose caller-controlled dialect discovery, one-dialect source discovery, and one-source citation retrieval as separate bounded operations. Keep private endpoint/form fields hidden, do not invent pagination, never auto-follow lexical-entry links, and keep this result model distinct from both English citation-text search and online-corpus passage retrieval.


## R-021 — Current full-entry citations expose structural item/separator semantics

**Rechecked:** 2026-09-06.

Issue #41's focused `br N` probe shows that current `cal_entry_web.php` citation groups wrap each citation in `span.cit-item` and wrap the punctuation *between* citations in `span.cit-sep`. Citation content itself may contain semicolons: the current `BT Yev 76a(40)` citation includes one inside its transliteration and another clause semicolon in the rendered translation. Current entries also pre-render hidden alternate `span.cit-script` representations and distinguish unlinked references with `span.cit-ref-plain`.

The old semantic parser flattened those boundaries and then treated whitespace-adjacent semicolons as citation separators. That can inflate a rendered three-citation group to four or more parsed citations and trigger the otherwise-correct citation-count drift guard. It can also mix hidden alternate script text into the visible citation representation.

Source: https://cal.huc.edu/cal_entry_web.php?lemma=br+N and `docs/research/issue-41-lexicon-citation-count-drift.md`, rechecked 2026-09-06 with three fixed requests to that single entry (final structural probe run `34024100169` used the production CAL-MCP User-Agent). No neighboring entries were enumerated.

**Implication:** current structural `cit-sep` boundaries must take precedence over punctuation splitting; hidden alternate `cit-script` variants must not contaminate visible citation text; safely delimited `cit-ref-plain` references may be preserved with a null URL. Legacy/reduced markup without structural separators may retain the existing semicolon fallback. Rendered citation-count equality remains a strict fail-closed invariant.


## R-022 — Current one-text concordance rows are inline BR-delimited streams

**Rechecked:** 2026-09-06.

A release-blocking live check of `newconcord.php?text=13250&cset=S` found that CAL still returns HTTP 200, the expected `Frequencies of lemmas in text 13250` marker, and 41 `showKWIC.php` lemma links with the same `lemma`, `charset`, and `texts` semantics. The row layout has changed from the reduced table-row shape captured on 2026-09-05: current rows are rendered in an inline `span` stream and separated by `<br>`, for example an integer frequency and dotted filler followed by the lemma link, `:`, and the gloss.

One fixed branch-only probe made one CAL GET with a 20-second timeout and 256 KiB cap; it returned 7,071 bytes. No text enumeration, pagination, KWIC follow-up, or retry occurred. Detailed evidence and the reduced structural fixture are recorded in `docs/research/issue-42-text-concordance-parser-drift.md`.

Source:

- https://cal.huc.edu/newconcord.php?text=13250&cset=S

**Implication:** the single-text concordance parser recognizes the current BR-delimited semantic rows while retaining the earlier table parser as a strict compatibility fallback. Required frequency/link/gloss semantics and link/request consistency checks remain fail-closed. The public MCP schema, request contract, provenance, and one-request bound do not change.

## R-023 — v0.1 release validation separates built-artifact proof from capped live drift smoke

**Rechecked:** 2026-09-06.

Issue #15 release research established two distinct validation boundaries. The existing `tests/test_bootstrap.py` proves the editable development install can launch `cal-mcp` over stdio and expose the frozen 26-tool schema without CAL traffic, but current CI does not yet build a wheel/sdist and install that wheel into a fresh environment. Release evidence therefore requires a built-artifact clean-install/stdio check rather than reusing editable-install success as proof of publishability.

A previous branch-only release probe (workflow run `33995822616`) exercised eight representative released service families under concurrency 1, retries disabled, cache disabled, and a hard **9 CAL-request** budget. It exposed genuine current-CAL parser drift in lexicon and one-text concordance (#41/#42), both now fixed through their own research/TDD/review loops. The same probe showed that the MCP client may return a tool result with `is_error=true` for server-side parser failure, so a returned result object cannot be treated as smoke success without inspecting that flag.

Current shared-client exceptions distinguish network/upstream failures from `CalContentError`, while each domain exposes a dedicated parser-error subclass. Permanent live smoke can therefore diagnose domain parser exceptions as drift and network/upstream exceptions as availability/HTTP failures without changing the public MCP error contract. The researched smoke set remains nine requests total: one two-request exact lexicon success plus one request each for text search, text concordance, bibliography, dictionary collation, external citations, Targum comparison, and Syriac Peshitta comparison. No result links or pagination are followed.

PyPI's current official Trusted Publishing documentation recommends GitHub Actions OIDC with job-level `id-token: write` and the PyPA publishing action. PyPI must separately trust the repository/workflow (and optionally a GitHub `pypi` environment); repository code cannot infer or create that account-side trust. A pending publisher can create a new project on first upload but does not reserve its name before publication.

Sources and full evidence: `docs/research/issue-15-v0.1-release.md`; https://docs.pypi.org/trusted-publishers/; release research workflow run `33995822616`.

**Implication:** v0.1 ships an offline built-wheel/stdio gate and a separate opt-in/scheduled nine-request drift smoke. Publishing automation is compatible with PyPI Trusted Publishing, but documentation must not claim a successful PyPI release until the external trust prerequisite and actual upload have succeeded.


## R-024 — Current CAL text pages use more than one lexical-token link family

**Rechecked:** 2026-09-08.

Issue #79's bounded Tel Dan probe established that current `get_a_chapter.php?file=13250` rows link lexical tokens through `getlex.php?coord=...&word=...&hasvariant=0`, while the current paginated `BT AZ` text (`file=71026`) still exposes `bablex.php?coord=...&word=...` token links. Tel Dan with and without upstream `page=0` returned the same 9,002-byte HTML, so page-number mapping is not the regression. The file-info link, unpaginated line text, decimal token coordinates/word indexes, and comment links remain semantically intact.

Detailed evidence and probe load are recorded in `docs/research/issue-79-tel-dan-text-page.md`. The branch-only probe made four fixed Tel Dan GETs total and was removed before planning; no linked token analysis or neighboring text/page traversal occurred.

**Implication:** text-page parsing must recognize both current CAL lexical-token endpoint families while preserving the exact returned URL and existing coordinate/index validation. Do not infer tokens from unlinked text, replace one endpoint globally with the other, or expose CAL-private link parameters in the MCP schema.


## R-025 — Mandaic collection 74 mixes subdivided and direct text routes

**Rechecked:** 2026-09-08.

Issue #97 corrects the route assumption introduced by #95. Current CAL does not expose every `74...` Mandaic file through the same `showsubtexts.php` / `get_a_chapter.php?...&sub=NNN` workflow. A bounded live menu audit found both route kinds inside the same collection and even inside the same numeric subfamilies.

The current live menu snapshot exposes these files through `showsubtexts.php`: `74401`, `74402`, `74410`, `74411`, `74421`, `74422`, `74423`, `74428`, `74430`, `74432`, `74701`, and `74923`. It exposes `74420`, `74424`, `74425`, `74426`, `74427`, `74429`, `74431`, and `74501` directly through `get_a_chapter.php`. Independent browser/index evidence also shows direct `74716`/`74717` and subdivided `74700`. Therefore neither `74`, `744`, nor `747` is a valid route discriminator.

A post-review bounded direct-page probe of `74717` confirmed HTTP 200 with the expected file heading, ordinary line/token coordinates, the first `getlex.php` token link, and no previous/next-page navigation. The reduced `tests/fixtures/cal/text_page_mandaic_direct_74717.html` fixture preserves only those parser-relevant semantics.

Five fixed branch-only CAL GETs were made in total: four menu/rendering requests while resolving route classification and one direct-page request for `74717`. Each had a 15-second timeout and 512 KiB cap. No token, comment, next-page, catalogue-child, or other returned navigation link was followed. Detailed evidence is in `docs/research/issue-97-mandaic-route-scope.md`.

**Implication:** `cal_text_page` keeps one public schema and one-request behavior, but private Mandaic route selection must be per-file. A current allowlist selects only CAL files explicitly observed as subdivided; all other `74...` files use the direct Mandaic page-1 route rather than inventing `sub=NNN`. Explicit public `subtext_id` and non-Mandaic routing remain unchanged. New subdivided files require researched allowlist updates rather than prefix inference or runtime discovery.

### 2026-09-09 exact-head review amendment

A fresh independent check of the same current Mandaic menu found three subdivided `747xx` rows omitted by the first partial observation: `74702`, `74711`, and `74714`. The current `747xx` subdivided set is therefore `74700`, `74701`, `74702`, `74711`, and `74714`; neighboring rows `74703`–`74710`, `74712`–`74713`, and `74715`–`74723` are direct links. This confirms again that `747` is a mixed route family and cannot be handled by a prefix rule.

The review did not traverse those texts. It classified the menu's own destination hrefs and recorded the complete current `747xx` mapping in `docs/research/issue-97-review-747xx-route-addendum.md`.

**Amended implication:** the private subdivided-file allowlist must include `74702`, `74711`, and `74714` in addition to the previously researched entries. Any future route change still requires explicit current-menu evidence rather than arithmetic inference or runtime probing.

## R-026 — Current Syriac Peshitta book rows use shallow catalogue navigation

**Rechecked:** 2026-09-09.

Current CAL OT and NT Peshitta category pages no longer expose their biblical book rows as direct text-page links. Representative current rows such as `62001 P Gn` and `62040 P Mt` link to `showsubtexts.php` with a decimal book selector; the immediate destination is a shallow chapter catalogue whose chapter rows then use ordinary `file` + `sub` text-page navigation. This route is distinct from Syriac grouped navigation selected by CAL's `keyword` field.

Focused evidence and bounded request details are recorded in `docs/research/issue-110-syriac-peshitta-subtext-routing.md`.

**Implication:** Syriac category parsing preserves three navigation kinds: direct `text`, grouped `group`, and shallow `catalogue`. Peshitta book rows use `catalogue` and compose explicitly through `cal_text_catalogue(category_id=<returned upstream_id>)`; CAL-MCP does not prefetch chapters or expose private selector/form controls.

## R-100 — Jerusalem Talmud line coordinates include a folio-side letter (2026-12-03, #382)

The [Galilean catalogue](https://cal.huc.edu/showsubtexts.php?subtext=53) lists Shabbat as file `53300`, subtext `12`. Its [first page](https://cal.huc.edu/get_a_chapter.php?file=53300&sub=12&page=0) returns 48 lines and reports 18 pages. The token links on that page carry 14-character coordinates such as `533001202b0802`. They start with file `53300`, two tractate digits and two folio digits, followed by one of CAL’s observed side letters `a`–`d` and four digits.

[Word index 1 on that line](https://cal.huc.edu/getlex.php?coord=533001202b0802&word=1) returns a linked analysis for `)ty V` through the existing token-analysis parser. CAL supplies an explicit no-data response for indexes 4 and 6. Index 0 returns a separate post-table markup shape that the existing token-analysis parser rejects. That failure concerns the lexical response, after the coordinate has already been accepted.

**Implication.** Validate the observed shape on Jerusalem Talmud text pages and bind it to the requested file and tractate. Preserve the coordinate and word index exactly for the existing token-analysis request. Both operations keep their current request budgets.

## R-081 — Current Peshitta token sense outlines omit closing dialect tags

**Observed:** 2026-10-10, Peshitta John 1:1–4, `getlex.php?coord=620430101&word=1`; see release-blocking issue #261 and `docs/research/issue-261-unclosed-dial-outline.md`. CAL emits an unclosed inner `<dial title="except for OA">-OA</sup>` inside a `span.dial-tag > sup` sense outline after a valid linked `)yt V` token result table. A blind depth counter treated the legitimate following `<hr>` as still inside the outline, rejecting common verbs and particles as parser drift. The parser must implicitly close only the direct `sup > dial` mismatch when `sup` closes; other unbalanced markup, stray post-table text and in-outline `<hr>` stay parser drift. This is a bounded structural repair, not a new source model or tolerance for arbitrary malformed CAL HTML. A complete 37-token live acceptance also depends on request pacing issue #262 and is deliberately separate from offline fixture tests.

## R-080 — Sequential token analysis exceeds CAL's tolerated request rate

**Observed 2026-10-10; implemented policy decision D-024.** The installed-wheel Peshitta John 1:1–4 evaluation sent 37 sequential token analyses in approximately 4.6 seconds (~8 CAL requests/s), eliciting six HTTP 429 responses. This proves that limiting `max_concurrency` without pacing is not sufficient. The shared HTTP client previously discarded `Retry-After` and treated 429 as a terminal, non-retryable `upstream_http`. The rate-limit response is CAL's direct signal to reduce load. A three-second MCP process-wide transport-start interval plus typed 429 and bounded hint-aware retries is documented by issue #262, its dated research/plan, and D-024. The subsequent installed-wheel #261 run at about 1.2 seconds/request still received 3/21 HTTP 429, motivating the superseding 3-second live default. A 37-token paced live acceptance is separately gated and must use strict outbound request counting; zero 429 cannot be presumed from offline tests alone.

**R-080 follow-up observed 2026-10-10.** One measured installed-wheel MCP trial with exactly 3.002219291-second minimum spacing encountered HTTP 429 on the 10th request after nine 200 responses, and stopped at 10/38 capped attempts (run 38083038703). The upstream rate/window is unknown, so fixed minimum spacing is not sufficient evidence for safe 37-token completion. A shared terminal-429 cooldown is now required as a protective behavior, pending independent verification and a separate future calibration decision.

## R-086 — Dialect KWIC reports unrenderable examples separately from rendered hits

**Observed 2026-10-10, issue #266.** JBA `mlk N` dialect `71` responded with 271 reported examples and a literal `error: line not found for 71600222x004133` between rendered KWIC target paragraphs. This is a CAL-generated unrenderable hit, not a malformed form summary or a text-bearing target. Reconciliation must use rendered hits **plus** explicitly recognized unrenderable notices for each following form count; the notice preserves its opaque coordinate and original message, with no invented target URL or context. Source-backed support is restricted to dialect-scoped BR-line form pages; unknown messages and text-scoped notices fail closed. No further CAL requests were made for this parser correction while upstream 429 behavior remains unresolved.

## R-080 slow acceptance follow-up — 2026-10-11 UTC

One independently reviewed installed-wheel MCP invocation completed all 37 Peshitta John 1:1–4 token analyses with zero HTTP 429, local refusals or parser drift. The authoritative private transport meter counted exactly 38 starts including the chapter page; caller waits were at least 60.000115 seconds after each completed operation, with concurrency one, retries zero, bounded cache and the normal three-second/eight-start protective limits preserved. Total elapsed time was about 37.5 minutes. This is evidence for that slow caller-controlled invocation only, not a CAL quota or safety at the default pace. Source/artifact binding, exact provenance, decision, controls and sanitized measurements are in `docs/research/issue-262-slow-acceptance.md` and its JSON companion. No upstream content or 38-attempt runner is included.

## R-087 — Recent bibliography is a CAL-owned snapshot (2026-11-04, #39)

The official [CAL bibliography index](https://cal.huc.edu/bibliography/index.html) links the “five most recent years” view to parameterless [GET /getrecentbib.php](https://cal.huc.edu/getrecentbib.php). The current rendered page is titled `CAL Recent Bibliography` and displays ordered publications from 2021–2025 although the calendar year is 2026. Raw one-GET structural probes from 2026-10-10 measured 63,520 response bytes, 126 paragraph blocks and no apparent continuation/form; they do not establish the number of actual records or formal publication-year data fields. Preserve CAL's order, repeated-looking citations and links; do not infer calendar-year ranges or synthesize record groups. There is no known explicit empty marker for this recent view, so an unrecognized zero-record response must remain parser drift. See `docs/research/issue-39-recent-bibliography.md` for dated evidence, provenance, limits and original bounded run links. No CAL pages are stored as fixtures; only reduced structural excerpts are kept.

## R-088 — Bibliography typed navigation needs exact URL identity (2026-11-07, #328)

Current reduced CAL bibliography fixtures from the author, keyword and lemma result surfaces show root-level links to `getbibauthor.php`, `getbibsigla.php` and `getbiblemma.php` with exactly one `myauthor` value. The shared link parser previously recognized any final filename match and ignored other query keys, meaning `/getbibsigla.php?myauthor=TADA&mode=changed` was advertised as the same typed follow-up as canonical `TADA`. Source paths with dot segments or extra directories and malformed percent escapes were likewise not validated before a typed result was constructed. A dated fixture-based audit and the narrow supported contract are in `docs/research/issue-328-bibliography-link-identity.md`. No CAL HTTP request was added; a failing test-only RED demonstrated 19 genuine noncanonical-link acceptances in both offline CI environments before the guarded parser change. Successful current CAL bibliography values and upstream source URLs remain unaltered.

## R-089 — A future 37-tool release needs a complete smoke gate (2026-11-07, #330)

After #39, current 0.2.0.dev0 source advertises 37 tools and the package verifier already checks all 37 on installation. However, `stdio_live_smoke.DEFAULT_SMOKE_CASES` and its anti-vacuity floor still represented the immutable published 12-case/11-CAL-backed v0.1.0 release. A future tag could therefore pass without invoking the newly exposed recent-bibliography tool in the exact release wheel. That operation separately passed a one-call installed-wheel E2E with 126 citations and one measured CAL start ([run 42310066016](https://github.com/alexsosn/CAL-MCP/actions/runs/42310066016)). Issue #330 extends the reviewed current matrix to 13 cases/12 CAL-backed with the published original identity and 25-attempt budget intact. No CAL requests were made for research or offline tests. See `docs/research/issue-330-current-release-smoke.md` and the issue TDD plan; historic v0.1.0 release evidence is unchanged.

## R-090 — Legacy citation fallback must preserve internal semicolons (2026-11-15, #336)

One bounded web recheck of
<https://cal.huc.edu/cal_entry_web.php?lemma=%29lh+N> still shows the
`BT Yom 9b(41)` citation containing `mˀlhˀ; snynˀ lkw`, alongside its
Syriac-script punctuation. This confirms the internal-semicolon distinction;
it does not establish a machine contract for arbitrary CAL punctuation. No
neighboring entries or context links were followed, and no full page is retained.

R-021's current structural separator handling already preserves such punctuation
when structural separators are present. The legacy fallback still split on a
semicolon with whitespace on either side. The locally saved composite legacy
fixture therefore fails the strict citation-count guard on development main.
That fixture rearranges excerpts, uses placeholder links, and includes synthetic
text/groupings; its metadata explicitly distinguishes it from a current CAL capture.

**Implication:** for legacy markup only, require whitespace on both sides of a
semicolon. Split reference-delimited slices before trimming, so a separator just
before the next anchor is removed rather than glued to the prior citation text.
Structural boundaries remain authoritative, including for whitespace-surrounded
semicolons inside text. Legacy whitespace-surrounded in-text punctuation remains
ambiguous; keep strict count validation instead of guessing. Public models,
provenance and request policy do not change. See the test-first
[issue plan](docs/plans/issue-336-legacy-citation-semicolons.md).

## R-091 — KWIC needs CAL's `T` spelling for ṭ lemma keys (2026-12-02, #360)

CAL lemma keys write ṭ as `+` (`)s+l N`, headwords `ˀsṭl`, `ˀsṭlˀ`); CAL's documented input
code writes the same letter as `T`. Three bounded requests on 2026-12-02 showed the two KWIC
forms treat `+` differently:

- `GET show1dialectKWIC.php?lemma=%29s%2Bl&pos=N&texts=6` searched the key correctly
  (45 examples for `)s+l N`, 2 for `)c+l) N`, two empty forms, grand total 47). Its heading
  echoes the key as `Looking for )sTl N in 6`, but the form summaries keep `+`.
- `POST showdialectKWIC.php` with `lemma=)s+l`, `pos=N`, `texts=60040`, `charset=S` dropped
  the `+`: `Looking for )sl N in dialect 60040`, 0 examples. This matches R-045, where the
  same form drops undocumented capitals.
- The same POST with `lemma=)sTl` found the lemma: `Looking for )sTl N in dialect 60040`, one
  hit at target `6004011436`.

**Implication:** `cal_kwic_dialect` keeps submitting the key unchanged and accepts a heading
that spells the requested key's `+` as `T`. `cal_kwic_texts` submits the lemma with `+`
written as `T` and accepts the same heading. Results, provenance and `lemma_key` keep the
canonical `+` key. Only this one substitution is accepted: a heading with `+` dropped, or
naming any other key, still fails closed. Request volume does not change. Other lemma-key
forms (Targum concordance and examples, bibliography lemma) were not rechecked. Reduced
fixtures: `kwic_dialect_astl_tet_heading_current.html`, `kwic_texts_astl_60040_tet_current.html`.

## R-092 — Reflex example entry links drop a numbered key's two digits (2026-12-02, #362)

`cal_targum_hebrew_reflexes` returns CAL reflex keys whose suffix often ends in a two-digit
number (`qTl V01`, `qTl V02` for MT הרג, id 747; `hpk V04`, `hpk V01`, `$ny V01` for MT הפך,
id 743; Onqelos). Two bounded `GET getOMT.php` requests on 2026-12-02 (`MT=747&cal=qTl V01`,
`MT=743&cal=hpk V04`) rendered `is rendered by Aramaic <a href="/oneentry.php?lemma=qTl V&cits=all">qTl V01</a>`
and `… lemma=hpk V … >hpk V04</a>`. The heading, link label and source selectors carry the
full key, but the lexicon-entry link names the entry without the number. The same happens
for a ṭ key (`qTl`) and a plain one (`hpk`), so it is not tied to the ṭ spelling tracked in #360.

**Implication:** when the requested reflex key's suffix is letters followed by exactly two
digits, accept an entry link naming the same lemma and letters without those digits, in
addition to the full key. The label must still equal the full key, and every other link
check is unchanged. CAL-MCP does not interpret the number and keeps CAL's full reflex key in
the result. The rule is not limited to `V`, but only `V` suffixes (`V01`, `V02`, `V04`) were
observed on Onqelos example pages; Neofiti pages were not rechecked. Request volume does not
change. Reduced fixture: `targum_reflex_examples_onqelos_743_hpk_v04_current.html`.

## R-093 — CAL echoes `q+l V` as `qTl V` on three specialist surfaces (2026-12-02, #366)

Three sequential requests confirmed that each endpoint accepts the submitted `+` key:

- `POST https://cal.huc.edu/showtargumKWIC.php` with `lemma=q+l`, `pos=V` returned 21 rows
  and a total of 1,798. The identifying title and count statement say `qTl V`. Links
  use `lemma=qTl` with the original POS, text selectors, and `charset=H`. CAL counted
  210 for Onqelos and 8 for TgJob.
- [TgJob examples](https://cal.huc.edu/show1dialectKWIC.php?lemma=q%2Bl&pos=V&texts=81004&charset=H)
  used `qTl V` in the heading, `q+l V` in the positive summary, and listed eight
  Hebrew-script hits, beginning at `8100401151`. The same response includes zero
  counts for `k+l V`, `q+lw N`, and `qtl V`, followed by a grand total of 8. The
  former exact-total check also rejected those zero summaries after the heading
  was corrected in the capture.
- [Bibliography for `q+l V`](https://cal.huc.edu/getbiblemma.php?myauthor=q%2Bl+V)
  used `qTl V` in the heading and returned one record, by J. Tropper in JNSL.

The three adapters accept the submitted key and the spelling obtained by replacing
every `+` with `T` in those echoes. Bibliography still accepts the escapes in R-075.
Targum examples validate the exact source group, the sole positive form's key and
hit boundaries, and the optional grand total. The adapters preserve CAL's links,
records, source coordinates, and the submitted key in the result and provenance.
Each tool still makes one logical CAL request. Reduced fixtures are listed in the
[fixture index](tests/fixtures/cal/README.md).

The candidate wheel launched over MCP stdio and listed all 37 tools. CAL returned
HTTP 429 to the first live tool request, so live verification stopped after one
transport attempt. Replaying the three full CAL responses through the installed
MCP server verified the 1,798 concordance count, eight TgJob hits, the bibliography
record, the submitted key, and source URLs and timestamps.

## R-094 — Dialect KWIC can group the `T` and `+` keys differently (2026-12-02, #367)

Five sequential checks established that `T` occurs in ordinary CAL concordance
links and that both key spellings are valid dialect selectors:

- [Peshitta James concordance](https://cal.huc.edu/newconcord.php?text=60040&cset=S)
  exposes the ordinary row `lemma=%29sTl+N` for "stole, garment". The page parses
  as 1,422 rows and returns `)sTl N` as this row's key with frequency 1.
  The [TgJob concordance](https://cal.huc.edu/newconcord.php?text=81004&cset=S)
  also exposes an ordinary link `lemma=qTl+V` for "to kill", with frequency 9.
  That full page hits the text-concordance parser's existing invalid-key guard.
- CAL dialect discovery for [`)sTl N`](https://cal.huc.edu/dKWIC.php?lemma=%29sTl+N)
  and [`)s+l N`](https://cal.huc.edu/dKWIC.php?lemma=%29s%2Bl+N) each returned
  21 dialect options and preserved the submitted spelling in the hidden lemma selector.
- [Syriac dialect KWIC for `)sTl N`](https://cal.huc.edu/show1dialectKWIC.php?lemma=%29sTl&pos=N&texts=6)
  used `)sTl N` for both the heading and the sole form summary, with 45 hits.
  For the [`)s+l N` request](https://cal.huc.edu/show1dialectKWIC.php?lemma=%29s%2Bl&pos=N&texts=6),
  R-091 recorded the same heading and 47 hits across four forms, including 45 for
  `)s+l N` and 2 for `)c+l) N`. The fixture showing the latter page represents
  CAL's response to the `+` request.

Keep both spellings as CAL supplies them. The identical heading establishes an
echo spelling and the different form groups establish that substituting across
query keys can change the evidence returned. `requested_form_listed` checks the
exact key in CAL's form summaries, so it is true for each of the two live
responses. See [D-014](wiki/decisions.md#d-014--dialect-kwic-reports-cals-per-form-grouping-instead-of-attributing-hits-to-the-requested-key).

## R-095 — TgJob's concordance links proper-noun keys with a capital `N` (2026-12-02, #369)

One `GET newconcord.php?text=81004&cset=S` (TgJob) on 2026-12-02, made through CAL-MCP's own
client, returned HTTP 200 with 2061 lemma rows. Exactly six rows failed CAL-MCP's returned-key
check, and `cal_text_concordance("81004")` therefore failed as `parser_drift` (the failure R-094
noted). All six are proper-noun or place-name keys with an undocumented capital `N`: `)hrN PN`,
`dtN PN`, `syxwN PN`, `tymN GN`, `byt@mrwN GN` and `qrN@hpwK PN` (which also has `K`). In
all six, `N` ends its word. On this page the pattern is consistent: of 51 proper-noun and
place-name keys, all 14 whose word ends in one of these letters use the capital (`)dM PN`,
`(wC GN`, `swP GN`, ...), and none uses the lower-case letter. A capital can also stand
mid-word elsewhere (R-045's `$lMn) PN`).

**Implication:** extend the observed returned-key capitals from `C`/`K`/`M` (R-045, R-072) to
`C`/`K`/`M`/`N`, and require that a key using them still contain a CAL consonant (including
`)`, `(`, `$`, `&` and `+`); otherwise `NAME PN` would pass as the vowel codes `AE`. Keys such
as `$M PN` (Shem) or `)N GN` (On), whose only other letter is written as punctuation, stay
accepted, and keys without these capitals, such as `($ N` ("moth"), are unaffected. Keys are
kept verbatim. As before, the KWIC tools still reject such a key as
input and point to the row's `kwic_url`, and any other undocumented capital still fails closed.
With the change the full saved TgJob page parses (2061 rows). Request volume does not change.
Reduced fixture: `text_concordance_81004_capital_n_current.html`.

## R-096 — CAL's robots policy closes getlex.php to CAL-MCP (2026-12-02, #372)

The `v0.2.0` release run [46966653885](https://github.com/alexsosn/CAL-MCP/actions/runs/46966653885)
stopped when `cal_token_analysis` got HTTP 403 from `getlex.php?coord=7102601002203&word=0`. The
other 27 CAL requests in that job, paced about 60 s apart, all returned 200. On 2026-12-02
the same call from a second machine and network, a second coordinate
(`getlex.php?coord=620430101&word=1`, which worked in R-081), and one `curl -i` with CAL-MCP's
User-Agent all returned 403. The 403 was nginx's bare default page. A maintainer
confirmed that `getlex.php` still opens in a web browser.

One read of `https://cal.huc.edu/robots.txt` (HTTP 200, `Last-Modified: Fri, 20 Nov 2026
01:43:16 GMT`, after the #340 acceptance run of 2026-11-15) explains it:

- a "Live User-Driven AI (Human explicitly requested)" section allows `/` for named agents only:
  `ChatGPT-User`, `Claude-User`, `PerplexityBot` and `Claude-SearchBot`;
- `User-agent: *` disallows `/getlex.php` (with `/cgi-bin/`, `/gifs/`, `/J/`, `/levy`,
  `/Schulthess`) and sets `Crawl-delay: 60`.

CAL-MCP identifies as `CAL-MCP/<version> (+https://github.com/alexsosn/CAL-MCP)`, so it falls
under `*`. Of the paths CAL-MCP requests, only `getlex.php` is disallowed, so only
`cal_token_analysis` is affected. Live requests to `getlex.php` stopped after the
four described; finding what the rule matches would mean probing CAL's access control.

**Implication:** CAL-MCP keeps its honest User-Agent and does not borrow a listed agent's name.
The maintainers have been asked to list CAL-MCP. Until then a 403 from `getlex.php` gets an
explicit public message pointing to the page in a browser, and the release smoke accepts
exactly that refusal for its token-analysis case (D-027). The request itself is unchanged
(one user-driven GET), so token analysis recovers without a release if CAL lists CAL-MCP.

## R-097 — CAL-MCP access authorization and getlex ceiling (2026-12-03, #374)

The CAL maintainer confirmed that CAL-MCP is listed in robots.txt and subsequently that access should be enabled within agreed limits. He specified six valid `getlex.php` requests per minute, requested notification of planned functionality additions, and full CAL credit for AI users. The project maintainer relayed these terms in #372. This records the agreed policy, not independent evidence of a successful request. No CAL data request was made for this change; an independent robots.txt read through the available web service was unavailable. The old v0.2.0 tag points to `3383020a68e9947a39eb0dd073e79d84cf4d43d8` and release run 47001268962 was in progress at research time. Do not rewrite that tag or start parallel live probes. A new reviewed artifact must satisfy D-028.

**Follow-up evidence:** the tagged v0.2.0 run 47001268962 completed successfully. Its installed-wheel MCP log (job 143894832259) records 21+13+13 successful scenarios; token_analysis is explicitly `ok`, not the historical policy exception. Actual transport counts were 22+13+14=49. PyPI publishing and GitHub release creation both completed successfully. The tag is immutable; its published client still has the old eight-start ceiling and needs a patch release. No additional live calls are needed to establish that access was restored at this time. The corrected artifact still needs its own release acceptance.

## R-098 — v0.2.1 published; word analysis verified live under the agreed ceiling (2026-12-03, #376)

The annotated `v0.2.1` tag points to `a52e489ef088abe82843fddf4d05d7cebfed5f7f`. [Release run 47080434606](https://github.com/alexsosn/CAL-MCP/actions/runs/47080434606) installed the exact built wheel (User-Agent `CAL-MCP/0.2.1`, inferred from the installed package version because the log does not record headers; six-request `getlex.php` ceiling counted from request return) and ran all 47 scenarios: 21+13+13 `ok`, with 22+13+14 = 49 actual CAL transport starts, each batch within its cap of 25, no retries and no 429. The single `getlex.php` request returned HTTP 200 and `token_analysis` was `ok`. This confirms that CAL serves word analysis to CAL-MCP under the access agreed in R-097. PyPI (`cal-mcp==0.2.1`) and the [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1) carry identical wheel and sdist SHA-256 digests. A fresh PyPI install reported `cal-mcp 0.2.1` and exactly 37 tools without contacting CAL. No other CAL requests were made for this record.

## R-099 — Mandaic KWIC returns M links and two context layouts (2026-12-03, #380)

The [dialect 74 response for `lyly#2 N`](https://cal.huc.edu/show1dialectKWIC.php?lemma=lyly%232&pos=N&texts=74) returned 463 ordered target anchors with `cset=M`, including repeats. CAL declared 460 for `lyly#2 N` and 3 for `lly N`. The existing parser reconciles all of them once it accepts `M`. The [Book of John context](https://cal.huc.edu/get_a_kwicchapter.php?file=74402&sub=004&cset=M&target=7440200406) uses standard linked rows. The [MandAmulet context](https://cal.huc.edu/get_a_kwicchapter.php?file=74702&sub=17&cset=M&target=7470217R12) has letter-bearing coordinates and one empty terminal lexical anchor at the next word index on a surrounding row.

[74798](https://cal.huc.edu/get_a_kwicchapter.php?file=74798&sub=1&cset=M&target=74798105) and [74799](https://cal.huc.edu/get_a_kwicchapter.php?file=74799&sub=0&cset=M&target=74799014) render plain rows. Their target is bold with display numbers `105` and `014`. Those numbers are the exact suffix after the file ID, including any leading zero. The requested subtext can be a prefix of that suffix. A 74799 surrounding comment link carries `74799020` with display number `020`.

**Implication.** Accept CAL’s `M` selector on the existing KWIC paths. Verify a plain target with the CAL target marker, the displayed identity and the request. Preserve a matching comment coordinate on another row, and keep unlinked surrounding rows without machine coordinates or tokens. Each step stays within its existing request budget.

## R-101 — Inline text concordances can have a blank gloss (2026-12-03, #388)

The [Bava Batra frequency index](https://cal.huc.edu/newconcord.php?text=71022&cset=S) returned 1,730 linked rows. CAL can leave the gloss blank after the colon following the KWIC link. The connected `cal_text_concordance` rejected the page with `CAL inline concordance row lacks a gloss`. The index gives one occurrence for `lylyt) N`. The recorded evidence does not say whether this is the row with the blank gloss. The [dialect KWIC for that exact key](https://cal.huc.edu/show1dialectKWIC.php?lemma=lylyt%29&pos=N&texts=71) returns coordinate `7102201073127`. The [token analysis](https://cal.huc.edu/bablex.php?coord=7102201073127&word=5) links to the dictionary key `lyly#2 N`.

**Implication.** For a complete inline row, preserve the blank gloss as an empty string. The required delimiter and link identity still verify the row. A blank gloss has no explicit CAL no-data marker.

**Page-level guard (2026-12-03, #390).** The per-row gloss check was the only check that failed if CAL's inline layout lost its glosses. An ordinary row is one without CAL's `no data found for <label>` marker. The parser now rejects a page with two or more ordinary rows when none of them has a gloss. The no-data marker is fixed CAL text, so it does not count: otherwise one no-data row would hide a page whose ordinary glosses had all gone blank. A page with only one ordinary row is still accepted with a blank gloss, because one row cannot show whether CAL left the gloss blank or moved it. A page of only no-data rows is also still accepted. The `13250` live smoke applies the same rule: it requires a non-empty gloss on an ordinary row. Neither check finds a last-row gloss moved to the next line, or output cut off after the last colon, while other ordinary rows keep their glosses.

**Installed MCP verification.** The candidate wheel returned all 1,730 rows, including one blank `gloss` with `cal_reports_no_data: false`. A separate `cal_kwic_texts` call using the index key `lylyt) N` returned one hit at `7102201073127`. Both responses carried CAL URLs and retrieval timestamps. The successful run measured two sequential transport starts with retries disabled. An earlier index-only verification stopped after one request because the raw-HTML count of colon-ended rows overestimated the number of blank glosses.

## R-102 — Text concordances report "no data found" for the whole text (2026-12-03, #392)

`cal_text_concordance("74420")` (Mandaic, plain text rows per R-042) failed with `parser_drift: CAL text concordance contains no recognizable lemma rows`. Three bounded `newconcord.php` requests on 2026-12-03, sent one after another through `CalHttpClient` with caching off:

- [`text=74420&cset=S`](https://cal.huc.edu/newconcord.php?text=74420&cset=S): HTTP 200, 2,202 bytes. The summary card has the heading `Frequencies of lemmas in text 74420`, the usual instruction line and one line `no data found for 74420`. There are no lemma rows and no KWIC links.
- [`text=99999&cset=S`](https://cal.huc.edu/newconcord.php?text=99999&cset=S), an arbitrary ID that was not checked against the catalogue: HTTP 200 and the same page byte for byte apart from the ID.
- [`text=55430&cset=S`](https://cal.huc.edu/newconcord.php?text=55430&cset=S) (Christian Palestinian Aramaic, plain text rows per R-042): HTTP 200, 109,066 bytes, an ordinary linked index (for example `ˀb, ˀbˀ n.m.: father`).

**Implication.** CAL’s page-level `no data found for <text_id>` line is an explicit CAL no-data state, as with `NO LINES FOR … ARE CURRENTLY STORED` for text pages (D-018). Report it as `status: not_found` with no lemmas only when the page has no rows: the marker follows the matching heading (after at most one other unlinked line, currently CAL's instruction line), only linked page chrome follows it, and nothing on the page looks like a lemma row or KWIC link. It does not show whether the text exists: `74420` is a real text (R-042), and CAL renders the same page for the arbitrary `99999`. Plain text rows do not predict an empty index. The row-level `no data found for <label>` gloss (R-045) is unchanged.

**Installed MCP verification.** A wheel built from the candidate and installed in a fresh environment was called over MCP stdio on 2026-12-03. `cal_text_concordance("74420")` returned `status: not_found`, no lemmas, and CAL provenance with the source URL and retrieval time. `cal_text_concordance("13250")` returned `status: found` with 41 rows, the first being `ˀb, ˀbˀ n.m.: father`. Each call made one request. A first run stopped after its `74420` request because of a client-script error, so the check used three sequential requests in all.

After review, the check was tightened to the rule in `docs/tools/concordance.md`:
- the unlinked marker must follow the heading, after at most one unlinked line;
- only linked lines may follow it;
- no line may start with a frequency;
- the raw page must not contain `showkwic` in any letter case.

Offline, the captured full `74420` and `99999` pages still give `not_found`, and `55430` gives `found` with 1,047 rows.

Later on 2026-12-03 (UTC), while CAL was offline for a few hours, three attempts to repeat the stdio check for `74420`, using a wheel built from an intermediate tightened commit, each ended in `network: CAL request timeout`. Those runs used the server's default client settings, which retry a timeout once, so they made at most six transport starts. No further attempts were made while CAL was down. Once CAL was back, a wheel built from the final code (`0277145`) and installed in a fresh environment returned `status: not_found`, no lemmas and CAL provenance for `74420` over MCP stdio (retrieved 2026-12-03T23:36:19Z), in one request.

Requests for #392 so far:
- one connected-tool call for `74420`;
- the three evidence requests above;
- two stdio runs on the first candidate (three requests: the first run's client script failed after its `74420` request);
- the three timed-out rechecks;
- one successful final recheck.

## R-103 — CAL publishes an Automated Access Policy (2026-12-04, #394)

CAL now publishes an [Automated Access Policy](https://cal.huc.edu/automated-access.html). One GET on 2026-12-04 with CAL-MCP's User-Agent (`CAL-MCP/0.2.1 (+https://github.com/alexsosn/CAL-MCP)`) returned HTTP 200 with `Last-Modified: Thu, 03 Dec 2026 16:00:17 GMT`; the page says "Last updated: 12/02/2026". Its HTTP response carries `Link: <https://cal.huc.edu/automated-access.html>; rel="terms-of-service"`, as does robots.txt. One GET of [robots.txt](https://cal.huc.edu/robots.txt), about 30 s later, returned HTTP 200 with `Last-Modified: Thu, 03 Dec 2026 17:20:01 GMT`. Its header comment points to the policy, and it now has a `User-agent: CAL-MCP` group with only `Allow: /` and no `Crawl-delay`. The `User-agent: *` group still disallows `/getlex.php` and sets `Crawl-delay: 60`, but under RFC 9309 a client that matches its own group follows only that group. CAL also listed `ClaudeBot` (`Crawl-delay: 3`, disallowing `/showtargumKWIC.php` and `/ask_ai_prompt.php`) and `Reflectionbot` (disallowing `/getlex.php`, `/ask_ai_prompt.php` and `/oneentry.php`). No other CAL page was requested. The policy's contact address is deliberately not recorded here.

The policy in summary:

- **§1 Welcome uses.** Interactive, low-volume use by scholars and students, including through software and AI assistants acting on a person's behalf, such as looking up a lemma, analysing a passage or retrieving a concordance for the user's question.
- **§2 Not permitted without written permission.** Systematic or bulk retrieval of entries, texts, parsings, concordances or citations, including crawling, scripted traversal, prefetching or cache warming; building a local copy, mirror or derived dataset; republishing CAL content or making it available through another service; training or fine-tuning models; circumventing access controls, rate limits or referer checks, or disguising the source of requests.
- **§3 Technical requirements.** An honest, stable User-Agent naming the tool with a contact URL or email. Requests one at a time and not faster than one every few seconds. In its words: "Heavy pages, such as KWIC concordances, need more spacing. Complicated pages requiring heavy database searching, in particular lexical display of parsing tags, should be spaced no closer than 10 seconds apart to avoid 403 responses." Honor robots.txt and stop on 403 or 429. Cache only briefly and only for the user's current session.
- **§4 Attribution.** Cite CAL with the retrieval date and page URL, as on CAL's citation page; tools should show users source URLs and retrieval dates.
- **§5–6.** No endorsement or warranty; CAL remains the authority for its data. CAL may rate-limit or block non-compliant clients. The policy does not change the copyright or licensing terms of CAL texts and data.

**Which pages show parsing tags.** CAL's word-analysis pages show the parsing of one token, for example `)mr verb G` in `token_analysis_multi_lexeme_verb_current.html` (from `getlex.php?coord=56000112010&word=0`). They are `getlex.php` and, for Babylonian Talmud tokens, `bablex.php` (R-024, R-030, R-101). Lexicon, gloss-search and browse pages show only a lemma's part of speech, and text, KWIC and concordance pages link to word analyses rather than showing them. `cal_token_analysis` is the only tool that requests `getlex.php`. No tool requests `bablex.php`; CAL-MCP only validates and preserves its links.

**Verdicts against `main` at 087fda6** (offline code reading; D-029 and D-030 record the decisions):

| Policy point | Verdict |
| --- | --- |
| §3 User-Agent | Compliant: `CAL-MCP/<version> (+https://github.com/alexsosn/CAL-MCP)` names the tool with a contact URL and matches the `CAL-MCP` robots group. |
| §3 robots.txt | Compliant: the `CAL-MCP` group allows `/`; requests follow explicit tool calls only. |
| §3 one at a time | **Fixed:** the live default client allowed two requests in flight (`max_concurrency=2`); it now sends one at a time. |
| §3 one every few seconds | Compliant: 3 s between starts and at most 8 starts per 60 s (D-024). |
| §3 heavy pages such as KWIC | **Decided in D-030 (#396, 2026-12-05).** KWIC gets its own sentence ("more spacing", no figure), which suggests it is separate from the 10 s tier. But "in particular" introduces parsing tags as an example of "complicated pages requiring heavy database searching", so the text does not clearly exclude KWIC and concordance searches from that tier. Under either reading, the ordinary 3 s spacing that D-029 left in place was less than asked. D-030 takes a conservative interim reading until the CAL maintainer answers: the KWIC and concordance pages CAL-MCP requests share the word-analysis queue (one at a time, each more than 10 s after the previous heavy page of any kind returned). |
| §3 parsing tags ≥ 10 s | **Fixed:** `getlex.php` requests could start 3 s apart (six per rolling minute). Word-analysis pages now start strictly more than 10 s after the previous one returned. |
| §3 stop on 403 | **Fixed:** a 403 was never retried, but it did not pause later requests, and the stdio smoke runner did not stop on it. |
| §3 stop on 429 | **Fixed:** a terminal 429 already started a ≥ 60 s pause, but a valid `Retry-After` of 1–2 s allowed one automatic retry (D-024). |
| §3 caching | Compliant: in-process memory only, 128 entries, 900 s TTL, no disk or database, discarded when the process ends, and disabled by `cache_enabled=False` (D-008). |
| §4 attribution | Compliant: every result carries `source_url` and `retrieved_at`; the server instructions ask AI clients to credit CAL and cite both (D-028). |
| §2 prohibited uses | Compliant with the existing boundaries (D-001, D-008): no crawling, prefetch, cache warming, mirroring, persistence or training. CAL-MCP fetches only what a user's tool call asks for, under the maintainer's agreement (R-097). |

**Implication:** see D-029. Request load can only fall. The only CAL requests for this entry were the two reads above.

**Follow-up for #396 (2026-12-05, no CAL request).** Re-reading the recorded §3 text above gives no figure for "more spacing" and no list of the pages it calls "complicated pages requiring heavy database searching". Supporting evidence already recorded: CAL's robots.txt disallows `/showtargumKWIC.php` for `ClaudeBot`, which suggests that CAL treats at least that KWIC page as costly. Mapping the CAL pages CAL-MCP requests from the code: `dKWIC.php` serves `cal_kwic_dialects`, `showdialectKWIC.php` serves `cal_kwic_texts`, `show1dialectKWIC.php` serves `cal_kwic_dialect` and `cal_targum_concordance_examples`, `get_a_kwicchapter.php` serves `cal_kwic_full_context`, `newconcord.php` serves `cal_text_concordance`, `showtargumKWIC.php` serves `cal_targum_concordance`, and `getOMT.php`/`getNMT.php` serve `cal_targum_reflex_examples`. D-030 records the decision; which pages the 10 s rule covers remains a question for the CAL maintainer.

## R-104 — v0.2.2 published; CAL served the full release gate under its Automated Access Policy (2026-12-05, #399)

The annotated `v0.2.2` tag points to `bb4a4a48a949256a71d195c080665d46ebae55a4`. [Release run 47548247409](https://github.com/alexsosn/CAL-MCP/actions/runs/47548247409) installed the exact built wheel (User-Agent `CAL-MCP/0.2.2`, inferred from the installed package version because the log does not record headers) and ran all 47 scenarios: 21+13+13 `ok`, with 22+13+14 = 49 actual CAL transport starts, each batch within its cap of 25. All 49 logged responses were HTTP 200; there was no 403, no 429 and no retry. The single `getlex.php` request returned HTTP 200 and `token_analysis` was `ok`. The smoke spaces CAL-backed cases about 60 s apart, so this confirms that CAL serves CAL-MCP 0.2.2, not the D-029/D-030 10-second heavy-page spacing itself; deterministic tests cover that. PyPI (`cal-mcp==0.2.2`) and the [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2) carry identical wheel and sdist SHA-256 digests (`88a79a34fb87c1de7288fa2a901c7d21fbb2be5b6bd354491448341ad920d46b`, `836ad55074c70aa0cbc0c255c3526514051224ca6795eeea3e6f178f6caa455c`). A fresh PyPI install reported `cal-mcp 0.2.2`, exactly the 37 release tools and server instructions that credit the Comprehensive Aramaic Lexicon, without contacting CAL. An earlier tag attempt (run 47546111171, cancelled before publication so the docs could ship in released form) had sent 8 CAL requests, all HTTP 200. No other CAL requests were made for this record.

## R-105 — CAL's authenticated JSON API for word analysis (2026-12-07, #402, #403)

CAL publishes a [JSON API guide](https://cal.huc.edu/cal-api-guide.html) for pre-authorized users. The project maintainer holds a personal key issued by the CAL project; its responses report `X-Units-Limit: 5000`. No correspondence is quoted or summarized here, and no key is recorded anywhere in the repository.

**The guide**, read on 2026-12-07 in the morning and again at 19:07 UTC (`Last-Modified: Mon, 07 Dec 2026 16:43:42 GMT`, so CAL updated it during the day), in summary:

- **Endpoints.** `getlex_api.php` returns the same data as `getlex.php`'s lexicon display for one word of a text (`coord`, `word`, `hasvariant`; pass `hasvariant=1` if the word has an adjacent manuscript variant, which sets `has_variant_note`), as JSON; 1 unit per call. CAL's own text pages link tokens with `hasvariant=0` (R-024), and the guide's examples use it too. `getlex_line_api.php` returns the same per-word object for every word of one line; 1 unit per word, nothing for a 404.
- **Keys.** Issued by the CAL project, whose contact the guide gives as `skaufman@huc.edu` (CAL-MCP's `key_request` uses this address; its email template is the project's own, from #402), to a named user, with scopes (the endpoint names without `.php`), a daily quota and an optional expiry. Sent in the `X-API-Key` header on every request, never in the URL; kept in an environment variable or a tool's secrets setting, never in code, a public repository, a shared document or a screenshot. A leaked key is revoked and replaced. Use is subject to the Automated Access Policy (R-103).
- **Quota and rate.** The default daily quota is 2,000 units and resets at 00:00 UTC. Successful responses carry `X-Units-Limit` and `X-Units-Remaining`. A short-term rate limit of about 30 requests per minute per key, with a small burst, answers HTTP 429. Clients should cache results for no more than one month rather than re-request the same word.
- **Errors.** JSON `{"error": "message"}` with 400 (bad input), 401 (missing, malformed or unknown key), 403 (revoked, expired or not authorized for the endpoint), 404 (no data), 429 (daily quota or rate limit) or 503 (temporarily unavailable).
- **Response.** `type` is `parse` (variants → typed morphemes → dictionary entries with header and hierarchical senses) or `prose_comment` (a hand-written note: `form` and `comment`). Morpheme types are `lemma`, `proper_noun`, `non_aramaic`, `part_of_previous_word` and `incomplete`. `gloss_html` and `dialect_html` keep CAL's markup. The afternoon version adds each entry's `senses_status`: `available`, `excluded` (a very frequent lemma such as `dy c`, `dy p`, `w_ c`, `l_ p` or `d_ p`, whose senses are withheld as on `getlex.php`; the header is still returned and `senses_excluded_reason` says why), `none_on_file`, or `no_lexicon_entry` (`header` is `null`). `senses` is empty unless the status is `available`, and clients should rely on `senses_status`, not `meanings_found`.

**Morning probe** (8 calls at least 11 s apart, 17 units; User-Agent `CAL-MCP-research/0.2.2 (+https://github.com/alexsosn/CAL-MCP)`; key from an untracked local `.env`, sent only in the header). Results, the layout issues found and a reproduction for each are recorded in #403. In short: every `getlex_api.php` answer for `11200204`/6, `56000112010`/0, `620570101`/1 and /2, `5101801011`/0 and the Jerusalem Talmud letter coordinate `533001202b0802`/1 was HTTP 200 `parse`; `620570101`/99 was a 404 `{"error": …}` that cost a unit; one `getlex_line_api.php` call for `620570101` returned 10 words for 10 units. Every body began with `<meta http-equiv="Content-Type" content="text/html; charset=utf-8">` and seven newlines although the `Content-Type` was `application/json; charset=utf-8`; every response had `Cache-Control: no-store`. Compared offline with the HTML parser on the same words, the JSON carries everything `cal_token_analysis` returns plus typed morphemes, parse codes, manuscript variants, homonym numbers and the full sense hierarchy with dialect tags. The same day, one `getlex.php` page request sent with this research User-Agent, which is not the `CAL-MCP` agent named in CAL's robots.txt, was refused with HTTP 403 and was not retried; the API calls with it were served. All later requests used `CAL-MCP/0.2.2 (+https://github.com/alexsosn/CAL-MCP)`.

**Afternoon re-probe** (19:07 UTC, after the guide changed; 6 calls 11 s apart, 6 units, `CAL-MCP/0.2.2`): `11200204`/6, `620570101`/1 and /2, `56000112010`/0 and `5101801011`/0 returned HTTP 200 and `620570101`/99 a 404 with the same error body, charged one unit. Compared with the morning:

- the `<meta …>` prefix is gone; `Content-Type` and `Cache-Control: no-store` are unchanged;
- every entry has `senses_status` and `senses_excluded_reason`. `gwgl N`, `)syr N` → `)syr A`, `)mr V` and `nbw)h N` are `available` with a `null` reason; `w_ c` and the redirect `d_ p` → `dy p` are `excluded` with a reason string;
- `d_ p` → `dy p` now returns the target header (`dy p`, `dy`, `prep.`, "of, genitive particle") and `meanings_found: true`; in the morning it had `header: null` and `meanings_found: false`;
- the markup in `gloss_html` and `dialect_html` across all five full responses uses only `<dial>`, `<i>`, `<b>`, `<small>` and `<sup>`, with no literal `<`;
- unchanged: no surface form in a `parse` response; morpheme-level `binyan_label` still holds the decoded parse (`verb G`, `noun sg. emphatic`), not the stem tag the guide describes; `formal_shape` and `vocalized_shape` as before; numeric character references and `<small>` in `gloss_html`.

**Opt-in live check** (`tests/test_token_analysis_api_live.py`, 19:13 UTC, `CAL-MCP/0.2.2`): `cal_token_analysis_api` for `11200204`/6 through the in-process server returned `found`, a `parse` analysis, integer `quota` values and both provenance URLs, with the key nowhere in the result. It ran twice, one request each; the first run failed after its request on a test-side attribute name.

So, of the issues listed in #403, issue 1 (HTML before the JSON) and issue 6 (excluded senses look missing) are fixed by CAL; 2, 3, 4, 5, 8 and 9 stand; 7 was withdrawn. The API fixtures in `tests/fixtures/cal_api/` are reduced from the afternoon responses.

**Requests for this record:** two GETs of the guide, 15 `getlex_api.php` calls and one `getlex_line_api.php` call (25 units), and the one refused `getlex.php` request above. **Implication:** see D-031.

## R-106 — CAL's API guide documents `pos_description` before the API sends it (2026-12-08, #403)

Re-read before the v0.3.0 release: CAL's [JSON API guide](https://cal.huc.edu/cal-api-guide.html), fetched on 2026-12-08 at 20:48 UTC with `CAL-MCP/0.3.0 (+https://github.com/alexsosn/CAL-MCP)`, had changed again since R-105 (`Last-Modified: Mon, 07 Dec 2026 23:11:36 GMT`). Compared with the 19:07 UTC copy:

- **New field.** A `lemma` morpheme has `pos_description`, "the decoded part-of-speech and form information taken from pos_code", for example `verb G`, `noun sg. emphatic` or `adj. sg. abs. or construct`, and `null` "for other parts of speech". The guide gives this field to lemma morphemes only.
- **`binyan_label` clarified.** The guide already described it as the short stem tag (R-105); it now adds that it has "the same form on a lemma morpheme and inside senses" and is `null` for every morpheme that is not a verb. It documents the field for lemma morphemes and senses only, not for proper nouns or the other morpheme types. This answers #403 issue 3 in the guide.
- **New section** on parsing-data lemma strings and how CAL derives `lookup_key` from them: split on `+` or `;`, keep the lemma and only the part-of-speech letter, change `T` to `+`, and `P`, `a` and `n` to `R`, `X` and `b`; proper names (`PN`, `GN`) are not converted, and the reverse conversion cannot recover the digits.
- Wording only: `prose_comment`, `redirect_from`/`redirect_to` and `meanings_found` no longer name CAL's internal tables.

**Live check** (20:48 UTC, 2 `getlex_api.php` calls 11 s apart, 2 units, the key only in `X-API-Key`): `11200204`/6 and `56000112010`/0 returned HTTP 200 bodies identical to the 2026-12-07 19:07 UTC responses: no `pos_description`, and morpheme-level `binyan_label` still `noun sg. abs. or construct` and `verb G`. CAL has documented the change but not yet deployed it.

**Implication.** `cal_token_analysis_api` checked CAL's answer against exact field sets, so the documented field would have failed every call as `parser_drift` once CAL sends it, and the guide had changed twice in two days. Before the 0.3.0 tag the tool was changed to pass CAL's JSON on as CAL sends it, checking only that the answer is a JSON object about the requested word (D-031, item 2). The documented shape, with `pos_description` optional on lemma morphemes, moved to `tests/cal_api_documented_shape.py`, which the opt-in keyed live test runs to notice CAL's next change.

## R-107 — v0.3.0 published; CAL served the full release gate and the keyed checks (2026-12-08, #405)

The annotated `v0.3.0` tag points to `e4301fa3afb2381446dd67c4ae96dd74dfdae549`, the merge of PR #405, whose tree is identical to the last tested branch commit `024a860`. [Release run 48168635150](https://github.com/alexsosn/CAL-MCP/actions/runs/48168635150) installed the exact built wheel and first ran the keyless `cal_token_analysis_api` check: `api_key_required` with its `key_request`, 0 CAL attempts. It then ran all 47 scenarios: 21+13+13 `ok`, with 22+13+14 = 49 actual CAL transport starts, each batch within its cap of 25. All 49 logged responses were HTTP 200; there was no 403, no 429 and no retry. The single `getlex.php` request returned HTTP 200 and `token_analysis` was `ok`. As in R-104, this confirms that CAL serves CAL-MCP 0.3.0, not the 10-second heavy-page spacing itself. PyPI (`cal-mcp==0.3.0`, uploaded 22:32 UTC) and the [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.3.0) carry identical wheel and sdist SHA-256 digests (`c8aa0ae8aed08d84b9a2afe32bc1983bf34518d866d0d0fa6b7f4eceddb6c9db`, `1eb30b7544b1b4ab102c235dafeb8260c303dae6203beb1bd91dd5af21cd1c75`), the same as a local build of `024a860`. A fresh PyPI install reported `cal-mcp 0.3.0`, exactly the 38 release tools and server instructions that credit the Comprehensive Aramaic Lexicon, with CAL unreachable; the PyPI description is the tagged README.

**Before tagging** (all 2026-12-08 UTC, User-Agent `CAL-MCP/0.3.0`): a local run of the release workflow's three live batches on a wheel built from `640a4b8` passed 47/47 with 49 CAL starts, all HTTP 200, and a positive `token_analysis` (20:00–20:47). The guide was re-read once (R-106). With the project maintainer's own key, sent only in `X-API-Key`: the two R-106 probe calls, then seven tool calls on wheels built from successive branch commits, the last two on `024a860` (21:43:15 through the installed wheel: `found`, `parse`, 38 tools listed, the key nowhere in the result; 21:43:33 the opt-in live test, whose documented-shape check found no difference). That is 9 units of the key's daily quota, every response HTTP 200. Two of the keyed calls (20:53:10 and 20:53:17) were about 6 s apart rather than the intended 11 s; CAL served both. The GitHub release run made no API request: no key is stored in CI.

## R-108 — CAL text pages render a chosen script through `cset` (2026-12-09, #409)

**Probes.** 22 GETs and POSTs on 2026-12-09, 16:49–16:53 UTC, through CAL-MCP's own HTTP client (User-Agent `CAL-MCP/0.3.0 (+https://github.com/alexsosn/CAL-MCP)`, one request at a time, no retries, no cache): 18 text pages about 8 s apart, then 2 concordance and 2 KWIC pages 15 s apart. All returned HTTP 200; there was no 403, 429 or retry. No other page was requested. CAL's text pages offer the same choice to readers: the `cset=R` page of Tel Dan links "View in Transliteration" (`cset=T`); the `T` page links "View in Cal Code" (`R`), "View in Syriac" (`S`) and "View in Hebrew" (`H`); `S` links "View in Serto" (`U`) and `U` links "View in Estrangelo" (`S`).

**`get_a_chapter.php` (`cal_text_page`).** Without `cset`, ordinary texts render CAL code; their own links say `cset=R` (fixtures `text_page_samaritan_56000_112_current.html`, `text_page_philemon_62057_current.html`).

| `cset` | Tel Dan `13250` (Old Aramaic) | Peshitta Philemon `62057` | BT Berakhot `71001`, page 2 | CPA `55000`/`01001a` | Mandaic `74401`/`12` |
| --- | --- | --- | --- | --- | --- |
| `R` | CAL code (`wy$kb`) | (default) | – | **ignored**: CPA script, links say `cset=C` | CAL code (`m$abamarai`; follow-up below) |
| `T` | transliteration (`wyškb`, `ʿ`) | vocalized transliteration (`ʾasiyreh`; CAL's vowel letters such as `A` remain) | – | **ignored**, as `R` | transliteration (`mšabamarai`) |
| `H` | Hebrew square script | pointed Hebrew | Hebrew; navigation keeps `cset=H` | – | – |
| `S` | Syriac letters, `span.syr` | vocalized Syriac, `span.syr` | – | – | – |
| `U` | same letters as `S`, `span.ssyr` | same letters as `S`, `span.ssyr` | – | – | – |
| `C` | same letters as `S`, `span.psyr` | – | – | (default) | – |
| `M` | Mandaic-style transliteration that keeps some CAL code (`)by`, `ˁ`, `x` for ḥ) | – | – | – | (default) |
| `J` | Mandaic letters for some consonants only (`]wࡂࡆࡓ[`) | – | – | – | Mandaic script; navigation keeps `cset=J` |
| `Z` (not a CAL value) | renders exactly as `R`, but links say `cset=Z` | – | – | – | – |

Observations:

- **Echo.** Every page's Ask-AI link (`ask_ai_prompt.php?…&cset=`), manuscript-variants link (`get_a_chapter.php?…&cset=…&variants=0`) and, where present, previous/next/show-all links repeat a `cset`. CAL repeats the submitted value, even an unknown one (`Z`), except where it substitutes its own: on the CPA text both `R` and `T` came back as `cset=C` with the CPA rendering. A matching echo therefore shows that CAL did not substitute; it does not by itself prove that CAL knows the value.
- **Identity.** Coordinates and word indexes are the same in every rendering: every `(coord, word)` handle on Tel Dan's `R` page also appears on its `T`, `H`, `S`, `U`, `C`, `M` and `J` pages, and Philemon's `S`, `U`, `T` and `H` pages share theirs. Hebrew script adds handles: on Tel Dan, CAL renders each word divider `*` as its own linked word (word `1`, `3`, … on line `03`), absent from the `R` and `T` pages, and ends every row with an empty lexical slot (13 rows, 128 linked words and 13 empty slots against 80 linked words in `R`); Philemon in Hebrew has 278 linked words, as in every other rendering, plus 25 empty slots.
- **Same letters, different fonts.** `S` (Estrangelo), `U` (Serto) and `C` (CAL's CPA font) give token-for-token identical Unicode text on Tel Dan, and `S`/`U` on Philemon; the two Philemon pages differ only in the CSS class and the toggle link.
- **Markup.** Hebrew, Syriac and CPA renderings wrap the table in `<div align="right">` and a `span.heb`/`syr`/`ssyr`/`psyr`, and put each display coordinate in `<span class="mono" dir="ltr">`; Syriac rows put the links in `span.poetic-line`/`poetic-half`. Mandaic script uses `<table dir="rtl" class="text-display">` with `<td dir="ltr">` coordinates. Every rendering, including `R`, ends the table with empty `<BDO dir="rtl"></BDO>` and `<BDO dir="ltr"></BDO>` outside any row. No coordinate on these pages is written reversed.
- **Babylonian Talmud.** The `H` page's `bablex.php` rows end with an empty `bablex.php?coord=…&word=N` slot (no `hasvariant`); navigation links carry `cset=H` and `clen=5`.

**`newconcord.php` (`cal_text_concordance`).** `cset=T` and `cset=H` for text `13250` return pages of the same length (6145 bytes, 41 rows) whose labels and glosses match the existing `cset=S` fixture; only the `charset` of each row's `showKWIC.php` link follows `cset`.

**`showdialectKWIC.php` (`cal_kwic_texts`).** `charset=T` renders the 6 `mlk N` hits of `13250` in transliteration, with `cset=T` full-context links; even here CAL writes each coordinate reversed inside `<BDO dir="rtl">` (R-051). `charset=U` gives the same Syriac letters as `S`.

**Requests.** `get_a_chapter.php?file=13250&cset={R,T,H,S,U,C,M,J,Z}&page=0` (9), `get_a_chapter.php?file=62057&cset={U,S,T,H}&page=0` (4), `get_a_chapter.php?file=71001&cset=H&page=1`, `get_a_chapter.php?file=55000&sub=01001a&cset={R,T}&page=0` (2), `get_a_chapter.php?cset={J,T}&file=74401&sub=12` (2), `newconcord.php?text=13250&cset={T,H}` (2), and `POST showdialectKWIC.php` with `lemma=mlk`, `pos=N`, `texts=13250`, `charset={T,U}` (2).

**Mandaic follow-up (same day, after review).** Four more text pages on 2026-12-09, 17:14:49–17:15:16 UTC, under the same conditions and about 9 s apart, all HTTP 200: `get_a_chapter.php?cset=R&file=74401&sub=12`, `?cset=J&file=74420`, `?cset=T&file=74420` and `?cset=J&file=74501`. Each page's Ask-AI and variants links (and the navigation links of `74401` and `74501`) repeat the requested `cset`.
- `R` on `74401/12` renders CAL code (`m$abamarai`, page 1 of 20, 26 rows) in a left-to-right table.
- `J` on lemmatized direct `74501` renders Mandaic script throughout, in a `dir="rtl"` table.
- Plain, unlemmatized `74420` is converted as well: `J` gives Mandaic script with no Roman letters left, and `T` gives transliteration (`kušṭa`), in 46 plain rows each.
- The handles of the `74401/12` `R` page are a subset of those of its `J` and `T` pages (432 against 433). The `J` and `T` pages end row `0760` with an empty `getlex.php` slot (word 18) that the `R` page leaves out; there the `R` token reads `ptha[ua]` and the `J` and `T` tokens leave out the closing bracket.

Reduced fixtures: `text_page_mandaic_74401_12_cal_code_current.html`, `text_page_plain_mandaic_74420_transliteration_current.html`.

**Mandaic in Hebrew script (same day).** Two more text pages on 2026-12-09, 18:12:36 and 18:12:48 UTC, under the same conditions, both HTTP 200: `get_a_chapter.php?cset=H&file=74401&sub=12` (lemmatized) and `?cset=H&file=74420` (plain). CAL accepts `H` on both. Their Ask-AI and variants links, and the navigation links of `74401/12`, repeat `cset=H`. The table sits in `<div align="right">` and `span.heb`, as on ordinary texts, and the rows and display coordinates match the `R`, `J` and `T` pages. Every `R` handle of `74401/12` is on the `H` page with the same coordinate, word index and `hasvariant` (459 handles against 432). The extra 27 are empty slots, one at the end of each row, as with Hebrew on ordinary texts; there are no divider tokens. The conversion is incomplete, though:
- the proclitic that CAL code writes as `D` (Mandaic `ࡖ` on the `J` page) stays a Roman `D`, as in `Dהִִַ` for `Dhiia` (59 of 459 tokens on `74401/12` carry a Roman letter);
- CAL code's `H` and `J` also stay Roman (`בשכִנתH`, `Jִדִִַֻ` for `Jiduia`);
- the vowel letters `a`, `i` and `u` become the Hebrew points pataḥ, ḥiriq and qibbuṣ, so 134 of 432 rendered tokens start with a point that has no base letter (`ֻסַם`).

The plain page `74420` shows the same pattern (569 Roman letters, mostly `D`). `hebrew` is therefore not offered on Mandaic texts (D-032).

**Implication.** D-032: `cal_text_page` gains an optional `script`, offered only where these probes or CAL's own links show CAL renders it (Roman CAL code, transliteration, Hebrew and Syriac on ordinary texts; CAL code, transliteration and Mandaic script on Mandaic texts; nothing but the default on CPA texts); the page must echo the requested `cset`; `T` joins the `script` choices of `cal_text_concordance` and `cal_kwic_texts`. Reduced fixtures: `text_page_tel_dan_13250_hebrew_current.html`, `text_page_tel_dan_13250_transliteration_current.html`, `text_page_philemon_62057_syriac_current.html`, `text_page_bt_ber_p2_hebrew_current.html`, `text_page_mandaic_74401_12_mandaic_current.html`, `text_page_cpa_55000_01001a_cset_r_current.html`, `kwic_texts_mlk_13250_transliteration_current.html`, `text_concordance_13250_transliteration_current.html`.

## R-109 — Aleph and ayin are written six ways, two of them by CAL (2026-12-09, #412)

**Requests.** Two CAL documentation pages on 2026-12-09, through CAL-MCP's own client (User-Agent `CAL-MCP/0.3.0 (+https://github.com/alexsosn/CAL-MCP)`), one at a time and 11 s apart, both HTTP 200: `searching/fullbrowser.html` at 18:51:46 UTC and `prova.html` at 18:51:57 UTC. No other page was requested.

**CAL writes aleph and ayin in two forms.**
- *Lexicon browser.* Its table (https://cal.huc.edu/searching/fullbrowser.html) pairs CAL code `)` and `(` with `ˀ` U+02C0 and `ˁ` U+02C1. Its jump bar uses the same letters. CAL-MCP's transliteration table has always followed it.
- *Text pages and KWIC.* With `cset=T`/`charset=T` they write `ʾ` U+02BE and `ʿ` U+02BF, for example `wyškb ʾby … wyʿl mlk` on Tel Dan, and `ʿ` in Mandaic `uʿshiṭabun`. Every transliteration fixture captured for R-108 uses only these two. CAL's concordance labels and lexicon pages use `ˀ ˁ`.

**Unicode (NamesList 18.0.0, https://www.unicode.org/Public/UCD/latest/ucd/NamesList.txt).**
- U+02BE is annotated "transliteration of Hebrew alef" and U+02BF "transliteration of Hebrew ayin".
- U+02C0 is a "typographical alternate for 02BC or 02BE", and U+02C1 a "typographical alternate for 02BF".
- U+0294 LATIN LETTER GLOTTAL STOP is the IPA glottal stop, cross-referenced to U+02C0. U+0295 is the pharyngeal fricative, annotated "ain" and cross-referenced to U+02C1.

All six letters therefore name the same two consonants, CAL `)` and `(`.

**Vowels carrying a mark.** The user asked for vowel letters with an aleph or ayin mark: `ả ỉ ủ` (U+1EA3, U+1EC9, U+1EE7, which decompose to the base letter plus U+0309 COMBINING HOOK ABOVE), `e͗ o͗` (plus U+0357 COMBINING RIGHT HALF RING ABOVE) and `a͑ i͑ u͑ e͑ o͑` (plus U+0351 COMBINING LEFT HALF RING ABOVE).
- *What Unicode establishes.* The mark itself: NamesList cross-references U+0309 with U+02C0 (`ˀ`), and the combining half rings above repeat the shapes of `ʾ` (right half ring) and `ʿ` (left half ring). NamesList gives U+0351 and U+0357 no annotation.
- *What no source establishes.* No published transliteration table was found that defines these forms. No source fixes whether the consonant comes before or after the vowel (`ʾa` or `aʾ`). The 2002 Unicode-list thread that preceded the combining half rings ("Combining half rings?", https://unicode.org/mail-arch/unicode-ml/y2002-m05/0141.html) says only that biblical scholars used them over vowels. A reply there notes an `i` with a right half ring in older Egyptology, where it is a different sign. CAL's own pages write aleph and ayin as separate letters (`ʾasiyreh`, R-108) and never as marks on vowels.
- *Treatment.* These forms are recognized as a vowel with an aleph or ayin mark. Because CAL-code conversion is consonantal, they fail closed with a message naming the form, its code points, the vowel and the mark. Their order and vowel conversion belong to #414.

**CAL's coding page** (https://cal.huc.edu/prova.html) lists, besides the consonants, Jewish Aramaic vowel codes, Syriac diacritics, the Mandaic `D = ḏ`, `H = ẖ`, `S = ṣ`, and editorial syntax. It names no aleph/ayin form beyond `)` and `(`. Its vowel and Syriac rows are evidence for #414.

**Implication.** D-033: transliteration input accepts all six letters and composes decomposed input. The lexicon query rewrites them to CAL's browser letters `ˀ ˁ`, and the vowel-mark forms fail closed with a precise message.

## R-110 — Letter correspondences across CAL's scripts (2026-12-09, #413)

**Requests.** None to CAL. The evidence is CAL's lexicon browser table as read for R-109, the R-108 text-page fixtures, the Unicode Standard and Wikipedia's alphabet tables.

**CAL's own tables and renderings.**
- *Lexicon browser table* (https://cal.huc.edu/searching/fullbrowser.html, read 2026-12-09). Its columns are CAL code, Unicode transliteration, Hebrew and Syriac. `$` is a bare ש and `&` is ש with the sin dot (U+05C2). `P` has no Hebrew letter and is ܧ in Syriac; `&` has no Syriac letter. `@` is typed with the space bar, and bound forms are typed as `w_`.
- *Coding page* (https://cal.huc.edu/prova.html, read for R-109). For Mandaic, `D` = ḏ, `H` = ẖ, `S` = ṣ.
- *Text pages* (R-108 fixtures). In Hebrew, CAL ends words with final letters (`מלך`). Its Estrangelo, Serto and CPA renderings use the same Unicode letters and differ only in font. CAL's Mandaic page in CAL code writes `D`, `H`, `S` and `kD`. Its transliteration writes `kušṭa`, but keeps `D` and `S` in Roman (`Dhiia`, `bʿuSrai`).

**Unicode.**
- *Paleo-Hebrew.* The Unicode Standard 18.0, §10.3 (https://www.unicode.org/versions/Unicode18.0.0/core-spec/chapter-10/#G26686), says the Phoenician script "is intended for the representation of text in Paleo-Hebrew". Paleo-Hebrew has no block of its own, and the section mentions no final forms.
- *NamesList 18.0.0.* It names one final form in Palmyrene, U+1086D FINAL NUN, next to U+1086E NUN. Nabataean has nine final forms: aleph, beth, he, yodh, kaph, lamedh, mem, nun and shin. A single Hatran letter, U+108E3 DALETH-RESH, writes both daleth and resh. Samaritan U+0814 SHAN is the only shin. Syriac has U+0716 DOTLESS DALATH RISH, and U+0727 REVERSED PE is "used in Christian Palestinian Aramaic". Mandaic has U+0856 DUSHENNA and U+0857 KAD.

**Wikipedia** (read 2026-12-09).
- The [Aramaic alphabet](https://en.wikipedia.org/wiki/Aramaic_alphabet) table aligns the 22 letters across Phoenician, Imperial Aramaic, Palmyrene, Nabataean, Syriac, Mandaic and Hebrew.
- The [Syriac alphabet](https://en.wikipedia.org/wiki/Syriac_alphabet) page names Estrangela, Serto and East Syriac as variants of one alphabet. East Syriac marks vowels with dots, and Serto with signs taken from Greek letters.
- The [Mandaic alphabet](https://en.wikipedia.org/wiki/Mandaic_alphabet) table gives each letter's Hebrew and Syriac counterpart: halqa א/ܐ, ushenna ו/ܘ, aksa י/ܝ, it ח/ܚ (transliterated ẖ), asz צ/ܨ, in ע/ܥ. Dushenna (ḏ) has none, and KAD is an old ligature of k and ḏ.

**Not established.** No source gives sin (`&`) a letter in Syriac, Imperial Aramaic, Palmyrene, Nabataean, Hatran or Mandaic, or emphatic p (`P`) a letter outside Syriac. No source says whether Palmyrene and Nabataean inscriptions use their final forms consistently.

**Implication.** D-034: `cal_convert_script` converts consonants between these scripts and transliterations through CAL-code letters. It uses only the correspondences above, gives final forms where they are optional, and refuses letters a script lacks.

## R-111 — Which vowels CAL's sources fix one-to-one (2026-12-09, #414)

**Requests.** None to CAL. The evidence is CAL's coding page as read for R-109, the R-108 fixtures, and Unicode NamesList 18.0.0.

**CAL's coding page** (https://cal.huc.edu/prova.html, read 2026-12-09) names CAL's vowel and diacritic codes:
- *Jewish Aramaic*: `a` pataḥ, `A` qameṣ, `e` seghol, `E` ṣere, `i` ḥireq, `u` qibbuṣ, `U` šureq, `o` holem, `O` plene holem, `:` shewa, `:a` ḥataf pataḥ, `:e` ḥataf seghol, `:o` ḥataf qameṣ, `%` sof pasuq.
- *Syriac diacritics*: `.` supralinear point, `_` sublinear point, `:` syame, `~` supralinear line, `+` sublinear line, `'` abbreviation and `F` sublinear double point. The page lists no Syriac vowel codes.
- *Syriac final punctuation*: `,` `;` `%`.

So `:` has two meanings: shewa in Jewish Aramaic and syame in Syriac. The page does not say whether `U` and `O` stand for the vowel alone or also for the waw that Hebrew writes them with.

**Unicode** (NamesList 18.0.0). Eleven Hebrew points have the same names as the vowels in prova's list, one each:
- U+05B7 PATAH, U+05B8 QAMATS, U+05B6 SEGOL, U+05B5 TSERE, U+05B4 HIRIQ, U+05BB QUBUTS and U+05B9 HOLAM;
- U+05B0 SHEVA, U+05B2 HATAF PATAH, U+05B1 HATAF SEGOL and U+05B3 HATAF QAMATS.

U+05B8 is "used generically or as qamats gadol", and U+05C7 QAMATS QATAN is a separate point that prova does not mention. U+05BC DAGESH OR MAPIQ is also šureq ("= shuruq"). U+05BA HOLAM HASER FOR VAV has no prova counterpart.

**CAL's renderings.** In CAL's Hebrew rendering of Mandaic (R-108), the CAL-code letters `a`, `i` and `u` appear as pataḥ, ḥiriq and qibbuṣ, the points this mapping gives those codes. In CAL code, the vocalized Peshitta writes a vowel after its mater: Philemon's first word is `)asyireh` (`text_page_philemon_62057_current.html`). Syriac script puts such a vowel on the consonant before the mater. CAL's Syriac rendering of the same words (`text_page_philemon_62057_syriac_current.html`) keeps its vowel signs: ܐܰܣܺܝܪܶܗ. The ten words pair one by one and suggest a sign for `a`, `A`, `e`, `i` and `w_` (#422). No source gives a table, and the order of vowel and mater differs between the two spellings, so no Syriac vowel is converted yet.

**Not established.**
- How CAL codes qameṣ qaṭan, dagesh or the holam on waw.
- Which CAL code gives which Syriac vowel sign.
- How transliteration writes each vowel. No source maps `a`, `ā` and the like to CAL's codes. This also leaves open the order question for the vowel-mark forms in R-109.

**Implication.** D-035: the eleven codes convert to and from Hebrew points, one-to-one. A bare `:` keeps both its readings. Everything listed under "Not established" is refused.

## R-112 — CAL's pointed text pages fix dagesh, šureq, plene holem and K M N (2026-12-09, #418)

**Request.** One GET of `get_a_kwicchapter.php?file=31000&sub=4&cset=R&target=31000414` (BA Ezra 4, CAL code) on 2026-12-09, through CAL-MCP's own client with its User-Agent: HTTP 200. Reduced fixture: `kwic_full_context_ba_ezra_31000_4_cal_code_current.html` (Ezra 4:13–15), paired word by word with the existing Hebrew fixture of the same rows.

**Findings.** All 65 words match under one mapping; only the 6 words ending in maqaf `+` differ, because the Hebrew page drops a word-final maqaf.
- `.` directly after a consonant is U+05BC dagesh or mappiq, written before that consonant's vowel (`k.:(aN` כְּעַן, `b.:gaw.ah.` בְּגַוַּהּ).
- `U` is waw with U+05BC; `O` is waw with U+05B9. A waw with dagesh and a vowel is `w.` plus the vowel.
- `K M N` are ך ם ן. On the whole page (277 words) every word-final kaph, mem and nun is a capital, and none stands inside a word.
- CAL's pointed Hebrew writes shin as U+FB2A (shin with shin dot); its unpointed rendering writes a bare ש (R-108).
- `:A` gives U+05B3 once, inside the maqaf word `k.Al+ q:AbEl`.

**Not established.** `C`/`P` as final tsade/pe (none on the page; prova gives `P` as emphatic p), a consonantal waw with holam, qameṣ qaṭan. *Correction, 2026-12-10:* maqaf was listed here too, but CAL's KWIC pages in the fixtures do print it (`מִנְדָּה־בְלוֹ`, `עַל־דְּנָה`) where the code has `+`. Converting it is #421.

**Implication.** D-036.

## R-113 — Scripts and transliterations in other Aramaic sources (2026-12-10, #413)

**Why.** CAL-MCP is used beside other plugins in the Agora ecosystem, so `cal_convert_script` was tested on text that does not come from CAL. Whole corpora were run offline, and nothing larger than a word was kept. The tests aimed to break the converter: every distinct word of each corpus, foreign ASCII codes, and random and damaged Unicode.

**Requests.** None to CAL. Sefaria: 6 short passages through its MCP server, plus the version lists of 6 texts for their licences. SEDRA: 1 word lookup. SIMTHO: 3 bounded queries through SIMTHO-MCP, one at a time and at least 11 s apart (09:25:41–09:26:05 UTC, corpus `simthoV4`, 8 hits and 40 word-list rows at most). BHSA, the Peshitta, SyrNT and DSS are local Context-Fabric copies; the word layers of the Targum, Syriac and Samaritan Pentateuch corpora were fetched once from GitHub.

**Sources.**

| Source | Version | Licence of the text | Script as stored | ASCII code |
| --- | --- | --- | --- | --- |
| ETCBC BHSA, Biblical Aramaic | 2021, v1.8.1, `b112c161` | CC BY-NC 4.0 | Hebrew with vowels, dagesh, accents, meteg, maqaf | ETCBC |
| ETCBC Peshitta | 0.2, v0.5, `9850f5ad` | CC BY-NC 4.0 | Syriac letters with U+0308, U+0307, U+0323 | ETCBC |
| ETCBC SyrNT | 0.1, `a997b71c` | not stated (derived from SEDRA III) | Syriac letters only | SEDRA 3, ETCBC |
| ETCBC DSS, Aramaic scrolls | 0.6, `9b52e40a` | CC BY-NC 4.0 | Hebrew letters; geresh U+05F3, U+059C, U+05C5 as editorial signs | ETCBC; Martin Abegg's source code |
| ETCBC Targum | 0.1, `b57577486b80` | CC BY-NC 4.0 | Hebrew with vowels and dagesh, no accents | ETCBC |
| ETCBC Syriac | 0.92, `0b6ded2b369c` | CC BY-NC 4.0 | Syriac letters only | ETCBC |
| Samaritan Pentateuch (DT-UCPH/sp) | 7.5.0, `ecc33cae1eaa` | CC BY-NC 4.0 | square Hebrew letters; U+FB2A and U+FB2B for shin and sin | ETCBC |
| Sefaria: Onkelos, Targum Jonathan, Daniel, Bavli, Yerushalmi, Zohar | as served on 2026-12-10 | by version: CC BY-NC, public domain, CC BY-SA, CC BY-NC, CC BY, unknown | Hebrew with vowels and dagesh; accents, meteg, maqaf and U+05BA in Daniel only; attached `:` `.` `,` `?!`, gershayim U+05F4 and HTML tags | none |
| SEDRA (Beth Mardutho) | API, 2026-12-10 | not stated | Syriac with West Syriac vowels U+0730, U+0733, U+0736 and qushshaya U+0741 | SEDRA 3 |
| SIMTHO (Beth Mardutho) | `simthoV4` | not stated; nothing kept | Syriac letters with U+0308, U+0307, U+0323; punctuation U+0706, U+0707 | none |

The Samaritan Pentateuch and the scrolls marked `paleohebrew` are stored in square script, so no source here uses the Samaritan or Phoenician blocks.

**Aleph and ayin.** None of these sources writes a Latin transliteration with half rings or IPA letters for classical Aramaic. They use script or an ASCII code:

| | aleph | ayin | ḥeth | ṭeth | yodh | ṣade | shin | sin | samekh | pe | qoph | kaph |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CAL code | `)` | `(` | `x` | `T` | `y` | `c` | `$` | `&` | `s` | `p` | `q` | `k` |
| ETCBC | `>` | `<` | `X` | `V` | `J` | `Y` | `C` | `F` | `S` | `P` | `Q` | `K` |
| SEDRA 3 | `A` | `E` | `K` | `Y` | `;` | `/` | `W` | – | `S` | `I` | `X` | `C` |

SEDRA writes waw as `O`. The other letters of both codes are the capital of CAL's letter. The ETCBC table is Text-Fabric's `tf/writing/transcription.py`; the SEDRA table was read from SyrNT's paired `word` and `word_sedra`. The Samaritan Pentateuch corpus writes `C` for sin as well as shin. The Neo-Aramaic corpus `CambridgeSemiticsLab/nena_tf` uses its own phonetic Latin transcription, which is outside CAL's period and was not tested.

**Consonants.** Each Unicode word was converted to CAL code and compared with the corpus's own ASCII code, mapped by the tables above and independently of CAL-MCP.

| Corpus | Distinct words | Converted | Wrong | Refused because of |
| --- | --- | --- | --- | --- |
| BHSA Aramaic, consonants | 1434 | 1434 | 0 | – |
| Peshitta | 59,930 | 36,878 | 0 | syame and dots U+0308, U+0307, U+0323 |
| SyrNT | 16,439 | 16,398 | 0 | hyphen in compounds |
| ETCBC Syriac | 14,648 | 14,648 | 0 | – |
| DSS Aramaic (`glyph`) | 5908 | 4658 | 0 | geresh and editorial signs |
| Samaritan Pentateuch | 7994 | 7994 | 0 | – |

Two comparisons needed care and are not errors: BHSA writes three names as two words in one node, and the Samaritan Pentateuch's `C` does not separate sin.

**Defects found and fixed in #413's change.**
- *One-letter words.* BHSA writes proclitics as words of their own (`כְּ` + `עַן`), always with the ordinary letter. The converter wrote them with a final letter (`ך`). A Hebrew word of one letter now keeps the ordinary form.
- *Refusals that did not name the character.* 23,012 of the 23,052 Peshitta refusals said only "not valid syriac-script CAL input". The same held for the other scripts, for NO-BREAK SPACE, and for attached punctuation. Every refusal now names the first character that stands in the way. For Syriac marks it also gives the word without them, which the reader may choose to send, unless a mark carries a letter (superscript alaph, or the dot on ܖ).

**Pointed words** (with #417 and #419). The whole Targum corpus and the whole of BHSA, Hebrew as well as Aramaic, were converted without accents and meteg and compared with the ETCBC code in the same way.

| Corpus | Distinct words | Converted | Wrong |
| --- | --- | --- | --- |
| Targum, vowels and dagesh | 44,264 | 44,185 | 0 |
| BHSA, vowels and dagesh | 38,623 | 38,522 | 0 |
| of these, Biblical Aramaic | 1705 | 1702 | 0 |
| Biblical Aramaic as stored, with accents and meteg | 2988 | 160 | 0 |

- *Plene holem is encoded in two ways.* ETCBC puts the holam on the letter before a bare waw (`יֹומָת`): 33,571 words in BHSA and 9934 in the Targum. CAL, Sefaria and 585 Targum words put it on the waw (`יוֹמָת`). The converter read the first as `yowmAt`, where CAL writes `yOmAt`. It now gives `O` for both, which agrees with CAL's Ezra 4:13–15 (`b:lO`, `w:hOda(:nA)`, `yOmAt`) and 4:20 (`h:awO`, BHSA הֲוֹו). No word of either corpus has a consonantal waw that is bare after a holam: such a waw always carries a point of its own (101 words).
- *Two waws.* The Targum's הוֹו (76 words of this kind) can be `hOw` or `hwO`. It is refused.
- *Ezra 4:13–15* has 66 words in BHSA. 65 now give CAL's own code. The last is קֳבֵל: CAL writes `q:AbEl`, the converter `q:obEl` after CAL's coding page (#421).
- *Damaged words.* 120,000 corpus words had marks and letters removed, added or swapped. Every accepted word kept all its letters and points when written back, or the writer refused it.
- *Long words.* One word of 200,000 letters took 39 s, because the time grew with the square of the length. It now takes about 1 s.
- *Waws that Hebrew cannot keep apart.* An independent review wrote every CAL-code string of one to five signs around waw (271,452) to Hebrew and read it back. 1179 came back as another word, all with `w.` and no vowel (`hw.` → הוּ → `hU`). That is now refused, and a repeat of the test found no difference in 30,455 written words.
- *Waw with holam at the start of a word.* It was read as `O`, though no consonant stands before it. CAL's pages show no such `O`, BHSA has no such word, and the Targum has three forms. It is now refused.

**Foreign ASCII read as CAL code.** A word whose letters all exist in CAL code cannot be told from CAL code. Without a `source`, this many distinct words were accepted with a wrong reading: ETCBC Peshitta 3 of 59,930, ETCBC Biblical Aramaic 3 of 1434, SEDRA 10 of 16,439. `cal_convert_to_code`, which passes CAL code through, accepts 184, 19 and 358 of them. The risk is far greater with Martin Abegg's source code in the DSS corpus (feature `glypho`), which is mostly lower case: its `a` is aleph and its `o` is ayin, where CAL code has pataḥ and holem. 575 of 5915 Aramaic words were accepted with a wrong reading (`bo`, בע, as `b` with holem), and at least 1041 by `cal_convert_to_code`. Nothing in such a word tells the two codes apart. These codes are therefore not supported; Unicode features should be used. Named sources are #423.

**Random and damaged input.** 60,000 random strings per run were converted: letters, marks and presentation forms of every block, controls, lone surrogates, zero-width and bidirectional characters, and decomposed forms. There was no unexpected exception. No character vanished without changing the result, and no output read back as a different word.

**Implication.** D-034 is unchanged except for one-letter Hebrew words. Marks and codes that need new rules have their own issues: accents, meteg and punctuation (#420), maqaf (#421), Syriac points and vowels (#422), ETCBC, SEDRA and Abegg's code (#423).

## R-114 — CAL's codes for maqaf, syame and final punctuation, and running text in other sources (2026-12-10, #420, #421)

**Why.** `cal_convert_script` refused a whole text because of one accent or comma. The change to convert and report needs two facts: which of these signs CAL has codes for, and what running text looks like in the sources researchers use.

**Request.** One POST to `showdialectKWIC.php` (`lemma=)sTl`, `pos=N`, `texts=60040`, `charset=R`) on 2026-12-10, through CAL-MCP's own client with its User-Agent: HTTP 200. It returns the Peshitta verse of the existing Hebrew-script and Syriac fixtures in CAL code. Reduced fixture: `kwic_texts_astl_60040_tet_cal_code_current.html`.

**CAL's codes.** Pairs of CAL's own pages, the same words in CAL code and in script:

| Sign | CAL code | CAL's script | Page |
| --- | --- | --- | --- |
| Sof pasuq | `t.:han:ziq%` | תְּהַנְזִק׃ U+05C3 | Ezra 4:13 (31000) |
| Maqaf | `min:d.Ah+ b:lO` | מִנְדָּה־בְלוֹ U+05BE | Ezra 4:13, KWIC; the full-context page drops a word-final maqaf (R-112) |
| Syame | `b:ny`, `s:pr)`, `wpr:y$)` | ܒ̈ܢܝ, ܣ̈ܦܪܐ, ܘܦܪ̈ܝܫܐ U+0308 | Peshitta Matthew (60040) |
| Syriac full stop | `hw,` | ܗܘ܂ U+0702 | 60040 |
| Syriac colon | `)axA);` | ܐܰܚܳܐ܃ U+0703 | Philemon 1 (62057) |
| End of paragraph | `hww%` | ܗܘܘ܀ U+0700 | 60040 |

- All 37 words of the Peshitta verse pair one to one. 36 convert both ways. The last is `lklh.` ܠܟܠܗܿ, a supralinear point (#422).
- Syame stands after the letter that carries it, as in Unicode.
- `+` has a second use: CAL's lexicon links write ṭeth as `+` (R-091). In a pointed word it is maqaf; in an unpointed word nothing decides.
- CAL writes קֳבֵל as `q:AbEl` (Ezra 4:14), though its coding page gives ḥaṭef qameṣ as `:o`.
- CAL's coding page has no code for an accent or a meteg, and its pointed Hebrew pages leave them out.

**Running text of whole corpora**, offline, in the versions of R-113, each in its default text format:

| Corpus | Words | Converted to CAL code | Not converted |
| --- | --- | --- | --- |
| BHSA, every verse with accents, meteg, maqaf and paseq | 308,646 | 308,646 | 0 |
| Peshitta, with points and punctuation | 426,286 | 426,286 | 0 |
| SyrNT | 109,715 | 109,715 | 0 |
| Targum, with vowels | 501,664 | 501,664 | 0 |
| ETCBC Syriac | 406,610 | 406,610 | 0 |
| Samaritan Pentateuch | 114,986 | 114,986 | 0 |
| DSS (`glyph`) | 408,147 | 408,140 | 7, in Greek letters |

Each word was checked three ways. Every character is in the output or in the report. The characters that were kept give the same result in strict mode. No letter is in the report. Two oracles written without CAL-MCP then compared the readings:

- *BHSA*: 91,694 distinct written forms against ETCBC's own ASCII code, accents removed. 13 differ, all with two waws, such as הֲוֹו. The oracle reads the first as the vowel letter; CAL-MCP gives `h:awO`, as CAL does in Ezra 4:20.
- *Peshitta*: 66,682 distinct forms, 14,539 of them with syame. No difference.

**Cases that need a rule.**
- BHSA has signs between words that are not attached to either, and maqaf joins words without a space. A verse has to be split at maqaf, as CAL's code does (`(al+ d.:nAh`).
- The DSS corpus's editorial format puts `#` and `?` inside words. They may stand for an uncertain sign, so leaving them out could lose a letter. Such a word stays unconverted.
- Sefaria's Zohar puts two vowel points on one letter (גּוָֹון). One can be read.
- 28 Peshitta words carry two syame. CAL-MCP reads one per word.
- Written to Syriac, 1187 of 31,094 Hebrew words are not converted, all because of sin, which has no Syriac letter in CAL's table.

**Foreign ASCII.** ETCBC's and SEDRA's codes are all capitals. With `source` left out, every ETCBC and SEDRA text of eight words (22,733 texts) is now refused with a message that names the two codes. Abegg's code stays a risk: 54 of 5003 such texts were read as CAL code without any sign of trouble, and most of the others in part (#423).

**Random input.** 1,260,000 random strings were converted in both modes, and the modes agree wherever the result is complete. Another 450,000 were converted alone and beside a sign that is left out, and gave the same words. Every CAL-code string of one to five signs around waw (579,194) was tried, and the Hebrew of the 107,335 that could be written as one word was read back. It gives the code without the reported signs, except that a maqaf is left out where its word lost its only vowel (104 strings). These tests found defects that are now fixed: a compound joiner before final punctuation was read (`mlk@%`), a sign that was in the output could be reported as left out (`w.b.`), and a transliteration letter typed with a combining mark (`h` and U+0323) was refused in a text with punctuation.

**Independent review (2026-12-11).** Two reviewers read the code and the docs and tried to break them. The main defects, all fixed: `)` and `(` of a CAL-code word beside transliteration were left out as brackets (`mlk) šlm`); `target_ambiguities` gave a wrong place in every word with a sign left out; a sign beside possible Mandaic code (`malka_1`) made it pass as CAL code; ETCBC words in capitals with `&` were not recognised, and `TT&` was read as CAL code. Old and new code were then compared on 513,763 conversions of words from BHSA, the Peshitta, the Targum and ETCBC Syriac. No candidate changed. The place of a letter changed in 11,013 results, and it is now right in all 32,876.

**Implication.** D-037. Syriac points and vowels stay in #422. In vocalized Syriac, CAL's `:a`, `:e`, `:A` and `:o` may be syame and a vowel.

## R-115 — ETCBC's and SEDRA's ASCII codes as sources (2026-12-11, #423)

**Why.** Context-Fabric often returns a word in ETCBC's transcription (`g_cons`, `g_word`, `lex`), and SyrNT also in SEDRA's. `cal_convert_script` refused them without a `source` (R-114) and had no name for them.

**Requests.** None to CAL. Two files from GitHub (`ETCBC/syrnt`, `programs/`), one documentation page (`ETCBC/bhsa`, `docs/features/lex.md`); the corpora are the local copies of R-113.

**Tables.**

- *ETCBC, Hebrew and Syriac*: `hebrew_mapping` and `syriac_mapping` in Text-Fabric 13.1.1 and 13.1.2, `tf/writing/transcription.py`. The only difference between the two versions is that 13.1.2 adds `97`. The two agree on the letters and not on the points: `A` is pataḥ and zqapha, `@` qameṣ and pthaha, `"` gershayim and syame, `#` an undotted shin and a dot below, `.` dagesh and a middle dot.
- *SEDRA 3*: `tosyr` in `ETCBC/syrnt` `programs/constants.py`, commit `dae3eb6f`: `ABGDHOZKY;CLMNSEI/XRWT` for the 22 letters in alphabetical order. It drops `,`. SyrNT has no vowels, and no source for SEDRA's vowel signs was looked for.
- *Lexemes*: BHSA's documentation of [`lex`](https://github.com/ETCBC/bhsa/blob/master/docs/features/lex.md): `/` ends a noun, `[` a verb, and `=` separates homographs.

CAL-MCP's tables were compared with Text-Fabric's by program: every sign, and every pair of signs after a letter. `97` was first taken from the corpus: all 195 words of BHSA 2021 that have it have U+05A2 in the Unicode text (`g_word_utf8`). Text-Fabric 13.1.2 gives it the same value. They differ on purpose in these places, and only in signs that are left out:

- Text-Fabric drops the lexeme markers `/`, `[`, `=` and the Syriac shewa `:`. CAL-MCP reports them, and refuses a word with a letter after a marker (no lexeme of BHSA has one).
- `*` is U+05AF in the table, but the corpus's Unicode text leaves it out of all 1892 words that have it, each of them a ketiv. It is reported as the sign of a ketiv.
- `ñ` (inverted nun) gets an upper dot in Text-Fabric; CAL-MCP reads the nun alone.
- `55`, `56`, `57` mark a large, small or suspended letter. Text-Fabric writes a note into the text; CAL-MCP leaves them out and reports them.
- Two or more dots are an ellipsis in the Targum corpus (`ZKWRN...`, 584 words, most of them dots alone). Read sign by sign, the first would be a dagesh.

**Against the corpora's Unicode text**, offline. Every distinct word was converted to CAL code twice, from the ASCII code and from the Unicode text beside it:

| Feature | Pairs | Same CAL code | Different |
| --- | --- | --- | --- |
| BHSA `g_word` | 92,756 | 92,753 | 0; 3 have no letter |
| BHSA `g_cons` | 24,438 | 24,438 | 0 |
| BHSA `lex` | 15,784 | 15,784 | 0 |
| BHSA `voc_lex` | 8091 | 8091 | 0 |
| BHSA `qere` | 1261 | 1260 | 0; the Unicode of one word has the digits `97` in it, and only the ASCII converts |
| Targum `voc` | 44,268 | 44,246 | 0; 22 have no letter |
| Samaritan Pentateuch `g_cons_raw` | 7994 | 7629 | 365, all because `C` is sin as well as shin |
| Peshitta `word_etcbc` | 59,930 | 59,919 | 0; 11 have no letter |
| ETCBC Syriac `g_cons` | 14,648 | 14,648 | 0 |
| SyrNT `word_etcbc` and `word_sedra` | 16,439 each | all | 0 |
| SyrNT `lexeme_sedra` | 3038 | 3038 | 0 |
| SyrNT `root_sedra` | 1800 | 1800 | 0 |

As running text, with the trailers: 23,206 of BHSA's 23,213 verses give the same words, and the other 7 end in `00_N`, where `N` is an inverted nun in Unicode and the letter nun in ASCII. 31,340 of the Peshitta's 31,341 verses give the same words; the last has no letter. The pointed ETCBC Syriac words (`g_word`, 21,913) all convert; that corpus has no pointed Unicode text to compare with.

**Random and damaged input.** 1,000,000 strings of the codes' signs mixed with foreign characters, in both modes and to every target. Checked: nothing but a documented error is raised, each place in the result holds the sign it names, every typed character is in some word's `original`, the modes agree when the result is complete, and the words are those of the Unicode text. One oddity remains: an ETCBC `-` or `_` that stands alone between spaces stays in the `original` of the word before it.

**Without a `source`.** Text was passed as it would be copied, each distinct piece alone. "Named" is a refusal that names the three values:

| Text | Pieces | Named | Read as CAL code | Other message |
| --- | --- | --- | --- | --- |
| BHSA `g_word` | 92,756 | 92,710 | 21 | 25 |
| BHSA `g_word` joined at maqaf | 127,086 | 127,082 | 0 | 4 |
| BHSA `g_cons` joined at maqaf | 45,205 | 45,200 | 2 | 3 |
| BHSA `qere` | 1261 | 1026 | 4 | 231 |
| Peshitta `word_etcbc` | 59,930 | 59,915 | 1 | 14 |
| SyrNT `word_sedra` | 16,439 | 16,439 | 0 | 0 |

- All but one of those read are a lone `K` or `M` with its points, the same letter in both codes. ETCBC's qameṣ `@` is left out there and reported.
- `qere` writes final letters in lower case, so its words are not in capitals only. 69 of the 231 messages name ETCBC's two values. One word is read in part: `<;74y` gives `y`.
- Before this change 75 words of `g_word` were read, among them `>;T` (אֵת): `;` ends a word in CAL code, so it was split and its `T` read as ṭeth.

These tests found defects that are now fixed: the one just named; code `97` and the ellipsis; an internal character in messages; and `MLK>` with `source='sedra_ascii'`, which was read as `mlx` with the `>` left out. ETCBC's `>` and `<` do not exist in SEDRA's code, so such a text is now refused.

**Independent review (2026-12-11).** Two reviewers checked the code and the docs, with their own comparison against the corpora, and found no wrong CAL code for text with the right `source`. They found that `&`, CAL's sin and ETCBC's maqaf, switched off the refusal of capitals: `TT&` (תת־) was read as CAL code, and 14,848 of the 127,086 pieces above got another message. Also fixed: `U` alone, CAL's šureq, was refused; a lexeme marker before a letter joined two words (`MLK/BR/`); and a `-` at the start of a word was shown with the word before it.

**Implication.** D-038. Syriac vowels written in ETCBC's code wait for #422, like those in Syriac script.

## R-116 — v0.4.0 published; CAL served the full release gate and the keyed checks (2026-12-11, #426)

The annotated `v0.4.0` tag points to `62f056ae96463228345aa7f51a2cc9c40389563c`, the squash merge of PR #426, whose tree is identical to the last tested branch commit `3301998`. [Release run 48876235706](https://github.com/alexsosn/CAL-MCP/actions/runs/48876235706) (21:09–21:57 UTC) passed build-and-test, including the artifact verifier, installed the exact built wheel and ran the 39-tool preflight (49 cases, 46 CAL-backed invocations). It then ran the two offline checks: the keyless `cal_token_analysis_api` check (`api_key_required`, 0 CAL attempts) and the new `cal_convert_script` check (the whole documented conversion of מלכא to Syriac, 0 CAL attempts). After that it ran all 47 scenarios: 21+13+13 `ok`, with 22+13+14 = 49 actual CAL transport starts, each batch within its cap of 25. All 49 logged responses were HTTP 200; there was no 403, no 429 and no retry. The single `getlex.php` request returned HTTP 200 and `token_analysis` was `ok`. As in R-104 and R-107, this confirms that CAL serves CAL-MCP 0.4.0, not the 10-second heavy-page spacing itself. PyPI (`cal-mcp==0.4.0`, uploaded 21:56 UTC) and the [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.4.0) carry identical wheel and sdist SHA-256 digests (`b4138e2b68488b594021ca30e99c349f2d7398663407187e65ba61237e7525d5`, `97ddc28a5f597d9c863e20a8164ed572c3f7a6e46dbeff25d3d2d1598c04cd37`), the same as a local build of `3301998` made before the PR was opened. A fresh PyPI install reported `cal-mcp 0.4.0`, exactly the 39 release tools and server instructions that credit the Comprehensive Aramaic Lexicon, with CAL unreachable; the PyPI description is the tagged README.

**Before tagging** (2026-12-11 UTC, User-Agent `CAL-MCP/0.4.0`): on the candidate built locally from `3301998`, the preflight and both offline checks passed with 0 CAL attempts. With the project maintainer's own key, sent only in `X-API-Key`: one call through the installed wheel at 21:03:16 (`found`, `parse`, 39 tools listed, quota 4999/5000, the key nowhere in the result), then the opt-in live test, whose documented-shape check found no difference. That is 2 units of the key's daily quota, both HTTP 200, the second sent after the first had returned. CAL's API guide was fetched once and checked with one HEAD request: `Last-Modified: Mon, 07 Dec 2026 23:11:36 GMT`, as in R-106, so the guide has not changed since the 0.3.0 review. Two earlier attempts of the keyed call that day got no HTTP response, because the local network did not reach CAL; they used no quota. No local run of the 47 live scenarios was made for this release: the tagged gate was their only run. The GitHub release run made no API request: no key is stored in CI.

## R-117 — Opening a known lexicon entry and reusing a cursor (2026-12-23, #428–431)

At 21:26:51 UTC the [mn page](https://cal.huc.edu/browseSKEYheaders.php?first3=%22mn%22) gave no exact match for `mn@(lm` and a continuation. At 21:27:25 the [entry route](https://cal.huc.edu/cal_entry_web.php?lemma=mn%40%28lm+X) returned the requested article, parsed by the existing entry parser. A control key with homograph 999 returned HTTP 404. At 21:45:49 an installed development wheel over stdio returned `found` for the query/key pair and the key alone with one HTTP 200 and a cache hit. No neighboring pages were fetched.

Offline replay showed that lookup's native Hebrew and Syriac prefixes can fail initial browse normalization. This also happens when a mark beyond the first three characters selects native lookup and the prefix alone has an ambiguous shin. The cursor request uses direction and sort key alone. Existing examples R-092 and R-095 distinguish attested link targets and concordance-only capital spellings from analysis labels. Cross-tool tests exercise the selectors without asserting that CAL has an article for every concordance row.

## R-118 — CAL JSON API check (2026-12-23)

The [API guide](https://cal.huc.edu/cal-api-guide.html), fetched 21:34:32 UTC (Last-Modified 19:16:21), still describes the two operations in R-105 and the lemma fields in R-106. No additional documented endpoint was found. An initial malformed local header gave 401. After user authorization the correctly configured live test of [word 6](https://cal.huc.edu/getlex.php?coord=11200204&word=6) at 21:40:55 UTC passed the shape and non-disclosure checks. The sampled morpheme retained `binyan_label` without `pos_description`. This is evidence for one response only. No line API call was needed.

## R-119 — West Syriac CAL code and Unicode (2026-12-23, #422)

Compared the ten shared tokens of the existing Philemon 1:1 fixtures `text_page_philemon_62057_current.html` and `text_page_philemon_62057_syriac_current.html` in both directions. The CAL-code fixture alone also contains verse 2, which cannot establish additional paired mappings. Vowels a, A, e, i correspond to U+0730, U+0733, U+0736, U+073A. In yi following a consonant the point precedes the yodh in script. In internal w_ the U+073D stands before waw. CAL's U+073F and U+073C correspond to period and underscore. The SEDRA observations in #422 use U+0741 and U+0742 for the hard and soft points. The existing 37-word paired Peshitta KWIC fixtures also show syame as U+0308 and lklh. with U+073F on he. Generic dots above and below lack a unique reading and East Syriac vowels have no verified pairs here. No new CAL text was fetched or copied.

## R-120 — CAL-MCP v0.5.0 publication and installed-wheel checks (2026-12-24, #432–434)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51576896215) tested the tagged merge `8644349d63c0b1f38aa88b50cc68ead4553abd7c`. Both keyless API and script conversion checks passed with zero CAL attempts. The dependent, independent and representative batches passed 21, 13 and 13 cases in 21, 13 and 12 actual transport attempts respectively, each below the 25-attempt limit. The independent batch reported success for `token_analysis`.

[PyPI](https://pypi.org/project/cal-mcp/0.5.0/) and the [GitHub Release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.5.0) reported the same SHA-256 digests as the local build of the identical tree.

- `cal_mcp-0.5.0-py3-none-any.whl` — `63029b8f1898fa45f453cfa1e69bd9902798f20470fad81930c21f5e6dccc660`
- `cal_mcp-0.5.0.tar.gz` — `49b20578dbeac8d99b4fa428ed5fe759cf0a3603cb73f72d8a8dcf6fec1d7a00`

The PyPI description matched the tagged README. In a fresh Python 3.13 environment outside the checkout, the PyPI pin reported `cal-mcp 0.5.0`. The stdio client verified version 0.5.0, all 39 tool identities and the Comprehensive Aramaic Lexicon credit without invoking any CAL tool.

## R-121 — Script classes on line comments (2026-12-24, #436)

A researcher following a line to its lexical evidence could receive parser drift on a valid CAL page. Four bounded, user-requested comment.php checks returned HTTP 200. No citation content was saved.

| Text | Coordinate | Records | Source and translation classes |
| --- | --- | ---: | --- |
| IshGen 3:9 | `6310100309` | 4 | `syr`, `rom` |
| IshGen 3:11 | `6310100311` | 1 | `syr`, `rom` |
| Mandaic 74401/12 | `74401120782` | 2 | `mand`, `rom` |
| CPA 55430 | `5543018807` | 1 | `ssyr`, `rom` |

The last two coordinates came from the respective text pages. The first CPA comment request timed out. A separate connection returned the observed structure. These samples establish individual layouts, not an exhaustive CAL class inventory. Keep the existing Hebrew and nested uncertain Roman cases. Accept only the observed source classes followed by `rom`, sharing the source list with the structural diagnostic. Test order, preservation of Unicode and provenance, unknown pairs and the one-request boundary using synthetic records. Verify the four coordinates through the installed server.

## R-122 — Additional script and parallel checks (2026-12-24, #436)

Single-coordinate checks with the installed client confirmed a plain Mandaic line (`744202129`, one mand/rom record), a Hebrew source (`8100110821`, two heb/rom records) and Tel Dan (`1325002`, one rom/rom record with an uncertain wrapper). The expanded candidate also returned found on Gen 1:1 through both parallel tools. An earlier Peshitta probe stopped on a network error. The new installed-wheel check succeeded with one HTTP 200 response.

Offline review reproduced malformed layouts that could lose translations or move reading text into a label. Those were synthetic tests. They do not establish that CAL serves those layouts. Keep parallel script roles separate from the comment.php classes. A Targum reading may contain multiple spans of one script. A different reading in the same response can use a different script.

Two more coordinates selected from existing fixtures, Samaritan `56000112010` and Berakhot `7100101003124`, each returned one record over stdio with a single HTTP 200 response. No new class allowance was needed.

## R-123 — CAL-MCP v0.5.1 publication (2026-12-24, #437)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51637122982) passed on `2da5ca1035d33779b7b37c6c43cd488e2eb7ed4e`. The two offline checks used zero CAL requests. The 21, 13 and 13 scenarios used 21, 13 and 12 transport attempts respectively. Token analysis succeeded.

[PyPI](https://pypi.org/project/cal-mcp/0.5.1/), the downloaded [GitHub assets](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.5.1) and local distributions matched by SHA-256.

- `cal_mcp-0.5.1-py3-none-any.whl` — `99f6109985d8c1264ab70b4fc1372c2172ed8fd266f0abdbd3484e88d5f9581d`
- `cal_mcp-0.5.1.tar.gz` — `470586a853a3c5e366e613c9dc4bde3b8812c19428f8493f01d499287ea4dd4d`

Once the PyPI index refreshed, a clean Python 3.13 install reported 0.5.1 on the CLI and over stdio. The 39 tool names matched the release manifest and server instructions credited CAL. The PyPI description matched the tagged README.

## R-124 — Lexical selectors and Targum Neofiti (2026-12-25, #439–441)

Bounded probes through the project HTTP client used no retries, with at least 12 seconds between successive searches. Text KWIC for 54001 accepted lexical keys but echoed parsing suffixes. The repaired parser preserved the submitted keys. Results for both R and P submissions were 327 for `hdyn`, 0 for `hd)` and 127 for `hdh`. In dialect 53 both `hdh R` and `hdh P` returned 254 and each form summary used the submitted suffix. The R selector returned 21 dialect options. `mn@(lm X` echoed `mn@(lm a` and `mlk b` echoed `mlk n`. The single-letter probe `b b` produced an ERROR heading, which must not pass validation. A literal `m%x% N` probe echoed the original string. Do not rewrite outgoing selectors.

The English all-glosses search for “this” returned `hd) R` but did not expose `hdh R` as a key. The [word analysis](https://cal.huc.edu/getlex.php?coord=5400113151&word=8) gives the analyzed form `hdh R` linked to `hd) R`. The direct lexical entry does not establish a complete list of text filing keys. Use this specific relationship as a dated, attributed local search suggestion. Do not extrapolate spelling rules or expand requests.

[Targum Neofiti](https://cal.huc.edu/newconcord.php?text=54001&cset=R) returned 3,923 rows including `l_ plwwT N`, `l_ plwy PN` and `l_ plywy A`. Preserve these three otherwise rejected link selectors without deleting any row or relaxing user input. Index frequencies of 334 for `hdyn P` and 133 for `hdh P` differ from KWIC. The probes do not explain this difference.

## R-125 — CAL AI help and API guide (2026-12-25, #442–444)

[CAL’s search menu](https://cal.huc.edu/searching/CAL_search_page.html) links [Using CAL with an AI Assistant](https://cal.huc.edu/AI_assistant_help.html), dated December 24. It points to this project, installation instructions and the API guide. Its installation and local MCP setup examples agree with our README. We did not independently test mobile clients or subscriptions.

The [API guide](https://cal.huc.edu/cal-api-guide.html) still lists getlex_api.php (one word) and getlex_line_api.php (one line, charged by word). It documents about 30 requests per minute per key with limited bursts. Only the word operation is integrated. Verify the cap with simulated time, never a burst against CAL.

## R-126 — CAL-MCP v0.5.2 publication (2026-12-25, #445)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51801201917) passed on `1dafe052d82675eb8f1c05be25d28186634ad650`. All 47 live scenarios passed in 46 transport attempts, with a positive token analysis.

[PyPI](https://pypi.org/project/cal-mcp/0.5.2/) and the [GitHub assets](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.5.2) matched by SHA-256. A local build of the tagged commit gave the same wheel.

- `cal_mcp-0.5.2-py3-none-any.whl` — `218e6fc5efb6807713b6cc1ff9a1589056a952d12a90076fc0d7593561ac40a2`
- `cal_mcp-0.5.2.tar.gz` — `eabe2062c9f3b31474a1ab657da73eb8b2b275c247dc9a010f80e244b96ed3b2`

A clean install from PyPI reported 0.5.2, and its 39 tool names matched the release manifest. The PyPI description matched the tagged README. The offline interoperability check of SIMTHO-MCP 0.2.0 passed against this install.

Zenodo now archives each GitHub release. Version 0.5.2 is [10.5281/zenodo.25633908](https://doi.org/10.5281/zenodo.25633908). [10.5281/zenodo.25633907](https://doi.org/10.5281/zenodo.25633907) covers all versions. The title and author come from `CITATION.cff`.

## R-127 — CAL's KWIC JSON endpoint (2026-12-25, #448)

CAL has added `kwic_api.php` to its authenticated JSON API: the occurrences of one lemma in a dialect (`6` for all Syriac, `7` for 70, 71 and 72) or in one to eight texts, 100 per page, or totals only. By default it also searches the lexicon entries that cross-refer to the lemma, and it reports a count per key. A request costs 1 unit, a 404 costs 1 and a 400 costs nothing. CAL says a large dialect may take several seconds. The interface is summarized in [#448](https://github.com/alexsosn/CAL-MCP/issues/448).

**First probe.** Without a key: 401 with a JSON `error`. With a key that lacked the `kwic` scope: 403, `This API key is not authorized for 'kwic'.`, without `X-Units-*` headers.

**Live probe after CAL added the scope** (same day, User-Agent `CAL-MCP/0.5.2`, one request at a time, about 24 units). The [API guide](https://cal.huc.edu/cal-api-guide.html) (Last-Modified 2026-12-25 16:28 GMT) now documents the endpoint, and the answers had exactly its fields.

| Search | Result |
| --- | --- |
| `hd) R`, text 54001 | `searched` `hd) R`, `hdh R`, `hz) R`, `(d) R`; total 133, all under `hdh R`; 2 pages |
| the same with `variants=0` | total 0, `pages` 0 |
| `hd) R`, dialect 53 | total 1378: 1124 + 254 + 0 + 0 |
| `mlk N`, dialect 6 | total 6179, 62 pages |
| `mlk N`, dialect 7 | `scope` `70`, `71`, `72`; total 306 |
| `mlk N`, dialect 74 (Mandaic) | total 1578 |
| `hd) P`; `Tb N` | `requested` echoes the submitted spelling, `searched` gives the lexical key |
| `+b N` | also searches the homograph key `+b#2 N`, so a searched key is not necessarily a synonym |
| page 99 of 2 | 200 with `page` 99 and no hits |
| dialect `99`; text `99999` | 200 with 0, not an error; `scope` repeats the unknown number |
| `zzzzq N` | 404, 1 unit |
| `mlk` | 400 with CAL's reason, no quota headers |

Answers took 0.7–4.2 s. `coord` and `word_num` of four hits (54001, dialect 70, Mandaic 74401, Peshitta 60040) went to `getlex_api.php` as `coord` and `word`, and each returned the searched lemma, so `word_num` is zero-based. `line` was in CAL code in all four, Mandaic in CAL's Mandaic code.

**Difference from the public pages.** The 133 for `hdh R` in 54001 equals the text concordance's frequency for `hdh P`; the public KWIC page gave 127 (R-124). The cause was not investigated.

## R-128 — Two unusual parts of speech (2026-12-25)

The [browse page for `mrx`](https://cal.huc.edu/browseSKEYheaders.php?first3=%22mrx%22) marks `mrxqny A` with `<pos>adj,</pos>` where other rows have `adj.`. The parser rejected this row and with it the whole page, so none of its entries could be browsed or looked up by headword. `adj,` is now read in result rows, and `part_of_speech` keeps CAL's text. The page of a word analysis still rejects it; it is not known whether CAL ever prints it there. The [page for `rwm`](https://cal.huc.edu/browseSKEYheaders.php?first3=%22rwm%22) failed in the same way because `rwmyn N` has `n.m./f.(?)`, with the question mark in parentheses. It is now read like `n.f.?`. Any other value without a period still fails as `parser_drift`. These were two of 40 prefixes browsed for a comparison with SEDRA, one page each, ten seconds apart.

## R-129 — CAL-MCP v0.5.3 publication (2026-12-25, #450)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51820050469) passed on `4cbf26dd3996a8d11ac8a6f8e5758598e91cf8e3`. All 47 live scenarios passed in 46 transport attempts, with a positive token analysis.

[PyPI](https://pypi.org/project/cal-mcp/0.5.3/) and the [GitHub assets](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.5.3) matched by SHA-256.

- `cal_mcp-0.5.3-py3-none-any.whl` — `f24d74559b27937f37241500434e18745b9e685386ebca7878e1748ce3abd8a8`
- `cal_mcp-0.5.3.tar.gz` — `8896a64fdafac56590b641b3a50eaa2b289e46d2c79f31d0dcb9990de810e17a`

An install from PyPI reported 0.5.3 with 39 tools and read the `rwm` page live. The offline interoperability check with SIMTHO-MCP 0.3.0 passed.

The dependency `cryptography` has no wheels for Intel Macs since version 49. On such a Mac a clean install builds it from source and needs a working Rust toolchain; without one it fails.

Zenodo archived the release as [10.5281/zenodo.25637621](https://doi.org/10.5281/zenodo.25637621).

## R-130 — Dialect codes of CAL's KWIC API (2026-12-25, #448)

Seventeen count-only searches for `mlk N` through `cal_kwic_api`, one at a time, 14 units. The API guide's KWIC section still matched R-127.

| Scope | Result |
| --- | --- |
| dialects `1`, `2`, `3` | 400: `dialect must be 2 digits, or 6 (all Syriac) or 7 (all JBA: 70, 71, 72)`; no unit used |
| dialect `31`; text 31000 (Ezra) | 45; 45 |
| dialect `32`; text 32000 (Daniel) | 135; 135 |
| dialects `11`, `21`, `22`, `23` | 3, 7, 19, 249 |
| dialects `10`, `30`, `33`, `34` | 0 |
| dialect `54`; text 54001 (Targum Neofiti) | 326; 154 |

The public KWIC page offers `1`, `2` and `3` for Old, Imperial/Official and Biblical Aramaic, and `cal_kwic_dialects` returns them. The API uses the first two digits of the text number instead: 31 and 32 match the only texts tested there, and the group codes 70 to 72 follow the same pattern. CAL does not document this.

## R-131 — CAL's collocation JSON endpoint (2026-12-25, #454)

CAL's [API guide](https://cal.huc.edu/cal-api-guide.html) now documents `colloc_api.php`, with its own key scope, `colloc`. It returns the places where `lemma1`, `lemma2` and optionally `lemma3` occur within `within` words (1 to 50, normally 5). Each may hold up to eight alternatives separated by `|`. `order=forward` requires the given order. `dialect`, `texts`, `count_only`, `variants` and `page` work as for `kwic_api.php` (R-127). A request costs 1 unit; a badly formed one costs nothing.

Checked live with single requests at least three seconds apart:

| Request | Result |
| --- | --- |
| `mlk N`; `swsy N` or `rk$ N`; text 54001; within 30 | 1 match, distance 23 |
| `mlk N`; `byt N`; dialect 6; count only | total 1, after **32 s**; other searches took 1 to 19 s |
| `$nh N`; `yld V`; text 54001; within 5 | 65 in either order, 63 forward |
| `mlk N`; `)mr V`; text 32000; within 5 | 46 in either order, 28 forward |
| a mistyped alternative beside a good one | 200, with `not_in_lexicon` |
| a position with an unknown lemma only | 404, 1 unit |
| `within=51`; `order=any`; both scopes; a key without part of speech | 400 with a reason, no unit |
| two very common words, dialect 6 | 400: `every lemma is too common for this scope; choose a narrower dialect or texts` |
| a page after the last | 200 with empty `hits` |

**Independent recount.** All occurrences of `$nh N` (373) and `yld V` (228) in Targum Neofiti were read through `kwic_api.php` and paired by `coord` and `word_num`. The recount gave the same 64 places in either order and the same 62 forward, with the same distances. CAL's totals are one higher because it lists one match twice: the word at 5400111123, number 8, has two analyses, both with the lemma `$nh N`.

**Verses.** The guide says that in verse-based texts all the words must be in one verse. No Neofiti match crossed a verse. In Daniel (32000) 5 of 46 matches joined neighbouring verses, for example 2:25 and 2:26. CAL does not say which texts count as verse-based.

**Other keys.** `byt N` has no occurrences in 54001 or 32000 in `kwic_api.php`, so CAL files the common word for "house" there under another key.

**Text 54001 is all of Targum Neofiti,** not only Genesis: the digit after 54001 in a coordinate is the book, and `$nh N` occurs in books 1 to 5. R-124 and R-130 first called it Neofiti Genesis; that is corrected. Dialect 54 also covers other texts, for example 54002.

## R-132 — CAL-MCP v0.6.0 publication (2026-12-25, #455)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51854839381) passed on `e44f455245bd4f295ea52d09a83c2016459aa960`. All 47 live scenarios passed in 46 transport attempts, with a positive token analysis and no 403 or 429. The three keyed live checks passed locally on the same commit before tagging.

[PyPI](https://pypi.org/project/cal-mcp/0.6.0/) and the [GitHub assets](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.6.0) matched by SHA-256.

- `cal_mcp-0.6.0-py3-none-any.whl` — `c1f1c531f07007b546dd8b5143be4a37169d8896ad6f73258a3d44a52338d092`
- `cal_mcp-0.6.0.tar.gz` — `e55b06926ae23911390e1ec81f261dcec6e07822d4662a8019a9f0bcbc32fce8`

An install from PyPI reported 0.6.0 with 41 tools, and `cal_colloc_api` found the one match for `mlk N` with `swsy N` or `rk$ N` within 30 words in Targum Neofiti.

Zenodo archived the release as [10.5281/zenodo.25642636](https://doi.org/10.5281/zenodo.25642636), the first record with the author's ORCID.

## R-133 — Capital letters in two Qumran identifiers (2026-12-26, #458)

The lists [`subtext=44408`](https://cal.huc.edu/showsubtexts.php?subtext=44408) and [`subtext=44`](https://cal.huc.edu/showsubtexts.php?subtext=44) hold two identifiers with a capital letter. Every other identifier on both pages is digits, with at most one lowercase letter at the end.

| File | Identifier | Title | Line coordinates |
| --- | --- | --- | --- |
| 44408 | `6Q8` | 6QGiants | `444086Q80102`, `444086Q82603` |
| 44001 | `7A` | 11QtgJob column 07A | `440017A012301`, `440017A042303` |

A coordinate is the file, the identifier and digits, as elsewhere. CAL-MCP accepts one or two digits followed either by one capital letter other than Q (`7A`) or by Q and one to three digits (`6Q8`). A bare `6Q` is refused, because CAL matches decimal selectors as prefixes and may do the same here. Coordinates of this form are accepted only in files 44000 to 44999; if CAL lists such an identifier in another file, the list opens but the text page fails with an error. Any other identifier still fails, and the error names it.

A coordinate does not show where the identifier ends: `444086Q800102` could belong to `6Q8` or to a future `6Q80`. The page's file-information link, which names the identifier exactly, decides which text the page shows. KWIC targets for these texts must carry the letter; a decimal target beside a capital-letter identifier is refused, as before (D-023).

## R-134 — Page shapes of the Old Aramaic inscriptions (2026-12-26, #462–#465)

Checked on CAL's live pages.

- **Lines numbered by face.** Zakkur (`file=13200&sub=202`) has the coordinates `13200202a01`–`a17`, `13200202b01`–`b28` and `13200202c01`–`c02`. Sefire (`sub=224`) begins with `13200224a01`. Each is the file, the subtext, a lowercase letter and digits. CAL-MCP accepts the letter only in file 13200: elsewhere it can belong to the subtext (`01001a`, `01001b`), and a shortened selector would then return several texts under one label.
- **Empty word slots.** Line `13200202a06` begins with an empty `getlex.php` anchor (`word=0`) in CAL code, on the text page and in full context alike.
- **Line comments.** Romanized source spans hold no `uncertain` wrapper (`13200202a11`, `13200202a15`, `1325003`), one (`1325002`) or several (`1325005`, `1325006`). The translation is a second `rom` span without wrappers.
- **No lines.** For `file=12200&sub=214` CAL says `NO LINES FOR 12200 214 ARE CURRENTLY STORED`, with a variants link that names the subtext and the script (`sub=214&cset=R&variants=0`). The CPA form has `sub=&cset=C`. That the link repeats file, subtext and script on other text types too is inferred from these pages.
- **One text of a file.** `showdialectKWIC.php` with `texts=13200202` returns the hits of all texts in 13200 (19 for `)mr V`, from subtexts 202, 222, 223 and 224), and `newconcord.php?text=13200202` is headed `Frequencies of lemmas in text 13200`. The keyed `kwic_api.php` limits its answer to the one text.
- **A fault on CAL's side.** `getlex.php?coord=1325009&word=4` returns HTTP 500 after its first segment.

## R-135 — CAL-MCP v0.6.1 publication (2026-12-26, #467)

The [release workflow](https://github.com/alexsosn/CAL-MCP/actions/runs/51874215757) passed on `bd91f9d0ff819c3a08ec9430ffb9902fa962edd7`. All 47 live scenarios passed in 46 transport attempts, with a positive token analysis and no 403 or 429. The three keyed live checks passed locally on `6367e9d`; the tagged commit differs from it only in recognizing a no-lines page for subtexts with a letter.

[PyPI](https://pypi.org/project/cal-mcp/0.6.1/) and the [GitHub assets](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.6.1) matched by SHA-256.

- `cal_mcp-0.6.1-py3-none-any.whl` — `8c97f128c5f61fcf7fc37b5cd9f711cc0a195922967d826eaccf9fdd98a4ee18`
- `cal_mcp-0.6.1.tar.gz` — `98dbe3eb602a3a95bb6f3f15d32e250e3170537a9ff515e2738b557e506f40f6`

An install from PyPI reported 0.6.1. It opened the list 44408 (9 texts), the Zakkur stele (47 lines) and the comments on Tel Dan line 5.

Zenodo archived the release as [10.5281/zenodo.25644942](https://doi.org/10.5281/zenodo.25644942).

## R-136 — CAL's dialect codes, its key to the text, and the names of texts (2026-12-26, #459)

- **Dialect codes.** CAL publishes them at [Cal_dialect_codes.html](https://cal.huc.edu/Cal_dialect_codes.html). This corrects R-130, which said CAL does not document them. The codes that worked in R-130 (`11`, `21` to `23`, `31`, `32`, `54`) are on the list; `30`, `33` and `34`, which counted 0 there, are not. `10` (Eretz-Israel) is on the list and also counted 0, so a zero does not show that a code is unknown. The list as read that day is in [concordance](docs/tools/concordance.md).
- **Marks.** A text page links to a [key to CAL code](https://cal.huc.edu/cal_encoding.html). It defines `[ ]` as broken text, `?` as an unclear but quite certain letter and `*` as a very uncertain one. It also defines `{ }` as deleted by the editor, `{{ }}` as deleted in the manuscript, `< >` as added by the editor, `<< >>` as added in the manuscript, `^ ^` as interlinear text and `/ /` as a variant. It does not explain the commas in broken passages (`,,,,`).
- **From a coordinate to a text.** `cal_text_catalogue` with the first five digits lists the texts of files 44403, 32000 and 54001 with their subtexts, and for 13250 (Tel Dan), which has none, that one text. `get_file_info.php` accepts a full line coordinate, but for `4440320612103` it describes the Enoch scrolls in general and not 4Q206.
- **Citation search.** One search (`tongue fire`) returned seven citations. The page has no coordinates and no links except to the lexicon entries.

CAL did not answer three requests around 12:10 UTC; the same pages opened a few minutes later.

## R-137 — Lexical keys and parsing keys (2026-12-25, #446)

[Which CAL keys can we recover?](docs/research/issue-446-lemma-correspondences.md) compares word and line JSON with HTML, English gloss references and dialect groups. An explicit token redirect names two keys. Appearing in the same dialect group does not prove that two keys are the same word. Since 0.6.0 `cal_kwic_api` answers the reverse question: `searched` lists the keys CAL itself searches with a lemma (R-127).

## R-138 — English synonyms in CAL's gloss search (2026-12-26, #470)

Thirty-six single searches with `all_glosses=true`, about nine seconds apart. For the first ten rows the synonyms were fixed before any search. "Rows" counts CAL's rows, relevant or not.

| Word | Rows | Synonyms (rows) | What the synonyms added |
| --- | --- | --- | --- |
| octopus | 0 | polyp (6), polypus (0), cuttlefish (2) | `pwlwpws N`, `sgy@rgl) N`, `sgy@brglwhy N` |
| kidnap | 0 | abduct (0), steal (8) | `gnb V`, `gzl V` |
| hippopotamus | 1, unrelated | river horse (0), behemoth (1) | `bhmwt N` |
| doctor | 5, none the usual word | physician (9), healer (6) | `)sy N` |
| cancer | 3 | tumor (15), ulcer (10) | related words |
| homeless | 3 | wanderer (5), vagrant (2) | related words |
| diarrhea | 9 | flux (4), bowels (11) | related words |
| eclipse | 15 | darken (13), obscure (18) | related words |
| pregnant | 19 | conceive (9), with child (0) | `hry V` |
| prostitute | 24 | harlot (3), whore (4) | related words |
| vulva | 0 | pudenda (8), genitals (9), womb (25) | `byt@twrp N`, `sb) N`, `mbrkh#2 N` |
| vagina | 1, marked `(??)` | the same | the same |

Two or three synonyms were enough where the first word failed. A list of words in one call would save calls but not CAL requests, so it is not added. Five rows is a cut-off chosen from this small table: it covers the six words that, in our judgement, missed the usual lemma (octopus, kidnap, hippopotamus, doctor, vulva, vagina). Whether assistants follow the hint has not been measured.

## R-139 — CAL-MCP v0.7.0 and v0.7.1 publication (2026-12-26, #471, #473)

The release workflows passed for [0.7.0](https://github.com/alexsosn/CAL-MCP/actions/runs/51952256982) on `e80b646633b94099806e56f7f0a333b8102e80f7` and for [0.7.1](https://github.com/alexsosn/CAL-MCP/actions/runs/51975066115) on `3c8e11e53574a1ad34483922a8a86c4bb0b92cc8`. In each, all 47 live scenarios passed in 46 transport attempts, with a positive token analysis and no 403 or 429. The three keyed live checks passed locally before each tag.

PyPI and the GitHub assets matched by SHA-256.

- `cal_mcp-0.7.0-py3-none-any.whl` — `3ff7b6e1815c9e8b76074ef7f6c28c6d242f13cdc00a6ab64c8969b16ddadbd0`
- `cal_mcp-0.7.0.tar.gz` — `47ede80c3b363f5146494438561c5e606c7938288bed8dc360d59371c0834f41`
- `cal_mcp-0.7.1-py3-none-any.whl` — `ab8c5e7809b7588fdb8f7c69d0a950842cef793ae20b467676484bb770d44aec`
- `cal_mcp-0.7.1.tar.gz` — `40c58100d63e024f1213870637beed56d71a9b9b70ad3ee53138fd375c09e0d3`

Installs from PyPI listed 41 tools. The installed 0.7.1 returned `search_hint` for `octopus` and `vulva`, which match no CAL gloss.

Zenodo archived the releases as [10.5281/zenodo.25658598](https://doi.org/10.5281/zenodo.25658598) and [10.5281/zenodo.25663230](https://doi.org/10.5281/zenodo.25663230).

## R-140 — Search state and variant readings in CAL's JSON searches (2026-12-27, #478)

`kwic_api.php` and `colloc_api.php` have changed since R-127 and R-131. The [API guide](https://cal.huc.edu/cal-api-guide.html) (Last-Modified 2026-12-25 18:28 GMT) did not describe the changes yet. Bounded keyed searches, one at a time:

| Search | Result |
| --- | --- |
| `br N`, texts 54001 and 12200214 (Panamuwa) | total 2202; `text_status` `searched` and `no_text`; `scope` lists both |
| `br N`, text 12200214 | 200, total 0, no hits, `text_status` `no_text` |
| `br N`, text 54001, `xrefs=0`; the same with `variants=0` | the same answer: `searched` holds only `br N`, total 2202 |
| `mlk N`, text 54001, page 1 of 2 | `variant_only` on every hit; `true` on one of 100, parsed `mlkw N05;mlk N02` |
| `mlk N` near `br N`, texts 54001 and 12200214 | `text_status` as above; `variant_only` on each match and each word |
| dialect `99`; text `99999` | 400: `unknown dialect: 99`, `unknown text: 99999`. R-127 found 200 with 0 |

`not_lemmatized` and `restricted` are further states; they were not observed. `variant_only` is not exact: it marks what follows a `;` in the parsing, which can also be a mere word boundary, and older parsings with `+` for a variant are not marked. Neither point can be checked in the public guide, which on 2026-12-28 was still the version of 2026-12-25. Dialect searches have no `text_status`.

## R-141 — Text search lists matching subtexts as rows of their own (2026-12-27, #480)

`newsearchtxts.php` answered every search with HTTP 500 and an empty page on 2026-12-26. On 2026-12-27 it worked again and listed more: on 2026-12-25 `Giants` gave only `44408` and `44408203`. Checked live, one request at a time:

| Request | Result |
| --- | --- |
| search `Giants` | 10 rows: `44408`, then its nine manuscripts, `44408123` to `44408533` and `444086Q8` |
| search `Enoch`, `Neofiti`, `zzqqxx` | 23 rows, 2 rows, the no-files message |
| `showsubtexts.php?subtext=44408123&cset=H` | a list with one text, `get_a_chapter.php?file=44408&sub=123` |
| `showsubtexts.php?subtext=444086Q8&cset=H` | "No texts found for this selection" |
| `showsubtexts.php?subtext=44408&cset=H` | links 6Q8 as `get_a_chapter.php?file=44408&sub=6Q8` |

Every row links to `showsubtexts.php` with the number CAL prints: the five-digit file followed by the subtext.

**Implication:** a row whose subtext has a letter names its file and subtext and points to `cal_text_page`. Rows with digits only and the lettered CPA rows of R-083 keep pointing to `cal_text_catalogue`, which opens them. Apart from those CPA rows, only 6Q8 was seen with a letter in a search. The fixed `cal_text_search` returned all ten rows live, and `cal_text_page` opened 6Q8 from the last one.

## R-142 — Letters in text numbers and lines (2026-12-28, #484)

Read live, at most eight requests a minute: `showsubtexts.php` for 23 sections of the text menu (2, 3, 8, 14, 22, 23, 27–29, 41–45, 50, 52–56, 70–72; section 2 contains 22, 23, 27 and 28) and 17 text pages.

| File | Numbers | Line coordinates |
| --- | --- | --- |
| 54003, marginalia of Neofiti | `M101`–`M534` (187), `M239I`, `M421I`, `M511I` | `54003M10202`, `54003M23927I` |
| 27351, ADAB | `C01`–`C10`, `D01`–`D18` | `27351C01R101`, `27351C01V251` |
| 27550, ADAB | `A01`–`A10`, `B01`–`B10` | `27550A01R01`, `27550A01V14` |
| 22556, Clermont-Ganneau | `X11`; the others are digits | `22556X11R01`, `22556001V04` |
| 26300, Samaria papyri | `010` and similar, `10r`, `11v` | `26300010001`, `2630010r001`, `2630010v001` |

Lowercase endings such as `004a` occur in 42200, 43200, 43201, 45201, 45202, 50303 and 55000, as before. No other list had capitals, apart from the two texts of R-133.

- **CAL names some texts by a shorter number.** The information link and the no-lines message of 26300 omit the last character: `010` is `2630001`, `10r` is `2630010`. The page of `10r` holds recto and verso. `11r`, `11v` and `13r` give `NO LINES FOR 26300 11` (or `13`). `M239I` is named `54003M239` and holds the whole chapter.
- **A shortened number returns several texts.** `sub=C0` returned the lines of C01 to C09 under the name `ADAB C1`, `sub=M10` those of seven chapters, `sub=6Q` those of 6Q8. This confirms the caution of R-133.
- `showsubtexts.php` accepts letters since this day: `subtext=444086Q8` now lists 6Q8 (compare R-141).

Through the fixed tools, live: section 54 lists 501 texts; `54003/M102` and `22556/002` open; the words `54003M10202` 1, `27351C01R101` 0 and `2630010r012` 7 have analyses; `cal_text_information` describes `26300/10r` as Samaria papyrus 10. `23r` is also `not_found`.

**Implication:** a list keeps any number of up to eight letters and digits that has a digit. Only the forms above are opened, and each line must begin with the number under which CAL shows the text.

## R-143 — XX catalogue identifiers in text search (2026-12-30)

[CAL text search](https://cal.huc.edu/newsearchtxts.php) (POST `search=papyrus`, 18:23:54 UTC) returned 87 rows, including 17 with `XX` followed by seven digits.
[CAL's XX2335303 node](https://cal.huc.edu/showsubtexts.php?subtext=XX2335303&cset=R) (14:01:40 UTC) links to a chapter with `file=XX233` and `sub=5303`. The numeric file reader cannot use that selector. The prefix's meaning remains unknown.

Keep the identifier as an opaque category in the search result with a null follow-up tool. This preserves the ordered results without changing reader validation or adding requests.

## R-144 — CAL-MCP 0.8.0 publication (2026-12-30)

[Release run 52815719498](https://github.com/alexsosn/CAL-MCP/actions/runs/52815719498) built and tested commit `1e2e45d99f2c04fa4b99be08829d9151fda1fd89` after [main CI](https://github.com/alexsosn/CAL-MCP/actions/runs/52815437478). The three keyed API tests passed locally before tagging. The installed wheel passed the offline checks and 21 dependent, 13 independent and 13 representative scenarios with 21, 13 and 12 transport attempts respectively.

[GitHub release](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.8.0) downloads matched the [PyPI metadata](https://pypi.org/pypi/cal-mcp/0.8.0/json) by SHA-256.

| File | SHA-256 |
| --- | --- |
| cal_mcp-0.8.0-py3-none-any.whl | `53b038e0fb7cc3d207f17b4c5b77f4723a515b4082d8404c266a777f0428ad59` |
| cal_mcp-0.8.0.tar.gz | `d8d8f2781ba9851afbea6e080e4609bcaf902d71ee1a0470404bc12298f80e25` |

A fresh Python 3.11 environment installed the wheel downloaded from PyPI with cached dependencies. The CLI reported `cal-mcp 0.8.0` and stdio discovery matched the 41-tool manifest without contacting CAL.

## R-145 — CAL selections checked 2026-12-31 UTC

- #474. The [line endpoint](https://cal.huc.edu/getlex_line_api.php?coord=7441000101&hasvariant=0) returned 11,501 bytes and five positions. Its first object exactly matched [word 0](https://cal.huc.edu/getlex_api.php?coord=7441000101&word=0&hasvariant=0). Through MCP at 00:06:12, [line 04](https://cal.huc.edu/getlex_line_api.php?coord=7441000104&hasvariant=0) serialized to 16,836 UTF-8 bytes with errors at positions 9 and 10. The normal 2 MiB response limit applies.
- #475. In outline mode JLA gives [mlkw N](https://cal.huc.edu/JLAentry.php?lemma=mlkw+N&cits=no) in vocalized Hebrew with abbreviated dialect labels. The [full entry](https://cal.huc.edu/oneentry.php?lemma=mlkw+N&cits=no) includes Roman forms and expandable citations. [mlk V](https://cal.huc.edu/JLAentry.php?lemma=mlk+V&cits=no) groups senses by stem with KWIC links and abbreviated exclusions, unlike the [full display](https://cal.huc.edu/oneentry.php?lemma=mlk+V&cits=no). [mlk#2 N](https://cal.huc.edu/JLAentry.php?lemma=mlk%232+N&cits=no) retains the homonym number and Com. label where the [full entry](https://cal.huc.edu/oneentry.php?lemma=mlk%232+N&cits=no) expands Common Aramaic and lists six citations. The selection rule remains unknown. MCP opened the key from [browse](https://cal.huc.edu/browseJLAKEYheaders.php?first3=mlk) at 00:05:35–38. A prefix without entries ([zzq](https://cal.huc.edu/browseJLAKEYheaders.php?first3=zzq), 2027-01-01 20:23:53 UTC) gives "There are no headwords beginning with: zzq", as in the full lexicon; `mlk` two seconds later gave nine rows, none with a blank gloss or markup in it.
- #476. [Root](https://cal.huc.edu/allsigs.html) offers classes and direct subclasses, including General Topics. [Qumran](https://cal.huc.edu/browsegclass.php?generalclass=Qumran) offers 11 choices. [Qumran Enoch](https://cal.huc.edu/browsesigla.php?subclass=Qumran+Enoch&generalclass=Qumran) yielded the exact [6Q8 keyword](https://cal.huc.edu/getbibsigla.php?myauthor=6Q8) and three records via MCP at 00:05:41–44.
- #483. [CAL encoding](https://cal.huc.edu/cal_encoding.html) separates internal codes from display. [T](https://cal.huc.edu/get_a_chapter.php?cset=T&file=74410&sub=001), [R](https://cal.huc.edu/get_a_chapter.php?cset=R&file=74410&sub=001) and [J](https://cal.huc.edu/get_a_chapter.php?cset=J&file=74410&sub=001) at 00:01:38, 00:01:50 and 00:01:55 respectively preserve 7441000104 index 9 as %, % and period. CAL-MCP marks these standalone separators nonlexical and leaves CAL's display intact.

## R-146 — CAL's Greek Bible endpoint (2027-01-01, #491)

CAL's JSON API now has `text_api.php`. The public [API guide](https://cal.huc.edu/cal-api-guide.html) (Last-Modified 2026-12-25 18:28 GMT) does not describe it yet. `coord` is `G` and the digits of a Peshitta coordinate after its leading 6, matched as a prefix. `pair=1` adds the Peshitta. A key with the `kwic` scope works. Single requests, at least two seconds apart:

| Books | Layout after `G` | Checked |
| --- | --- | --- |
| most | book (4), chapter (2), verse (2) | Genesis, Jeremiah, Malachi, 1 Chronicles, Matthew, Romans, Titus and others |
| Psalms | chapter (3), verse (3) | `G2027023`: 6 verses |
| 1 Kings | one more digit after the verse | `G201007`: `G201007011` to `G201007511` |
| 2 Peter | chapter (1), verse (2) | `G30611`: 21 verses |
| 2 and 3 John, Jude, Revelation | chapter (2), verse (2), although also numbered 30xx | `G306301`, `G306401`, `G306501`, `G306601`, `G306622` |
| Daniel | `2035`, `001`, chapter (2), verse (2) | `G203500101`: 21 verses |
| Bel; Dragon | `2035`, `002` or `003`, `00`, verse (2) | verses 1–22 and 23–42 |
| Susanna | `2035`, `04`, verse (2) | `G203504`: 64 verses |
| Letter of Jeremiah | `2074`, verse (2) | `G207402`; `G20740` gives verses 1–9; `G2074` alone gives 400 |

- **Prefixes.** `G2035001` is all of Daniel and was cut at 400 lines with `truncated: true`. A book without a chapter (`G3065`) gives 400, a chapter with no lines 404.
- **Coverage.** Greek was found in chapter 1 of Judith, Sirach, Tobit, Baruch, Wisdom, 1–4 Maccabees, 1 Esdras and the Psalms of Solomon. CAL's second Syriac versions of Tobit (`2068`) and 1 Maccabees (`2078`) had no Greek in the one chapter requested of each. Chapter 1 of the Prayer of Manasseh (`2084`) and of the Apocryphal Psalms (`2085`) gave 404. These four are not offered. The remaining books follow the numbers of CAL's [Old Testament](https://cal.huc.edu/ot_peshitta.html) and [New Testament](https://cal.huc.edu/nt_peshitta.html) Peshitta lists and were not each requested.
- **Alignment.** Malachi 3:22–24 keeps Swete's order, so the same coordinates hold different verses. In Daniel 3 both languages have 24 to 33 twice, the second time with `x`. Psalm 64:3 is missing from the Greek.
- **Verses the edition leaves out.** In Romans 16 the Greek goes from verse 23 to 27. The SBLGNT, in its first version and now, ends with the grace as 16:24 and has the doxology (16:25–27) only in its apparatus. CAL gives that grace the number 27, where the Peshitta has it, so nothing is lost. John 8 starts at verse 12 in the Greek and at 1 in the Peshitta, and 7:53 has Syriac only. The SBLGNT files had no John 7:53–8:11 in 2010, added it in [July 2023](https://github.com/LogosBible/SBLGNT/commit/736fdc76158950c3d04b949b7e013ca14305145a) and removed it again on 2026-12-15 (commit `489e9591`).
- **Text under another number.** These give 404: `G203500113` and `G203500114` (Daniel 13 and 14), `G206906` (Baruch 6), `G202604` (Malachi 4) and `G203411` (Esther 11). CAL has the text as Susanna, Bel and the Dragon, the Letter of Jeremiah and Malachi 3:19–24. The additions to Esther, 10:4–16:24 in printed Bibles, stand inside the Greek of 1:1, 3:13, 4:17, 5:1, 5:2, 8:12 and 10:3, as very long lines. Daniel 3 ends at verse 90; 3:91–100 of Greek editions is 24 to 33 with `x`. Joel has four chapters, of which 3 has 5 verses and 4 has 21. Psalm 151 (`G2027151`) gives 404.
- **Permission and cost.** That the `kwic` permission opens the endpoint, and that a request without result costs a unit, is information from the CAL project. The project's key, which has `kwic`, works, and the remaining units fell by one on a 404.
- **Sources.** That CAL used these two editions is information from the CAL project; the answers do not name them. The [SBLGNT](https://github.com/LogosBible/SBLGNT) is CC BY 4.0. The [Swete repository](https://github.com/eliranwong/LXX-Swete-1930) declares GPL-3.0 and names public-domain scans of the printed volumes. CAL-MCP stores neither text.

## R-147 — Script toggles carry a page number on texts of several pages (2027-01-01, #493)

**Probes.** Two GETs on 2027-01-01 through CAL-MCP's own HTTP client, both HTTP 200:

| Request | "View in Cal Code / Syriac / Hebrew" links | Ask-AI, variants and navigation links |
| --- | --- | --- |
| `get_a_chapter.php?file=23600&cset=T&page=0` (Ahiqar, page 1 of 5; 19:41:17 UTC) | `…&cset=R&page=0`, `S`, `H` | all `cset=T` |
| `get_a_chapter.php?file=13250&cset=T&page=0` (Tel Dan, one page; 19:41:32 UTC) | `…&cset=R`, `S`, `H`, without `page` | all `cset=T` |

CAL renders Ahiqar in transliteration as asked (`ʾḥyqr šmh spr ḥkym`). CAL-MCP told the toggles from the links that repeat the script by the missing `page`, so it reported `parser_drift` on a correct page.

**Not known.** Two texts suggest that the toggles carry `page` whenever a text has several pages. Whether CAL always did so is not recorded: the R-108 fixture of a page from a longer text (`71001`) has no toggles in it.

**Implication:** the label "View in …" identifies a toggle. Every other link is checked as before (D-032, rule 4).

**After the fix** (19:44:24 and 19:44:27 UTC, two more GETs, HTTP 200): `cal_text_page`'s service opened Ahiqar page 1 with `cset=T` (50 lines) and page 2 with `cset=H` (49 lines).

Reduced fixture: `text_page_ahiqar_23600_transliteration_current.html`.

## R-148 — JLA browsing, bibliography levels and the Mandaic divider (2027-01-01, #474, #475, #476, #483)

Thirteen HTML pages, read once each between 20:21 and 20:24 UTC, all HTTP 200. The first seven were sent within two seconds by a probe script without the agreed three-second spacing. That was a mistake in the script; the MCP server and the default client keep the spacing, and the other six requests did.

- **JLA browse** (`browseJLAKEYheaders.php`). `first3=mlk` gives nine entries in one column, `first3=ml` 48 in three, alphabetical down each column. Cells and rows often lack closing tags, and a gloss can have markup (`glacis, <i>millo</i>`).
  - **Further pages.** `ml` has a NEXT PAGE link, `direction=1&sortkey=mls a`. That page also has 48 entries and a further link.
  - **Entries listed twice.** `← מלפפון` stands before the link to `mylppwn N`: CAL lists the entry here under another form. Three of the 48 cells of `ml` are of this kind.
  - **No headwords.** `first3=qqq` answers `There are no headwords beginning with: qqq`, as the full lexicon does (R-071).
- **JLA letter ṭ.** At 20:35 UTC `first3=mlT` and `first3=ml%2B` gave the same three entries, so the prefix may be sent with CAL's `T`.
- **JLA entry.** `JLAentry.php?lemma=qqq+N&cits=no` says `NO MEANINGS RECORDED FOR qqq N`.
- **Bibliography.** On `allsigs.html` the group labels `Babylonian` and `Palestinian` apply only to the indented choices after them. `LJLA` and `Modern Aramaic` follow without indent and belong to neither. `browsegclass.php` and `browsesigla.php` list one choice per row under a heading.
- **Mandaic divider.** Word 9 of `7441000104` is `.` with `cset=M` (the default) and `J`, and `%` with `T` and `R`. The ten words of the line have the same indexes in all four.
- **Line API.** `tests/test_line_analysis_api_live.py` passed at 20:30:08 UTC on `7441000101` with the project maintainer's key (five units): five words, each with the documented shape, and the key nowhere in the result. At 20:35:52 `620012414` (Peshitta Genesis 24:14), a long verse, gave 26 words, all numbered and without errors, in a tool result of 98,828 bytes.

## R-149 — CAL's comparison endpoint (2027-01-02, #497)

CAL's JSON API now has `compare_api.php`. The parameters are `witness1` to `witness4` (five digits and up to 15 further characters) and `passages`. Eighteen keyed single requests, after 00:32 UTC:

| Request | Answer |
| --- | --- |
| `540011`, `51001`, `2201-2203` (Neofiti and Onqelos, Genesis 22:1–3) | 28 KB in 1.6 s |
| `62040`, `600401`, `600402`, `0503-0505` (Peshitta, Curetonian and Sinaitic, Matthew 5:3–5) | both manuscripts compared |
| `62040`, `60040`, `0503` | label "OS Mt", but the line is `missing` |
| `99999` as second witness | 200 with an empty label and `missing` |
| passage `22` or `220` | `missing` in both: no selection by prefix |
| `2201:2202` and `2201:22011` | each text's own line |
| 50 passages, two texts; four texts | 369 KB in 3.8 s; 769 KB in 6.6 s |
| a falling range, a four-digit witness, three parts for two texts | 400 with a reason, no unit used |

- **Coordinates.** Onqelos lines end with one more digit (`5100122011`), which a request may leave out.
- **Names.** Pairs have the `status` `same_lemma`, `form`, `same_root` or `moved`. Unpaired morphemes are in `gaps`, and `totals` counts them as `unmatched_base` and `unmatched_other`. An empty `totals` is `[]`. Morphemes also have `glosses`. Most `form` pairs differ in `code`, some of them in the verbal stem; a few `same_lemma` pairs do too.
- **Cost.** One unit per answered request, whatever the number of passages.
- **Information from the CAL project:** one unit per request, the limits of four texts and 50 passages, 403 for a text that is not public, and the meaning of `not_comparable`, `moved`, `via_xref`, `prefix_vs_word` and `closer`. A 403 was not provoked.
