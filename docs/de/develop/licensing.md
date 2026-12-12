# Lizenzen

**Nichts unter der AGPL**: nicht im Code, nicht in einer Abhängigkeit, nicht in einem Image, das
dieses Repository baut. GPL-Software läuft nur auf dem Server, als eigene Programme (git, TeX Live,
latexmk, biber, texcount); nichts unter der GPL erreicht den Browser. Die Regeln für den Editor
(kein Overleaf-Code, die MIT-Portierungen aus LaTeX Workshop und synctex-js) stehen unter
[Kompilierdienst → Lizenzen](./compile#lizenzen).

## Was geprüft wird

| Wo | Prüfung |
|---|---|
| Python-Abhängigkeiten | `sqa_papers/licenses.py` liest die Lizenzangaben jeder installierten Distribution (`License-Expression`, die erste Zeile von `License`, `License ::`-Klassifikatoren, Namen der Lizenzdateien). `test_no_installed_python_dependency_is_agpl.py` führt es in der CI aus; der Release-Job führt `python -m sqa_papers.licenses` im gebauten Backend-Image aus, mit dem Docling-Extra |
| Compiler-Image | der Build von `infra/Dockerfile.compiler` schlägt fehl, wenn die Copyright-Datei eines Debian-Pakets `License: AGPL…` angibt, ein TeX-Live-Paket die AGPL in seiner Katalog-Lizenz nennt oder `gs` noch vorhanden ist |
| Frontend | `package-lock.json` enthält keine Lizenz der GPL-Familie (geprüft am 12.12.2026); das Browser-Bundle bleibt MIT/BSD/Apache/ISC |

## PDF-Engine

PDFs werden mit PDFium gelesen (pypdfium2, BSD-3-Clause / Apache-2.0; das Wheel enthält FreeType
unter der FTL-Option und weitere freizügig lizenzierte Bibliotheken), über das eine Modul
`sqa_papers/pdf.py`. PyMuPDF, die übliche Wahl, steht unter der AGPL-3.0 (oder einer kommerziellen
Lizenz) und wird nicht verwendet. Im Vergleich damit an sechs arXiv-Papern und einer
Abschlussarbeit gemessen (12.12.2026): dieselben Seitengrößen, Seitenzahlen und Titel;
Text- und Wortextraktion und Ausschnitte mit 150 dpi gleich schnell; der Textebenen-Fallback findet
mehr Sätze (z. B. 797 statt 700 von 810 bei BERT) in etwa einem Zehntel der Zeit; die
Layout-Prüfung der Positions-Builds kommt zu denselben Urteilen. Wie Positionen und Suche
funktionieren: [Ingest-Pipeline → PDF-Engine](./ingest#pdf-engine).

Unterlegene Alternativen: pdfplumber/pdfminer.six (MIT, reines Python, deutlich langsamer, rendert
ohnehin mit pypdfium2), pypdf (keine Positionen, kein Rendern), docling-parse (nur mit dem
Docling-Extra, kein Rendern), Poppler (GPL, eigene Programme, kein Gewinn), eine kommerzielle
MuPDF-Lizenz (Kosten).

## Compiler-Image

Das TeX-Live-Basisimage bringt Ghostscript mit `libgs`, jbig2dec, die URW-base35-Schriften und
poppler-data mit, alle AGPL-3, und 21 CTAN-Pakete nennen die AGPL in ihrer Katalog-Lizenz
(Nischenpakete wie `codehighlight` und `tikz-umld`; nur Sammlungen hängen von ihnen ab). Das Image
entfernt sie alle; DejaVu übernimmt die fontconfig-Abhängigkeit, die die URW-Schriften erfüllt
haben. Die eigenen URW-Schriften von TeX Live (Times, Helvetica, … unter `fonts/type1/urw`) stehen
nicht unter der AGPL und bleiben.

Der Preis: **EPS- und PostScript-Grafiken werden nicht umgewandelt** (`epstopdf` und `dvipdfmx`
rufen Ghostscript auf); ein Dokument, das eine `.eps`-Abbildung einbindet, lässt sich nicht bauen.
Solche Abbildungen vor dem Hochladen in PDF umwandeln. PDF-, PNG- und JPEG-Abbildungen, TikZ/PGF und
alle drei Engines sind nicht betroffen.
