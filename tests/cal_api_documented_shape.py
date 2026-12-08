"""The shape of cal_token_analysis_api's analysis as CAL's guide documents it (R-105, R-106).

The tool passes CAL's JSON on as CAL sends it (D-031), so a change to CAL's API never breaks a
user's call. This check is how the project notices such a change: the opt-in keyed live test
runs it on a real answer, and a difference means the docs (docs/tools/token-analysis.md) and
this shape should be updated to what CAL now sends. Offline tests run it on the fixtures.

It checks field names, value types, the guide's rules between fields, and that CAL-MCP could
turn every gloss_html and dialect_html into text (a null text means CAL uses new markup).
"""

from __future__ import annotations

from typing import Any, TypeGuard

# Value kinds: "str", "int" (not bool), "bool", "list", "object"; a trailing "?" allows null.
_Spec = dict[str, str]

# CAL's fields, without the echoed coord and word_num (the result's coordinate and word_index).
_PARSE: _Spec = {
    "type": "str",
    "has_variant_note": "bool",
    "speculative_reading": "bool",
    "variants": "list",
}
_PROSE_COMMENT: _Spec = {"type": "str", "form": "str?", "comment": "str?"}
_VARIANT: _Spec = {
    "variant_number": "int",
    "variant_count": "int",
    "omitted": "bool",
    "morphemes": "list",
}
_LEMMA: _Spec = {
    "type": "str",
    "lemma": "str",
    "pos_code": "str",
    "binyan_label": "str?",
    "lookup_key": "str",
    "no_match": "bool",
    "entries": "list",
}
_MORPHEMES: dict[str, tuple[_Spec, _Spec]] = {
    # morpheme type -> (required fields, optional fields)
    # pos_description: documented on 2026-12-07 (R-106); not yet sent by CAL on 2026-12-08.
    "lemma": (_LEMMA, {"pos_description": "str?"}),
    "proper_noun": (
        {
            "type": "str",
            "lemma": "str",
            "code": "str",
            "category": "str",
            "lookup_key": "str",
            "description": "str?",
            "xref": "str?",
            "xref_description": "str?",
        },
        {},
    ),
    "non_aramaic": ({"type": "str"}, {}),
    "part_of_previous_word": ({"type": "str"}, {}),
    "incomplete": ({"type": "str", "raw": "str"}, {}),
}
_ENTRY: _Spec = {
    "redirect_from": "str?",
    "redirect_to": "str?",
    "meanings_found": "bool",
    "header": "object?",
    "senses_status": "str",
    "senses_excluded_reason": "str?",
    "senses": "list",
}
_SENSES_STATUSES = frozenset({"available", "excluded", "none_on_file", "no_lexicon_entry"})
_HEADER: _Spec = {
    "cal_lemma": "str",
    "formal_shape": "str",
    "pos": "str",
    "vocalized_shape": "str",
    "primary_gloss": "str",
    "is_verb": "bool",
    "homonym_number": "str?",
}
_SENSE: _Spec = {"binyan_label": "str?", "top": "object", "subs": "list"}
# gloss_text and dialect_text are CAL-MCP's plain-text additions; null means unknown markup.
_LINE: _Spec = {
    "hier": "str",
    "hlevel": "int",
    "gloss_html": "str",
    "gloss_text": "str",
    "dialect_html": "str",
    "dialect_text": "str",
}
_KINDS = {"object": "object", "list": "list", "str": "str", "int": "int", "bool": "bool"}


def documented_shape_differences(analysis: object) -> list[str]:
    """Where a tool result's analysis differs from the documented shape; empty if it matches."""

    differences: list[str] = []
    if not isinstance(analysis, dict):
        return ["analysis: not an object"]
    kind = analysis.get("type")
    if kind == "prose_comment":
        _fields(analysis, _PROSE_COMMENT, {}, "analysis", differences)
        return differences
    if kind != "parse":
        return [f"analysis: undocumented type {kind!r}"]
    _fields(analysis, _PARSE, {}, "analysis", differences)
    variants = _objects(analysis.get("variants"), "variants", differences)
    if isinstance(analysis.get("variants"), list) and not analysis["variants"]:
        differences.append("variants: empty")
    for v, variant in enumerate(variants):
        where = f"variants[{v}]"
        _fields(variant, _VARIANT, {}, where, differences)
        number, count = variant.get("variant_number"), variant.get("variant_count")
        if _is_int(number) and _is_int(count) and not 1 <= number <= count:
            differences.append(f"{where}: variant_number outside 1..variant_count")
        morphemes = _objects(variant.get("morphemes"), f"{where}.morphemes", differences)
        if variant.get("omitted") is True and morphemes:
            differences.append(f"{where}: morphemes although omitted")
        for m, morpheme in enumerate(morphemes):
            _morpheme(morpheme, f"{where}.morphemes[{m}]", differences)
    return differences


