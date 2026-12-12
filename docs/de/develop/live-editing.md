# Gemeinsames Bearbeiten

Schreibprojekte werden von mehreren Personen gleichzeitig bearbeitet. Die maßgebliche Fassung
jeder Textdatei ist ein **Yjs-Dokument in Postgres**; Git, Kompilieren und Downloads sind
Projektionen davon. Code: `backend/src/sqa_papers/ydocs/`, `api/routes/ydoc_ws.py`,
`frontend/src/lib/collab/`.

```
 Browser: Monaco + y-monaco ── y-websocket ───────▶ Raum (pycrdt-Doc, je Datei und Prozess)
                                                      │ append                ▲ LISTEN ydoc
 Agenten, Git-Push, Wiederherstellen, sqa-refs.bib ─ ydocs.service ─▶ ydoc_updates ── NOTIFY ydoc '<file>:<id>'
```

## Speicherung

- Ein `Y.Doc` pro Textdatei mit genau einem Wurzel-`Y.Text` namens `content`. Binärdateien
  (Bilder, PDFs, Schriften) sind Blobs, kein CRDT.
- Jede Änderung ist eine Zeile in `ydoc_updates` (das Yjs-Update plus `origin` =
  `user|guest|agent|token|git|system` und der Nutzer, das Token bzw. der Freigabelink dahinter).
  Dieselbe Anweisung markiert das Projekt als geändert (`projects.dirty_at`, das der
  [Git-Snapshot](./git-bridge) auswertet), seine Quellen als geändert
  (`projects.sources_changed_at`, `autobuild_since`, die der
  [automatische Build](./compile#automatische-builds) auswertet) und ruft
  `pg_notify('ydoc', '<file_id>:<update_id>')`
  auf; Postgres stellt die Benachrichtigung beim Commit zu.
- **Kompaktierung** fasst die Updates einer Datei in `ydoc_snapshots` zusammen und löscht die
  zusammengefassten Zeilen in derselben Transaktion – nach 200 offenen Updates und beim Entladen
  eines Raums. Schreibende halten bis zum Commit eine *geteilte* Advisory-Sperre je Datei; die
  Kompaktierung braucht die *exklusive* und lässt aus, wenn sie belegt ist. Läuft sie, sind also
  alle vergebenen Update-IDs der Datei committet, und spätere Updates bekommen höhere IDs. Lesende
  laden Snapshot und spätere Updates in einer Anweisung (ein MVCC-Snapshot).

## Räume

Ein Raum ist das `Doc` einer geöffneten Datei im Speicher eines API-Prozesses
(`ydocs/rooms.py`) und bedient `GET /api/projects/{project_id}/ws/{file_id}` mit dem
y-websocket-Protokoll (Sync-Schritt 1/2, Updates, Awareness).

- Ein Client-Update wird auf den Raum angewandt; gespeichert wird nur der für den Raum neue Teil,
  mit dem `Actor` des Clients, bevor die nächste Nachricht dieses Clients verarbeitet wird.
  Scheitert das Speichern, schließt der Raum alle Clients; deren Provider verbinden sich neu und
  senden erneut, was dem Server fehlt.
- Eine `LISTEN ydoc`-Verbindung pro Prozess speist anderswo geschriebene Updates (andere
  Replikate, Worker, `ydocs.service`) in offene Räume ein. Eigene IDs überspringt ein Raum; ein
  Update zweimal anzuwenden ist ohnehin wirkungslos. Fehlt eine Zeile (inzwischen kompaktiert)
  oder verbindet sich der Listener neu, lädt der Raum den vollständigen Stand.
- Weil CRDT-Updates kommutieren, dürfen beliebig viele API-Replikate und der Worker schreiben;
  Sticky-Routing ist unnötig. Auch die Anwesenheit (Awareness) reicht über Replikate, siehe
  [Anwesenheit](#anwesenheit).
- Ein Raum ohne Clients wird nach 30 s entladen (und kompaktiert). Ein Client, der mehr als 2000
  Nachrichten zurückliegt, wird getrennt und verbindet sich neu.

**Grenzen pro Socket.** Eine Nachricht über 2 MB (`MAX_MESSAGE_BYTES`) schließt ihren Socket mit
**4413**. Jeder Socket wird über einen Token-Bucket gedrosselt (50 Nachrichten/s, Burst 200; eine
Nachricht kostet 1 plus ihre Größe in 64-KiB-Blöcken): Über der Rate liest der Server diesen
Socket einfach langsamer. Eine Nachricht, die der Raum nicht dekodieren kann (abgeschnittener
Frame, unsinniger State-Vektor, Update oder Awareness), schließt **nur ihren Absender** mit
**4400**; pycrdt wendet ein Update ganz oder gar nicht an, Raum und übrige Clients laufen also
unverändert weiter. Nur ein Fehler des Raums selbst (Speichern) schließt weiterhin alle Clients.

**Rollen.** Der Socket wird wie REST autorisiert (`projects.access.viewer_for_ws`: Session-Cookie,
`?share=` + `?guest=` oder ein Bearer-Token). Lesen und Kommentieren synchronisieren und zeigen
Anwesenheit, ihre Dokument-Updates werden aber verworfen; generierte Dateien sind für alle Clients
schreibgeschützt. Der Server nimmt den Socket an und schließt ihn dann mit **4401** (kein Zugriff),
**4403** (ein Agent-Token oder Gast über Freigabelink verlangt die generierte `sqa-refs.bib`) oder
**4404** (keine Textdatei des Projekts): Browser sehen Close-Codes erst nach dem Handshake, und
y-websocket versucht es bei 4400–4499 nicht erneut. Die Live-`sqa-refs.bib` führt vertrauliche
Paper auf, deshalb betreten Tokens und Gäste ihren Raum nie; sie lesen die gefilterte Kopie über
`GET …/files/{id}/raw`, und genau die lädt der Editor für Gäste.

**Erneute Prüfung.** Der Zugriff wird nicht nur beim Öffnen geprüft
(`projects.access.recheck`, ohne Audit): bei internen `access`-Projektereignissen (Freigabelink
widerrufen, Mitglied entfernt oder Rolle geändert) und alle 30 s (`events.RECHECK_SECONDS`).
Verlorener Zugriff (widerrufener Link oder Token, entfernte Mitgliedschaft, beendete Sitzung)
schließt den Socket mit **4401**; eine Rolle unter Bearbeiter macht den Socket schreibgeschützt,
Bearbeiter macht ihn wieder beschreibbar, ohne Neuverbindung. Scheitert die Datenbankabfrage,
bleibt der Socket offen; die nächste Prüfung entscheidet.

**Rückgängig** nutzt einen `Y.UndoManager`, der nur den Ursprung dieses Editors verfolgt
(`frontend/src/components/editor/monaco/undo.ts`), und macht damit nur eigene Änderungen
rückgängig.

**Wartet nie auf einen Compile.** Eine Datei öffnen (Raum laden), eine Änderung speichern (Append,
das auch `sources_changed_at` der Projektzeile setzt) und ein Projekt öffnen (`request_if_stale`
der Build-Liste) müssen fertig werden, während ein Compile desselben Projekts läuft. Darum ist über
den Aufruf des Compile-Dienstes keine Transaktion offen: der automatische Build committet seine
Übernahme, bevor er kompiliert, `builds.service` entscheidet unter der Advisory-Sperre
`builds:<project>` in einer kurzen Transaktion und kompiliert ohne Verbindung, und eine zweite
Anfrage für einen laufenden Build fragt periodisch nach, statt auf eine Sperre zu warten
([Kompilierdienst](./compile)). Wächter: `test_ydocs_a_running_compile_never_blocks_joining_a_document.py`
(ein angehaltener Fake-Compiler; Öffnen, Beitreten und Append jeweils in unter 2 s).

## Anwesenheit

Zwei Ebenen, beide unabhängig davon, mit welchem API-Replikat ein Browser verbunden ist.

**Cursor (Awareness)** laufen innerhalb des Raums einer Datei als y-websocket-Awareness-Nachrichten
und zwischen Prozessen als `NOTIFY yawareness '{"f": file_id, "o": origin, "u": base64(update)}'`
(`ydocs/relay.py`, `RoomManager` in `ydocs/rooms.py`). `origin` ist eine Zufalls-ID pro
Raumverwaltung (eine pro Prozess und Event-Loop), so überspringt ein Prozess seine eigenen
Benachrichtigungen; die vorhandene `LISTEN`-Verbindung der Räume hört auch auf `yawareness` und
wendet die Updates der anderen auf den offenen Raum an, der sie an seine Clients verteilt.

- **Drossel.** Pro Client höchstens ein weitergeleitetes Update alle 100 ms (`relay.INTERVAL`);
  Änderungen dazwischen werden zusammengefasst: Das Update wird erst beim Senden kodiert und trägt
  so den neuesten Stand.
- **Größe.** Postgres erlaubt NOTIFY-Payloads unter 8000 Byte; eine Relay-Payload über 7900 Byte
  wird verworfen (geloggt), nie aufgeteilt. Ein Cursor-Zustand hat wenige hundert Byte.
- **Späte Teilnehmer.** Ein in einem Prozess neu angelegter Raum sendet `{"f", "o", "q": 1}`; die
  anderen Prozesse antworten mit den aktuellen Zuständen ihrer Clients. Eine Neuverbindung des
  Listeners macht dasselbe für jeden Raum.
- **Verlassen und tote Prozesse.** Das Entfernen eines Clients wird wie jede Änderung
  weitergeleitet. Weitergeleitete Zustände, die 45 s nicht erneuert wurden (Browser erneuern alle
  15 s), fallen weg; Cursor eines abgestürzten Replikats verschwinden so.

**Projekt-Anwesenheit** (wer welche Datei des Projekts offen hat; die Avatare im Editorkopf) ist
das Projektereignis `presence`, `{users: [{key, name, color, file_id}], total}`
(`ydocs/presence.py`):

- Jeder Dokument-Websocket hat eine Zeile in `project_presence` (Unlogged-Tabelle): geschrieben
  beim Beitreten, gelöscht beim Verlassen, `color` folgt `user.color` aus der Awareness (nur
  `#rgb`…`#rrggbbaa`). Jede Änderung veröffentlicht die ganze Liste (höchstens 30 Einträge nach
  Namen sortiert; `total` zählt alle), so bleiben Payloads weit unter der NOTIFY-Grenze.
- **Datenschutz.** `key` ist eine Zufalls-ID pro Verbindung, nie eine Nutzer-ID; Mitglieder,
  Gäste und Tokens bekommen dieselbe Liste. `name` ist der Name, den der Server der Verbindung
  gibt (Anzeigename des Nutzers, Gastname eines Freigabelink-Gasts), nicht der aus der Awareness
  des Browsers: Niemand kann als jemand anderes erscheinen. `file_id` ist null, sobald die Datei
  gelöscht wurde.
- **Ablauf.** Der Prozess mit dem Socket frischt seine Zeilen alle 15 s auf (und legt
  verschwundene neu an, etwa wenn ein Datenbankabsturz die Unlogged-Tabelle geleert hat). Zeilen
  ohne Herzschlag seit 45 s sind sofort unsichtbar und werden beim nächsten Durchlauf irgendeines
  Prozesses mit Event-Hub gelöscht, der dann die kürzere Liste veröffentlicht.
- **Momentaufnahme.** Jeder SSE-Stream beginnt mit einem `presence`-Frame mit der aktuellen Liste
  und folgt dann den Ereignissen.

Wächter: `test_ydocs_awareness_reaches_browsers_on_another_api_process.py` (zwei App-Instanzen
auf einer Datenbank) und `test_projects_presence_shows_guests_by_name_and_never_user_ids.py`.

## Schreiben auf dem Server

Agenten, Git-Pushes, Wiederherstellungen und die verwaltete `sqa-refs.bib` schreiben über
`ydocs.service`:

- `replace_text(file, new_text)` vergleicht den aktuellen Text mit dem Ziel per
  diff-match-patch (semantische Bereinigung) und wendet das Ergebnis als Einfügungen und
  Löschungen in **einer** Transaktion an. Unberührte Zeichen behalten ihre CRDT-Identität;
  Anker, Kommentare, Aussagen und gleichzeitige Browser-Änderungen überstehen so auch ein
  „ersetze die ganze Datei“.
- `apply_edits(file, [(start, end, text)], expect={start: alt})` wendet exakte Änderungen an und
  verweigert (`ValueError`), wenn der Text an einer Stelle nicht mehr dem entspricht, was der
  Aufrufer gesehen hat – so wird ein [Vorschlag](../guide/writing-review#vorschlage) *veraltet*,
  statt etwas zu überschreiben.
- Schreibende auf dem Server werden je Datei über eine transaktionsweite Advisory-Sperre
  serialisiert: Zwei gleichzeitige „ersetze durch X“ dürfen X nicht zweimal einfügen.

Offsets sind auf dem Server Python-String-Offsets (Codepoints); pycrdt indiziert `Text` in
UTF-8-Bytes, `ydocs.text` rechnet um. Der Browser arbeitet mit UTF-16-Offsets und tauscht
Positionen deshalb als Yjs-`RelativePosition` aus, nie als Zahlen.

## RelativePosition-Austausch (pycrdt-Umgehung)

Anker speichern Yjs-`RelativePosition`-Bytes, die beide Seiten identisch lesen und schreiben
müssen (`ydocs/positions.py` ⇄ `frontend/src/lib/collab/relpos.ts`). pycrdts eigene
`sticky_index`/`get_index` mischen innerhalb eines Items UTF-8-Byte- und UTF-16-Offsets (falsche
Positionen nach jedem Nicht-ASCII-Zeichen) und brechen am Textende ab; sie werden daher nicht
verwendet. Stattdessen:

- **Kodieren**: In einer Wegwerf-Kopie des Dokuments ein Sondenzeichen (Private-Use-Bereich) am
  Offset einfügen, aus dem entstehenden Update die IDs der Nachbarzeichen lesen (`origin` = links,
  `rightOrigin` = rechts) und genau die Bytes schreiben, die Yjs' `encodeRelativePosition`
  schreibt: `00 <client> <clock> <assoc>` bzw. `01 "content" <assoc>` an Anfang/Ende des Textes.
- **Dekodieren**: Ein von Hand gebautes Sonden-Item, dessen `origin` das referenzierte Zeichen
  ist, in eine Kopie integrieren und sehen, wo es landet; eine Sonde der kleinsten freien
  Client-ID sortiert sich direkt hinter ihren Ursprung. Gelöschte Ziele lösen sich zu ihrer
  früheren Stelle auf.

`assoc` folgt Yjs: `0` haftet am Zeichen rechts des Offsets (Bereichsanfang), `-1` am Zeichen
links davon (Bereichsende). Wächter: `test_anchors_relative_positions_match_yjs.py` (Byteformat
gegen Yjs) und `relposFollowsEdits.test.ts` (Browserseite).

## Projektereignisse

Alles, was kein Text ist, läuft als **Projektereignis**: `NOTIFY project_events '<json>'`, an den
Browser über `GET /api/projects/{id}/events` (SSE) als `files`, `build`, `comments`, `claims`,
`suggestions`, `refs`, `git`, `members`, `project`, `presence` ([Anwesenheit](#anwesenheit)),
mit Keep-alive alle 20 s (`projects/events.py`).

- **Ein `LISTEN` pro Prozess.** Ein Hub pro Event-Loop hält die einzige
  `LISTEN project_events`-Verbindung und verteilt Ereignisse auf Warteschlangen der Abonnenten im
  Speicher; er startet mit dem ersten Abonnenten und endet mit dem letzten. Ein Abonnent, der mehr
  als 500 Ereignisse zurückliegt, wird getrennt (der Browser verbindet sich neu und lädt nach).
  Nach einer Neuverbindung des Listeners bekommt jeder Abonnent ein künstliches
  `access`-Ereignis, da Benachrichtigungen verloren sein können.
- **Obergrenzen.** Höchstens 8 gleichzeitige Streams pro Betrachter-Identität (das Token, sonst
  der Nutzer, sonst der Freigabelink) und 200 pro Projekt; darüber antwortet die Route mit
  **429** `too_many_streams`.
- **Erneute Prüfung.** Wie die Websockets löst ein Stream seinen Betrachter alle 30 s und bei
  `access`-Ereignissen neu auf und endet, sobald der Zugriff weg ist. `access`-Ereignisse sind
  intern und gehen nie an Browser.

## Projektweites Suchen und Ersetzen

Die Suchleiste des Editors ([Benutzerhandbuch](../guide/writing-search)) ruft
`GET /api/projects/{id}/search` (Lesen) und `POST /api/projects/{id}/replace` (Bearbeiten) auf;
Code in `backend/src/sqa_papers/projects/search.py` und `api/routes/project_search.py`, im
Browser `frontend/src/components/editor/search/`.

- **Semantik** wie bei der Suche in der Datei (Suchfeld von Monaco): Klartext wird wörtlich
  gesucht, der Regex-Modus ist mehrzeilig, die Ersetzung kennt `$&`, `$1`…, `$$` und
  `\n`/`\r`/`\t`/`\\`; „ganzes Wort“ heißt, ein Treffer beginnt und endet nicht mitten in einem
  Wort. Ein- und Ausschlüsse sind kommagetrennte Globs wie in VS Code. Offsets in den Treffern
  sind UTF-16-Codeeinheiten (wie der Editor zählt), Zeilen 1-basiert.
- **Obergrenzen.** Suchtext ≤ 1000 Zeichen, Ersetzung ≤ 10 000, Filter ≤ 500; höchstens 2000
  aufgelistete Treffer (darüber `truncated`); Dateien über 4 Mio. Zeichen werden übersprungen.
- **Regex-Zeitlimits.** Muster laufen im Modul `regex` mit Zeitlimit: 0,5 s pro Datei und 8 s für
  die ganze Suche. Überschreitet eine einzelne Datei ihr Limit, scheitert die Anfrage mit 422
  `pattern_too_slow` (katastrophales Backtracking scheitert schnell, statt einen Worker zu
  blockieren); ist das Gesamtbudget aufgebraucht, ist das Ergebnis `truncated`. Kaputte oder
  leere Muster ergeben 422 `invalid`.
- **Ersetzen** gilt für alle Dateien oder keine. Der Body nennt die Zieldateien, die Trefferzahlen,
  die der Nutzer gesehen hat (`expected_counts`), und optional einen Treffer (`match_from`); jede
  Abweichung ergibt 409, und die Leiste sucht neu. Jede Datei bekommt einen Aufruf von
  `ydocs.service.apply_edits` mit dem erwarteten Text an jedem Offset; offene Editoren erhalten
  die Änderungen live, und Anker an unberührtem Text bleiben erhalten. Generierte Dateien werden
  übersprungen (`skipped`); danach folgt ein `files`-Ereignis (`action: "replaced"`).
- Externe Aufrufer (Tokens, Gäste) durchsuchen `sqa-refs.bib` ohne vertrauliche Einträge.
- Die Bedienung folgt dem Such-Panel der Workbench von mdeo-cloud (EPL-2.0) und VS Code; neu
  implementiert, kein Code übernommen (vermerkt in `results.ts` und `ProjectSearch.vue`).

## Tokens in Logs

Freigabe-Tokens stehen in URLs (`?share=` bei EventSource-, PDF- und Websocket-URLs,
`/git/s/<token>/`), Agent-Tokens in Headern, die ein Fehler protokollieren könnte.
`backend/src/sqa_papers/logscrub.py` setzt einen `logging.Filter` auf den Root-Logger, `uvicorn`,
`uvicorn.access` und `uvicorn.error` und deren Handler; er macht aus `share=<wert>` ein
`share=***`, aus `/git/s/<token>/` ein `/git/s/***/` und aus `sqa_share_…`-/`sqa_pat_…`-Geheimnissen
ihr nicht geheimes Präfix plus `***`. `serve` installiert ihn vor dem Start von uvicorn, die
App-Factory erneut, sobald uvicorn seine Handler eingerichtet hat. nginx schwärzt dieselben Werte
in seinem Access-Log.
