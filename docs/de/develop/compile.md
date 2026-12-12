# Kompilierdienst

LaTeX läuft in einem eigenen Container, nie im API-Prozess. Code: `compiler/sqa_compiler/` (der
Dienst, nur Python-Standardbibliothek), `infra/Dockerfile.compiler`,
`backend/src/sqa_papers/builds/` (Client, Build-Zeilen, Log-Parser, Positions-Builds),
`api/routes/builds.py`; im Browser `frontend/src/lib/synctex/`, `frontend/src/lib/positions/` und
`components/editor/pdf/`.

```
 POST /api/projects/{id}/compile ─▶ builds.service ── Tar der geänderten Dateien ──▶ compiler :8060
   Live-Quellen materialisieren        ◀── Tar: result.json, output.pdf,           (TeX Live full,
   project_builds-Zeile, Blobs              output.synctex.gz, .log, .blg,           bwrap-Sandbox)
                                            output.sqapos eines Positions-Builds)
```

## Backend (`builds/`)

- `compile()` materialisiert den Live-Stand aller Dateien (`projects.materialize`), lässt den
  reservierten Ordner `sqa-out/` und `.sqa*`-Namen weg, weist Projekte über
  `COMPILE_MAX_PROJECT_MB` (200) ab und legt eine `running`-Zeile in `project_builds` mit der
  nächsten Nummer des Projekts an (Advisory-Sperre; Zeilen, die lange nach dem Timeout noch
  `running` sind, werden `error`). **Während TeX läuft, wird keine Datenbankverbindung gehalten.**
  Beim Start und am Ende geht ein Projektereignis `build` hinaus.
- Der Client (`builds/client.py`) fragt den Dienst nach dem Manifest seines warmen Verzeichnisses
  und schickt nur Dateien mit abweichendem SHA-256 plus das vollständige Manifest. Hat sich das
  warme Verzeichnis inzwischen geändert (Verdrängung, Neustart, paralleler Build), antwortet der
  Dienst mit 409 und den fehlenden Pfaden, und die Anfrage wird einmal wiederholt.
- **Ohne Kompilierdienst** (`COMPILER_URL` leer; Helm `compiler.enabled: false` setzt es so) gibt
  es keine automatischen Builds, und ein Kompilieren oder eine Wortzählung antwortet *Compiling is
  not available on this server* (ein Build mit Status `error` und dieser Meldung in seinen
  Diagnosen) statt eines Verbindungsfehlers.
- PDF, SyncTeX und das Log (Haupt-`.log` + `.blg` + latexmk-Ausgabe) werden Blobs an der
  Build-Zeile; Meldungen und ihre Zahlen liegen als JSON daneben. `GET …/builds/{n}/output.pdf`
  liefert einzelne Bereiche (pdf.js lädt stückweise).
- `COMPILE_TIMEOUT` (90 s) begrenzt einen Build; `GET /api/projects/{id}/wordcount` führt
  `texcount -inc -sum` auf dem gleichen Weg aus. Bei unveränderten Quellen kommt die Wortzahl aus
  einem Cache pro Prozess.
- **Name der Hauptdatei.** Die Hauptdatei landet in Befehlszeilen von latexmk und texcount, daher
  dürfen ihre Pfadsegmente nur Buchstaben, Ziffern, `_`, `.`, `+`, `-` und innere Leerzeichen
  enthalten und müssen mit einem Buchstaben oder einer Ziffer beginnen
  (`projects/paths.is_safe_main`, dieselbe Regel wie `safe_main` im Dienst). Eine
  Projektänderung mit anderer Hauptdatei wird abgewiesen; ein älteres Projekt mit einer solchen
  bekommt beim Kompilieren 422 `invalid_main_file`. Kein Pfadsegment im Projekt darf mit `-`
  beginnen (es würde als Option gelesen); ältere Dateien mit einem solchen Segment bleiben bei
  Builds außen vor.

### Wiederverwendung, Zusammenlegen, Sperrzeit

Auch Betrachter, Lese-Links und `projects:read`-Tokens dürfen kompilieren (ein Build ändert keine
Quellen), daher werden Kompilierungen pro Projekt unter der Advisory-Sperre `builds:<projekt>`
dedupliziert:

- **Identische Builds werden wiederverwendet.** Der Quellschlüssel (SHA-256 über Engine,
  Hauptdatei und das Manifest der materialisierten Quellen) steht an der Build-Zeile
  (`project_builds.source_sha256`, nicht Teil der API; Migration 008 hat `counts._sources` älterer
  Zeilen dorthin verschoben). Endete der neueste Build
  mit demselben Schlüssel als `success` oder `failed`, wird er ohne Kompilieren zurückgegeben.
  `error`-/`timeout`-Builds werden immer wiederholt.
