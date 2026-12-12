# Licensing

**Nothing under the AGPL**: not in the code, not in a dependency, not in an image this repository
builds. GPL software runs on the server only, as separate programs (git, TeX Live, latexmk, biber,
texcount); nothing GPL reaches the browser. The editor-specific rules (no Overleaf code, the MIT
ports from LaTeX Workshop and synctex-js) are under [Compile service → Licences](./compile#licences).

## What is checked

| Where | Guard |
|---|---|
| Python dependencies | `sqa_papers/licenses.py` reads every installed distribution's licence metadata (`License-Expression`, the first line of `License`, `License ::` classifiers, licence file names). `test_no_installed_python_dependency_is_agpl.py` runs it in CI; the release job runs `python -m sqa_papers.licenses` in the built backend image, Docling extra included |
| Compiler image | the build of `infra/Dockerfile.compiler` fails if a Debian package's copyright file declares `License: AGPL…`, if a TeX Live package lists the AGPL in its catalogue licence, or if `gs` is still there |
| Frontend | `package-lock.json` has no GPL-family licence (checked 2026-12-12); the browser bundle stays MIT/BSD/Apache/ISC |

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

The TeX Live medium base image brings Ghostscript with `libgs`, jbig2dec, the URW base35 fonts and
poppler-data, all AGPL-3. The collections the image adds (`latexextra`, `pictures`, `publishers`)
bring 21 CTAN packages that list the AGPL in their catalogue licence (niche packages such as
`codehighlight` and `tikz-umld`; only those collections depend on them). The image removes all of
them in the same build step that installs them, so they never land in a layer; DejaVu takes over
the fontconfig dependency the URW fonts satisfied. TeX Live's own URW fonts (Times, Helvetica, …
under `fonts/type1/urw`) are not AGPL and stay.

The price: **EPS and PostScript graphics are not converted** (`epstopdf`, `dvipdfmx` call
Ghostscript), so a document that includes an `.eps` figure fails to build. Convert such figures to
PDF before uploading. PDF, PNG and JPEG figures, TikZ/PGF and all three engines are unaffected.
