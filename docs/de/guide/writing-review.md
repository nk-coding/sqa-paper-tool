# Kommentare, Vorschläge und der Review-Rand

Wer Text im Editor markiert, sieht darüber ein kleines Menü: *Kommentieren*,
*Aussage verknüpfen …* ([Aussagen](./writing-claims)) und *Änderung vorschlagen*, soweit die
Rolle es erlaubt. Kommentieren darf die Rolle Kommentieren; die Rolle Bearbeiten darf alle drei.

Dieselben drei gibt es für eine Textauswahl im **kompilierten PDF**. Der Kommentar wird
trotzdem im Quelltext verankert: Die ausgewählten Wörter werden im LaTeX rund um die Stelle
gesucht, die der Build für sie festhält (die Positionen des Builds, sonst SyncTeX). Zitate,
Verweise und Formeln im Fließtext zwischen diesen Wörtern gehören zur Stelle, und eine Gruppe,
die die Auswahl anschneidet, wird geschlossen (`\emph{multi-agent}`, nicht `\emph{multi`). Danach
öffnet sich die Datei neben dem PDF, und die neue Karte erscheint an dieser Stelle. Während Sie
schreiben, ist die Stelle im PDF markiert. Steht die Auswahl so nicht im Quelltext, etwa eine
Formel, eine Zitatmarke oder eine Kopfzeile, erscheint stattdessen ein Hinweis.

## Der Review-Rand

Kommentare, Aussagen und Vorschläge stehen im **Review-Rand**, einer Spalte rechts neben dem
Editor (wie in Overleaf). Der Sprechblasen-Knopf in der Werkzeugleiste des Editors blendet ihn
ein und aus; seine Zahl zeigt, was in der geöffneten Datei wartet (offene Kommentare und
Vorschläge). Ob der Rand offen ist, merkt sich das Werkzeug pro Projekt.

Der Rand zeigt nur die geöffnete Datei. Jeder Kommentar-Thread, jede Aussage und jeder offene
Vorschlag ist eine Karte auf Höhe ihrer Zeile und scrollt mit dem Text; Scrollen über dem Rand
scrollt den Editor. Würden sich Karten überdecken, rücken sie nach unten, und eine dünne Linie
verbindet jede verschobene Karte mit ihrer Zeile.

- **Fokus**: Ein Klick auf eine Hervorhebung im Text (oder ihren Punkt am Rand der Zeilen)
  öffnet ihre Karte; ein Klick auf eine Karte hebt ihre Passage hervor. Die fokussierte Karte
  zeigt alles (alle Antworten, das Antwortfeld, Belege, die Begründung eines Vorschlags) und
  steht genau auf ihrer Zeile; die anderen Karten machen Platz. Ein Klick in den leeren Rand
  hebt den Fokus auf.
- **Im PDF**: Der fokussierte Kommentar, die Aussage oder der Vorschlag ist auch im kompilierten
  PDF markiert, über den Wörtern der Passage wie eine Textauswahl, und das PDF scrollt dorthin,
  wenn die Passage nicht zu sehen ist (nicht, während Sie das PDF gerade selbst scrollen). Ohne
  Fokus verschwindet die Markierung; im Layout *Quelltext* oder ohne Build mit SyncTeX-Daten wird
  nichts markiert.
- **Vorheriges / nächstes**: Die Pfeile im Kopf des Rands (oder Alt+F9 / Umschalt+Alt+F9 im
  Editor, auch im Kontextmenü) gehen die Einträge durch, die der Filter zeigt, in der Reihenfolge
  des Texts, und springen am Ende an den Anfang; *n/gesamt* zeigt die Stelle. Verwaiste Einträge
  werden übersprungen.
- **Filter** oben: *Alle*, Kommentare, Aussagen, Vorschläge (mit ihrer Anzahl in dieser Datei).
  Erledigte Kommentare sind ausgeblendet; der Augen-Knopf zeigt sie.
- **Neues**: *Kommentieren*, *Aussage verknüpfen …* und *Änderung vorschlagen* im Auswahlmenü
  öffnen eine neue Karte auf Höhe der Auswahl, der Cursor steht schon darin (Esc bricht ab).