- **Gleichzeitige Anfragen werden zusammengelegt.** Läuft ein Build des Projekts, warten weitere
  Anfragen darauf (Abfrage in Abständen, begrenzt auf `COMPILE_TIMEOUT` + 60 s, dann 503 `busy`).
  Aufrufer auf Betrachterebene bekommen diesen Build; Bearbeiter bekommen ihn bei gleichem
  Schlüssel und kompilieren sonst danach neu.
- **Sperrzeit für Betrachter.** Unterhalb der Bearbeiterrolle startet pro Projekt höchstens alle
  `VIEWER_MIN_INTERVAL` (10) Sekunden ein neuer Build; sonst 429 `rate_limited` mit
  `Retry-After`-Header.

### Automatische Builds

Der Server kompiliert ein Projekt selbst, sobald sich seine Quellen ändern, damit immer ein
gespeichertes PDF bereitliegt, auch nach einem git-Push, der Änderung eines Agenten oder wenn der
bearbeitende Browser früh geschlossen wurde. Code: `builds/auto.py`, gestartet vom Worker
(`builds/worker_hook.py`, `PARALLEL` = 2 Threads pro Worker-Prozess).

- **Markieren.** Jeder Schreiber kompilierbarer Quellen setzt `projects.sources_changed_at = now()`
  und, sofern noch kein Build ansteht, `projects.autobuild_since = now()` (`auto.SOURCES_CHANGED`,
  Migration 012): das Yjs-Append (`ydocs/store.py`, also Live-Bearbeitung, git-Push-Merges und
  Token-Agenten gleichermaßen), `projects.registry.touch` (Datei anlegen, hochladen, verschieben,
  löschen, Vorlagendateien) und eine Projektänderung von Hauptdatei oder Engine (oder das
  Einschalten von `auto_compile`).
- **Entprellen.** Ein markiertes Projekt ist fällig, wenn seine Quellen `DEBOUNCE` (3 s) lang
  unverändert sind oder seine älteste ungebaute Änderung `MAX_DELAY` (30 s) alt ist; auch bei
  ununterbrochenem Tippen entsteht so alle 30 s ein Build. Die Worker-Threads sehen jede Sekunde
  nach.
- **Übernehmen.** Ein `UPDATE projects … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1)` leert
  `autobuild_since` und liefert das Projekt, sodass bei mehreren Worker-Prozessen jedes markierte
  Projekt genau einmal übernommen wird; eine Änderung danach markiert es erneut. Projekte ohne
  Manuskript oder mit `settings.auto_compile = false` werden übernommen und ohne Build verworfen.
- **Der Build** läuft wie jeder andere über `service.compile`: Identische Quellen verwenden den
  neuesten Build wieder, auf einen laufenden Build wird gewartet, die Sperre `builds:<projekt>`
  reiht ihn mit Browser-Kompilierungen auf, und die `build`-Ereignisse erreichen jeden offenen
  Browser. Auftraggeber ist der Server selbst (`auto.SYSTEM`): `started_by` ist NULL, er zählt als
  Bearbeiter (keine Sperrzeit für Betrachter; er belastet kein Kontingent einer Person, und nur
  Schreibende können einen auslösen).
- **Kompilieren beim Öffnen.** Das Lesen der Build-Liste (`GET …/builds[?main=]`, das der Editor
  beim Öffnen eines Projekts oder beim Wechsel des Kompilierziels abruft, auch über Lese-Links) ruft
  `auto.request_if_stale` auf: Ist die letzte Quelländerung dieses Ziels weder von seinem neuesten
  `success`-/`failed`-Build abgedeckt noch durch einen automatischen Build erledigt
  (`project_build_targets.settled_at`: Übernahmezeit des letzten automatischen Builds des Ziels, der
  mit `success`/`failed`/`timeout` endete, wiederverwendet oder neu, oder als nicht baubar
  abgewiesen wurde, z. B. ohne Hauptdatei), wird der Build sofort fällig. Solange ein Build des
  Ziels läuft oder sein neuester vor weniger als `VIEWER_MIN_INTERVAL` endete, wird nichts
  markiert; `error`-Builds (Kompilierdienst nicht erreichbar) werden also höchstens so oft
  wiederholt (das `build`-Ereignis am Ende eines Builds lässt jeden Browser die Liste neu lesen, was
  nicht den nächsten Versuch starten darf), und ein Lesender kann höchstens die Builds auslösen, die
  die aktuellen Quellen brauchen. Die Anfrage selbst kompiliert nie.
- **Kein Kompilieren im Browser nach Änderungen.** Früher kompilierte der Editor 2,5 s nachdem die
  Person vor dem Browser aufgehört hatte zu tippen. Das erfasste nur Änderungen aus einem offenen
  Browser und kompilierte dieselbe Änderung einmal pro offenem Browser (über den Quellschlüssel
  dedupliziert, aber trotzdem je eine Anfrage). Jetzt entscheidet nur der Server: Der Browser
  kompiliert nur auf Wunsch (*Kompilieren*, Strg+S / Strg+Enter) und folgt sonst den
  `build`-Ereignissen; die Statusanzeige wechselt auf *Kompiliert …*, sobald der Build des Servers
  startet (etwa so früh wie vorher). Die PDF-Ansicht behält den neuesten Build mit PDF
  (`builds.ts` `pdfBuild`, beim Öffnen unter den letzten 20 Builds gesucht), während ein neuerer
  läuft oder fehlgeschlagen ist.

