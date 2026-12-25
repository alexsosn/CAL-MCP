"""Reading the answers of CAL's authenticated JSON API (D-031, D-043)."""

from __future__ import annotations

import json
import math
from typing import Any

from cal_mcp.errors import CalParseError

# CAL sent this line, then blank lines, before every JSON body in the morning of 2026-12-07
# and had stopped by 19:07 UTC (R-105). Exactly this prefix is still tolerated; any other
# content before the JSON fails closed.
_RESPONSE_PREFIX = '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">'
# Far deeper than CAL's analysis (about 12 levels); only a bound against pathological input.
MAX_DEPTH = 64


class CalApiParseError(CalParseError):
    """Raised when CAL's API answer is not a JSON object about what was asked."""


def json_object(body: bytes) -> dict[str, Any]:
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CalApiParseError("CAL API response is not UTF-8") from exc
    text = text.removeprefix(_RESPONSE_PREFIX)
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_unique_keys,
            parse_constant=_not_json,
            parse_float=_finite_float,
        )
    except (ValueError, RecursionError) as exc:
        raise CalApiParseError("CAL API response is not the expected JSON") from exc
    if type(payload) is not dict:
        raise CalApiParseError("CAL API response is not a JSON object")
    return payload


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        # json.loads would otherwise keep the last value and hide the first.
        raise CalApiParseError("CAL API response repeats a JSON key")
    return result


def _not_json(name: str) -> Any:
    # json.loads accepts NaN, Infinity and -Infinity, which JSON does not allow.
    raise CalApiParseError("CAL API response is not the expected JSON")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise CalApiParseError("CAL API response has a number out of range")
    return value


def mentions(value: Any, needle: str, *, depth: int = 1) -> bool:
    """Whether a JSON value has ``needle`` in any string or object key."""

    if depth > MAX_DEPTH:
        raise CalApiParseError("CAL API response nests too deeply")
    if isinstance(value, str):
        return needle in value
    if isinstance(value, list):
        return any(mentions(item, needle, depth=depth + 1) for item in value)
    if isinstance(value, dict):
        return any(
            needle in key or mentions(item, needle, depth=depth + 1) for key, item in value.items()
        )
    return False


__all__ = ["MAX_DEPTH", "CalApiParseError", "json_object", "mentions"]
