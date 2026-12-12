# Teilen, Git und Verlauf

## Freigabelinks

**Teilen & Mitglieder** in der Projektleiste zeigt die Mitglieder und – für Mitglieder mit der
Rolle Bearbeiten oder Eigentümer – die Freigabelinks: Links, die ohne Konto funktionieren:

| Link | Gäste dürfen |
|---|---|
| **Lesen** | lesen, kompilieren, PDF und ZIP herunterladen, `git clone`/`fetch` |
| **Bearbeiten** | zusätzlich bearbeiten, kommentieren, Änderungen vorschlagen und annehmen, `git push` |

Ein Link bekommt eine Bezeichnung (für wen?) und auf Wunsch eine Gültigkeit in Tagen. Link und
zugehörige Git-Clone-URL werden **einmal** angezeigt; gespeichert wird nur ein Hash. Die Liste
zeigt, wann jeder Link erstellt, zuletzt genutzt wurde und wann er abläuft.

Wer als Gast den Link (`/s/…`) öffnet, gibt einmal einen Namen an; andere sehen ihn neben dem
Cursor und an den Kommentaren des Gastes. Angemeldete Personen, die einen Link öffnen, erscheinen
mit ihrem Kontonamen, und Mitglieder behalten ihre eigene Rolle. Die Leiste eines Gastes hat nur
**Dateien**, **Suchen & ersetzen** und **Literatur** (ohne die vertraulichen Paper des
Projekts): keinen Chat, keinen Verlauf, keine Mitglieder, Freigabelinks oder Einstellungen. Jeder Zugriff über einen
Freigabelink wird im Audit-Log festgehalten.

**Widerrufen** beendet einen Link: Jede neue Anfrage damit wird sofort abgewiesen, und offene
Browser-Tabs verlieren ihre Live-Verbindungen sofort (spätestens nach etwa 30 Sekunden). Dasselbe
gilt, wenn ein Mitglied entfernt wird; sinkt die Rolle eines Mitglieds unter Bearbeiten, kann es
weiter lesen, seine Änderungen werden aber ohne Neuladen nicht mehr angenommen.

### Gäste und Tokens sind extern

Gäste über Freigabelinks und [Agent-Tokens](./agent-tokens) gelten als **außerhalb der
Plattform**, wie ein externer Agent, auch bei einem Bearbeiten-Link:

- **Vertrauliche Paper sind für Gäste unsichtbar** (Agenten-Tokens sehen sie seit 2026-12-11 in
  begrenzten Auszügen, [Agenten-Tokens](./agent-tokens); alles Übrige in dieser Liste gilt für
  beide): Gäste können keines zur Literatur hinzufügen,
  keines als Beleg sehen oder anhängen und keines in der Projektsuche finden. Sie lesen
  `sqa-refs.bib` ohne die Einträge vertraulicher Paper (ein Kommentar am Anfang nennt, wie viele
  fehlen); die Live-Datei wird für sie im Editor nicht geöffnet, sie bekommen diese gefilterte
  Kopie.
