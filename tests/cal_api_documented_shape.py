"""The shape of cal_token_analysis_api's analysis as CAL's guide documents it (R-105, R-106).

The tool passes CAL's JSON on as CAL sends it (D-031), so a change to CAL's API never breaks a
user's call. This check is how the project notices such a change: the opt-in keyed live test
runs it on a real answer, and a difference means the docs (docs/tools/token-analysis.md) and
this shape should be updated to what CAL now sends. Offline tests run it on the fixtures.
"""

from __future__ import annotations

from typing import Any

# CAL's fields, without the echoed coord and word_num (the result's coordinate and word_index).
_PARSE = frozenset({"type", "has_variant_note", "speculative_reading", "variants"})
_PROSE_COMMENT = frozenset({"type", "form", "comment"})
_VARIANT = frozenset({"variant_number", "variant_count", "omitted", "morphemes"})
_MORPHEMES: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    # type: (required fields, optional fields)
    "lemma": (
        frozenset(
            {"type", "lemma", "pos_code", "binyan_label", "lookup_key", "no_match", "entries"}
        ),
        # Documented on 2026-12-07 (R-106); not yet sent by CAL on 2026-12-08.
        frozenset({"pos_description"}),
    ),
    "proper_noun": (
        frozenset(
            {
                "type",
                "lemma",
                "code",
                "category",
                "lookup_key",
                "description",
                "xref",
                "xref_description",
            }
        ),
        frozenset(),
    ),
    "non_aramaic": (frozenset({"type"}), frozenset()),
    "part_of_previous_word": (frozenset({"type"}), frozenset()),
    "incomplete": (frozenset({"type", "raw"}), frozenset()),
}
_ENTRY = frozenset(
    {
        "redirect_from",
        "redirect_to",
        "meanings_found",
        "header",
        "senses_status",
        "senses_excluded_reason",
        "senses",
    }
)
_SENSES_STATUSES = frozenset({"available", "excluded", "none_on_file", "no_lexicon_entry"})
_HEADER = frozenset(
    {
        "cal_lemma",
        "formal_shape",
        "pos",
        "vocalized_shape",
        "primary_gloss",
        "is_verb",
        "homonym_number",
    }
)
_SENSE = frozenset({"binyan_label", "top", "subs"})
# gloss_text and dialect_text are CAL-MCP's plain-text additions.
_LINE = frozenset({"hier", "hlevel", "gloss_html", "gloss_text", "dialect_html", "dialect_text"})


def documented_shape_differences(analysis: object) -> list[str]:
    """Where a tool result's analysis differs from the documented shape; empty if it matches."""

    differences: list[str] = []
    if not isinstance(analysis, dict):
        return ["analysis: not an object"]
    kind = analysis.get("type")
    if kind == "parse":
        _fields(analysis, _PARSE, frozenset(), "analysis", differences)
        for v, variant in enumerate(_items(analysis.get("variants"), "variants", differences)):
            where = f"variants[{v}]"
            _fields(variant, _VARIANT, frozenset(), where, differences)
            morphemes = _items(variant.get("morphemes"), f"{where}.morphemes", differences)
            for m, morpheme in enumerate(morphemes):
                _morpheme(morpheme, f"{where}.morphemes[{m}]", differences)
    elif kind == "prose_comment":
        _fields(analysis, _PROSE_COMMENT, frozenset(), "analysis", differences)
    else:
        differences.append(f"analysis: undocumented type {kind!r}")
    return differences


def _morpheme(morpheme: dict[str, Any], where: str, differences: list[str]) -> None:
    kind = morpheme.get("type")
    if kind not in _MORPHEMES:
        differences.append(f"{where}: undocumented morpheme type {kind!r}")
        return
    required, optional = _MORPHEMES[kind]
    _fields(morpheme, required, optional, where, differences)
    if kind != "lemma":
        return
    for e, entry in enumerate(_items(morpheme.get("entries"), f"{where}.entries", differences)):
        at = f"{where}.entries[{e}]"
        _fields(entry, _ENTRY, frozenset(), at, differences)
        if "senses_status" in entry and entry["senses_status"] not in _SENSES_STATUSES:
            differences.append(f"{at}: undocumented senses_status {entry['senses_status']!r}")
        if isinstance(entry.get("header"), dict):
            _fields(entry["header"], _HEADER, frozenset(), f"{at}.header", differences)
        for s, sense in enumerate(_items(entry.get("senses"), f"{at}.senses", differences)):
            _fields(sense, _SENSE, frozenset(), f"{at}.senses[{s}]", differences)
            if isinstance(sense.get("top"), dict):
                _line(sense["top"], f"{at}.senses[{s}].top", differences)
            subs = _items(sense.get("subs"), f"{at}.senses[{s}].subs", differences)
            for n, sub in enumerate(subs):
                _line(sub, f"{at}.senses[{s}].subs[{n}]", differences)


def _line(line: dict[str, Any], where: str, differences: list[str]) -> None:
    _fields(line, _LINE, frozenset({"subs"}), where, differences)
    for n, sub in enumerate(_items(line.get("subs", []), f"{where}.subs", differences)):
        _line(sub, f"{where}.subs[{n}]", differences)


def _items(value: object, where: str, differences: list[str]) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        differences.append(f"{where}: not a list")
        return []
    objects = [item for item in value if isinstance(item, dict)]
    if len(objects) != len(value):
        differences.append(f"{where}: holds something other than objects")
    return objects


def _fields(
    value: dict[str, Any],
    required: frozenset[str],
    optional: frozenset[str],
    where: str,
    differences: list[str],
) -> None:
    for name in sorted(required - set(value)):
        differences.append(f"{where}: missing field {name}")
    for name in sorted(set(value) - required - optional):
        differences.append(f"{where}: undocumented field {name}")