- **Verwaiste** Einträge der Datei – ihr Text ist verschwunden – stehen oben angeheftet unter
  *Verwaist (n)* mit ihrem ursprünglichen Wortlaut und *Neu verankern* (siehe
  [Verwaiste Aussagen](./writing-claims#verwaiste-aussagen)).

Den Rand gibt es nur neben dem Quelltext-Editor, nicht neben Bildern oder dem PDF (was im PDF
angelegt wird, öffnet seine Quelldatei).

## Kommentare

*Kommentieren* eröffnet einen neuen Thread zur markierten Passage (Strg+Enter speichert). Die
Passage ist im Editor hervorgehoben. In der fokussierten Karte eine Antwort schreiben und Enter
drücken (Umschalt+Enter beginnt eine neue Zeile); das Häkchen erledigt den Thread, *Wieder
öffnen* holt einen erledigten zurück. Eigene Kommentare lassen sich bearbeiten und löschen; der
Eigentümer darf jeden löschen.

Kommentare bleiben an ihrer Passage, während sich der Text drumherum ändert. Ist die Passage
verschwunden, wandern sie mit dem Wortlaut, auf den sie sich bezogen, nach *Verwaist* (wann das
passiert, steht unter [Verwaiste Aussagen](./writing-claims#verwaiste-aussagen)). Verwaiste
Threads und Threads an einer *ungefähren Position* (gestrichelt unterstrichen) lassen sich wie
dort beschrieben an einer markierten Passage neu verankern oder an Ort und Stelle bestätigen;
bei Threads dürfen das auch Kommentierende.

## Vorschläge

Ein Vorschlag ist eine Änderung, die den Text erst berührt, wenn jemand sie annimmt. Vorschläge
kommen von zwei Seiten:

- **von Ihnen**: Text markieren, *Änderung vorschlagen*, den Ersatztext und optional eine
  Begründung schreiben;
- **vom Projekt-Agenten** im [Chat](./chat) des Projekts, der nur vorschlagen, nie selbst ändern
  kann.

Im Text erscheint ein Vorschlag als nachverfolgte Änderung: die alten Wörter durchgestrichen,
die neuen daneben. Seine Karte zeigt den wortgenauen Diff und wer ihn vorgeschlagen hat. Mit der
Rolle Bearbeiten lässt er sich auf der Karte oder direkt im Text *Annehmen* oder *Ablehnen*; die
fokussierte Karte bietet außerdem *Alle annehmen* für die ganze Gruppe (etwa alles, was eine
Chat-Antwort vorgeschlagen hat): Sie werden der Reihe nach übernommen, beim ersten Vorschlag,
der nicht mehr passt, wird angehalten.

Ein Vorschlag wird nur angewandt, wenn der Text, auf den er sich bezieht, noch genau so dasteht.
Hat jemand die Passage inzwischen geändert, wird der Vorschlag beim Annehmen als **veraltet**
markiert statt angewandt; dann den Agenten erneut fragen oder von Hand ändern. Ein offener
Vorschlag, dessen Passage gewandert oder verschwunden ist, zeigt *Neu verankern* (an einer
ungefähren Position auch *Position bestätigen*): Danach ersetzt er den Text der markierten
Passage, und Annehmen erwartet genau diesen Text (Rolle Bearbeiten).

Die Begründung des Projekt-Agenten zu einem Vorschlag kann Paper zitieren; Gäste über
Freigabelinks und Agent-Tokens sehen seine Vorschläge deshalb ohne Begründung. Begründungen,
die Menschen selbst schreiben, sehen alle.

## Der Projekt-Agent

Der [Chat](./chat) des Projekts (Chat in der Projektleiste) arbeitet mit den Papern und den
Dateien des Projekts. Zusätzlich zu den Paper-Werkzeugen kann der Agent

- die Dateien des Projekts auflisten, lesen und durchsuchen,
- die Meldungen des letzten Builds lesen und kompilieren,
- Aussagen auflisten und Belege an sie hängen,
- Änderungen vorschlagen, die als Vorschläge im Review-Rand ankommen.

Wie jede Chat-Antwort belegt er seine Aussagen mit Quellen. Der Chat steht nur angemeldeten
Mitgliedern zur Verfügung, nicht Gästen über Freigabelinks.

Externe Agenten mit Token arbeiten anders: Mit `projects:write` ändern sie Dateien direkt; jede
Änderung wird dem Token zugeordnet und landet im Git-Verlauf. Siehe
[MCP und REST](../agents/mcp#schreibprojekte); die Werkzeuge beider Agenten beschreibt
[Schreiben: Literatur und Agenten](../develop/writing-agents).