### Kompilierziele

Ein Projekt hat eine Hauptdatei (`projects.main_path`, Projekteinstellungen oder „Als Hauptdatei
festlegen“), aber mehrere Fassungen eines Dokuments können nebeneinander liegen (`paper.tex`,
`paper-short.tex`). Jedes **Wurzeldokument** (eine `.tex`-Datei mit `\documentclass` außerhalb
eines Kommentars, `service.is_root`) lässt sich eigenständig kompilieren und ansehen:

- **API.** `GET …/compile-targets` liefert `[{path, main}]` (Hauptdatei zuerst). `POST …/compile`
  nimmt optional `{"main_path"}`; ein anderes Ziel als die Hauptdatei muss ein sicherer Pfad sein
  (`paths.normalise`, `is_safe_main`), auf `.tex` enden, existieren und ein Wurzeldokument sein,
  sonst 422 `invalid_main_file` / `no_main_file` / `not_a_root_document`. Aufrufer auf
  Betrachterebene behalten ihre Grenzen: Die Sperrzeit zählt jeden Build des Projekts, egal welches
  Ziel. `GET …/builds?main=` und `GET …/wordcount?main=` filtern nach Ziel; das `build`-Ereignis
  trägt `main_path`. Die Werkzeuge der Agenten (`writing/agent.py`) bleiben bei der Hauptdatei.
- **Pro Ziel:** der neueste Build, das Warten auf einen laufenden Build und die Wiederverwendung
  (der Quellschlüssel enthält die Hauptdatei bereits). Die Sperre `builds:<projekt>` und die
  Build-Nummern bleiben pro Projekt. Ein anderes Ziel als die Hauptdatei kompiliert in einem eigenen
  warmen Verzeichnis des Kompilierdienstes (`<projekt>-<12 Hex von SHA-256(Pfad)>`,
  `service.warm_id`), weil `sqa-out/output.*` (aux, bbl, fdb) zweier Dokumente sich nicht mischen
  dürfen.
- **Automatische Builds** umfassen die Hauptdatei und jedes **aktive** Ziel: eines, das innerhalb von
  `ACTIVE_HOURS` (24 h) kompiliert oder dessen Build-Liste gelesen wurde
  (`project_build_targets.requested_at`). Ein Ziel, das verschwindet oder kein Wurzeldokument mehr
  ist, wird abgewiesen und fällt nach 24 h heraus.
- **Die Wahl gilt pro Browser** (`lib/writing/prefs.ts` `ProjectPrefs.target`, null = Hauptdatei)
  und steht im Menü des geteilten Kompilieren-Knopfs (*Kompilierziel*). `compileTarget()` fällt auf
  die Hauptdatei zurück, wenn die gewählte Datei nicht mehr existiert. `builds.ts` listet,
  kompiliert und verfolgt nur Ereignisse des gültigen Ziels; PDF-Ansicht, SyncTeX, Probleme,
  PDF-Download und Wortzahl folgen ihm also.

### Positions-Builds (genaue PDF-Markierungen)

