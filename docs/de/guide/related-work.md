# Literatur

Jedes Projekt hat genau eine Ansicht **Literatur** (Eintrag mit dem Bücher-Symbol in der
Leiste) für alles rund um Paper. Eine globale Bibliothek gibt es nicht: Paper gehören zu
Projekten. Wie ein Datei-Explorer hat sie zwei Teile:

- die **Seitenleiste** enthält die eine Paperliste des Projekts: das Feld zum Hinzufügen,
  einen Filter, die Zustände als Marken und die Zeilen. Die Auswahl einer Zeile öffnet das
  Paper im Hauptbereich.
- der **Hauptbereich** zeigt das ausgewählte Paper im Reader oder, ohne Auswahl, die
  Übersicht: *In Papern suchen* und – in Projekten mit Manuskript – *Aussagen* und *Literatur*.

Ein Klick auf den aktiven Leisteneintrag blendet die Seitenleiste aus; der Hauptbereich bietet
dann **Paperliste einblenden** an.

## Paper

Jede Zeile zeigt Titel, Autoren, Jahr, den Zitierschlüssel, wie viele Aussagen des
Manuskripts das Paper belegen, Ihre Notiz und eine Zustandsmarke (bereite Paper brauchen
keine):

| Zustand | Bedeutung |
|---|---|
| bereit | Analysiert: Sätze, Abbildungen, Tabellen, Formeln und Literatur sind zitierbar |
| in Analyse | Das PDF wartet auf die Analyse oder wird analysiert |
| PDF fehlt | Über die Kennung bekannt, noch kein PDF (früher der Eingang *Gesuchte PDFs*) |
| fehlgeschlagen | Die Analyse ist gescheitert; der Reiter *Analyse* im Reader zeigt warum |

Die Liste lässt sich nach Text (Titel, Autor, Schlüssel, DOI, Notiz) und Zustand (die Marken
mit ihren Anzahlen) filtern. Sie folgt Änderungen von selbst: Ein über die Kennung
hinzugefügtes Paper zeigt seinen Titel, sobald die Metadatensuche geantwortet hat, eine
Zustandsmarke wechselt, wenn die Analyse fertig ist. Beim Überfahren (oder Fokussieren) einer
Zeile erscheinen ihre Aktionen: Notiz, vertraulich, entfernen.

## In Papern suchen

**In Papern suchen** in der Übersicht durchsucht Sätze, Abbildungen und Tabellen aller
analysierten Paper des Projekts auf einmal; ein Treffer öffnet den Reader an seiner Stelle.

## Paper hinzufügen

Bearbeiter fügen Paper auf drei Wegen hinzu:

- **Ein Feld** für DOI, arXiv-ID, URL oder einen **Titel**. Ein Titel wird in den
  Metadatendiensten (Crossref, arXiv, OpenAlex) gesucht; nur der Titel verlässt das Haus.
- **PDFs**: irgendwo auf der Seitenleiste ablegen oder über die Upload-Schaltfläche wählen. Ein
  Paper ohne PDF bekommt es über die Upload-Schaltfläche in seiner Zeile oder durch
  Ablegen im Reader.
- **BibTeX importieren**: eine `.bib` einfügen oder wählen. Die Vorschau zeigt je Eintrag,
  ob ein vorhandenes Paper wiederverwendet, ein neues registriert wird oder die Zuordnung
  mehrdeutig ist, und ob ein PDF vorliegt. Einträge ohne PDF erscheinen als *PDF fehlt*.

**„Dieses Paper wurde schon hochgeladen – verwenden?“** Paper werden für das ganze Haus
nur einmal gespeichert. Vor dem Hinzufügen prüft das Werkzeug (über DOI, arXiv-ID, Titel
oder die Prüfsumme des PDFs), ob es das Paper schon in einem anderen Projekt gibt.
*Verwenden* verknüpft PDF und Analyse in einem Schritt, nichts wird doppelt hochgeladen
oder analysiert. Welches Projekt es hält und wer es hochgeladen hat, bleibt unsichtbar.
Notizen, Zitierschlüssel, Aussagen und Kommentare bleiben je Projekt.

## Vertrauliche Paper

Markieren Sie ein Paper als **vertraulich** (Schloss-Symbol in der Zeile, Schalter im
Reader), wenn es unveröffentlicht oder in Begutachtung ist. Ein vertrauliches Paper wird
anderen Projekten nie zur Wiederverwendung angeboten und ist für Gäste von Freigabelinks
unsichtbar. Die Agenten-Tokens des Projekts erreichen es nur in begrenzten Auszügen (nie ganz,
nie als PDF), während sie die übrigen Paper des Projekts ganz lesen dürfen. Ein PDF, das Sie ohne
DOI oder arXiv-ID hochladen, beginnt vertraulich. Der eingebaute Chat des Projekts kann weiterhin
alles lesen.

## Reader

Die Auswahl eines Papers in der Liste öffnet den Reader: das PDF neben der extrahierten Struktur
(Gliederung, Abbildungen, Tabellen, Formeln, Literatur, Analyse). Zeilen der Struktur
springen an ihre Stelle; die Kopier-Schaltfläche legt die Agenten-Adresse
(`arxiv:2401.01234#fig:3`) in die Zwischenablage. **Zitieren** fügt `\cite{key}` an der
Cursorposition des offenen Editors ein oder kopiert es, wenn kein Editor offen ist. Der
Reader steht Projektmitgliedern offen; Gäste eines Freigabelinks sehen nur die Liste.

**BibTeX** (im Kopf des Readers oder das Klammer-Symbol, wenn Sie über eine Zeile der Liste fahren)
zeigt den BibTeX-Eintrag des Papers so, wie `sqa-refs.bib` ihn enthält, zum Kopieren; Bearbeitende
ändern ihn dort, auch den Schlüssel, nur für dieses Projekt
([Literaturverzeichnis](./writing-references)).

## Aussagen und Literatur

In Projekten mit Manuskript listet der Reiter **Aussagen** jede Aussage mit ihren Belegen,
unverknüpfte Zitate und verwaiste Einträge; der Reiter **Literaturverzeichnis** zeigt die Schlüssel,
die verwaltete `sqa-refs.bib` (alle Paper des Projekts) und unaufgelöste Schlüssel mit
Schnellkorrektur. Siehe [Aussagen](./writing-claims) und [Literatur](./writing-references).

## Was das Haus verlässt

Nur Kennungen und Titel gehen an Crossref, arXiv oder OpenAlex, um Metadaten zu ergänzen.
PDFs und ihr Inhalt verlassen das Haus nie. Das Werkzeug lädt nie selbst PDFs hinter einer
Bezahlschranke herunter.
