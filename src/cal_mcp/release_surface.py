from __future__ import annotations

V01_PUBLIC_TOOLS: frozenset[str] = frozenset(
    {
        "cal_convert_to_code",
        "cal_lexicon_lookup",
        "cal_lexicon_browse",
        "cal_lexicon_citation_context",
        "cal_gloss_search",
        "cal_gloss_field",
        "cal_citation_text_search",
        "cal_text_catalogue",
        "cal_text_search",
        "cal_text_page",
        "cal_text_information",
        "cal_text_line_comments",
        "cal_token_analysis",
        "cal_text_concordance",
        "cal_kwic_texts",
        "cal_kwic_dialects",
        "cal_kwic_dialect",
        "cal_kwic_full_context",
        "cal_bibliography_authors",
        "cal_bibliography_author",
        "cal_bibliography_keyword",
        "cal_bibliography_lemma",
        "cal_dictionary_collation",
        "cal_targum_parallel",
        "cal_targum_concordance",
        "cal_targum_concordance_examples",
        "cal_targum_hebrew_lemmas",
        "cal_targum_hebrew_reflexes",
        "cal_targum_reflex_examples",
        "cal_external_citation_dialects",
        "cal_external_citation_sources",
        "cal_external_citations",
        "cal_syriac_texts",
        "cal_syriac_group",
        "cal_syriac_missing_words",
        "cal_syriac_peshitta_parallel",
    }
)

# Additive development surface after the immutable v0.1.0 release.
# The tagged v0.1.0 manifest above must never be expanded in place.
# The published v0.2.0, v0.2.1 and v0.2.2 surface; never expand it in place either.
V02_PUBLIC_TOOLS: frozenset[str] = V01_PUBLIC_TOOLS | {"cal_bibliography_recent"}

# The v0.3.0 surface adds the CAL JSON API word analysis, which needs the user's own key.
V03_PUBLIC_TOOLS: frozenset[str] = V02_PUBLIC_TOOLS | {"cal_token_analysis_api"}

# The v0.4.0 surface adds local conversion between scripts and transliterations.
V04_PUBLIC_TOOLS: frozenset[str] = V03_PUBLIC_TOOLS | {"cal_convert_script"}

# The v0.6.0 surface adds the CAL JSON API concordance search, which needs the user's own key.
V06_PUBLIC_TOOLS: frozenset[str] = V04_PUBLIC_TOOLS | {
    "cal_kwic_api",
    "cal_colloc_api",
}

# Tools on main that no release has published yet. The tagged release gate pins the current
# tool count and requires every tool to be covered by an installed-wheel smoke case, so a tag
# fails until a release preparation covers new tools there (wiki/release-checklist.md).
UNRELEASED_PUBLIC_TOOLS: frozenset[str] = frozenset(
    {"cal_greek_text_api", "cal_line_analysis_api", "cal_bibliography_tags", "cal_jla"}
)

CURRENT_PUBLIC_TOOLS: frozenset[str] = V06_PUBLIC_TOOLS | UNRELEASED_PUBLIC_TOOLS
