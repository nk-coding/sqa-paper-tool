# Anker

Kommentare, Aussagen und Vorschläge zeigen auf einen Bereich des Projekttextes, ohne ihn zu
verändern (Stand-off-Annotation; die `.tex` bleibt sauber). Der Bereich muss Live-Änderungen
folgen und auch Änderungen überstehen, die als reiner Text von außen kommen: ein Git-Push, eine
Wiederherstellung, ein Agent, der eine Datei ersetzt. Code: `backend/src/sqa_papers/anchors.py`,
`ydocs/positions.py`, `ydocs/textquote.py`; Tabelle `anchors`.

## Was ein Anker speichert

| Teil | Zweck |
|---|---|
| `rel_start`, `rel_end` | Yjs-`RelativePosition`-Bytes (der Anfang haftet am ersten, das Ende am letzten Zeichen); exakt, solange die Zeichen existieren. Siehe [Gemeinsames Bearbeiten](./live-editing#relativeposition-austausch-pycrdt-umgehung). |
| `quote`, `prefix`, `suffix` | der verankerte Text und je 32 Zeichen davor und danach (W3C TextQuoteSelector) |
| `pos_hint` | der zuletzt bekannte Start-Offset |
| `state`, `confidence` | Ergebnis der letzten Auflösung |

Der Browser legt Anker aus seinen eigenen `RelativePosition`s an (`rel_start`/`rel_end` im
Request, Base64) und muss sich daher nie mit dem Server auf numerische Offsets einigen.
Serverseitige Aufrufer (Agenten-Werkzeuge, Sidecar-Import) übergeben Codepoint-Offsets. Jede
API-Form eines Kommentars, einer Aussage oder eines Vorschlags trägt
`{id, file_id, path, start, end, quote, state, confidence, rel_start, rel_end}`; Browser setzen
Hervorhebungen anhand von `rel_start`/`rel_end`, die Offsets sind für die Serverseite.

## Auflösen

1. **Sticky**: die relativen Positionen dekodieren. Enthält der Text dazwischen noch den
   gespeicherten Wortlaut — ihm ähnlich (normalisierte Levenshtein-Ähnlichkeit ≥ 0,6) oder mit
   mindestens 60 % davon in der richtigen Reihenfolge (`textquote.retained`) —, ist der Anker `ok`.
   Die zweite Prüfung lässt eine Passage wachsen: In den Bereich eingefügter Text (ein abgelegtes
   Zitat, ein neuer Nebensatz, eine Agenten-Änderung) verschiebt das Sticky-Ende mit, und eine
   lange Einfügung würde sonst die reine Ähnlichkeit unter 0,6 drücken und einen Anker verwaisen
   lassen, dessen Text vollständig noch da ist
   (`test_anchors_grow_with_long_text_inserted_inside_them.py`).
2. **Unscharf, dieselbe Datei**: den Wortlaut in der Datei suchen. Kandidaten sind exakte
   Vorkommen, sonst ungefähre aus dem Bitap-Matcher von diff-match-patch über die ersten und
   letzten 32 Zeichen. Bewertet wird wie im Hypothesis-Client: Ähnlichkeit des Wortlauts
   (Gewicht 50), Präfix (20), Suffix (20), Abstand zu `pos_hint` (2). Ein Kandidat braucht für
   den Wortlaut ≥ 0,6; Wortlaute unter 8 Zeichen brauchen zusätzlich passenden Kontext (≥ 0,5).
3. **Unscharf, ganzes Projekt**: dieselbe Suche in allen anderen Textdateien (Konfidenz × 0,95).
4. Sonst bleibt ein Sticky-Bereich, der noch schwach ähnlich ist (≥ 0,4), als `fuzzy` erhalten;
   andernfalls ist der Anker **verwaist** (`orphaned`).

Nach einer guten Auflösung werden Wortlaut, Kontext, Positionshinweis und (bei verschobenen
Ankern) die relativen Positionen aktualisiert, damit die nächste externe Änderung mit dem
aktuellen Wortlaut verglichen wird. Ein per Suche wiedergefundener Anker bleibt `fuzzy` (und wird
so angezeigt), bis er neu angelegt wird.

| Zustand | Bedeutung |
|---|---|
| `ok` | die Sticky-Positionen umfassen noch den zitierten Text |
| `fuzzy` | über die Wortlautsuche wiedergefunden (oder nur schwach ähnlich); einen Blick wert |
| `orphaned` | nicht gefunden; bleibt mit seinem Wortlaut erhalten, gelistet unter *Verwaist* |

**Wann aufgelöst wird.** Das Auflisten von Kommentaren, Aussagen oder Vorschlägen löst deren
Anker auf (ein Sondendurchlauf pro Datei für alle zusammen). Verwaiste werden dabei nicht erneut
gesucht; der vollständige Durchlauf `reanchor_project` (nach einem Git-Push und nach einer
Wiederherstellung) versucht es auch mit ihnen und liefert Zahlen je Zustand sowie, wie viele in
eine andere Datei gewandert sind.

**Warum Anker verwaisen.** Der zitierte Text wurde gelöscht oder so weit umgeschrieben, dass keine
Stelle im Projekt die Schwellen erreicht. Typisch ist ein Push, der einen Absatz komplett neu
fasst: Die CRDT-Identität seiner Zeichen ist weg (der Push wird zwar als minimaler Diff
angewandt, aber ein völlig neu geschriebener Absatz hat nichts gemeinsam), und der neue Wortlaut
ähnelt dem alten nicht. Änderungen im Browser verwaisen einen Anker kaum, solange nicht der
verankerte Text selbst gelöscht wird. Eine Aktion zum Neu-Anhängen gibt es noch nicht: die
Annotation auf dem neuen Text neu anlegen.

**Vorschläge** dürfen einen leeren Bereich verankern (eine Einfügung). Beim Annehmen wird der Anker
aufgelöst und der Ersatz mit `expect = {start: original}` angewandt; ein verwaister Anker oder ein
geänderter Originaltext macht den Vorschlag `stale` (veraltet).

## Warum so

- Inline-Makros (`\claim{…}`) würden das LaTeX vom Werkzeug abhängig machen und mit jedem anderen
  Editor brechen; Stand-off-Anker halten die `.tex` portabel und Git-Diffs sauber.
- Sticky-Positionen allein sterben mit ihren Zeichen, Wortlaute allein sind mehrdeutig; zusammen
  sind sie im Normalfall exakt und nach Umformulierungen robust. Die Bewertung über Wortlaut und
  Kontext ist der Ansatz, den Browser-Annotationswerkzeuge (Hypothesis) für dasselbe Problem
  verwenden.
- Die Aussagen gehen auch als `.sqa/claims.json` mit Wortlaut, Kontext und Positionshinweis nach
  Git und lassen sich allein aus der Datei neu verankern (der Sidecar-Import nutzt dieselbe Suche
  nach dem Wortlaut).