SyncTeX kennt Quell*zeilen*, ordnet den Text eines Makroarguments der schließenden Zeile des Arguments
zu (`\textcolor{black}{…}` über drei Zeilen: alles unter der dritten), und die Wortsuche in der
Textebene (siehe [SyncTeX](#synctex)) scheitert an erzeugtem Text (Makros, Zitatnummern, Mathematik).
Deshalb hält der Server fest, wo Passagen wirklich stehen: Nach jedem Build mit PDF (`success` oder
ein `failed`-Build, der trotzdem eines erzeugt hat, manuell oder automatisch) kompiliert der Worker
**denselben Quellstand noch einmal als Schatten-Build** mit unsichtbaren Positionsmarken. Code:
`builds/texscan.py` (wo eine Marke sicher ist), `builds/markers.py` (Einfügen, TeX-Makros,
Datensätze), `builds/layout.py` (Layout-Gleichheit), `builds/positions.py` (Warteschlange, Lauf,
Speicherung, API), Migration 014; im Browser `lib/positions/`.

**Marken.** Die Schattenkopie der Quellen bekommt `\sqaPOS{n}` (ein Anfang) und `\sqaPOE{n}` (ein
Ende) im Rumpf der Hauptdatei und in jeder `.tex`-Datei, die der Rumpf per `\input`/`\include`
einbindet (in der Präambel eingebundene Dateien bleiben unberührt). Die Definitionen sind eine Zeile,
die der Hauptdatei vorangestellt wird; keine Zeilennummer ändert sich, die Dateien der Nutzer nie.
Beide fügen ein `\pdfsavepos` und ein `\write`-Whatsit ein — ohne Breite, ohne Text —, dessen
Schreiben beim Ausgeben der Seite `n Seite x y baselineskip` nach `output.sqapos` schreibt (der
Kompilierdienst gibt die Datei wie das Log zurück). Die Primitive kommen über die
engine-unabhängigen expl3-Namen (`\tex_savepos:D`, `\tex_lastxpos:D`), die Seite aus
`\ReadonlyShipoutCounter`; pdfLaTeX, XeLaTeX und LuaLaTeX verhalten sich gleich. Eine Anfangsmarke
steht nur vor einem Zeichen, das im vertikalen Modus ohnehin einen Absatz beginnt, und darf deshalb
`\leavevmode` ausführen; eine Endmarke wirkt nur im horizontalen Modus (nach `\title{…}` tut sie
nichts).

- **Eintragsmarken** an Anfang und Ende jeder verankerten Passage (Kommentar-Thread, Aussage,
  Vorschlag, unbelegte Aussage; `anchors`, aufgelöst gegen denselben Live-Text, den der Quellstand
  enthält), mit der **Anker-ID** als Schlüssel. Eine Grenze mitten im Wort rückt an dessen Rand.
- **Satzmarken** an Anfang und Ende des Texts jeder Quellzeile (`edge`) und an den Satzgrenzen
  innerhalb von Zeilen (`writing/latex.boundaries`, kennt „e.g.“ und „et al.“), mit
  `(path, line, col, side)` des Quellstands als Schlüssel (`col` in UTF-16-Einheiten wie im Editor).
  Ein Paper mit einem Satz pro Zeile hat so Anfang und Ende jedes Satzes.
- Ein angefragter Punkt darf **nur über Markup** wandern (`\textcolor{black}{`, schließende
  Klammern), nie über gesetzten Text (ein „, which“ nach einem Ende darf mitgenommen werden). Ein Punkt
  ohne sichere Stelle bekommt keine Marke; der Browser sucht dort weiter nach Wörtern. Höchstens
  `PDF_POSITIONS_MAX_MARKERS` (20 000) Stellen pro Build, Einträge zuerst.

**Wo eine Marke sicher ist** (`texscan`, liest den Text so, wie TeX ihn in Token zerlegt):

- nur in laufendem Text des Rumpfs: der Dokumentrumpf, einfache Gruppen und die Textargumente
  bekannter Textbefehle (`\textit`, `\emph`, `\textbf` …, das zweite von `\textcolor`, der Text von
  `\href`, `\footnote`, `\mbox`, `\underline` …), Listeneinträge, Tabellenzellen, Gleitumgebungen,
  Umgebungsrümpfe;
- nie in der Präambel, in Kommentaren, Verbatim-artigen Umgebungen (`verbatim`, `lstlisting`,
  `minted`, `comment`, `filecontents` …), `\verb`/`\lstinline`, Mathematik (`$…$`, `\(…\)`, `\[…\]`,
  `equation`, `align` …), Bildern (`tikzpicture` …), `thebibliography`, den Argumenten
  `\cite`-artiger Befehle, `\ref`/`\label`, der URL von `\url`/`\href`, Gliederungsbefehlen,
  `\caption`, `\title`/`\author`, skalierten oder gedrehten Boxen (`\resizebox` …, Positionen dort
  ignorierten die Transformation), Tabellenpräambeln, den Argumenten eigener Makros des Dokuments
  (Stelligkeit aus `\newcommand`/`\def`/`\newenvironment`/`\newtheorem`) und unbekannter Makros (sie
  schlucken jede folgende Gruppe, und das nächste Wort bekommt keinen Anfang, weil so ein Makro noch
  ein Argument nehmen könnte);
- nur an Wortgrenzen: ein Anfang nach einem Leerzeichen (einem echten Leerzeichen-Token, nicht dem,
  das TeX nach einem Steuerwort oder dem Zeilenende eines Kommentars schluckt), einem Absatzumbruch,
  einer geöffneten Textgruppe oder einem zeilenartigen Befehl (`\item`, `\\`, `\begin{…}`), vor einem
  Buchstaben, einer Ziffer, `` ` `` oder `(`, und nur, wenn das Token davor vollständig ist; ein Ende
  nach einem gesetzten Zeichen, Inline-Mathematik, einer abgeschlossenen Gruppe oder einem
  Steuersymbol, vor einem Leerzeichen, Kommentar, einer schließenden Klammer oder dem Ende — nie direkt
  nach einem Steuerwort (das geschluckte Leerzeichen würde echt) und nie vor der schließenden Klammer
  eines Textschriftbefehls (`\textit{…}` setzt die Kursivkorrektur seines letzten Zeichens).
  Silbentrennung, Ligaturen und Unterschneidung bleiben, wie sie waren: Ein Whatsit zwischen einem Wort
  und seinem Leerzeichen oder vor dem ersten Buchstaben eines Worts überspringt TeX beim Trennen, und es
  trennt kein Glyphenpaar.

**Layout-Gleichheit.** Positionen gelten nur, wenn das Schatten-PDF wie das echte aussieht
(`layout.difference`, gelesen mit PDFium: [PDF-Engine](./ingest#pdf-engine)): gleiche Seitenzahl und pro Seite dieselben Wörter in derselben
Reihenfolge auf denselben Grundlinien (±0,05 pt), jedes höchstens 1 pt seitlich versetzt. Die seitliche
Toleranz gilt microtype: pdfTeX sucht das Zeichen für den optischen Randausgleich an einem Zeilenrand
und überspringt dabei Leim, Kerns, Strafen, Marken und leere Boxen, aber keine Whatsits; eine Marke
ganz am Anfang einer Zeile (das erste Wort eines `\item`) oder an ihrem Ende hält den Randausgleich
dieses einen Zeichens an (etwa 0,5 pt, die Leerräume der Zeile dehnen sich um ebenso viel). Ein anderer
Zeilen- oder Seitenumbruch oder eine andere Gleitobjekt-Platzierung verschiebt Wörter viel weiter oder
in andere Zeilen und ergibt `unavailable` mit dem ersten Unterschied als Grund (geloggt). Das PDF, das
Nutzer sehen und herunterladen, ist immer das des echten Builds; das Schatten-PDF wird verworfen.

**Warteschlange und Kosten.** `positions_status` an der Build-Zeile (Migration 014): `pending`, wenn ein
Build mit PDF fertig ist (`unavailable` mit `PDF_POSITIONS=false`), dann `running`, `ready` (ein
JSON-Blob, `positions_sha256`) oder `unavailable` (`positions_reason`). Ein Thread pro Worker-Prozess
(`builds/worker_hook.py`) holt sich den ältesten wartenden Build, der seit mindestens `DEBOUNCE` (5 s)
fertig ist, solange kein Build und kein Positions-Build seines Projekts läuft; ein wartender Build
eines Ziels, das einen neueren Build mit PDF hat, wird übersprungen (überholt), einer, dessen
Live-Quellen nicht mehr den Quellschlüssel des Builds haben, ist `unavailable` (die neueren Quellen
bekommen ihren eigenen Build). Der Schatten-Build läuft in einem eigenen warmen Verzeichnis
(`<projekt>-<hash des Ziels>-pos`, damit sich Aux-Dateien nie mit denen des echten Builds mischen) als
**Hintergrund**-Kompilierung: Der Dienst führt ihn nur mit einem freien Platz übrig aus (mit einem
Platz: im Leerlauf), einen zur Zeit, mit `nice`, und lehnt sonst mit 429 ab — der Build bleibt wartend
und wird nach `DEBOUNCE` erneut versucht. Gleiche Sandbox, Limits und `COMPILE_TIMEOUT`. Echte Builds
und ihre `build`-Ereignisse warten nie darauf. Der erste Positions-Build eines Ziels ist eine kalte
Vollkompilierung (etwa wie der erste Lauf des echten Builds), spätere sind warm (latexmk wiederholt
nur, was sich geändert hat). Aus für eine Instanz mit `PDF_POSITIONS=false` (Helm
`config.pdfPositions`), für ein Projekt mit der Einstellung `pdf_positions: false`.

**API.** `GET /api/projects/{id}/builds/{n}/positions` (Zugang und Regeln wie PDF und SyncTeX des
Builds: Mitglieder, Ansichtslinks, `projects:read`-Tokens; die Paritätstabelle führt sie bei den
SyncTeX-Werkzeugen, und `find_pdf_for_source` ergänzt `exact` {start, end} der Zeile) antwortet
`{status: ready|pending|unavailable, reason?, items: {<Anker-ID>: {start, end}}, sentences: [{path,
line, col, side, edge, pos}]}` mit `pos = {page, x, y, h}` in PDF-Punkten ab der linken oberen
Seitenecke: `y` die Grundlinie, `h` der Zeilenabstand dort. Eine endgültige Antwort eines nummerierten
Builds darf gecacht werden. Builds tragen `positions` (den Status) und `positions_url`; ein
`positions`-Projektereignis meldet jeden Endzustand.

## Der Dienst (`compiler/`)

Interne HTTP-API ohne Authentifizierung (nur das Backend erreicht sie): `GET /health` (200 mit
Sandbox-Modus und Engines, im Modus `none` zusätzlich `warning`; 503, wenn die Sandbox nicht
verfügbar ist), `GET /projects/<id>/manifest`, `POST /projects/<id>/compile|wordcount` (Body: Tar
mit `.sqa-request.json` + geänderten Dateien), `DELETE /projects/<id>`. Eine Kompilierung wird mit
503 `sandbox_unavailable` abgewiesen, wenn bwrap verlangt ist, aber nicht läuft, und mit 422
`engine_disabled` für `lualatex` ohne Sandbox; das Backend reicht die Begründung des Dienstes an
den Build weiter.

**Hintergrund-Kompilierungen.** Eine Anfrage mit `"background": true` (die Positions-Builds) wartet
nie: Sie läuft nur, wenn sie einen Platz für gewöhnliche Builds frei lässt (mit
`COMPILER_MAX_PARALLEL=1`: im Leerlauf), höchstens eine zur Zeit, mit `nice -n 10`; sonst 429 `busy`.
Sie gibt zusätzlich `output.sqapos` zurück.

**Warme Verzeichnisse.** `<work_root>/<projekt>/work/` enthält den Projektbaum, das darin liegende
`sqa-out/` ist latexmks `-outdir`; `.aux`, `.bbl` und Co. bleiben so zwischen Builds erhalten, und
latexmk wiederholt nur, was sich geändert hat. `state.json` (außerhalb des Baums) hält die
synchronisierten Hashes fest; Dateien, die nicht im Manifest stehen, werden gelöscht, von einem
Lauf veränderte als fehlend gemeldet. Pro Projekt läuft höchstens ein Build (sonst 429),
insgesamt höchstens `COMPILER_MAX_PARALLEL` (2); über `COMPILER_MAX_WARM` (50) hinaus werden die
am längsten ungenutzten Verzeichnisse verdrängt.

**Der Lauf.**

```
latexmk -norc -pdf|-xelatex|-lualatex -f -synctex=1 -interaction=nonstopmode -file-line-error
        -no-shell-escape -outdir=sqa-out -jobname=output ./<main>
```

`-norc`, weil eine `latexmkrc` im Projekt Perl-Code wäre. Nutzereingaben erreichen genau eine
Stelle der Argumentliste, die Hauptdatei: von `safe_main` geprüft und immer als `./<main>`
übergeben, damit sie nie als Option gelesen wird (latexmk kennt kein `--` und macht aus `--x` ein
`-x`). Die Engine ist ein Flag aus einer festen Liste; Jobname und Ausgabeordner sind Konstanten,
bibtex/biber/makeindex sehen also keine Nutzereingabe. Der Dienst wiederholt die Pfadprüfungen
des Backends: kein `..`, keine Punkt- oder Steuerzeichen, kein `-` am Segmentanfang, nichts unter
`sqa-out/` oder mit Namen `.sqa*`. Überspringt latexmk einen Lauf (Quellen
seit einem Lauf mit denselben Fehlern unverändert) und gibt es kein Log, folgt ein erzwungener
Durchgang (`-g`). Ein altes PDF wird nur ausgeliefert, wenn die Engine gar nicht lief; lief sie
und schrieb kein PDF, hat der Build keines.

**Sandbox** (`sandbox.py`). `COMPILER_SANDBOX` ist `bwrap` (Standard) oder `none`, und die
Sandbox **schließt im Fehlerfall**: Es gibt keinen stillen Rückfall auf TeX ohne Namensräume. Ein
dritter Modus für Kubernetes-Cluster, deren Knoten sich nicht ändern lassen, ein Pod pro Lauf, ist
in [ADR 1](./decisions/0001-one-pod-per-compile) vorgeschlagen.

| Modus | Was |
|---|---|
| `bwrap` | neue User-/PID-/Netz-/IPC-/UTS-Namensräume, frisches `/proc`, `/usr` und `/etc` schreibgeschützt, nur Projektverzeichnis und ein privates Home beschreibbar, kein Netz |
| `bwrap-proc` | dasselbe, aber das `/proc` des Containers schreibgeschützt eingebunden (bei maskiertem `/proc`) |
| `unavailable` | `COMPILER_SANDBOX=bwrap` (oder ein unbekannter Wert), aber keiner der Modi funktioniert: `GET /health` antwortet 503, der Container wird nie bereit, jede Kompilierung und Wortzählung wird mit einer Erklärung abgewiesen, was der Host braucht |
| `none` | nur, wenn `COMPILER_SANDBOX=none` ausdrücklich gesetzt ist: keine Namensräume, beim Start als Warnung protokolliert und in `/health` enthalten. **Nur für Entwicklung mit einem Nutzer**: Ein Dokument kann Dateien des Containers und die warmen Verzeichnisse anderer Projekte lesen; nie für eine Instanz mit Freigabelinks oder externen Tokens |

Im Modus `none` ist `lualatex` abgeschaltet (LuaTeX' `io.open` liest trotz `openin_any=p`
absolute Pfade): `/health` führt die Engine nicht auf, eine Kompilierung antwortet 422.
`COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1` (Helm `compiler.allowLualatexUnsandboxed`) schaltet sie
für einen Ein-Nutzer-Betrieb wieder ein. Die Compose-Datei für die Entwicklung steht auf `none`
(die meisten Entwicklungsrechner können bwrap ohne das AppArmor-Profil nicht ausführen);
Produktions-Compose und Helm stehen auf `bwrap`.

Immer: `prlimit` (Adressraum, CPU-Sekunden, Dateigröße, Prozesszahl), ein Wanduhr-Timeout, das
die Prozessgruppe beendet, kpathsea `openin_any=p` / `openout_any=p` (kein Lesen oder Schreiben
außerhalb des Projekts), `shell_escape=f`. texcount läuft aus einer gepatchten Kopie
(`/usr/local/share/sqa-compiler/texcount.pl`, gebaut in `infra/Dockerfile.compiler`): Das
Original liest Dateien mit Perls `open` mit zwei Argumenten, ein `\input{… |}` im Dokument führte
also einen Befehl aus; die Kopie nutzt die schreibgeschützte Form mit drei Argumenten, und der
Image-Bau scheitert, wenn sich die Originalzeile ändert, damit der Patch nie unbemerkt wegfällt.

bwrap braucht unprivilegierte User-Namensräume: Die Compose-Datei startet den Container mit
`seccomp=unconfined`, dem AppArmor-Profil `infra/apparmor/sqa-compiler` (erlaubt genau `userns`;
nötig ab Ubuntu 23.10, wo `kernel.apparmor_restrict_unprivileged_userns=1` gilt; auf jedem Host
bzw. Knoten laden und `COMPILER_APPARMOR_PROFILE=sqa-compiler` bzw. Helm
`compiler.appArmorProfile` setzen) und `systempaths=unconfined`, entzieht alle Capabilities und
setzt `no-new-privileges`. Helm setzt standardmäßig `seccompProfile: Unconfined` und das
AppArmor-Profil `sqa-compiler`; mit `RuntimeDefault`-seccomp wird der Compiler nicht bereit.
**Der seccomp-Kompromiss:** eine breitere Syscall-Oberfläche für diesen einen Container ohne
Root, ohne Capabilities und ohne ausgehendes Netz, im Tausch gegen Namensräume pro Build.
Unconfined-seccomp ist unter dem Pod-Security-Standard „baseline“ nicht zulässig (Namespace als
`privileged` kennzeichnen oder ein Localhost-seccomp-Profil verwenden, das `unshare`/`clone`,
`mount` und `pivot_root` erlaubt). Das Netz `compile` ist `internal` (keine Route nach außen); nur
Backend und Worker teilen es.

Das Image ist TeX Live 2026 full, per Digest fixiert, ohne Ghostscript und die anderen AGPL-Teile
des Basisimages, daher werden EPS-/PostScript-Grafiken nicht umgewandelt
([Lizenzen](./licensing#compiler-image)). Ein beim Image-Bau erzeugter
luaotfload-/Font-Cache dient als Grundstock für das `TEXMFVAR` jedes Projekts, damit der erste
`lualatex`-Lauf nicht ~10 s damit verbringt.

## SyncTeX

SyncTeX schreibt absolute Pfade (`/work/sec/intro.tex` in der Sandbox). Der Dienst schreibt jede
`Input:`-Zeile von `output.synctex.gz` vor der Rückgabe auf den projektrelativen Pfad um, sodass
der Browser PDF-Positionen direkt Projektdateien zuordnen kann.

Im Browser holt `lib/synctex/` die `.synctex.gz` des Builds, entpackt sie mit
`DecompressionStream`, parst sie einmal pro Build und beantwortet die **Vorwärtssuche** (Zeile →
Seite und Rechteck) und die **Rückwärtssuche** (Punkt auf der Seite → Datei und Zeile) lokal,
ohne Serveranfrage. Die Spalte der Rückwärtssuche wird aus dem Text rund um den Doppelklick
bestimmt (`columnBySurroundingText`).

**Eine Passage markieren** (der fokussierte Eintrag im Review-Rand, die Aussage im Prüfmodus, die mit
„Diese Zeile im PDF zeigen“ gesendete Zeile) geschieht **genau**, wenn die Positionen des gezeigten
Builds fertig sind und sie abdecken (`lib/positions/`, `reviewMark.markOf`): der Eintrag über seine
Anker-ID, die Cursorzeile über die Ränder ihres Texts, jede andere Passage über ihren genauen Anfangs-
und Endpunkt. Die Rechtecke reichen vom x des Anfangs bis zum Zeilenende, dazwischen ganze Zeilen und
auf der letzten Zeile bis zum x des Endes; die Zeilen sind die äußersten Hboxen, die SyncTeX für die
Quellzeilen der Passage kennt (bis zur nächsten Zeile mit Einträgen erweitert, wenn die letzte keine
hat, wie bei einem Makroargument), geordnet nach Seite, Spalte und Höhe, jede auf ihre Box
beschnitten; die Seite malt sie ohne Wortsuche, nur auf die Textstücke jeder Zeile gekürzt (kein
Einzug, kein leeres Absatzende). Positionen werden einmal pro Build-Nummer geholt; eine
`pending`-Antwort wird nach dem `positions`-Ereignis erneut erfragt. Sonst — Positionen ausstehend
oder nicht verfügbar, ein Eintrag jünger als der Build, eine Position auf keiner Zeile der Passage —
wird die Markierung wie bisher gefunden, und das braucht mehr als eine Zeile: SyncTeX kennt Quellzeilen, und ein Absatz ist oft eine Zeile.
`forwardSearchRange` (`lib/synctex/range.ts`) liefert pro Seite die gesetzten Zeilen des
Quellbereichs; das ist nur die Region. Die Seite sucht dann die Wörter der Passage in der
Textebene von pdf.js (`components/pdf/passageMatch.ts`): Das LaTeX wird in die Textstücke zerlegt,
die es darstellt (Kommentare und einfaches Markup entfernt, geschnitten an `\cite`, `\ref`,
Mathematik), jedes Stück wird lose gesucht (Leerraum, Trennstriche am Zeilenende, Ligaturen), in
Lesereihenfolge innerhalb der Region; von einem Seiten- oder Spaltenumbruch zerschnittene Stücke
über ihren längsten Anfang oder ihr längstes Ende. Die Markierung reicht vom ersten bis zum letzten
Stück, gesetzte Zitate eingeschlossen; die DOM-Rechtecke dieses Bereichs werden pro Zeilenstück
zusammengefasst, wie bei einer Auswahl. Nur wenn kein Stück gefunden wird, fällt sie auf die
SyncTeX-Zeilenboxen zurück. Der Viewer scrollt einmal pro Auswahl zur Markierung (ein neuer Build
berechnet sie mit derselben Nonce neu), nur wenn sie nicht zu sehen ist und nicht innerhalb einer
Sekunde nach eigenem Scrollen.

## Log-Parser

`builds/logparse.py` macht aus dem LaTeX-`.log` und der `.blg` von BibTeX oder Biber Meldungen
`{severity: error|warning|badbox|info, file, line, message, raw?, source}`. Dateipfade werden
projektrelativ (`None` außerhalb des Projekts); eine Meldung aus einer TeX-Live-Datei wird der
innersten Projektdatei auf dem Dateistapel zugeordnet, ohne Zeile. Die Abweichungen vom Original
stehen im Docstring des Moduls.

## Lizenzen

- **Nirgends AGPL** (die projektweite Regel und ihre Prüfungen: [Lizenzen](./licensing)). Kein Overleaf-Code, kein `codemirror-lang-latex` (≥ 0.5) und keine von
  Overleaf abgeleitete Grammatik. Der Editor ist Monaco (MIT); die Monarch-Grammatiken für LaTeX
  und BibTeX (`frontend/src/components/editor/latex/grammar.ts`) sind für dieses Projekt
  geschrieben; Parsen über `@unified-latex/*` (MIT), Formeln über KaTeX (MIT).
- **Rechtschreibprüfung auf dem Server.** Monaco kann die Prüfung des Browsers nicht nutzen;
  `POST /api/projects/{id}/spellcheck` prüft die Fließtextwörter, die der Editor schickt, mit
  spylls (MPL-2.0, Hunspell in reinem Python) und den Hunspell-Wörterbüchern `en_US` und
  `de_DE_frami` (GPL/LGPL-Daten, nur serverseitig; das Image installiert `hunspell-en-us` und
  `hunspell-de-de-frami`, `SPELL_DICT_DIRS` zeigt anderswohin, `scripts/spell-dicts.sh` holt sie
  für die Entwicklung nach `DATA_DIR/hunspell`). Höchstens 2000 Wörter pro Anfrage; Ergebnisse
  werden pro Prozess zwischengespeichert; Vorschläge (für unbekannte Wörter langsam) bekommen
  1,5 s pro Anfrage und werden beim Öffnen der Schnellkorrektur je Wort nachgefragt. Das
  Projektwörterbuch ist `settings.spell_words` (`POST …/spellcheck/words`, Bearbeitende).
- **Keine GPL im Browser.** GPL-Werkzeuge laufen nur serverseitig als eigene Programme (git,
  TeX Live, latexmk, texcount, biber). Die Befehlsliste der Vervollständigung ist von Hand
  geschrieben; LaTeX Workshops `data/packages/*.json` und TeXstudios `.cwl`-Dateien (von GPL
  abgeleitet) werden nicht verwendet.
- **Portierungen aus LaTeX Workshop (MIT, © 2016 James Yu)**, jeweils mit dem MIT-Hinweis im
  Dateikopf: die Log-Parser (`latexlog.ts`, `bibtexlog.ts`, `biberlog.ts` → `builds/logparse.py`)
  und die SyncTeX-Suche (`locate/synctex/worker.ts` und die Spaltenverfeinerung aus
  `locate/synctex.ts` → `lib/synctex/locate.ts`). Dessen SyncTeX-Parser stammt von synctex-js
  (MIT, © 2018 Thomas Durieux) ab und behält diesen Kopf (`lib/synctex/synctexjs.ts`).
