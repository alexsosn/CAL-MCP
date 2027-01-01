# CAL-MCP

[![Zenodo DOI for CAL-MCP v0.8.0: 10.5281/zenodo.25806119](https://img.shields.io/badge/Zenodo-10.5281%2Fzenodo.25806119-1682D4?logo=zenodo&logoColor=white)](https://zenodo.org/records/25806119)

CAL-MCP lets your AI assistant use the [Comprehensive Aramaic Lexicon (CAL)](https://cal.huc.edu/). Ask in plain language to look up an Aramaic or Syriac word, read a text, see where a word occurs, compare Targum readings or find scholarship. The assistant gets the answer from CAL itself, together with the CAL page it came from and when it was retrieved, so you can check it and cite it.

CAL-MCP is a [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server: a small program that runs on your computer and that AI assistants such as Claude Desktop, Claude Code, Codex or Cursor can use. It is an independent project, not affiliated with or endorsed by the Comprehensive Aramaic Lexicon Project or Hebrew Union College.

## Questions to try

- "Look up the Aramaic word בר ('son') in CAL."
- "Look up the Syriac word ܡܠܟܐ ('king') in CAL."
- "Write ܡܠܟܐ in Hebrew square script and in Paleo-Hebrew."
- "Which Aramaic words does CAL gloss as 'camel'?"
- "Find the Tel Dan inscription in CAL and show me its text."
- "What does CAL say about the first word of that line?"
- "Where does *mlk* occur in Biblical Aramaic? Show me one example in context."
- "How do the Targums render Genesis 1:1?"

## Get started

You need Python 3.11 or newer and an internet connection. The commands below use `python`; on macOS and Linux it may be called `python3`, and on Windows `py`.

**1. Install CAL-MCP** from [PyPI](https://pypi.org/project/cal-mcp/).

```bash
python -m pip install "cal-mcp==0.8.0"
```

If pip refuses with an "externally managed environment" error, install it with [pipx](https://pipx.pypa.io/) instead: `pipx install "cal-mcp==0.8.0"`. Check that it worked with `cal-mcp --version`.

**Keep CAL-MCP up to date.** We release fixes regularly. In the environment where you installed it, periodically run `python -m pip install --upgrade cal-mcp` (or `pipx upgrade cal-mcp` for pipx), then restart your assistant.

**Need help with configuration?** Ask your assistant, “Read https://github.com/alexsosn/CAL-MCP and help me set up CAL-MCP for my app and operating system.” If it cannot open the link, paste the installation instructions. Keep API keys and private settings out of chat. See also [CAL’s guide to using an AI assistant](https://cal.huc.edu/AI_assistant_help.html).

**2. Add it to your AI assistant.** Your assistant starts CAL-MCP itself, with the command `cal-mcp` and no arguments. Client settings that ask for a server type call this `stdio`.

- Claude Code: `claude mcp add --scope user cal-mcp -- cal-mcp`
- Codex: `codex mcp add cal-mcp -- cal-mcp`
- Claude Desktop, Cursor and other clients configured with JSON: add this to the client's MCP settings file.

  ```json
  {
    "mcpServers": {
      "cal-mcp": { "command": "cal-mcp" }
    }
  }
  ```

  Desktop apps often cannot find commands installed by pip. If the client reports that `cal-mcp` was not found, use its full path, which `which cal-mcp` (macOS, Linux) or `where.exe cal-mcp` (Windows) prints.

**3. Ask a question.** Restart the client if needed, then try one of the questions above. The client starts CAL-MCP when it needs it.

Behind a proxy or a custom certificate authority? See [Installation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/installation.md#proxy-and-ca-troubleshooting-for-mcp-clients).

## What you can do

You don't need to know the tool names: your assistant picks the right ones. They are listed so that you recognise them when your assistant asks permission to use one. Version 0.8.0 has 41 tools.

| Area | What you can do | Tools |
| --- | --- | --- |
| Scripts | Turn Aramaic typed in Hebrew, Syriac or another script, or in transliteration (`š`), into CAL code, the Roman letters CAL uses for its texts (`$` for shin). Rewrite a word or a passage from one script or transliteration into another, such as Syriac into Hebrew, Mandaic or Paleo-Hebrew. Runs on your computer, without contacting CAL. | `cal_convert_to_code`, `cal_convert_script` |
| Development (not yet released) | Read one line with a CAL API key, browse Jewish Literary Aramaic or find bibliography tags. | `cal_line_analysis_api`, `cal_jla`, `cal_bibliography_tags` |
| Lexicon | Open a CAL lemma key or look up a word, root or headword and read its CAL entry; browse entries alphabetically; open the full passage behind a citation. | `cal_lexicon_lookup`, `cal_lexicon_browse`, `cal_lexicon_citation_context` |
| English search | Find Aramaic words by their English meaning, search specialised gloss fields, or search the English text of CAL's citations. | `cal_gloss_search`, `cal_gloss_field`, `cal_citation_text_search` |
| Texts | Find texts by catalogue or by name and description, read a page (in CAL code, transliteration, or Hebrew, Syriac or Mandaic script, where CAL offers it), see a text's edition and source details, and read line comments and translations. | `cal_text_catalogue`, `cal_text_search`, `cal_text_page`, `cal_text_information`, `cal_text_line_comments` |
| Word analysis | See CAL's analysis of one word in a text. With your own CAL API key (see below), get CAL's full structured analysis of the word, with every sense and dialect. | `cal_token_analysis`, `cal_token_analysis_api` |
| Concordance | List a text's words by frequency, or see where a word occurs in chosen texts or dialects, in context. With your own CAL API key, count or list a word together with its variant entries, also across all of Syriac, or find the places where two or three words stand near one another (both 0.6.0 and later). | `cal_text_concordance`, `cal_kwic_texts`, `cal_kwic_dialects`, `cal_kwic_dialect`, `cal_kwic_full_context`, `cal_kwic_api`, `cal_colloc_api` |
| Bibliography | Find scholarship by author, text or subject, or word; see CAL's list of recent publications. | `cal_bibliography_authors`, `cal_bibliography_author`, `cal_bibliography_keyword`, `cal_bibliography_lemma`, `cal_bibliography_recent` |
| Dictionaries | See which CAL entries match a page of a printed dictionary. | `cal_dictionary_collation` |
| Citations from other sources | Find CAL citations from texts that are not in CAL's online corpus. | `cal_external_citation_dialects`, `cal_external_citation_sources`, `cal_external_citations` |
| Targum | Compare a biblical verse across the Targums, count a word in the Targums and see examples, and trace a Hebrew word to its Targum equivalents. | `cal_targum_parallel`, `cal_targum_concordance`, `cal_targum_concordance_examples`, `cal_targum_hebrew_lemmas`, `cal_targum_hebrew_reflexes`, `cal_targum_reflex_examples` |
| Syriac | Browse Syriac texts by category and group, see CAL's lists of words missing from *A Syriac Lexicon*, and compare a verse in the Hebrew Bible and the Peshitta. | `cal_syriac_texts`, `cal_syriac_group`, `cal_syriac_missing_words`, `cal_syriac_peshitta_parallel` |
| Greek Bible (not yet released) | With your own CAL API key, read a verse or chapter of the Greek Bible beside the Peshitta. | `cal_greek_text_api` |

## Optional: your own CAL API key

In 0.8.0, three tools need a key: `cal_token_analysis_api`, `cal_kwic_api` and `cal_colloc_api` (the last two in 0.6.0 and later). Every other tool works without one. All three use CAL's JSON API, which needs a personal key from the CAL project. Without a key, they answer with a ready-made email you can send to the CAL project to request one, as CAL's [API guide](https://cal.huc.edu/cal-api-guide.html) describes. Once you have a key, add it to CAL-MCP's settings in your assistant as `CAL_API_KEY`, then restart the assistant. For clients configured with JSON:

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

For Claude Code and Codex, [Configuration](https://github.com/alexsosn/CAL-MCP/blob/main/docs/configuration.md#cal-api-key-optional) shows where the key goes. Keep the key private: never paste it into a chat or share the settings file.

## Good to know

- **Live, and only on request.** CAL-MCP contacts CAL only when your assistant calls a tool. It does not download, copy or store the CAL database, so it is not an offline lexicon.
- **Some answers take ten seconds or more.** CAL asks automated tools to go slowly, and CAL-MCP follows CAL's [Automated Access Policy](https://cal.huc.edu/automated-access.html): one request at a time, with HTML word analyses and concordance searches more than ten seconds apart. The optional JSON API has a separate limit of 30 requests per minute.
- **Every answer shows its source.** Results include the CAL page they came from and when they were retrieved. CAL is a work in progress and asks scholars to cite the date they consulted it; see [Provenance and citation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/concepts/provenance-and-citation.md).
- **CAL is the authority.** Results are passed on as CAL gives them. CAL-MCP does not correct them or add its own linguistic analysis, and when CAL offers several possible readings you get all of them.
- **Clear failures.** If CAL is unreachable or its pages change in a way CAL-MCP does not recognise, the tool reports an error rather than guessing. See [Limitations](https://github.com/alexsosn/CAL-MCP/blob/main/docs/limitations.md).

## Versions

The current version is [0.8.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.8.0). Texts with letters in their numbers now open, among them the marginalia of Targum Neofiti, the Aramaic documents from ancient Bactria and the Samaria papyri, and a search by name finds collections such as the Qumran Book of the Giants. A search with your own CAL API key now says when CAL could not search a text you named, instead of reporting that the word is not there. When an English search finds little, your assistant is advised to try other words, since CAL may use an older one: "octopus" finds nothing, "polyp" does. Text pages take much less room in a conversation, and a misspelled option is refused instead of ignored. You can open the lists of Qumran texts and read Old Aramaic inscriptions such as Zakkur and Sefire with CAL's comments on their lines. With your own CAL API key you can now count or list a word together with its variant entries, also across all of Syriac, and find the places where two or three words stand near one another. You can use pronoun keys from the lexicon in KWIC searches and inspect the Targum Neofiti concordance. You can open a known CAL entry directly, even beyond the first page, and convert pointed West Syriac words to and from CAL code. Already using CAL-MCP? Upgrade with `python -m pip install --upgrade "cal-mcp==0.8.0"`, or `pipx install --force "cal-mcp==0.8.0"` if you installed it with pipx, then restart your assistant. This matters most for older versions: releases before 0.2.2 do not fully follow CAL's Automated Access Policy. The [changelog](https://github.com/alexsosn/CAL-MCP/blob/main/CHANGELOG.md) lists every version.

## Documentation

- [User documentation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/index.md): everything CAL-MCP can do.
- [Getting started](https://github.com/alexsosn/CAL-MCP/blob/main/docs/getting-started.md): first research workflows.
- [Tool reference](https://github.com/alexsosn/CAL-MCP/blob/main/docs/index.md#tool-reference): each tool in detail.
- [Configuration](https://github.com/alexsosn/CAL-MCP/blob/main/docs/configuration.md): your CAL API key, request limits and other settings.
- [Limitations](https://github.com/alexsosn/CAL-MCP/blob/main/docs/limitations.md): what CAL-MCP does not do.

## Contributing

Development is issue-driven and test-first, and the normal test suite runs offline. Start with [AGENTS.md](https://github.com/alexsosn/CAL-MCP/blob/main/AGENTS.md) and [PRODUCT_GOALS.md](https://github.com/alexsosn/CAL-MCP/blob/main/PRODUCT_GOALS.md). The [maintainer wiki](https://github.com/alexsosn/CAL-MCP/blob/main/wiki/README.md) covers architecture, testing and releases, and [Installation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/installation.md#install-from-a-repository-checkout) shows how to set up a development checkout.

## License

CAL-MCP's code and documentation are licensed under the MIT License. That license does not cover CAL's data, website content, the text editions behind it, or third-party dictionaries; they belong to their owners and follow their own terms.
