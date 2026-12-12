# Schreibprojekte

Das Manuskript eines Projekts ist ein LaTeX-Dokument, an dem mehrere Personen gemeinsam im
Browser schreiben – ähnlich wie in Overleaf, aber mit der Literatur des Projekts
verbunden: Die Literatur stammt aus den Papern des Projekts, und Sätze im Text lassen sich mit den
Sätzen, Abbildungen und Tabellen der Paper verknüpfen, die sie belegen.

Die Projektliste (`/`, *Projekte* in der Navigationsleiste) zeigt alle Projekte, in denen man
Mitglied ist. *Neues Projekt* fragt nach Titel und Start: einer Vorlage – jede lässt sich so, wie
sie ist, kompilieren und zitiert aus der verwalteten `sqa-refs.bib` – oder *Nur Literatur*:

| Vorlage | Klasse | Dateien |
|---|---|---|
| Artikel | `article` | `main.tex`, `sections/introduction.tex` |
| IEEE-Konferenz | `IEEEtran` (conference) | `main.tex`, `sections/introduction.tex`, Stil `IEEEtran` |
| ACM-Konferenz | `acmart` (sigconf) | `main.tex`, `sections/introduction.tex`, Stil `ACM-Reference-Format` |
| Springer LNCS | `llncs` | `main.tex`, `sections/introduction.tex`, Stil `splncs04` |
| Präsentation | `beamer` | `main.tex`, `sections/introduction.tex` (Folien), Literaturfolie |
| Abschlussarbeit (deutsch) | `scrbook` (KOMA-Script, `babel` ngerman) | `main.tex`, `chapters/einleitung.tex`, Stil `plaindin` |
| Leer | – | keine Dateien |
| Nur Literatur | – | kein Manuskript: nur Paper, Chat und Berichte |

Ein Projekt nur mit Literatur hat weder Dateien noch Kompilieren noch PDF, und seine
Leiste hat weder Dateien noch Suchen noch Git & Verlauf. **Projekteinstellungen → Manuskript →
Manuskript hinzufügen** fügt später eines aus einer Vorlage hinzu.

Das Zeilenmenü bietet *Kopie anlegen* (alle), *Archivieren* / *Wiederherstellen* (Bearbeiten)
und *Löschen* (Eigentümer). Archivierte Projekte erscheinen nur, wenn *Archiviert* angehakt ist.

**Kopie anlegen** (Zeilenmenü oder *Kopie anlegen* in den Projekteinstellungen) erzeugt ein neues
Projekt, das nur einem selbst gehört: alle Dateien mit ihrem aktuellen Text (auch Binärdateien),
Hauptdatei, Engine und Einstellungen, die Paper des Projekts (mit ihrer Markierung *vertraulich*)
und Zitierschlüssel sowie die
Aussagen mit Belegen, Status und letztem Urteil (die Textstelle jeder Aussage wird über ihr
Zitat in der kopierten Datei neu gefunden; Aussagen mit verwaister Stelle bleiben zurück).
Nicht kopiert werden Mitglieder, Freigabelinks, Kommentare, Vorschläge, Builds, Git-Verlauf,
benannte Versionen und Projekt-Chats. Gäste eines Freigabelinks können nicht kopieren.

## Rollen

| Rolle | Darf |
|---|---|
| Lesen | lesen, kompilieren, herunterladen, klonen |
| Kommentieren | zusätzlich kommentieren |
| Bearbeiten | zusätzlich Text und Dateien ändern, Aussagen verknüpfen, Änderungen vorschlagen und annehmen, pushen |
| Eigentümer | zusätzlich Mitglieder verwalten und das Projekt löschen |

Wer ein Projekt anlegt, ist sein Eigentümer. **Teilen & Mitglieder** in der Projektleiste
links listet alle mit ihrer Rolle. Der Eigentümer fügt dort Personen hinzu, indem er
mindestens zwei Buchstaben ihres Namens oder Benutzernamens eingibt (die Suche zeigt höchstens
zehn passende Konten, die noch nicht Mitglied sind, und nichts außer ihren Namen), ändert Rollen
und entfernt Mitglieder; alle anderen sehen die Liste nur lesend. Administratoren haben keinen automatischen Zugriff, sondern sehen ein Projekt nur als
Mitglied. Personen ohne Konto arbeiten über [Freigabelinks](./writing-sharing).

