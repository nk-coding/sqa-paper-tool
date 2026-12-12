# Kompilieren und Downloads

**Kompilieren** (oder Strg+S / Strg+Enter) baut das PDF aus dem aktuellen Live-Text aller
Dateien; es enthält also immer die neuesten Änderungen aller Beteiligten. Ein Build läuft
standardmäßig höchstens 90 Sekunden. Auch Lesende dürfen kompilieren, denn ein Build ändert
keine Quellen. Hat sich seit dem letzten abgeschlossenen Build nichts geändert, wird dieser Build
erneut gezeigt, statt neu zu kompilieren, und eine Anfrage, während schon ein Build des Projekts
läuft, wartet auf ihn. Unterhalb der Rolle Bearbeiten (Lesende, Lese-Links, Tokens mit
Leserechten) wird ein Projekt höchstens alle 10 Sekunden kompiliert; eine schnellere Anfrage wird
mit „bitte gleich noch einmal“ abgewiesen.

Der Pfeil neben *Kompilieren* (Rolle Bearbeiten) schaltet **Nach Änderungen automatisch
kompilieren** und führt zu den **Projekteinstellungen** (Zahnrad unten in der Projektleiste), wo
die Build-Optionen liegen. Sie gelten für alle Mitglieder; ändern darf sie nur die Rolle
Bearbeiten:

- **Nach Änderungen automatisch kompilieren** (standardmäßig an): Der Server startet etwa 3 Sekunden
  nach der letzten Änderung einen Build, egal wer oder was sie gemacht hat (Tippen in einem
  beliebigen Browser, ein Upload, ein git-Push, ein Agent), und bei ununterbrochenem Tippen
  mindestens alle 30 Sekunden. Kein Browser muss dafür offen bleiben: Wer das Projekt später
  öffnet, sieht sofort das gespeicherte PDF; haben sich die Quellen seit dessen Build geändert
  (oder wurde nie kompiliert), startet sofort ein neuer Build, während das vorige PDF stehen
  bleibt. Builds, die nichts ändern würden, entfallen.
- **Engine**: `pdflatex` (Standard), `xelatex` oder `lualatex`.
- **Hauptdatei**: jede `.tex`-Datei des Projekts. Wird die Hauptdatei
  umbenannt oder verschoben, zieht die Einstellung mit. Ihr Pfad darf nur Buchstaben, Ziffern,
  `_`, `.`, `+`, `-` und innere Leerzeichen enthalten, und jeder Teil muss mit einem Buchstaben
  oder einer Ziffer beginnen.
- **Rechtschreibprüfung**: *Aus* (Standard), *Englisch* oder *Deutsch*; die Hunspell-Wörterbücher
  des Servers prüfen den Fließtext, nicht Befehle, Formeln, Schlüssel oder Labels (siehe
  [den Editor](./writing#der-editor)).

**Abbildungen** können PDF, PNG oder JPEG sein (dazu TikZ/PGF im Dokument). EPS- und
PostScript-Abbildungen werden auf diesem Server nicht umgewandelt; ein Dokument, das eine einbindet,
lässt sich nicht bauen. Eine solche Abbildung vor dem Hochladen in PDF umwandeln (warum:
[Lizenzen](../develop/licensing#compiler-image)).

## Kompilierziele

Die Hauptdatei ist das Dokument des Projekts, aber ein Projekt kann mehrere Wurzeldokumente
enthalten (`.tex`-Dateien mit eigenem `\documentclass`), etwa eine lange und eine kurze Fassung
eines Papers. Der Pfeil neben *Kompilieren* listet sie unter **Kompilierziel** auf, die Hauptdatei
ist als *Hauptdatei* markiert. Wer eines wählt, kompiliert und sieht dieses: PDF, SyncTeX
(Doppelklick im PDF, *Diese Zeile im PDF zeigen*), Probleme, PDF-Download und Wortzahl folgen dann
diesem Dokument. Die Wahl gilt nur für Sie und wird in diesem Browser pro Projekt gemerkt; andere
sehen weiter ihre eigene Wahl (standardmäßig die Hauptdatei). Wird die gewählte Datei gelöscht
oder umbenannt, fällt die Ansicht auf die Hauptdatei zurück.

Bei automatischem Kompilieren baut der Server nach jeder Änderung die Hauptdatei und jedes andere
Wurzeldokument, das in den letzten 24 Stunden jemand kompiliert oder angesehen hat. Jede Fassung
kompiliert in einem eigenen Arbeitsverzeichnis, damit sich ihre Hilfsdateien nie mischen.

Kompiliert wird mit `latexmk` unter TeX Live 2026 (vollständig); BibTeX bzw. Biber, makeindex
und weitere Durchläufe laufen also bei Bedarf mit. Jeder Build beginnt im selben
Arbeitsverzeichnis des Projekts, Hilfsdateien bleiben erhalten und spätere Builds sind
schneller. Aus Sicherheitsgründen gilt:

- kein Shell-Escape (`minted`, `\write18` und Ähnliches funktionieren nicht),
- eine `latexmkrc` im Projekt wird ignoriert,
- TeX darf nur Dateien innerhalb des Projekts lesen und schreiben und hat kein Netz,
- der Ordner `sqa-out/` und Namen, die mit `.sqa` beginnen, sind reserviert und werden nicht
  mitkompiliert; kein Datei- oder Ordnername darf mit `-` beginnen; Projekte über 200 MB werden
  gar nicht kompiliert.

## Build-Status und Probleme

Die Plakette neben *Kompilieren* zeigt das Ergebnis – *Kompiliert*, *Fehlgeschlagen*,
*Zeitüberschreitung* oder *Fehler* (der Kompilierdienst selbst ist gescheitert) – mit der Zahl
der Fehler und Warnungen. Ein fehlgeschlagener Build lässt das vorige PDF stehen; der Kopf der
PDF-Spalte nennt den Build, der gerade zu sehen ist. Ein neuer Build behält Zoom und
Scrollposition des PDFs bei, die gerade gelesene Stelle bleibt also im Blick.

Das Feld **Probleme** unter dem Editor listet Fehler, Warnungen und Bad Boxes des letzten Builds,
nach Datei gruppiert und nach Schwere filterbar; ein Klick öffnet die Datei an der Zeile.
Dieselben Meldungen erscheinen am Rand des Editors. *Erster Fehler* (auch das rote Symbol in der
Werkzeugleiste des Editors) springt zum ersten Fehler. Meldungen aus einem TeX-Live-Paket werden der
Projektdatei zugeordnet, die es geladen hat – ohne Zeile.

Der Reiter **Log** zeigt das vollständige Protokoll: zuerst das LaTeX-`.log`, dann die `.blg`
von BibTeX/Biber, dann die Ausgabe von latexmk. Es ist durchsuchbar (Enter: nächster Treffer,
Umschalt+Enter: voriger).

## Wortzahl

*Wörter* in der Werkzeugleiste des Editors zählt mit `texcount` über die Hauptdatei und alles, was sie per
`\input` oder `\include` einbindet: Wörter im Text, in Überschriften und in Bildunterschriften
sowie Formeln im Text und abgesetzte Formeln.

## Downloads

Das Download-Menü bietet

- **PDF des letzten Builds** (des neuesten Builds, der ein PDF erzeugt hat) und
- **Quellen als ZIP**: den Live-Stand aller Dateien, einschließlich generierter wie
  `sqa-refs.bib` – das Archiv lässt sich also anderswo unverändert kompilieren.

Herunterladen darf jede Person mit Zugriff auf das Projekt, auch über einen Leselink.
