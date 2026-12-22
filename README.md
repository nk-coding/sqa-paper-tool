# SQA Paper Tool

Internal multi-user platform for related-work analysis: papers (DOI / arXiv / internal id)
are analysed into citable items (sections, sentences, figures, tables, equations,
references). The project owns everything (related work, optional manuscript, chats,
reports, tokens). External agents use a project's papers via MCP/REST with project
tokens and never receive a whole paper; the built-in agentic chat works over a project's
papers and cites every claim so it can be verified in the reader.

See [docs/develop/architecture.md](docs/develop/architecture.md) (architecture) and
[docs/develop/decisions](docs/develop/decisions) (decisions).

## Licence

Apache License 2.0 (see [LICENSE](LICENSE)). Our code and everything linked into it is under
permissive or weak-copyleft licences; the images also carry third-party programs and data under
their own licences, GPL and AGPL included, as separate works ([docs/develop/licensing.md](docs/develop/licensing.md)).

### Third-party code and components

- Ported from [LaTeX Workshop](https://github.com/James-Yu/LaTeX-Workshop) (MIT, © 2016 James Yu),
  with the notice in each file: `backend/src/sqa_papers/builds/logparse.py`,
  `frontend/src/lib/synctex/locate.ts`.
- Derived from [synctex-js](https://github.com/tdurieux/synctex-js) (MIT, © 2018 Thomas Durieux):
  `frontend/src/lib/synctex/synctexjs.ts`.
- Notable dependency licences: PDFium/pypdfium2 (BSD-3-Clause / Apache-2.0), psycopg 3 (LGPL-3.0),
  spylls (MPL-2.0); the rest of the backend and the frontend are MIT, BSD, Apache-2.0 or ISC.
- The images bring upstream software under its own licence: TeX Live (LPPL, GPL and others;
  Ghostscript and a few CTAN packages under the AGPL, listed with their sources in the compiler
  image's `/usr/share/doc/sqa-paper-tool/THIRD-PARTY-NOTICES.md`), Debian packages such as git and the Hunspell
  dictionaries (GPL/LGPL, run as separate programs or read as data), and the bundled GROBID
  (Apache-2.0) and pgvector images.
