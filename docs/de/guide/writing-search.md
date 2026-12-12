# Suchen und Ersetzen

Der Editor sucht an zwei Stellen: in der geöffneten Datei und in allen Textdateien des
Projekts. Beide haben dieselben Optionen, und eine Ersetzung ist eine gewöhnliche Änderung, die
alle, die das Projekt geöffnet haben, sofort sehen.

## In der geöffneten Datei

**Strg+F** öffnet die Suchleiste über dem Editor; **Strg+H** (oder **Strg+Alt+F**) öffnet sie
mit dem Ersetzen-Feld. Treffer werden im Text hervorgehoben, die Leiste zeigt „3 von 12“.

| Tasten | Aktion |
|---|---|
| Strg+F | suchen (eine einzeilige Auswahl wird zum Suchtext) |
| Strg+H, Strg+Alt+F | suchen und ersetzen |
| Enter, Umschalt+Enter (im Suchfeld) | nächster / vorheriger Treffer |
| F3 oder Strg+G, Umschalt+F3 oder Strg+Umschalt+G | nächster / vorheriger Treffer |
| Enter (im Ersetzen-Feld) | aktuellen Treffer ersetzen und zum nächsten gehen |
| Strg+Alt+Enter (im Ersetzen-Feld) | alle Treffer der Datei ersetzen |
| Alt+C, Alt+W, Alt+R | Groß-/Kleinschreibung, ganzes Wort, regulärer Ausdruck an/aus |
| Esc | Leiste schließen |

Auf dem Mac gilt Cmd statt Strg. *Alle Treffer auswählen* setzt einen Cursor auf jeden Treffer,
sodass man sie gemeinsam bearbeiten kann. Dateien, die man nur lesen darf (mit der Rolle Lesen
oder Kommentieren, und generierte Dateien wie `sqa-refs.bib`), haben die Suchleiste ohne
Ersetzen-Feld.

## Im ganzen Projekt

**Strg+Umschalt+F** irgendwo im Projekt oder **Suchen & ersetzen** in der Projektleiste öffnet
die Projektsuche in der Seitenleiste. Eine einzeilige Auswahl im Editor wird zum Suchtext. Die
Treffer erscheinen schon beim Tippen, nach Dateien gruppiert mit der gefundenen Zeile; neben dem
Dateinamen steht sein Ordner, und eine Datei lässt sich zuklappen. Ein Klick auf einen Treffer
öffnet die Datei an dieser Stelle. Ändern sich Dateien, werden die Treffer neu geladen;
*Erneut suchen* startet die Suche von vorn.

- **Optionen**: die drei Schalter im Feld – Groß-/Kleinschreibung, ganzes Wort, regulärer
  Ausdruck.
- **Filter**: *Einzuschließende / auszuschließende Dateien* öffnet zwei Felder mit
  kommagetrennten Mustern, etwa `*.tex, sections` zum Einschließen und `*.bib` zum Ausschließen.
  Ein Muster ohne Schrägstrich passt auf einen Namen in jedem Ordner; ein Ordnername schließt
  alles darin ein.
- **Grenzen**: Sehr lange Trefferlisten enden nach den ersten 2000 Treffern („Erste 2000 Treffer
  …; Suche eingrenzen“). Ein regulärer Ausdruck, der zu lange braucht, wird mit einer Meldung
  abgewiesen; dann den Ausdruck vereinfachen.

**Ersetzen** (Rolle Bearbeiten): Das Ersetzen-Feld öffnet der Pfeil links vom Suchfeld; nach
Eingabe der Ersetzung zeigt jeder Treffer den alten Text durchgestrichen und den neuen daneben.

- Die Schaltfläche an einem **Treffer** ersetzt nur diesen.
- Die Schaltfläche an einer **Datei** ersetzt alle Treffer dieser Datei, nach einer Rückfrage mit
  der Anzahl.
- *Alle ersetzen* neben dem Ersetzen-Feld ersetzt alle aufgelisteten Treffer in allen Dateien,
  nach einer Rückfrage („14 Treffer in 3 Dateien durch … ersetzen?“). Solange die Treffer an der
  Grenze abgeschnitten sind, steht es nicht zur Verfügung.

Generierte Dateien wie `sqa-refs.bib` erscheinen in den Treffern als *schreibgeschützt* und
werden beim Ersetzen nie geändert. Hat sich eine Datei zwischen Suche und Ersetzen geändert (weil
jemand weitergeschrieben hat), wird nichts ersetzt: Die Treffer werden neu geladen; prüfen und
erneut versuchen. Kommentare und Aussagen an Text, den die Ersetzung nicht berührt, bleiben, wo
sie sind.

Im Modus „regulärer Ausdruck“ kann die Ersetzung `$&` (der ganze Treffer), `$1`, `$2`, …
(Gruppen), `$$` (ein Dollarzeichen) sowie `\n` und `\t` enthalten. Reguläre Ausdrücke arbeiten
zeilenweise (`^` und `$` markieren Zeilenanfang und -ende).

Gäste über Freigabelinks und Agent-Tokens durchsuchen `sqa-refs.bib` ohne die Einträge
vertraulicher Paper ([Teilen](./writing-sharing#gaste-und-tokens-sind-extern)).

Der Aufbau der Suchleiste folgt dem Such-Panel der Workbench von
[mdeo-cloud](https://github.com/mde-optimiser/mdeo-cloud) (EPL-2.0) und VS Code; er wurde neu
geschrieben, Code wurde nicht übernommen.
