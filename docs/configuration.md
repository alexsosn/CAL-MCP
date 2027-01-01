# Configuration

CAL-MCP's request layer is deliberately conservative because CAL is a live academic service. CAL publishes an [Automated Access Policy](https://cal.huc.edu/automated-access.html) for automated clients (last updated 12/02/2026; see [CAL's access policy](#cals-automated-access-policy) below). This page documents the request-policy contract implemented by `CalClientConfig`.

The current MCP server creates one `CalHttpClient` with these defaults for its running server lifespan and reuses it across all CAL-backed tool calls. Starting the client does not itself contact CAL; a request is made only for a CAL-backed tool operation. The shared lifecycle preserves the process/session-local cache and single-flight guarantees described below, and the client is closed when the server shuts down. Apart from the optional [CAL API key](#cal-api-key-optional), the server takes no CAL-MCP settings from the command line or environment (proxy and certificate variables are handled as described in [Installation](installation.md#proxy-and-ca-troubleshooting-for-mcp-clients)); callers cannot widen the safety bounds through the MCP schema. Programmatic use of `CalHttpClient` may supply an explicit `CalClientConfig` within the enforced limits below.

## Default request policy

| Setting | Default | Enforced bound / behavior |
| --- | ---: | --- |
| Connect timeout | 5 s | number (`int`/`float`, not boolean); finite, > 0 |
| Read timeout | 10 s; at least 30 s for `cal_kwic_api` and `cal_line_analysis_api`, and 50 s for `cal_colloc_api` | number (`int`/`float`, not boolean); finite, > 0 |
| Total attempt timeout | 15 s; at least 35 s for `cal_kwic_api` and `cal_line_analysis_api`, and 55 s for `cal_colloc_api`, even if you set less | number (`int`/`float`, not boolean); finite, > 0 |
| Maximum concurrency | 1 for plain `CalHttpClient()` and the MCP server (one request at a time); 2 for explicitly supplied `CalClientConfig()` or injected fake transport | integer; 1–8 |
| Minimum HTML transport interval | 3 s for plain `CalHttpClient()` and the MCP server; 0 s for explicitly supplied `CalClientConfig()` or injected fake transport | number (`int`/`float`, not boolean); finite, 0–5 s |
| Local rolling HTML start ceiling | 8 starts per rolling 60 s for plain real-transport client, MCP server and explicit live-smoke client; disabled for explicit `CalClientConfig()` and injected fake by default | `max_cal_attempts_per_60s`: `None` or actual integer 1–25 |
| JSON API | 30 starts per rolling 60 s per client, including retries | fixed, separate from HTML |
| Heavy-page spacing | one word-analysis (`getlex.php`, `bablex.php`), KWIC or concordance request at a time, including retries; each starts strictly more than 10 s after the previous one of any of these kinds returned (plus the connect timeout if it failed or was abandoned); at most six waiting or in flight per client; see [Word-analysis spacing](#word-analysis-spacing-fixed) and [KWIC and concordance pages](#heavy-pages-such-as-kwic-concordances) | not configurable; also applies with explicit configuration or injected transport |
| Retry count | 1 (transient failures only; never HTTP 403 or 429) | integer; 0–3 |
| Initial retry backoff | 0.25 s | number (`int`/`float`, not boolean); finite, 0–1 s; exponential, capped at 1 second per retry sleep |
| Maximum response body | 2 MiB | integer; 1 byte–16 MiB; enforced while streaming decoded response bytes |
| Cache enabled | yes | boolean; completed-result retention can be disabled completely |
| Cache entries | 128 | integer; 0–4096; 0 retains nothing |
| Cache TTL | 900 s (15 min) | number (`int`/`float`, not boolean); > 0 and <= 86400 s |
| User-Agent | `CAL-MCP/<version> (+https://github.com/alexsosn/CAL-MCP)` | non-empty printable-ASCII string (`0x20`–`0x7E`) |

Timeout, TTL, retry-backoff, and minimum-interval settings accept ordinary numeric `int` or `float` values; booleans and non-numeric values are rejected at `CalClientConfig` construction rather than coerced or allowed to fail later inside transport operations. `cache_enabled` must be an actual boolean. User-Agent must be a non-empty string and may contain only printable ASCII characters (`0x20`–`0x7E`); non-string values, whitespace-empty values, non-ASCII Unicode, and control characters are rejected at `CalClientConfig` construction before HTTPX2 transport creation. These runtime checks complement Python type annotations, which do not validate constructor arguments by themselves.

HTTPX2 also receives explicit connection/read timeouts and connection-pool limits. CAL-MCP additionally wraps each transport attempt, with its ordinary pacing wait, in the total timeout. The installed MCP server sends **one CAL request at a time** and configures **three seconds between HTML transport starts** across HTML tools and retries, even for strictly sequential requests. It enforces the interval at the actual transport boundary, after cache and single-flight checks. Plain `CalHttpClient()` defaults to three-second HTML pacing. The JSON API limit applies even with explicit client settings. This three-second pacing is not a guaranteed CAL-accepted rate: the bounded 2026-10-10 Peshitta smoke received CAL HTTP 429 despite spacing transport attempts more than three seconds apart. An injected/offline fake transport and an explicit `CalClientConfig()` retain a configurable `0` default for existing fast tests/programmatic use; callers overriding the live client configuration must select safe pacing when contacting CAL. This is a per-process, not multi-process/global, limit.

## Response-size limit

The production HTTPX2 transport streams decoded response bytes instead of using an eager `response.content` read. `max_response_bytes` defaults to 2 MiB and cannot be configured above 16 MiB. It must be an actual integer value: booleans, floats, strings, and other non-integer values are rejected by `CalClientConfig` construction before a transport is created.

For a production response with status 300 or higher, except the JSON API answers named below, CAL-MCP keeps the status, URL, content type, and retrieval timestamp but does not iterate the application response body. The surrounding HTTPX2 streaming context closes that response, and the shared request layer then applies its existing redirect/4xx/5xx retry or error policy. Bodies are streamed only for responses below 300 that continue toward normal content validation and parsing; this optimization therefore does not weaken the successful-response byte limit. The exceptions are a JSON API 404 and, for `cal_kwic_api` and `cal_colloc_api`, a 400: their short JSON bodies are read within the same limit, because they say that nothing was found or what was wrong with the search.

CAL-MCP accumulates only chunks that keep the retained response body at or below the configured limit. The decoded streaming iterator is requested in bounded chunks of at most 64 KiB (or `max_response_bytes + 1` for smaller limits), so the transport needs only one bounded look-ahead chunk to detect an over-limit response. An exactly-at-limit body is accepted; the first chunk that would make the retained body exceed the limit raises `CalResponseTooLargeError`, a `CalContentError` subclass, and the response stream is closed.

An oversized response:

- is not retried as a transient network failure;
- never reaches an endpoint parser;
- is never inserted into the completed-result cache;
- does not cause later chunks to be consumed after the over-limit condition is known.

The limit applies to decoded bytes delivered by HTTPX2 to CAL-MCP. This is the representation that would otherwise become the HTML parser input. Normal tests use HTTPX2 `MockTransport` and synthetic streams; no live CAL request is needed to verify exact-limit and over-limit behavior.

## Retry behavior

Retries are explicitly whitelisted rather than applied to every transport exception. The current policy retries only:

- CAL-MCP's finite per-attempt timeout (`TimeoutError`);
- HTTPX2 timeout exceptions (`httpx2.TimeoutException`);
- HTTPX2 network exceptions (`httpx2.NetworkError`);
- HTTP 500, 502, 503, and 504.

`cal_kwic_api`, `cal_colloc_api` and the unreleased `cal_line_analysis_api` are the exception: they retry only a failed connection or HTTP 503. After a timeout, a connection that breaks once the search is sent, or HTTP 500, 502 or 504, the search may still be running at CAL and may use a unit (for a line, one per word), so it is not repeated and the error is `retryable: false`.

Other HTTPX2 errors, including local/protocol-type errors, are surfaced after one attempt as typed CAL-MCP transport failures. A bare `OSError` from an injected/custom transport is also treated as non-retryable rather than being assumed transient. This keeps retries tied to the explicit production HTTPX2 transient categories instead of a broad base exception class.

Other HTTP statuses are returned as typed upstream errors without retry. CAL's access policy asks automated clients to stop when CAL returns HTTP 403 or 429, so CAL-MCP **never retries either status**, whatever the retry budget or `Retry-After` value, and pauses new requests as described in [Stop on HTTP 403 or 429](#stop-on-http-403-or-429). For HTTP 429, `upstream_http` reports `retryable: true` to indicate that a caller may try *later*, not immediately; for HTTP 403 it reports `retryable: false`. A 429 from CAL's JSON API is the exception: it may mean the key's daily quota is used up until 00:00 UTC, so it is `retryable: false` ([CAL API key](#cal-api-key-optional)). A valid 429 `Retry-After` longer than 60 seconds lengthens the pause and is surfaced as a safe delay in the error message. The HTTP transport retains only this rate-limit header, not an arbitrary collection of response headers.

Production HTTP responses that are going to be retried or rejected on status are closed without consuming their application body. For a transient 500/502/503/504, each failed attempt is therefore status-classified before the retry sleep rather than downloading an error page that CAL-MCP will never parse. This does not alter the retry count or status-code whitelist.

The initial backoff is capped at 1 second and the retry count at 3. Each retry sleep uses `min(base * 2**attempt, 1.0)`, preserving exponential growth until the absolute 1-second per-sleep ceiling is reached. The configured retry sleep budget is therefore finite and cannot be made arbitrarily large by configuration.

HTTP redirects are not followed automatically. A 3xx response is returned as a typed upstream error before parsing or caching. If a later CAL endpoint demonstrably requires redirects, support should be added explicitly with a same-origin, bounded redirect policy rather than enabling arbitrary automatic redirect following.

No retry path creates background work or continues after the caller's operation has ended.

## Duplicate-request suppression and cache behavior

The v0.1 completed-result cache is **process-local memory only**. It is a bounded LRU cache with TTL expiry. In the MCP server, the cache belongs to the lifespan-managed `CalHttpClient`, so successive tool calls in the same running server share it; restarting the server discards it.

In addition, simultaneous requests with the same normalized request identity and parser/cache namespace are coalesced into one in-flight operation. One caller performs the request directly; matching callers await that same operation. Because the MCP server shares one client, identical overlapping tool calls participate in the same single-flight map rather than creating separate CAL requests. This is single-flight coordination only: it creates no background task and retains no extra CAL content. If completed-result caching is disabled, a later request after the in-flight operation has finished performs a new request normally.

Cancellation is caller-local where possible. Cancelling a follower does not cancel the active leader or the shared in-flight result. If the active leader itself is cancelled, that request stops promptly and its shared generation is cancelled and removed; independent matching followers do not inherit that cancellation. Surviving followers re-enter the same guarded single-flight election, coalesce onto at most one replacement generation, and only that replacement leader performs new CAL I/O. The replacement is still owned by a live caller—CAL-MCP does not spawn a background retry task—and cancellation of the replacement leader follows the same bounded handoff behavior.

The completed-result cache is intended only to suppress duplicate requests during a running CAL-MCP process. It is not an offline CAL store. An MCP host normally starts one stdio server process for its own session, and every entry expires after the TTL (15 minutes by default) even if that process keeps running. This keeps cached results brief and confined to the running session, as CAL's access policy asks; `cache_enabled=False` turns the cache off completely.

For programmatic/offline use, the optional `CalHttpClient(clock=...)` monotonic clock injection governs **both** the transport pacing/cooldown/rolling budget **and** the completed-result cache TTL. Entries expire when the injected clock reaches their retention boundary; a still-valid cached result can be returned during a CAL rate-limit cooldown, but an expired entry must go through admission again. The normal production client uses the same default `time.monotonic` source for these policies. This is a deterministic local clock contract, not a mechanism for relaxing CAL's request budget.

CAL-MCP does not provide:

- disk/database persistence;
- cache warming;
- prefetching;
- background refresh;
- corpus-building behavior.

### What is cached

Only a response that has passed all of the following steps is eligible:

1. request validation;
2. successful bounded HTTP request and response-size check;
3. successful HTTP status validation;
4. expected CAL HTML content validation;
5. successful endpoint parser callback.

The cache stores the **successfully parsed typed value and provenance**, not a durable archive of CAL HTML.

The following are never cached:

- network failures or timeouts;
- oversized responses;
- redirects or upstream HTTP errors;
- unexpected content types;
- probable maintenance pages;
- parser exceptions/drift failures.

### Cache and single-flight identity

The identity key includes:

- parser/cache namespace;
- normalized HTTP method;
- CAL-relative path;
- ordered query parameter pairs;
- ordered form-data pairs.

The namespace prevents two parsers/models from accidentally reusing the same representation for an otherwise identical CAL request. Ordered pairs preserve repeated CAL form/query fields rather than collapsing them into a dictionary.

### Provenance on cache hits

A cache hit preserves the original CAL retrieval timestamp and source URL. The hit exposes cache metadata separately; it must not rewrite `retrieved_at` to the time the cached value was reused.

An in-flight follower receives the result of the active request rather than a fabricated fresh retrieval. It does not cause a second CAL request while that generation remains active. If the active leader is cancelled, surviving followers may cause exactly one replacement generation as described above.

## Request boundary

`CalHttpClient` accepts only relative CAL paths and GET/POST requests. Absolute URLs, external hosts, embedded query strings/fragments, and path traversal are rejected before the transport is invoked. Low-level programmatic requests must use an actual `CalRequest` with string method/path fields; `params` and `data` must be immutable tuples of two-string tuples, and the cache/parser namespace must be a non-empty string. Invalid runtime shapes are rejected with `CalRequestValidationError` before cache-key construction or transport rather than being coerced. Ordered repeated query/form pairs remain intact, so request, cache, and single-flight identity use the same immutable representation.

Request **endpoint paths** must be unambiguous before URL resolution. A bare script name such as `entry.php`, a single-leading-slash name such as `/entry.php`, or a multi-component script path such as `cgi-bin/getlex.php` is accepted; redundant slash components, `.`/`..` segments (including a trailing dot segment), raw whitespace or controls, backslashes, percent-escaped *path components*, and literal `?`/`#` delimiters (including empty query/fragment suffixes) are refused locally with `CalRequestValidationError` and zero CAL traffic. Put CAL identifiers, Syriac/Hebrew transliteration, percent signs and other arbitrary values in `CalRequest.params` or `data`; those fields remain URL/form encoded by the transport and support repeated ordered keys. The validator protects the endpoint identity used by the cache and request policy; it is not evidence that a previously accepted path could escape the CAL hostname.

The production transport does not follow redirects. This keeps the validated `cal.huc.edu` origin as the actual network boundary rather than validating only the first URL and allowing a redirect to move the request elsewhere.

Deterministic transport-level tests exercise the actual HTTPX2 request construction with `MockTransport`: repeated query parameters, repeated POST form fields, the CAL-MCP User-Agent, redirect non-following, and response streaming/size limits are checked at the HTTP boundary rather than only against an injected `CalRequest` object.

## Example

```python
from cal_mcp.client import CalClientConfig, CalHttpClient

config = CalClientConfig(
    max_concurrency=1,
    max_retries=0,
    min_request_interval_seconds=3.0,
    max_cal_attempts_per_60s=8,
    max_response_bytes=1024 * 1024,
    cache_enabled=False,
)

async with CalHttpClient(config=config) as client:
    ...
```

The public MCP tools do not expose these low-level settings as arguments. Endpoint-specific services consume the server's shared request layer and inherit its bounded defaults. See [Lexicon lookup](tools/lexicon.md) and [Concordance and KWIC](tools/concordance.md) for representative CAL-backed tool behavior.

## Stop on HTTP 403 or 429

CAL's access policy asks automated clients to "stop when the server returns 403 or 429". CAL also says 403 responses follow when word-analysis pages are requested too close together. After one CAL HTTP 403 or 429 from any endpoint, the client therefore sends no retry and suppresses subsequent uncached calls for at least 60 seconds, or for a longer validated 429 `Retry-After`. The typed upstream error for that response reports the effective **local cooldown**, before its source URL, separately from CAL's original `Retry-After` hint (when present); an upstream hint of one second does not shorten the 60-second minimum. Suppressed later calls are typed `upstream_http` errors with the status that started the pause (`403` or `429`), `upstream_reached=false`, no `source_url` and zero transport attempts. A 429 pause is `retryable: true`, with a time after which a retry is acceptable, except for `cal_token_analysis_api`, `cal_kwic_api` and `cal_colloc_api` calls during a pause that a CAL API 429 started: those are `retryable: false` and say to ask the user. A pause started by a 403 is `retryable: false` and gives no retry-after advice: CAL asks clients to stop after a 403, so do not retry automatically, and ask the user before trying again. If a 429 from a request already in flight lengthens that pause, calls keep reporting the 403 until the 403's own pause ends. The 403 error itself says that all new CAL requests are paused, before its source URL. Cached results remain available. The pause applies to one CAL-MCP server process, not across separately running instances.

Until 2026-12-04 a valid `Retry-After` of one or two seconds allowed one automatic retry after a 429 (D-024). CAL's published policy supersedes that: a 429 now always stops the operation (D-029).

## Local rolling transport budget (protective precaution)

For HTML, the ordinary real-transport `CalHttpClient()`, the MCP server, and the deliberately scoped installed-wheel live-smoke client enforce **at most eight actual CAL transport starts in any rolling 60-second period**, in addition to the minimum three seconds between starts. This deliberately stops a repeated burst *before* the tenth transport attempt where CAL returned HTTP 429 in the measured 2026-10-10 Peshitta smoke. **Eight per 60 seconds is an adapter precaution, not a demonstrated or published CAL quota.** CAL may reject even earlier requests or requests after the local window expires. The [37-token installed-wheel acceptance](research/issue-262-slow-acceptance.md) completed once with zero 429s using caller-controlled waits of at least 60 seconds after every completed operation, concurrency one and zero retries; this does not establish safe completion at the default three-second pace.

The HTML eight-start cap does not coordinate across separate clients or IP addresses; never use multiple clients to bypass upstream limits. Word-analysis, KWIC and concordance pages have their own fixed spacing, described next.

The rolling admission check is atomic per client, even when the minimum interval is set to zero. Each actual transport start counts, including retries, GETs and POSTs. A bounded 60-second timestamp deque is pruned on admission. Cached results, already-coalesced in-flight waiters, invalid requests, and a transport hook that denies the attempt **do not consume a rolling slot**. No hidden retries or background CAL requests are initiated when the window fills.

On exhaustion, the attempted new CAL request is **not sent**. The tool returns `local_rate_limit`, with `upstream_reached=false` when no earlier HTTP response was received within that same fetch (or `true` if an earlier retry attempt already returned a real CAL HTTP response), `source_url=null`, `status_code=null`, and a conservative number of seconds before the oldest recorded attempt expires. This differs from a genuine CAL HTTP 403 or 429 (`upstream_http`) and the separate fail-closed 60-second pause it starts.

Direct programmatic clients supplying an explicit `CalClientConfig()` do **not** automatically inherit the HTML rolling cap; `max_cal_attempts_per_60s=None` disables it for backward compatibility with offline/injected test transports. The fixed spacing of word-analysis, KWIC and concordance pages still applies. Real CAL clients with explicit configurations must opt into conservative spacing and the overall rolling cap, as shown in the example above. Do not interpret the absence of this local guard as upstream CAL permission. The limit is process-local, not shared across separate CAL-MCP instances.

## Word-analysis spacing (fixed)

CAL's access policy says that "complicated pages requiring heavy database searching, in particular lexical display of parsing tags", should be spaced no closer than 10 seconds apart to avoid 403 responses. These are CAL's word-analysis pages: `getlex.php`, which `cal_token_analysis` requests, and `bablex.php`, CAL's word-analysis page for Babylonian Talmud tokens. CAL-MCP preserves `bablex.php` links but does not request that page today; the rule covers it in case a future tool does. Any request path with one of these names as a segment, in any letter case, counts.

The client sends these requests **one at a time**, including retries, and starts each one **strictly more than 10 seconds after the previous one returned**. asyncio may fire a timer up to the clock's resolution early (15.625 ms on Windows before Python 3.13), so the wait is padded by that resolution. An injected `sleep` that still wakes before the boundary gets at most two more sleeps; an injected clock that does not advance ends the wait after one. A request that returns normally reached CAL no later than its return, so network delay cannot bring two of them closer than 10 seconds at CAL. A request that fails, times out or is cancelled may still be in transit (for example through a proxy), so the next one waits an extra `connect_timeout_seconds` (5 s by default); that margin is a heuristic, not a guarantee. The ordinary three-second pacing and eight-start cap apply on top. The spacing cannot be configured and applies with an explicit configuration or an injected transport.

Seven such requests therefore span more than 60 seconds, so this spacing also keeps the CAL maintainer's agreed ceiling of six `getlex.php` requests per minute (R-097) in any closed 60-second interval at CAL. It replaces the separate six-request window that v0.2.1 enforced.

KWIC and concordance pages share this queue and spacing (D-030); see [the next section](#heavy-pages-such-as-kwic-concordances). Cached results, already-coalesced in-flight waiters and ordinary CAL pages do not wait for this spacing, and the wait does not count against the per-attempt total timeout. While a word analysis waits, the client keeps serving ordinary pages. At most six word-analysis, KWIC or concordance requests together may wait or be in flight in one client: a seventh fails at once with `local_rate_limit`, `upstream_reached=false` and no CAL request, instead of queueing for more than a minute. Its advice to retry after 60 seconds is how long it would have waited in that queue; a place may free sooner. A CAL 403 or 429 received while others wait stops them too.

## Heavy pages such as KWIC concordances

CAL's policy says: "Heavy pages, such as KWIC concordances, need more spacing. Complicated pages requiring heavy database searching, in particular lexical display of parsing tags, should be spaced no closer than 10 seconds apart to avoid 403 responses." The text gives no figure for KWIC and does not say whether KWIC and concordance searches count as "complicated pages requiring heavy database searching". Until the CAL maintainer says which pages need what, CAL-MCP takes a conservative interim reading ([#396](https://github.com/alexsosn/CAL-MCP/issues/396), D-030): its KWIC and concordance pages join the word-analysis pages in the one queue described [above](#word-analysis-spacing-fixed).

| Tool | CAL page |
| --- | --- |
| `cal_text_concordance` | `newconcord.php` |
| `cal_kwic_texts` | `showdialectKWIC.php` |
| `cal_kwic_dialects` | `dKWIC.php` |
| `cal_kwic_dialect` | `show1dialectKWIC.php` |
| `cal_kwic_full_context` | `get_a_kwicchapter.php` |
| `cal_targum_concordance` | `showtargumKWIC.php` |
| `cal_targum_concordance_examples` | `show1dialectKWIC.php` |
| `cal_targum_reflex_examples` | `getOMT.php` (Onqelos), `getNMT.php` (Neofiti) |
| `cal_token_analysis` (word analysis) | `getlex.php` |

`showKWIC.php`, the CAL page behind a concordance row's `kwic_url`, is covered too, although no tool requests it. Each of these requests starts strictly more than 10 seconds after the previous one of any of these kinds returned, so after a KWIC search, its full context, a concordance or a word analysis waits until more than 10 seconds have passed since the earlier request returned (15 seconds by default if that request failed). Ordinary pages, including gloss, citation and text searches, are served meanwhile and keep the ordinary policy: one request at a time, three seconds between starts and at most eight starts per 60 seconds. Because requests are sent one at a time, a slow KWIC page also delays the next request until it has returned. At most six of these requests may wait or be in flight together; a seventh fails at once with `local_rate_limit`. The installed-wheel release smoke additionally waits 60 seconds between CAL-backed cases. This rule changes only on CAL's word or evidence: it is relaxed if CAL says these pages need less, tightened if CAL gives a longer figure or returns 403 or 429 for them, and extended if CAL returns 403 or 429 for other pages. The published v0.2.1 release does not apply this spacing to KWIC and concordance pages; with that release, leave at least 10 seconds between the end of one such call and the start of the next yourself.

## CAL API key (optional)

v0.3.0 and later read this setting. `cal_token_analysis_api` needs v0.3.0 or later, and `cal_kwic_api` and `cal_colloc_api` v0.6.0 or later.

CAL issues personal keys for its [JSON API](https://cal.huc.edu/cal-api-guide.html). With a key, [`cal_token_analysis_api`](tools/token-analysis.md#structured-analysis-with-your-own-cal-api-key) returns CAL's structured analysis of a word, [`cal_kwic_api`](tools/concordance.md#cal_kwic_api) (0.6.0 and later) searches a lemma's occurrences and [`cal_colloc_api`](tools/concordance.md#cal_colloc_api) (0.6.0 and later) finds lemmas near one another. The unreleased [`cal_greek_text_api`](tools/syriac.md#cal_greek_text_api) reads the Greek Bible beside the Peshitta, and the unreleased [`cal_line_analysis_api`](tools/token-analysis.md#whole-lines-development) analyses a whole line. Every other tool works without one, and CAL-MCP never needs a key to start.

**Getting a key.** Ask the CAL project, as the [API guide](https://cal.huc.edu/cal-api-guide.html) says. When any of these tools is called without a key, its `api_key_required` error carries a `key_request` field with CAL's contact address, a subject and a request email to fill in with your name, affiliation and intended use. CAL-MCP never sends it for you.

**Access to each endpoint.** CAL opens each API endpoint for a key separately. Word analysis needs `getlex`; `cal_kwic_api` needs `kwic`, which also opens `cal_greek_text_api` (not yet released); `cal_colloc_api` needs `colloc`; `cal_line_analysis_api` (not yet released) needs `getlex_line`. If your key was issued before one of these existed, ask the CAL project to add it. Until then CAL answers 403, which also pauses all CAL requests for at least 60 seconds.

**Setting the key.** CAL-MCP reads the key once, when the server starts, from the `CAL_API_KEY` environment variable of the `cal-mcp` process. Set it in your MCP client's server settings, then restart the client or the server. For a client configured with JSON, such as Claude Desktop or Cursor:

```json
{
  "mcpServers": {
    "cal-mcp": {
      "command": "cal-mcp",
      "env": { "CAL_API_KEY": "<your CAL API key>" }
    }
  }
}
```

**Claude Code.** Add the server again with the key (use the scope you added it with):

```bash
claude mcp remove --scope user cal-mcp
claude mcp add --scope user -e CAL_API_KEY=<your CAL API key> cal-mcp -- cal-mcp
```

The key is then stored in Claude Code's settings and also stays in your shell history; keep both private.

**Codex.** Add the key to the server's entry in `~/.codex/config.toml`:

```toml
[mcp_servers.cal-mcp]
command = "cal-mcp"
env = { CAL_API_KEY = "<your CAL API key>" }
```

Use exactly the name `CAL_API_KEY`. On macOS and Linux environment names are case-sensitive, so a lowercase `cal_api_key` is not read (Windows ignores the case). CAL-MCP does not read `.env` files. Surrounding spaces and line breaks are removed; an empty value counts as no key.

**Keeping it private.** CAL's keys are personal. CAL-MCP sends yours only in the `X-API-Key` header of requests to CAL's API endpoint, over HTTPS to `cal.huc.edu`, and never to other CAL pages. It never puts the key in a URL, tool result, error, log message or cache key, and the key object prints as `CalApiKey(<redacted>)`. A client configuration file holds the key in plain text, so keep that file out of shared folders and repositories. Never paste the key into a chat with an assistant, an issue or a public repository.

**Pacing and errors.** Starting with 0.5.2, JSON requests have a separate rolling limit of 30 starts in 60 seconds per client, spaced about two seconds apart. A request waits for the next slot instead of failing; only when 30 are already waiting or in flight does another fail locally. Retries count and cache hits do not. CAL enforces its own limit per key across clients. HTTP 403 and 429 still stop both HTML and JSON traffic. CAL reports the remaining daily allowance in each response, and both keyed tools pass it on as `quota`. An HTTP 401 means CAL rejected the key; a 403 or 429 also starts the [60-second pause](#stop-on-http-403-or-429). None of them is retried, and an API 429 is reported as not retryable because it may be the daily quota, which lasts until 00:00 UTC. See [Token analysis](tools/token-analysis.md#requests-quota-and-errors).

## CAL's Automated Access Policy

CAL's [Automated Access Policy](https://cal.huc.edu/automated-access.html), read on 2026-12-04 (R-103), welcomes interactive, low-volume use through software and AI assistants acting on a person's behalf. It prohibits bulk retrieval, crawling, prefetching or cache warming, mirroring, building derived datasets, republishing, model training and circumventing access controls without written permission. CAL's robots.txt lists `User-agent: CAL-MCP` with `Allow: /`. How CAL-MCP meets the policy's technical and attribution requirements:

| CAL policy requirement | CAL-MCP behavior |
| --- | --- |
| Honest, stable User-Agent naming the tool with a contact URL | `CAL-MCP/<version> (+https://github.com/alexsosn/CAL-MCP)` |
| Honor robots.txt | the `CAL-MCP` group allows `/`; CAL-MCP fetches pages only for explicit tool calls |
| Requests one at a time, not faster than one every few seconds | one request at a time; for HTML pages, at least 3 s between starts and at most 8 starts per 60 s; for the JSON API, about 2 s between starts and at most 30 per 60 s |
| More spacing for heavy pages such as KWIC concordances | KWIC and concordance pages share the 10 s word-analysis queue until CAL says otherwise; see [Heavy pages](#heavy-pages-such-as-kwic-concordances) |
| Parsing-tag pages no closer than 10 s apart | see [Word-analysis spacing](#word-analysis-spacing-fixed) |
| Stop on 403 or 429 | never retried; at least 60 s pause; see [Stop on HTTP 403 or 429](#stop-on-http-403-or-429) |
| Cache only briefly and only for the current session | in-memory only, 15-minute TTL, discarded on restart; can be disabled |
| Cite CAL with the retrieval date and page URL; tools show source URLs and dates | every result carries `source_url` and `retrieved_at`; the server instructions ask AI clients to credit CAL |

These limits are per client process. They do not coordinate across separately running CAL-MCP instances or IP addresses, and they cannot guarantee that CAL accepts every permitted request.

The installed-wheel smoke runner now spaces completed CAL-backed tool cases by a full 60 seconds (issue #299), so its fixed matrix no longer blindly emits a cross-case burst against the rolling limit. A single tool can still exhaust either local window or receive an upstream 429. The separate 37-token acceptance passed under the documented caller waits; the fixed 12-case release smoke remains a separate publication gate and must pass on the selected installed artifact.

### Line analysis in development builds

`cal_line_analysis_api` reads the same server-side `CAL_API_KEY` and requires CAL's separate `getlex_line` permission. One line costs one unit per word. Never include a key in a prompt, URL or checked-in file.
