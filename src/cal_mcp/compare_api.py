"""CAL's comparison of the same passages in two to four texts, with the user's own key (D-050).

CAL aligns the texts. Its JSON is passed on as it is; only what ties it to the question is checked.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from cal_mcp.api_json import CalApiParseError, json_object, mentions
from cal_mcp.api_key import (
    ApiKeySetting,
    ApiKeyStatus,
    CalApiKeyInvalidError,
    CalApiKeyRequiredError,
)
from cal_mcp.client import CalHttpClient, CalRequest, CalResponse
from cal_mcp.errors import CalInputError, CalRejectedInputError

API_PATH = "compare_api.php"


def selectors(prefixes: list[str], passages: str) -> list[list[str]]:
    """Expand only for bounds and response checks. Send CAL the original selectors."""
    if not 2 <= len(prefixes) <= 4 or any(
        not isinstance(p, str) or not re.fullmatch(r"[0-9]{5}[a-zA-Z0-9]{0,15}", p)
        for p in prefixes
    ):
        raise CalInputError(
            "Supply two to four CAL witness prefixes, five digits plus up to 15 letters or digits"
        )
    if not isinstance(passages, str) or not 1 <= len(passages) <= 8192:
        raise CalInputError("Supply 1 to 50 passages as a string of at most 8192 characters")
    rows: list[list[str]] = []
    for item in re.split(r" *, *| +", passages.strip(" ")):
        if "-" in item:
            match = re.fullmatch(r"([0-9]{1,32})-([0-9]{1,32})", item)
            if not match or len(match[1]) != len(match[2]) or int(match[2]) < int(match[1]):
                raise CalInputError(
                    "Use an ascending numeric range of equal width, such as 2201-2203"
                )
            first, last = match.groups()
            if len(rows) + int(last) - int(first) + 1 > 50:
                raise CalInputError("At most 50 passages including expanded ranges")
            rows.extend(
                [str(n).zfill(len(first))] * len(prefixes) for n in range(int(first), int(last) + 1)
            )
        else:
            parts = item.split(":")
            if len(parts) not in (1, len(prefixes)) or not all(
                re.fullmatch(r"[a-zA-Z0-9]{1,32}", part) for part in parts
            ):
                raise CalInputError(
                    "Give a passage such as 2201 or one suffix per witness such as 2201:0107"
                )
            rows.append(parts if len(parts) > 1 else parts * len(prefixes))
        if len(rows) > 50:
            raise CalInputError("At most 50 passages including expanded ranges")
    return rows


def _objects(value: Any, count: int, field: str) -> list[dict[str, Any]]:
    if (
        not isinstance(value, list)
        or len(value) != count
        or not all(isinstance(v, dict) for v in value)
    ):
        raise CalApiParseError(f"CAL comparison has unexpected {field}")
    return value


def _validate(payload: dict[str, Any], prefixes: list[str], rows: list[list[str]]) -> None:
    if "error" in payload:
        raise CalApiParseError("CAL returned an error instead of a comparison")
    size = len(prefixes)
    witnesses = _objects(payload.get("witnesses"), size, "witnesses")
    if [w.get("prefix") for w in witnesses] != prefixes:
        raise CalApiParseError("CAL compared different witnesses")
    passages = _objects(payload.get("passages"), len(rows), "passages")
    for passage, row in zip(passages, rows, strict=True):
        lines = _objects(passage.get("lines"), size, "lines")
        for line, prefix, suffix in zip(lines, prefixes, row, strict=True):
            coord = line.get("coord")
            # Some texts end a coordinate with one character that CAL lets a request omit.
            if not isinstance(coord, str) or not re.fullmatch(
                re.escape(prefix + suffix) + r"[A-Za-z0-9]?", coord
            ):
                raise CalApiParseError("CAL compared a different passage")
            if line.get("missing") is True:
                continue
            if not all(isinstance(line.get(k), list) for k in ("words", "morphemes")):
                raise CalApiParseError("Incomplete CAL comparison line")
        comparisons = _objects(passage.get("comparisons"), size - 1, "comparisons")
        for index, c in enumerate(comparisons, 2):
            if type(c.get("witness")) is not int or c["witness"] != index:
                raise CalApiParseError("CAL comparison has a different witness order")
            if c.get("not_comparable") is True:
                continue
            if (
                lines[0].get("missing")
                or lines[index - 1].get("missing")
                or not isinstance(c.get("pairs"), list)
            ):
                raise CalApiParseError("Incomplete CAL comparison")
    totals = payload.get("totals")
    # CAL serializes an empty map as [] when there were no comparisons.
    if not isinstance(totals, dict) and totals != []:
        raise CalApiParseError("Missing or invalid CAL comparison totals")


async def compare(
    client: CalHttpClient,
    setting: ApiKeySetting,
    witness1: str,
    witness2: str,
    passages: str,
    witness3: str | None = None,
    witness4: str | None = None,
) -> dict[str, Any]:
    if witness4 is not None and witness3 is None:
        raise CalInputError("witness4 requires witness3")
    prefixes = [witness1, witness2] + [p for p in (witness3, witness4) if p is not None]
    rows = selectors(prefixes, passages)
    if setting.status is ApiKeyStatus.INVALID:
        raise CalApiKeyInvalidError()
    key = setting.key
    if key is None:
        raise CalApiKeyRequiredError()
    params = [(f"witness{i}", p) for i, p in enumerate(prefixes, 1)]
    params.append(("passages", passages))

    def parse(response: CalResponse) -> dict[str, Any]:
        payload = json_object(response.body)
        if mentions(payload, key.header_value()):
            raise CalApiParseError("CAL comparison contains the API key")
        try:
            json.dumps(payload, ensure_ascii=False).encode()
        except UnicodeEncodeError as exc:
            raise CalApiParseError("Invalid Unicode in CAL comparison") from exc
        reason = payload.get("error")
        if response.status_code == 400 and isinstance(reason, str) and reason.strip():
            raise CalRejectedInputError(f"CAL rejected the comparison: {reason}")
        if response.status_code != 200:
            raise CalApiParseError("Unexpected CAL comparison status")
        _validate(payload, prefixes, rows)
        return payload

    result = await client.fetch(
        CalRequest(method="GET", path=API_PATH, params=tuple(params)),
        parser=parse,
        cache_namespace="compare-api-v1",
    )
    quota = {"units_remaining": result.units_remaining, "units_limit": result.units_limit}
    compared = any(
        item.get("not_comparable") is not True
        for passage in result.value["passages"]
        for item in passage["comparisons"]
    )
    return {
        "status": "compared" if compared else "not_compared",
        "comparison": copy.deepcopy(result.value),
        "quota": None if set(quota.values()) == {None} else quota,
        "provenance": {
            "source": "CAL",
            "source_url": result.source_url,
            "api_url": result.source_url,
            "retrieved_via": "cal_json_api",
            "retrieved_at": result.retrieved_at.isoformat(),
        },
    }
