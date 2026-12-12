# Ingest-Pipeline

Der Worker führt `ingest_file` für jede hochgeladene PDF-Version aus (`sqa_papers/ingest/`).

1. **PDFium** ([PDF-Engine](#pdf-engine)) — Seitenzahl, Seitengrößen, Prüfung auf Textebene.
2. **GROBID** (`processFulltextDocument`, `segmentSentences=1`,
   `teiCoordinates=s,head,ref,biblStruct,figure,formula`, Konsolidierung **aus**, damit
   nichts an Crossref geht) — Kopf-Metadaten, Abstract, Abschnittsüberschriften, Sätze mit
   Koordinaten, Literaturverzeichnis, Zitatverweise im Text (`cites`-Links).
3. **Docling** (Standard-Pipeline auf CPU; optionales Extra `ingest`) — Abschnittsbaum,
   Abbildungen und Tabellen mit Rahmen und Unterschrift, Tabellenzellen (TableFormer),
   Formeln als LaTeX, OCR für Seiten ohne Textebene. Ohne Docling läuft die Pipeline nur
   mit GROBID + PDFium; ohne GROBID liefert die Textebene Absätze und verortete Sätze
   (`ingest/textlayer.py`).
4. **Abgleich** — GROBID-Sätze und Docling-Einträge werden über Seite und Überlappung der
   Rahmen zu einer Liste mit den Schlüsseln des [Datenmodells](./data-model) vereint. Finden beide
   dieselbe Abbildung oder Tabelle, ersetzt Doclings Rahmen den von GROBID.
5. **Index** — abschnittsbewusste Passagen (~1500 Zeichen) mit `tsvector`; Embeddings,
   wenn `EMBED_MODEL` gesetzt ist (siehe [Embeddings](#embeddings)).
6. **Abbildungsbeschreibungen** (optional, `LLM_VISION_MODEL`) — im `data` der Abbildung
   gespeichert, nie anstelle des extrahierten Texts.

## PDF-Engine

Jedes PDF, das das Backend liest, geht durch `sqa_papers/pdf.py` (PDFium über pypdfium2; warum diese
Engine: [Lizenzen](./licensing#pdf-engine)).

- **Bezugsrahmen.** Positionen sind PDF-Punkte auf der Seite, wie sie gezeigt wird — Crop-Box und
  Seitendrehung angewandt, Ursprung oben links — der Rahmen von pdf.js und jedes Locators.
  Ausschnitte (`Page.png`) nehmen Rahmen im selben Bezugssystem. PDFium liefert Rahmen von unten
  nach oben im ungedrehten Seitenraum; `_viewer` rechnet sie um.
- **Eine Sperre.** PDFium ist nicht threadsicher, nicht einmal über Dokumente hinweg: jedes
  `open_pdf`/`open_pdfs` hält eine prozessweite Sperre, solange die Dokumente offen sind (Doclings
  eigene PDFium-Sperre, wenn Docling installiert ist, damit der Worker nie beide gleichzeitig
  ausführt). Die `with`-Blöcke kurz halten.
- **Zeichen, Zeilen, Wörter.** `Page.chars()` liest jedes Zeichen mit seinem lockeren Rahmen (den
  Grenzen der Schrift, sodass die Unterkante eines Rahmens eine feste Unterlänge unter der
  Grundlinie liegt — das vergleicht die [Layout-Prüfung](./compile)). Eine Zeile endet am
  Zeilenumbruch von PDFium und dort, wo das nächste Zeichen sie nicht fortsetzt (seine Mitte liegt
  außerhalb der Zeilenhöhe, oder es endet links vom Beginn des vorigen Zeichens): nach einem
  Trennstrich am Zeilenende schreibt PDFium keinen Umbruch und meldet den Trennstrich als Code
  0x02 (U+FFFE in seinem Text).
- **Suche.** `Chars.find` vergleicht einen Suchschlüssel — ohne Leerraum, ohne Bindestriche (harte,
  weiche, am Zeilenende), Ligaturen ausgeschrieben — und liefert einen Rahmen pro Zeile. Die
  eigene Suche von PDFium verfehlt Sätze über getrennte Zeilenenden hinweg; diese nicht.
- **Absätze** (nur für den Textebenen-Fallback): aufeinanderfolgende Zeilen in Lesereihenfolge
  bilden einen Absatz, solange die nächste höchstens 0,6 Zeilenhöhen unter der letzten beginnt und
  sie waagerecht überlappt.

## Embeddings

`ingest/embed.py` schickt die Passagen in Stapeln zu 32 an `/v1/embeddings` des llm-proxy. Eine
schlechte Eingabe darf nicht das ganze Paper seine Vektoren kosten; Fehler werden danach
behandelt, was hilft:

- **Vorübergehend** (Zeitüberschreitung, Verbindungsfehler, 408, 429, 5xx): bis zu 3
  Wiederholungen mit exponentiellem Abstand (1, 2, 4 s); ein `Retry-After`-Header hat Vorrang,
  höchstens 60 s.
- **Abgelehnt** (jedes andere 4xx, eine unlesbare Antwort, ein leerer oder nicht endlicher
  Vektor): Der Stapel wird so lange halbiert, bis die abgelehnten Eingaben isoliert sind. Jede
  davon wird bereinigt (NFKC, Steuer-, NUL- und unsichtbare Zeichen entfernt, Leerraum
  zusammengefasst, auf `EMBED_MAX_CHARS` gekürzt, Standard 2000 ≈ 500 Token) und noch einmal
  versucht; scheitert auch das, bleibt die Passage ohne Vektor.
- **Endgültig** (401/403) oder ein Dienst, der nach den Wiederholungen noch ausfällt: Der Lauf
  endet; die übrigen Passagen bleiben ohne Vektor. Das Paper wird in jedem Fall bereit.

Jeder gelungene Vektor wird gespeichert. Das Ergebnis steht in `papers.metadata.ingest.embedding`
als `{embedded, total, failed: [Passagenpositionen, höchstens 50], retries?, stopped?}`; fehlende
Vektoren ergeben eine Warnung, und der Reiter *Analyse* im Leser zeigt „n von N Passagen
durchsuchbar“. Die Suche findet auch Passagen ohne Vektor: Der dichte Arm ordnet nur Passagen
mit Vektor, die Stichwort-Arme decken alle ab (`access/search.py`). Fehlermeldungen behalten nur
den HTTP-Status, weil eine Antwort Text des Papers zurückgeben kann.

### Interaktive Züge zuerst

Embeddings, Abbildungsbeschreibungen und eingereihte `verify_claim`-Jobs laufen im Worker und
teilen sich den llm-proxy mit dem Chat. Vor jeder ihrer Modellanfragen rufen sie
`llm_priority.yield_to_turns()` auf: Solange ein Chat-Zug streamt, warten sie (einmal pro
Sekunde geprüft) höchstens 20 s je Anfrage und machen dann weiter; die Analyse wird also
langsamer, bleibt aber nie stehen. Die Seite des Chats beschreibt die
[Architektur](./architecture#eingebauter-chat).

## Koordinaten

Docling-Rahmen geben ihren Ursprung an (oft unten links); GROBID liefert `page,x,y,w,h`
oben links. Vor dem Speichern wird alles auf **PDF-Punkte, Ursprung oben links, Seiten ab 1**
normalisiert. Ein Satz über mehrere Zeilen hat mehrere Rechtecke. Bilder von Abbildungen
und Tabellen werden nicht gespeichert, sondern bei Bedarf mit 150 dpi aus dem Rahmen
gerendert und unter `DATA_DIR/crops` zwischengespeichert.

Ein erneuter Lauf ersetzt die Einträge dieser Dateiversion in einer Transaktion. Verwendete Quellen,
Warnungen und das Embedding-Ergebnis stehen in `papers.metadata.ingest`; leere Paper-Felder (Titel, Autoren, Jahr,
Venue, Abstract, DOI, arXiv-ID) werden aus dem GROBID-Kopf gefüllt, Aliase und `ref` ändert
aber nur `resolve_metadata`.

## Validierung

Das GROBID-Parsing wurde mit `lfoppiano/grobid:0.8.2` (CRF, CPU) an „Attention Is All You
Need“ geprüft: 37 s, 392 Einträge (207 Sätze mit Koordinaten, 26 Abschnitte, 5 Abbildungen,
4 Tabellen mit Zellen, 12 Formeln, 40 Literaturangaben, 58 `cites`- und 14
`refers_to`-Links). GROBID hielt bei diesem Paper den arXiv-Hinweis für den Titel — die
Metadatenauflösung korrigiert solche Köpfe. Docling ist in der CI nicht installiert; seine
Tests werden übersprungen.
