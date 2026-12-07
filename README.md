# CAL-MCP

CAL-MCP lets your AI assistant use the [Comprehensive Aramaic Lexicon (CAL)](https://cal.huc.edu/). Ask in plain language to look up an Aramaic or Syriac word, read a text, see where a word occurs, compare Targum readings or find scholarship. The assistant gets the answer from CAL itself, together with the CAL page it came from and when it was retrieved, so you can check it and cite it.

CAL-MCP is a [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server: a small program that runs on your computer and that MCP clients such as Claude Desktop, Claude Code, Codex or Cursor can call. It is an independent project, not affiliated with or endorsed by the Comprehensive Aramaic Lexicon Project or Hebrew Union College.

```mermaid
flowchart LR
    You[You] --> Client[AI assistant or other MCP client]
    Client <--> Server[CAL-MCP, running on your computer]
    Server <-->|live requests, only when you ask| CAL[CAL website: cal.huc.edu]
```

## Questions to try

- "Look up the Aramaic word *br* in CAL."
- "Which Aramaic words does CAL gloss as 'camel'?"
- "Find the Tel Dan inscription in CAL and show me its text."
- "What does CAL say about the first word of that line?"
- "Where does *mlk* occur in Biblical Aramaic? Show me one example in context."
- "How do the Targums render Genesis 1:1?"

## Get started

You need Python 3.11 or newer and an internet connection. The commands below use `python`; on macOS and Linux it may be called `python3`, and on Windows `py`.

**1. Install CAL-MCP** from [PyPI](https://pypi.org/project/cal-mcp/).

```bash
python -m pip install "cal-mcp==0.2.2"
```

If pip refuses with an "externally managed environment" error, install it with [pipx](https://pipx.pypa.io/) instead: `pipx install "cal-mcp==0.2.2"`. Check that it worked with `cal-mcp --version`.

Please use 0.2.2 or later. Earlier releases do not fully follow CAL's published [Automated Access Policy](https://cal.huc.edu/automated-access.html).

**2. Add it to your MCP client.** CAL-MCP is a local (stdio) server started with the command `cal-mcp` and no arguments.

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

You don't need to know the tool names: your assistant picks the right ones. They are listed here so you can see what is covered. Version 0.2.2 has 37 public tools.

| Area | What you can do | Tools |
| --- | --- | --- |
| Typing Aramaic | Convert Aramaic typed in Hebrew, Syriac or another supported script into CAL's transliteration code. Runs locally, without contacting CAL. | `cal_convert_to_code` |
| Lexicon | Look up a word, root or headword and read its CAL entry; browse entries alphabetically; open the full passage behind a citation. | `cal_lexicon_lookup`, `cal_lexicon_browse`, `cal_lexicon_citation_context` |
| English search | Find Aramaic words by their English meaning, search specialised gloss fields, or search the English text of CAL's citations. | `cal_gloss_search`, `cal_gloss_field`, `cal_citation_text_search` |
| Texts | Find texts by catalogue or by name and description, read a page, see a text's edition and source details, and read line comments and translations. | `cal_text_catalogue`, `cal_text_search`, `cal_text_page`, `cal_text_information`, `cal_text_line_comments` |
| Word analysis | See CAL's analysis of one word in a text. With your own CAL API key, get CAL's full structured analysis of the word, with every sense and dialect (not yet released; not in 0.2.2). | `cal_token_analysis`, `cal_token_analysis_api` |
| Concordance | List a text's words by frequency, or see where a word occurs in chosen texts or dialects, in context. | `cal_text_concordance`, `cal_kwic_texts`, `cal_kwic_dialects`, `cal_kwic_dialect`, `cal_kwic_full_context` |
| Bibliography | Find scholarship by author, text or subject, or word; see CAL's list of recent publications (from version 0.2.0). | `cal_bibliography_authors`, `cal_bibliography_author`, `cal_bibliography_keyword`, `cal_bibliography_lemma`, `cal_bibliography_recent` |
| Dictionaries | See which CAL entries match a page of a printed dictionary. | `cal_dictionary_collation` |
| Citations from other sources | Find CAL citations from texts that are not in CAL's online corpus. | `cal_external_citation_dialects`, `cal_external_citation_sources`, `cal_external_citations` |
| Targum | Compare a biblical verse across the Targums, count a word in the Targums and see examples, and trace a Hebrew word to its Targum equivalents. | `cal_targum_parallel`, `cal_targum_concordance`, `cal_targum_concordance_examples`, `cal_targum_hebrew_lemmas`, `cal_targum_hebrew_reflexes`, `cal_targum_reflex_examples` |
| Syriac | Browse Syriac texts by category and group, see CAL's lists of words missing from *A Syriac Lexicon*, and compare a verse in the Hebrew Bible and the Peshitta. | `cal_syriac_texts`, `cal_syriac_group`, `cal_syriac_missing_words`, `cal_syriac_peshitta_parallel` |

Each tool call returns one bounded result, such as one lexicon entry, one text page or one list of hits, and sends only the few CAL requests needed for it. To see more (the next page, a fuller context, another text), the assistant makes another call.

## Good to know

- **Live, and only on request.** CAL-MCP contacts CAL only when your assistant calls a tool. It does not download, copy or store the CAL database, so it is not an offline lexicon.
- **Some answers take ten seconds or more.** CAL asks automated tools to go slowly, so CAL-MCP sends one request at a time, at least 3 seconds apart, and waits more than 10 seconds between word analyses, KWIC searches and concordances. If CAL refuses a request, CAL-MCP stops sending requests for at least a minute.
- **Every answer shows its source.** Results include the CAL page they came from and when they were retrieved. CAL is a work in progress and asks scholars to cite the date they consulted it; see [Provenance and citation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/concepts/provenance-and-citation.md).
- **CAL is the authority.** Results are passed on as CAL gives them. CAL-MCP does not correct them or add its own linguistic analysis, and when CAL offers several possible readings you get all of them.
- **CAL API key optional.** Every tool in 0.2.2 works without a key. The next release adds one tool that uses CAL's JSON API with your own personal key, which you ask the CAL project for; see [Configuration](https://github.com/alexsosn/CAL-MCP/blob/main/docs/configuration.md#cal-api-key-optional). Keep the key private.
- **Clear failures.** If CAL is unreachable or its pages change in a way CAL-MCP does not recognise, the tool reports an error rather than guessing. See [Limitations](https://github.com/alexsosn/CAL-MCP/blob/main/docs/limitations.md).
- **Agora is optional.** CAL-MCP has an entry in the [Agora](https://github.com/alexsosn/CAL-MCP/blob/main/docs/integrations/agora.md) plugin registry. That entry is merged, but the candidate v1.1 marketplace release that would list it is not yet published, so install CAL-MCP directly as above.

## Versions

| Version | Highlights | Tools |
| --- | --- | --- |
| [0.2.2](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.2) | Follows CAL's published access policy; Mandaic KWIC and Jerusalem Talmud pages; text-concordance fixes | 37 public tools |
| [0.2.1](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.1) | Enforces the word-analysis limit agreed with CAL | 37 public tools |
| [0.2.0](https://github.com/alexsosn/CAL-MCP/releases/tag/v0.2.0) | Adds CAL's recent-bibliography list | 37 public tools |
| [0.1.0](https://pypi.org/project/cal-mcp/0.1.0/) | First release | 36 public tools |

See the [changelog](https://github.com/alexsosn/CAL-MCP/blob/main/CHANGELOG.md) for details.

## Documentation

- [User documentation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/index.md): everything CAL-MCP can do.
- [Getting started](https://github.com/alexsosn/CAL-MCP/blob/main/docs/getting-started.md): first research workflows.
- [Tool reference](https://github.com/alexsosn/CAL-MCP/blob/main/docs/index.md#tool-reference): each tool in detail.
- [Configuration](https://github.com/alexsosn/CAL-MCP/blob/main/docs/configuration.md): request limits and settings for programmatic use.
- [Limitations](https://github.com/alexsosn/CAL-MCP/blob/main/docs/limitations.md): what CAL-MCP does not do.

## Contributing

Development is issue-driven and test-first, and the normal test suite runs offline. Start with [AGENTS.md](https://github.com/alexsosn/CAL-MCP/blob/main/AGENTS.md) and [PRODUCT_GOALS.md](https://github.com/alexsosn/CAL-MCP/blob/main/PRODUCT_GOALS.md). The [maintainer wiki](https://github.com/alexsosn/CAL-MCP/blob/main/wiki/README.md) covers architecture, testing and releases, and [Installation](https://github.com/alexsosn/CAL-MCP/blob/main/docs/installation.md#install-from-a-repository-checkout) shows how to set up a development checkout.

## License

CAL-MCP's code and documentation are licensed under the MIT License. That license does not cover CAL's data, website content, the text editions behind it, or third-party dictionaries; they belong to their owners and follow their own terms.
