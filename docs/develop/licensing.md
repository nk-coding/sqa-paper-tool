# Licensing

The SQA Paper Tool is licensed under the **Apache License 2.0**, and everything that becomes part
of its programs has to allow that:

- **Code and linked dependencies** (Python packages in the backend process, npm packages in the
  browser bundle): permissive or weak-copyleft licences only (MIT, BSD, Apache, ISC, MPL, LGPL,
  EPL-2.0). A package offered under a choice (`EPL-2.0 OR GPL-2.0 WITH Classpath-exception-2.0`,
  sprotty) is used under the alternative that fits.
  **No AGPL and no GPL here**: a library loaded into our process would make the combined program
  fall under it. This is why PDFs are read with PDFium, not PyMuPDF ([PDF engine](#pdf-engine)).
- **Separate programs and data in the images** (git, TeX Live and its packages, Ghostscript, fonts,
  Hunspell dictionaries) keep their own licences, GPL and AGPL included. The service runs them as
  separate programs or TeX reads them as input, unmodified; that is an aggregate, which leaves our
  licence alone. What distributing them asks of us is to say where their source is: for AGPL
  components the compiler image carries a notice with each one's version and source address
  ([Compiler image](#compiler-image)); Debian packages' sources are at `snapshot.debian.org` by
  name and version, TeX Live's in the dated snapshot the image installs from.
- Documents and PDFs users make are their own: output of a program is not covered by its licence. The editor-specific rules (no Overleaf code, the MIT
ports from LaTeX Workshop and synctex-js) are under [Compile service → Licences](./compile#licences).

## What is checked

| Where | Guard |
|---|---|
| Python dependencies | `sqa_papers/licenses.py` flags every installed distribution whose licence metadata (`License-Expression`, the first line of `License`, `License ::` classifiers, licence file names) declares the GPL or AGPL; LGPL passes. `test_nothing_gpl_or_agpl_is_linked_into_the_backend_or_the_browser_bundle.py` runs it in CI; the release job runs `python -m sqa_papers.licenses` in the built backend image, Docling extra included (checked against PyPI for all 188 locked packages on 2026-12-12: only psycopg is copyleft, LGPL-3.0) |
| Compiler image | `compiler/third-party-notice.sh` writes `/usr/share/doc/sqa-paper-tool/THIRD-PARTY-NOTICES.md` from what is installed: every Debian package whose copyright file declares the AGPL and every TeX Live package whose catalogue licence lists it, each with version and source address; the build fails if an entry lacks its address |
| Frontend | the same test fails if a non-dev package in `frontend/package-lock.json` (what ends up in the browser bundle) has a GPL-family licence, LGPL included; an SPDX `OR` passes when one alternative is outside that family (`gpl_family_licence`) |

Images (image sources, ADR 2) are decoded with Pillow (MIT-CMU, the historical PIL licence, also
listed as HPND; permissive), now a direct dependency instead of only through Docling. Only its PNG,
JPEG and WebP decoders are used, and its decompression-bomb guard stays on (`sources/pixels.py`).

## Shown in the app

*Settings → About* names the running version and lists what the app is made of:

- **Browser**: `third-party-licenses.json`, written by the frontend build beside the app
  (`frontend/build/licenses.ts`): every npm package with a module in a chunk or worker, the app's direct
  dependencies and the service worker's, each with the license and notice files it ships.
- **Server**: `GET /api/licenses` (`sqa_papers/notices.py`) reads the installed Python distributions, so it lists
  what this image runs; signed-in users only, since it tells exact versions.
- **Separate programs and data**: a short list by hand, `PROGRAMS` in `frontend/src/lib/about.ts`. A new
  program in an image or in the Helm chart gets a line there.

## PDF engine

PDFs are read with PDFium (pypdfium2, BSD-3-Clause / Apache-2.0; the wheel bundles FreeType under
its FTL option and other permissive libraries), through the one module `sqa_papers/pdf.py`. PyMuPDF, the
usual choice, is AGPL-3.0 (or a commercial licence) and is not used. Compared with it on six arXiv
papers and a thesis (2026-12-12): the same page sizes, page counts and titles; text and word
extraction and 150 dpi crops as fast; the text-layer fallback locates more sentences (e.g. 797
instead of 700 of 810 in BERT) at about a tenth of the time; the layout check of position builds
gives the same verdicts. How positions and
the search work: [Ingest pipeline → PDF engine](./ingest#pdf-engine).

Alternatives that lost: pdfplumber/pdfminer.six (MIT, pure Python, much slower, renders with
pypdfium2 anyway), pypdf (no positions, no rendering), docling-parse (only with the Docling extra,
no rendering), Poppler (GPL, separate programs, no gain), a commercial MuPDF licence (cost).

## Compiler image

The TeX Live full base image brings Ghostscript with `libgs`, jbig2dec, the URW base35 fonts and
poppler-data (AGPL-3) from Debian, and about 20 niche CTAN packages that list the AGPL in their
catalogue licence (`codehighlight`, `tikz-umld`, …). They stay: Ghostscript
converts EPS and PostScript figures, and every TeX package a document may load is there. Each is
used unmodified, and the image's `THIRD-PARTY-NOTICES.md` lists it with its version and source:
`https://snapshot.debian.org/package/<source>/<version>/` for the Debian packages, the package's
archive in the dated TeX Live snapshot the base image was installed from (`TL_REPOSITORY` in the
Dockerfile; the build checks its revision against the image's) for TeX packages.
Read it with `docker run --rm --entrypoint cat <image> /usr/share/doc/sqa-paper-tool/THIRD-PARTY-NOTICES.md`.

## Syntax grammars

`@shikijs/langs` is MIT as a package, but the TextMate grammars in it keep their authors' licences, which
the npm check cannot see. `frontend/src/components/editor/monaco/textmateLanguages.ts` therefore loads
only grammars that are MIT, Apache-2.0 or BSD-3-Clause, those they embed included, and
`languagesMonacoLacksGetSyntaxHighlighting.test.ts` fails when one is loaded that is not on its checked
list. Look a new one up in `tm-grammars` (`license` per grammar, texts in its `NOTICE`). Left out: Ada,
nginx and Racket (GPL-3.0); TOML and MATLAB (their repositories name no licence; our own grammars instead).

## Diagram editor (EPL-2.0)

The HyLiMo diagram editor ([HyLiMo diagrams](./hylimo)) bundles `@hylimo/diagram-ui` (EPL-2.0) and
sprotty / sprotty-protocol (EPL-2.0 or GPL-2.0 with the Classpath exception; we use them under the
EPL-2.0). The EPL-2.0 is a file-level copyleft like the MPL: our code that uses these modules stays
Apache-2.0; the modules themselves are used unmodified, in the lazily loaded diagram chunk, and
their source is public at github.com/hylimo/hylimo (`packages/diagram-ui`) and
github.com/eclipse-sprotty/sprotty. Should we ever change one of their files, that file's changes
are EPL-2.0 and must be published. The rest of HyLiMo is MIT; its bundled fonts are OFL-1.1.

pdf.js (Apache-2.0) brings its image decoders as WASM files: JBIG2 and CCITT fax from PDFium
(BSD-3-Clause), JPEG 2000 from OpenJPEG (BSD-2-Clause). Their licence texts lie beside them in
`pdfjs-dist/wasm/` and are added to pdf.js's entry in *Settings → About* (`PART_LICENSES`,
`frontend/build/licenses.ts`).

## draw.io (Apache-2.0, served beside the bundle)

The draw.io editor ([draw.io diagrams](./drawio#licences)) is jgraph's web app, Apache-2.0, served
as separate static files at `/drawio/` and talked to by `postMessage` from its own iframe; nothing
of it is linked into our bundle. Its own third-party parts keep their licences (`libavoid-js`
LGPL-2.1, JSZip `MIT OR GPL-3.0` under the MIT, templates CC BY 4.0); its icon sets and stencils
must not be used in Atlassian products. It is served unmodified except for `PreConfig.js`,
`PostConfig.js` and one CSP line in `index.html` (`infra/drawio/NOTICE.md`, shipped with it). The
official container jgraph/docker-drawio is GPL-3.0 and not used. "draw.io" is JGraph's trademark:
named only to say what a file is, never with its logo. The PDF of a draw.io diagram is made in the
bundle by `svg2pdf.js` and `jspdf` (MIT).
