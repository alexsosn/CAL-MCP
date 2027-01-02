# Errors and upstream drift

CAL-MCP is a thin adapter over live, undocumented CAL web interfaces. Public tool failures distinguish invalid caller input, transport failures, upstream HTTP failures, bounded-response/content failures, and parser drift without exposing tracebacks or CAL response bodies.

## Public MCP error contract

Anticipated CAL-MCP failures return an MCP tool result with `isError=true`, one concise text block, and matching structured content:

```json
{
  "error": {
    "kind": "invalid_input",
    "operation": "cal_text_page",
    "upstream_reached": false,
    "retryable": false,
    "message": "file_id must be a CAL decimal identifier",
    "source_url": null,
    "status_code": null
  }
}
```

`kind` is one of `invalid_input`, `network`, `upstream_http`, `local_rate_limit`, `response_too_large`, `content`, or `parser_drift`, and for `cal_token_analysis_api` (v0.3.0 and later), `cal_kwic_api` and `cal_colloc_api` (both v0.6.0 and later), `cal_greek_text_api` and `cal_line_analysis_api` (both v0.9.0 and later), and `cal_compare_api` (v0.10.0 and later) also `api_key_required` or `api_key_invalid`; see [CAL API key errors](#cal-api-key-errors).

`upstream_reached` is deliberately three-valued:

- `false` only when CAL-MCP knows the request was rejected locally before transport;
- `true` when a CAL HTTP response was received and the failure is response/content/parser based, or is caller input that only CAL's answer shows to be out of range;
- `null` for network or timeout failures where CAL receipt cannot be known.

`retryable` is caller-level advice after CAL-MCP's own bounded retry policy. Upstream HTTP errors are marked retryable only for the currently allowed transient statuses `500`, `502`, `503`, and `504`; for `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api` and `cal_compare_api`, only `503`. Invalid input, parser drift, content-policy failures, oversized responses, and ordinary non-transient HTTP failures are not marked retryable. For transport failures, exhausted retryable exception categories remain retryable; terminal transport categories that the adapter intentionally does not retry are marked non-retryable.

`source_url` and `status_code` are populated only from typed failure metadata already carried by the adapter. A source URL is exposed only after it validates as an HTTPS URL on the exact `cal.huc.edu` origin with printable characters and no fragment, credentials or explicit port; otherwise `source_url` is `null` and the untrusted URL is omitted from the public diagnostic message. CAL-MCP does not scrape URLs or status values from exception messages.

Public diagnostic messages are adapter-authored or derived from explicitly allowlisted CAL-MCP exception classes, normalized to one line, and capped at 500 characters. Unknown HTTP `Content-Type` values and their parameters are never copied into the public diagnostic. CAL's own `error` text for a rejected `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api` or `cal_compare_api` request is the one part of a JSON answer that a message quotes. Python class names, tracebacks, other response bodies, HTML fragments, and arbitrary unexpected exception text are not part of the structured contract.

A tool also refuses an argument it does not have, such as a misspelled option, before any CAL request (since 0.7.0). The `invalid_input` message names the unknown argument and lists the accepted ones, and every published input schema has `additionalProperties: false`. Request metadata outside `arguments`, such as `_meta`, is not affected.

Unexpected programming failures remain on the MCP SDK's generic sanitized error path and do not receive a CAL-MCP structured error payload.

## Caller validation

Invalid public arguments are rejected before a CAL request where the adapter can decide locally. Public caller-validation failures use the shared `CalInputError` family; request-boundary validation uses `CalRequestValidationError`. Both serialize as `invalid_input` with `upstream_reached=false` and `retryable=false`. Some cases are only detectable after CAL answers. They raise `CalRejectedInputError` (a `CalInputError`), serialized as `invalid_input` with `upstream_reached=true`:

- An incompatible lexicon key after a complete browse search, including one with no matches. If all pages came from cache, `upstream_reached` is false.
- A requested text page beyond the last page, which CAL silently clamps to its last page (the final `Page N of N`, or the only page of an unpaginated text). This raises `CalOutOfRangeError`, a `CalRejectedInputError` whose message names the last page.
- A citation-text search that CAL explicitly rejects with `"<query>" is not a valid search string` (for example `god` or `the`). The message quotes CAL's rejection. CAL-MCP keeps no local stop-word list, and a rejection quoting any other string is `parser_drift`.

Examples include malformed page references, unsupported public source selectors, invalid token indexes, unsafe/control-containing identifiers, and CAL request paths that would leave the allowed origin boundary.

A caller-validation failure should not consume a CAL request.

## Network and timeout failures

`CalNetworkError` represents a CAL transport operation that could not complete safely. Public results use `kind=network` and `upstream_reached=null`. Timeouts and network exceptions that exhaust CAL-MCP's bounded retries retain `retryable=true`; other HTTP transport exceptions and `OSError` instances that CAL-MCP does not retry return `retryable=false`. The original exception cause is inspected only for its type, never exposed as diagnostic text. A `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api` or `cal_compare_api` request that timed out or lost its connection after it was sent is `retryable=false`, because CAL may still run it and count units. A network error without a recorded cause retains the retryable default.

CAL-MCP retries only explicitly classified transient conditions and never creates an unbounded retry loop.

## Upstream HTTP failures

`CalUpstreamError` represents a non-successful CAL HTTP response after the bounded retry policy. The typed object records the status code and URL. The status is public; the URL is included only when it passes the exact CAL-origin validation described above.

Redirect responses are not followed automatically. A 3xx therefore remains an upstream error rather than silently moving a request outside the already validated CAL boundary.

## CAL API key errors

`cal_token_analysis_api` (v0.3.0 and later), `cal_kwic_api` and `cal_colloc_api` (both v0.6.0 and later), `cal_greek_text_api` and `cal_line_analysis_api` (both v0.9.0 and later), and `cal_compare_api` (v0.10.0 and later) use CAL's JSON API with the user's own key; see [Configuration](../configuration.md#cal-api-key-optional). Two kinds report a key problem found before any request, both with `upstream_reached: false` and `retryable: false`:

- `api_key_required`: no `CAL_API_KEY` is set. Only this error has a `key_request` object, with CAL's API guide URL, a contact address, a subject and a request email to fill in, and where to put the key once it arrives. The user decides whether to send the email; CAL-MCP never does.
- `api_key_invalid`: `CAL_API_KEY` is set to something that cannot be sent as a key, such as a value with spaces.

CAL's answers from the API are `upstream_http` errors with the status code, none retried:

| Status | Meaning | Pause |
| --- | --- | --- |
| 400 | CAL rejected the coordinate or word as bad input. For `cal_kwic_api`, `cal_colloc_api`, `cal_line_analysis_api` and `cal_compare_api` this is `invalid_input` instead, with CAL's reason | none |
| 401 | CAL rejected the key: missing, malformed or unknown | none |
| 403 | CAL refused the key: revoked, expired or not authorised for the endpoint. For `cal_compare_api` also: one of the texts is not public | at least 60 s for all CAL requests |
| 429 | the daily quota is used up (it resets at 00:00 UTC) or a rate limit was hit | at least 60 s for all CAL requests |

The 401, 403 and 429 messages say that CAL-MCP did not switch to the public HTML page. Those of `cal_greek_text_api` do not, because CAL has no public page of the Greek text, and neither do those of `cal_compare_api`, because no public page aligns texts. Only the 401 message names what works without a key: `cal_token_analysis`, or `cal_kwic_texts` and `cal_kwic_dialect` for a `cal_kwic_api` or `cal_colloc_api` call, or `cal_text_page` for a `cal_greek_text_api` call, or `cal_targum_parallel` for a `cal_compare_api` call. After a 403 or 429 CAL asks clients to stop, so those messages say not to retry or work around the refusal and to ask the user, and an API 429 is `retryable: false` because it may be a daily quota that lasts until 00:00 UTC. No error message, `source_url` or result contains the key. CAL's 404 "no data for this word" answer is not an error: it is a `not_found` result.

## Content and size failures

A successful HTTP status is not enough to trust a response.

`CalContentError` covers responses that are unsafe to interpret as the expected CAL content, for example an unexpected media type or recognized maintenance page. These return `kind=content` unless a more specific typed subclass applies. A content failure detected on a received page carries that page's CAL URL as `source_url`, subject to the same origin validation as HTTP errors.

`CalResponseTooLargeError` is raised while streaming when decoded response bytes exceed the configured bound. Oversized content is not truncated and passed to a parser; it returns `kind=response_too_large` and is not marked retryable.

See [Configuration](../configuration.md) for the shared HTTP policy.

## Parser drift

Each CAL research surface has a small parser with a surface-specific parse-error subclass under the shared `CalParseError` base. Parser drift means CAL returned a successful-looking response but the adapter can no longer recognize the required semantics with enough confidence to return a faithful result. Public results use `kind=parser_drift`, `upstream_reached=true`, and `retryable=false`. `source_url` is the CAL page that could not be parsed, so you can open it to see what changed. It is published only after the exact CAL-origin validation above, and the diagnostic message itself never quotes the page.

Examples include:

- missing or contradictory headings/counts;
- unexpected result-container structure;
- malformed or cross-origin navigation links;
- wrong echoed query/source/page identity;
- a returned CAL identifier that does not satisfy the reusable structural contract expected by the next explicit tool;
- a page containing neither recognized data nor CAL's documented explicit empty marker.

The parser fails closed rather than silently dropping material data or reclassifying unknown markup as “no results.”

## Explicit empty and not-found results

Empty and not-found results are successful tool results, not structured errors, when the relevant CAL surface supplies semantics that the adapter has researched and tested as genuine absence.

Examples include:

- a gloss/citation search that CAL explicitly reports has no matches;
- a Targum concordance with a complete zero-count table and total zero;
- a dictionary page with CAL's explicit no-data marker;
- an external-citation dialect/source with CAL's explicit no-sources/no-citations marker;
- supported coordinate/object surfaces with an explicit stable not-found marker.

A contradictory page containing both a not-found marker and valid result blocks fails closed instead of choosing one interpretation. Empty success is not interchangeable with parser drift.

## What to do as a caller

- **`invalid_input`:** correct the input locally; do not retry the same invalid request.
- **`api_key_required` or `api_key_invalid`:** the user has to set or fix `CAL_API_KEY` and restart the server; until then, use `cal_token_analysis`, or `cal_kwic_texts` and `cal_kwic_dialect` for a concordance.
- **retryable `network` or `upstream_http`:** retry only according to the client/application policy; CAL-MCP itself already applies its bounded retry budget.
- **non-retryable `network` or `upstream_http`:** inspect the failure and request semantics before deciding on another action.
- **`response_too_large`, `content`, or `parser_drift`:** do not interpret the failure as empty or partial CAL data. The adapter needs a configuration/research/parser decision rather than blind retry.
- **successful empty/not-found:** treat it as CAL's answer for that request at the recorded retrieval time.
- **generic SDK execution error without structured content:** treat it as an unexpected server/programming failure, not as a classified CAL response.

## Maintainer response to drift

A CAL markup/semantic change should normally be absorbed behind the existing MCP contract:

1. recheck the exact current CAL source;
2. add a reduced failing fixture/regression test;
3. update the parser minimally;
4. keep the public tool schema stable when the scholarly task has not changed;
5. update provenance/docs if the upstream semantics actually changed.

A breaking public schema change requires its own compatibility decision rather than being hidden inside a parser repair.

See [Limitations](../limitations.md) and the tool-specific pages under [User documentation](../index.md).