- **Kein Papertext über Aussagen**: Sie sehen den Status einer Aussage und ihre Belege als
  Adressen und Seitenpositionen, aber weder den Text der Items noch das Urteil, und können weder
  *Gegen die Belege prüfen* noch *Belege vorschlagen* ausführen
  ([Aussagen](./writing-claims#gaste-und-agent-tokens)).
- **Downloads** (ZIP) eines Gastes oder Tokens lassen vertrauliche Paper aus `sqa-refs.bib`
  weg. Kompiliert wird in der Plattform immer mit der vollständigen Datei; das PDF ist also für
  alle gleich.

## Git

Jedes Projekt ist zugleich ein Git-Repository. Man kann es klonen, lokal arbeiten und zurückpushen.

**Klone verlassen die Plattform.** Jeder Git-Clone, auch von Mitgliedern, enthält `sqa-refs.bib`
ohne die Einträge vertraulicher Paper und `.sqa/claims.json` ohne deren Belege. Eine so gepushte
Datei entfernt nichts: Weggelassene Einträge und Belege bleiben im Projekt. Klone und
ZIP-Downloads enthalten nur die eigenen Dateien des Projekts: Die PDFs der Literatur, ob
vertraulich oder nicht, bleiben in der Plattform und sind nie Teil davon.

**Clone-URLs** (der Reiter Verlauf und der Teilen-Dialog zeigen sie):

- Mitglieder: `https://<host>/git/<slug>.git`. Benutzername = der eigene Benutzername, Passwort =
  ein [Agent-Token](./agent-tokens) mit dem Scope `git`. Bearbeiten und Eigentümer dürfen pushen,
  Lesen und Kommentieren nur holen.
- Freigabelinks: `https://<host>/git/s/<Freigabe-Token>/<slug>.git` braucht kein Passwort;
  alternativ die einfache URL mit Benutzername `share` und dem Freigabe-Token als Passwort.
  Leselinks holen, Bearbeitungslinks pushen.

**Das Repository folgt dem Live-Text.** Das Werkzeug committet den Live-Stand etwa zwei Minuten
nach der ersten Änderung, die noch nicht in Git ist, und immer unmittelbar vor einem Clone oder
Fetch – man bekommt also den neuesten Text. Autoren der Commits sind die Mitglieder, deren
Änderungen enthalten sind (weitere als `Co-authored-by`); Änderungen von Gästen werden ohne
eigenen Namen committet.

**Regeln für Pushes.**

- Nur `main` und nur Fast-Forward: Hat sich das Projekt seit dem letzten Fetch geändert, erst
  `git pull`, dann pushen.
- `main` kann nicht gelöscht werden; Dateien über 20 MB und Projekte über 200 MB werden abgewiesen.
- Gepushte Änderungen an generierten Dateien (`sqa-refs.bib`) werden ignoriert, ebenso Symlinks
  und Submodule.
- Neue Textdateien (nach Name und UTF-8-Inhalt) werden Live-Dokumente, alles andere Binärdateien.
  Löschen und Umbenennen werden übernommen.

**Zusammenführen mit Live-Änderungen.** Während man lokal arbeitet, schreiben andere vielleicht
im Browser weiter. Nach einem Push führt das Werkzeug die Änderungen dreiseitig mit dem Live-Text
zusammen, wie `git merge`: Änderungen an verschiedenen Stellen bleiben alle erhalten. Wo man
selbst und jemand im Browser dieselben Zeilen unterschiedlich geändert haben, **gewinnt die
gepushte Fassung**; alle, die das Projekt geöffnet haben, sehen eine
Warnleiste mit den betroffenen Dateien (ein Klick öffnet die Datei), also diese Stellen nach dem
Push prüfen. Der zusammengeführte Stand wird danach
auf den Push committet („Merge live edits into push …“) – nach dem Pushen also `git pull`.
Kommentare und Aussagen werden nach jedem Push neu verankert.

### Aussagen in Git

Das Repository enthält `.sqa/claims.json`, die Aussagen des Projekts: ID, Art, Zitierschlüssel,
Notiz, Status, die verankerte Passage (Pfad, Wortlaut, je 32 Zeichen davor und danach, Position)
und die Adressen der Belege. Die Datei darf bearbeitet und gepusht werden:

- Aussagen werden über `id` zugeordnet. Eine neue ID legt eine Aussage an; ihre Passage wird über
  den Wortlaut in der angegebenen Datei gesucht (wird er nicht gefunden, entfällt die Aussage).
  Ein geänderter Wortlaut oder Pfad verschiebt die Aussage.
- Art, Zitierschlüssel, Notiz und Belege folgen der Datei. Beleg-Adressen, die kein Item eines
  analysierten Papers des Projekts bezeichnen, werden übersprungen.
- `status` wird ignoriert: Urteile kommen nur aus der Prüfung.
- Eine Aussage, die in der Datei fehlt, **bleibt erhalten**. Zum Löschen ihre ID in `"deleted"`
  eintragen.

## Verlauf, Versionen und Wiederherstellen

**Git & Verlauf** in der Projektleiste zeigt die Clone-URL, ob Änderungen noch
nicht in Git sind, die benannten Versionen und die Commits mit Autoren und geänderten Dateien.
Ein Klick auf eine Datei zeigt ihren Diff.

- **Version benennen** (Rolle Bearbeiten) committet den Live-Stand sofort und markiert ihn in Git
  als `v/<n>` mit der eigenen Bezeichnung.
- **Wiederherstellen** einer einzelnen Datei aus einem Commit oder *Alle Dateien dieses Commits
  wiederherstellen* (zum Bestätigen zweimal klicken). Eine Wiederherstellung ist eine neue
  Änderung obendrauf: Nichts geht verloren, der Verlauf behält alles. Wird ein ganzer Commit
  wiederhergestellt, werden auch Dateien gelöscht, die es damals nicht gab; generierte Dateien
  und `.sqa/claims.json` werden nicht wiederhergestellt. Kommentare und Aussagen werden danach
  neu verankert.