## Der Editor

In einem Projekt ist die Navigationsleiste die Aktivitätsleiste des Projekts (siehe
[Erste Schritte](./getting-started#orientierung)). **Dateien** öffnet die Seitenleiste mit dem
Dateibaum (überschrieben mit dem Projekttitel) und darunter der **Gliederung**; **Suchen &
ersetzen**, **Git & Verlauf** und **Teilen & Mitglieder** öffnen ihre Leisten an derselben Stelle.
Ein erneuter Klick auf das hervorgehobene Symbol blendet die Seitenleiste aus und wieder ein.

Über dem Editor liegt eine schmale Werkzeugleiste: *Kompilieren* mit automatischem Kompilieren,
der Build-Status, *Erster Fehler*, die Anwesenden (Initialen aller anderen, die gerade eine Datei
des Projekts geöffnet haben; der Hinweis nennt die Dateien), die Wortzahl, der
Ansichtsumschalter, der Schalter für die Randspalte und die Downloads.

Die Spalten sind in der Breite veränderbar; das Layout wird pro Projekt gespeichert:

- die **Seitenleiste** der Aktivitätsleiste (Dateien + Gliederung, Suchen, Git & Verlauf,
  Teilen & Mitglieder),
- **Quelltext**: Tabs der geöffneten Dateien mit dem Editor, daneben die **Randspalte** mit
  Kommentaren, Aussagen und Vorschlägen, darunter das Feld *Probleme*,
- **PDF** des letzten Builds.

Projekt umbenennen, Engine, Hauptdatei, automatisches Kompilieren und Rechtschreibprüfung ändern,
Agent-Tokens verwalten, archivieren oder löschen: in den **Projekteinstellungen** (Zahnrad unten
in der Leiste). Literatur und Chat ersetzen Editor und PDF im Hauptbereich; die
geöffneten Dateien bleiben, wie sie sind, und kommen mit **Dateien** zurück.

**Ansicht.** *Quelltext*, *Beides* oder *PDF* blendet die Quelltext- bzw. PDF-Spalte ein oder
aus. Wer in der Ansicht *PDF* eine Datei öffnet, landet in *Beides*; ebenso, wer in der Ansicht
*Quelltext* zu einer Stelle im PDF springt.

**Dateibaum.** Dateien und Ordner anlegen, hochladen (auch per Drag-and-drop auf einen Ordner
oder die freie Fläche; eine `.zip` wird entpackt), umbenennen, per Ziehen auf einen Ordner
verschieben, löschen (nach Rückfrage). Neue Dateien und Ordner werden direkt im Baum benannt, in
der Zeile, in der sie erscheinen; Umbenennen bearbeitet den Namen in seiner Zeile: Enter oder ein
Klick daneben übernimmt ihn, Escape bricht ab; ein Name, den der Server ablehnen würde (oder der
schon vergeben ist), färbt das Feld rot. Eine neue Datei darf als Pfad eingegeben werden
(`sections/intro.tex`). Geöffnete Ordner zeigen eine senkrechte Linie neben ihrem Inhalt; die
Hauptdatei trägt einen Stern. Ein Rechtsklick auf eine Zeile oder die freie Fläche öffnet das
Menü (neue Datei/neuer Ordner, hochladen, Pfad kopieren, herunterladen, als Hauptdatei festlegen,
umbenennen, löschen).

| Taste | Im Dateibaum |
|---|---|
| ↑ / ↓, Pos1 / Ende | Vorige / nächste Zeile, erste / letzte Zeile |
| → / ← | Ordner öffnen, dann hineingehen / schließen, dann zum übergeordneten Ordner |
| Enter, Leertaste | Datei öffnen oder Ordner auf-/zuklappen |
| F2 | Direkt umbenennen |
| Entf | Löschen (mit Rückfrage) |
| Buchstaben | Zur nächsten Zeile springen, die mit ihnen beginnt |

Textdateien (`.tex`, `.bib`,
`.sty`, `.cls`, `.txt`, `.md` und ähnliche, UTF-8) werden zu Live-Dokumenten; alles andere
(Bilder, PDFs, Schriften) wird als Binärdatei gespeichert und, wo möglich, als Vorschau gezeigt.
Generierte Dateien wie `sqa-refs.bib` sind als *Generiert, schreibgeschützt* markiert. Uploads
dürfen höchstens 100 MB groß sein, eine Zip-Datei höchstens 2000 Einträge und entpackt 200 MB
umfassen.

**Tabs.** Mehrere Dateien können gleichzeitig offen sein. Speichern ist nicht nötig: Jede
Eingabe erreicht sofort alle anderen, deren Cursor in ihrer Farbe erscheinen. Ein Tab schließt
mit seinem × oder per Mittelklick; die Reihenfolge lässt sich durch Ziehen ändern.

**Autovervollständigung** bietet Befehle, Umgebungen (mit passendem `\end`), Labels in
`\ref`-artigen Befehlen, Literaturschlüssel in `\cite`-artigen Befehlen (auch nach einem Komma),
Projektdateien in `\input`, `\include` und `\includegraphics` sowie Paketnamen; einen
Zitierschlüssel findet auch ein Wort aus dem Titel des Papers oder ein Autorname. Bleibt die Maus
auf einer Formel stehen, erscheint darüber eine **KaTeX-Vorschau**. **Hover** zeigt das
Projekt-Paper hinter einem Zitierschlüssel (mit einem Link, der es unter Literatur öffnet) und
den Kontext eines `\ref`-Labels. Die Formelvorschau kennt die eigenen
Makros des Projekts: `\newcommand` (auch mit optionalem Argument und dessen Vorgabe,
`\newcommand{\vect}[2][x]{…}`), `\renewcommand`, `\DeclareMathOperator` und einfache
`\def\name{…}` bzw. `\def\name#1#2{…}`.

**Mathematische Symbole.** Die Schaltfläche *Σ* in der Tableiste öffnet eine Palette mit
griechischen Buchstaben, Operatoren, Relationen, Pfeilen und weiteren Symbolen. Ein Klick fügt
den Befehl an der Cursorposition ein, außerhalb einer Formel in `$…$` eingeschlossen; Befehle mit
Argumenten (`\frac`, `\sqrt`, `\mathbb`, …) kommen mit Feldern, zwischen denen Tab wechselt.

**Bilder.** Ein eingefügtes Bild (etwa ein Screenshot) oder eine in eine `.tex`-Datei gezogene
Bilddatei wird unter einem freien Namen nach `figures/` hochgeladen (`figures/plot.png`,
`figures/plot-2.png`, …; Bilder aus der Zwischenablage heißen `figure`), und eine
`figure`-Umgebung mit `\includegraphics[width=\linewidth]{…}`, leerem `\caption{}` (dort steht
danach der Cursor) und `\label{fig:…}` wird eingefügt. PNG, JPEG und PDF bleiben, wie sie sind;
GIF, WebP, SVG und andere Formate werden zu PNG. Nur für Bearbeitende. Kopierter Text, der ein
Bild von sich selbst mitbringt (etwa aus Word), wird als Text eingefügt.

**Rechtschreibprüfung** ist aus, solange das Projekt sie nicht einschaltet: Projekteinstellung
*Rechtschreibprüfung* = Englisch oder Deutsch. Der Server prüft die Wörter (Hunspell-Wörterbücher
`en_US` und `de_DE_frami`); unbekannte Wörter werden blau gewellt unterstrichen. Geprüft wird
nur Fließtext: Befehlsnamen, Formeln, Kommentare, die Argumente von `\cite`, `\ref`, `\label`,
`\begin`/`\end`, `\usepackage`, `\includegraphics`, URLs und Ähnlichem, Verbatim-artige
Umgebungen, Akronyme (`BERT`, `GPUs`) und Binnenmajuskeln (`iPhone`) werden übersprungen. Mit dem
Cursor auf einem markierten Wort zeigt **Strg+.** (oder die Glühbirne) Vorschläge und
*„…“ zum Projektwörterbuch hinzufügen*; das Projektwörterbuch (Bearbeitende fügen Wörter hinzu)
gilt für alle im Projekt.

**BibTeX-Dateien** (`.bib`) werden hervorgehoben (Eintragstypen, Schlüssel, Feldnamen, Werte,
`@string`, `@comment`), jeder Eintrag lässt sich einklappen, `@` vervollständigt Eintragstypen
(mit ihren Pflichtfeldern) und am Anfang eines Felds dessen Namen. Der Hover über einem
Eintragsschlüssel zeigt, ob das Projekt ihn einem seiner Paper zugeordnet hat (über DOI,
arXiv-ID oder Titel) oder nicht. Die generierte `sqa-refs.bib` bleibt schreibgeschützt.

**Gliederung.** Abschnitte, Abbildungen und Tabellen des ganzen Dokuments in Lesereihenfolge,
ausgehend von der Hauptdatei, `\input`/`\include` an Ort und Stelle aufgelöst. Ein Klick springt
in den Quelltext; der Abschnitt unter dem Cursor ist hervorgehoben. **Strg+Umschalt+O** listet
Abschnitte, Abbildungen und Tabellen der offenen Datei zum Anspringen auf.

## Zitieren per Drag & Drop

Ein Stück Literatur lässt sich in eine `.tex`-Datei ziehen und dort zitieren, wo es hingehört:

- **Was sich ziehen lässt**: eine Zeile der Strukturliste im Reader (ein Abschnitt der
  Gliederung, eine Abbildung, eine Tabelle, eine Formel; nicht die Literaturliste des Papers
  selbst), ein Treffer der Suche in der Literatur oder eine Textauswahl im PDF (ihr Satz wird beim
  Ablegen anhand des Texts gesucht).
- **Zum Editor kommen**: Der Reader ersetzt das Manuskript im Hauptbereich. Den Zug kurz über
  **Dateien** (oder Suche) in der Aktivitätsleiste halten: Das Manuskript öffnet sich, und der Zug
  geht weiter. Ein schmaler Strich im Editor zeigt, wo das Element landet.
- **Ablegen**: Das Paper bekommt seinen Zitierschlüssel (ein Schlüssel aus der eigenen `.bib`
  bleibt; sonst kommt er aus `sqa-refs.bib`), und `\cite{key}` wird an der Stelle eingefügt, nach
  einem Wort mit Tilde (`Wort~\cite{key}`). Direkt hinter (oder in) einem vorhandenen `\cite{…}`
  abgelegt, wird der Schlüssel dort angehängt statt eines zweiten Befehls. Der Satz drumherum wird
  zur [Aussage](./writing-claims) mit dem gezogenen Element als Beleg; deckt schon eine Aussage
  die Stelle ab, kommt das Element zu ihren Belegen. Eine kurze Meldung unten im Editor bestätigt,
  was passiert ist.
- **Alt+Ablegen** fügt ein Zitat des Elements mit anschließendem Zitierbefehl ein: `\enquote{…}`,
  wenn das Projekt `csquotes` lädt, sonst ``` ``…'' ```, mit maskierten LaTeX-Sonderzeichen und
  höchstens 400 Zeichen (längerer Text endet auf `\ldots`).
- **Rückgängig**: Ein **Strg+Z** nimmt den eingefügten Text zurück (die Aussage bleibt und lässt
  sich im Review-Rand löschen).
- **Aussage-Karten**: Ein Element auf einer Aussage-Karte im Review-Rand abgelegt, kommt zu deren
  Belegen.

Ziehen und Ablegen können nur Personen, die das Manuskript bearbeiten dürfen (Lesende und
Kommentierende nicht; Gäste über Freigabelinks sehen den Reader nicht). Elemente vertraulicher
Paper ziehen Mitglieder wie jedes andere; Agent-Tokens und Gäste erreichen sie nie. Agenten tun
dasselbe mit dem [Werkzeug `cite_item`](../agents/mcp).

## SyncTeX: zwischen Quelltext und PDF

- **Quelltext → PDF**: **Strg+Alt+Enter** (Mac: Cmd+Alt+Enter) oder ein Klick auf das kleine `›`
  am Rand der Cursorzeile. Das PDF scrollt dorthin und hebt die Zeile hervor.
- **PDF → Quelltext**: **Doppelklick** ins PDF. Die Datei öffnet sich an dieser Zeile; die Spalte
  wird anhand der Wörter rund um den Klick bestimmt.

Beides braucht einen Build mit SyncTeX-Daten (jeder erfolgreiche Build hat sie).

## Zurück und vorwärts

Die beiden Pfeile links in der oberen Leiste, neben dem Projektnamen, gehen wie in VS Code durch
die Stellen zurück und vorwärts, die Sie im Projekt besucht haben: Paper und Elemente im
Literatur-Reader, Aussagen prüfen, Chats und im Editor die Datei und Zeile, an der Sie waren.
Ein Sprung merkt sich eine Stelle: ein zitiertes Paper aus dem Editor öffnen, die Gliederung, SyncTeX in beide
Richtungen (auch die PDF-Seite), ein Suchtreffer, ein Problem, ein Kommentar oder eine Aussage
aus dem Prüfrand, *Im Editor öffnen* beim Prüfen und ein Cursorsprung um mehr als zehn Zeilen oder
in eine andere Datei. Tippen und kleine Bewegungen nicht. Tasten: **Alt+←** / **Alt+→** (Mac:
**Ctrl+-** / **Ctrl+Umschalt+-**) und die Zurück-/Vorwärts-Tasten der Maus. Die Zurück-Taste des
Browsers geht weiterhin durch die Seiten; der Verlauf gilt für den Browser-Tab und beginnt nach
einem Neuladen von vorn.

## Tastenkürzel

| Tasten | Aktion |
|---|---|
| Strg+S, Strg+Enter | kompilieren (überall im Editor) |
| Strg+Alt+Enter | Cursorzeile im PDF zeigen |
| Strg+B, Strg+I | Auswahl in `\textbf{}` / `\textit{}` einschließen |
| Strg+/ | Zeilen aus- bzw. einkommentieren |
| Strg+Leertaste | Vervollständigungsliste öffnen |
| Tab, Umschalt+Tab | einrücken / ausrücken; in einem eingefügten Snippet: nächstes / voriges Feld |
| Strg+Umschalt+[, Strg+Umschalt+] | Abschnitt, Umgebung oder BibTeX-Eintrag am Cursor ein- / ausklappen |
| Alt+↑, Alt+↓ | Zeile(n) nach oben / unten verschieben |
| Umschalt+Alt+↑, Umschalt+Alt+↓ | Zeile(n) nach oben / unten kopieren |
| Strg+Umschalt+K | Zeile(n) löschen |
| Strg+D | nächstes Vorkommen der Auswahl mit auswählen |
| Strg+Z, Strg+Umschalt+Z | eigene Änderungen rückgängig machen/wiederherstellen (nicht die anderer) |
| Strg+F, Strg+H | in der Datei suchen / ersetzen ([Suchen und Ersetzen](./writing-search)) |
| Strg+Umschalt+F | im ganzen Projekt suchen |
| Alt+←, Alt+→ | zurück / vorwärts ([Zurück und vorwärts](#zuruck-und-vorwarts); Mac: Ctrl+-, Ctrl+Umschalt+-) |

Auf dem Mac gilt Cmd statt Strg (Einklappen: Cmd+Alt+[ / ]). In `.tex`-Dateien ist Strg+I
kursiv, nicht *Vorschläge anzeigen* (dafür Strg+Leertaste). Das `}` von `\begin{name}` fügt
darunter das passende `\end{name}` ein, sofern es nicht schon folgt. Zeilen `% region` …
`% endregion` lassen sich wie eine Umgebung einklappen. Strg+. öffnet die Schnellkorrekturen
einer Rechtschreibmarkierung.

## Weiter

- [Suchen und Ersetzen](./writing-search)
- [Kompilieren und Downloads](./writing-compile)
- [Literatur](./writing-references) und [Aussagen](./writing-claims)
- [Kommentare, Vorschläge und Projekt-Chat](./writing-review)
- [Teilen, Git und Verlauf](./writing-sharing)
- Externe Agenten lesen und bearbeiten Projekte mit einem Token: [MCP und REST](../agents/mcp#schreibprojekte).
- Wie Projekt-Agent und Agenten-Werkzeuge arbeiten: [Schreiben: Literatur und Agenten](../develop/writing-agents).