def _morpheme(morpheme: dict[str, Any], where: str, differences: list[str]) -> None:
    kind = morpheme.get("type")
    if not isinstance(kind, str) or kind not in _MORPHEMES:
        differences.append(f"{where}: undocumented morpheme type {kind!r}")
        return
    required, optional = _MORPHEMES[kind]
    _fields(morpheme, required, optional, where, differences)
    if kind != "lemma":
        return
    entries = _objects(morpheme.get("entries"), f"{where}.entries", differences)
    if isinstance(morpheme.get("no_match"), bool) and morpheme["no_match"] != (not entries):
        differences.append(f"{where}: no_match disagrees with entries")
    for e, entry in enumerate(entries):
        _entry(entry, f"{where}.entries[{e}]", differences)


def _entry(entry: dict[str, Any], where: str, differences: list[str]) -> None:
    _fields(entry, _ENTRY, {}, where, differences)
    status = entry.get("senses_status")
    if isinstance(status, str) and status not in _SENSES_STATUSES:
        differences.append(f"{where}: undocumented senses_status {status!r}")
    if (entry.get("redirect_from") is None) != (entry.get("redirect_to") is None):
        differences.append(f"{where}: redirect_from and redirect_to disagree")
    header = entry.get("header")
    if "header" in entry and (header is None) != (status == "no_lexicon_entry"):
        differences.append(f"{where}: header is null only for no_lexicon_entry")
    if status == "excluded" and not entry.get("senses_excluded_reason"):
        differences.append(f"{where}: excluded senses without a reason")
    if isinstance(header, dict):
        _fields(header, _HEADER, {}, f"{where}.header", differences)
    senses = _objects(entry.get("senses"), f"{where}.senses", differences)
    if senses and isinstance(status, str) and status in _SENSES_STATUSES and status != "available":
        differences.append(f"{where}: senses although senses_status is {status}")
    for s, sense in enumerate(senses):
        at = f"{where}.senses[{s}]"
        _fields(sense, _SENSE, {}, at, differences)
        if isinstance(sense.get("top"), dict):
            _line(sense["top"], f"{at}.top", 1, differences)
        for n, sub in enumerate(_objects(sense.get("subs"), f"{at}.subs", differences)):
            _line(sub, f"{at}.subs[{n}]", 2, differences)


def _line(line: dict[str, Any], where: str, depth: int, differences: list[str]) -> None:
    _fields(line, _LINE, {"subs": "list"}, where, differences)
    if _is_int(line.get("hlevel")) and line["hlevel"] < 1:
        differences.append(f"{where}.hlevel: below 1")
    if depth >= 8:
        differences.append(f"{where}: senses nest more than 8 levels")
        return
    for n, sub in enumerate(_objects(line.get("subs", []), f"{where}.subs", differences)):
        _line(sub, f"{where}.subs[{n}]", depth + 1, differences)


def _objects(value: object, where: str, differences: list[str]) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []  # its type is reported with its object's fields
    objects = [item for item in value if isinstance(item, dict)]
    if len(objects) != len(value):
        differences.append(f"{where}: holds something other than objects")
    return objects


def _fields(
    value: dict[str, Any], required: _Spec, optional: _Spec, where: str, differences: list[str]
) -> None:
    for name in sorted(set(required) - set(value)):
        differences.append(f"{where}: missing field {name}")
    for name in sorted(set(value) - set(required) - set(optional)):
        differences.append(f"{where}: undocumented field {name}")
    for name, spec in {**required, **optional}.items():
        if name in value and not _matches(value[name], spec):
            if name in ("gloss_text", "dialect_text") and value[name] is None:
                differences.append(f"{where}.{name}: null, so CAL's markup has a new tag")
            else:
                found = "null" if value[name] is None else repr(type(value[name]).__name__)
                documented = _KINDS[spec.rstrip("?")] + (" or null" if spec.endswith("?") else "")
                differences.append(f"{where}.{name}: {found}, documented as {documented}")


def _matches(value: object, spec: str) -> bool:
    if value is None:
        return spec.endswith("?")
    kind = spec.rstrip("?")
    if kind == "int":
        return _is_int(value)
    expected = {"str": str, "bool": bool, "list": list, "object": dict}[kind]
    return isinstance(value, expected)


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)
