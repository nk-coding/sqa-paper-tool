# Architektur

```
            ┌──────────── nginx (SPA + /api + /mcp) ────────────┐
 Browser ──▶│  Vue-3-SPA                                         │
 ext. Agent ┼─▶ FastAPI-Backend ── /api (Session-Cookie)         │
            │     └─ /mcp  (FastMCP, Streamable HTTP, Bearer)    │
            └──────────────┬─────────────────────────────────────┘
                  Postgres + pgvector        llm-proxy (OpenAI-kompatibel:
                           │                   Chat, Vision, Embeddings, Rerank)
                  Ingest-Worker ── GROBID (Java, CPU)
                     Docling + PDFium  
                  Blob-Verzeichnis (PDFs, Ausschnitte)
```

- **Ein Backend-Image, vier Befehle**: `sqa-papers serve | worker | migrate | create-admin`.
  `serve` führt zuerst `migrate` aus (`--no-migrate` überspringt das; `--reload` für die
  Entwicklung); `migrate` wartet bis zu 60 s auf die Datenbank, wendet nur ausstehende
  Dateien an und legt das erste Admin-Konto aus `ADMIN_USERNAME`/`ADMIN_PASSWORD` an, wenn
  noch kein Konto existiert.
- **Jobs** liegen in der Tabelle `jobs` und werden mit `FOR UPDATE SKIP LOCKED`
  übernommen; kein Redis, kein Celery. Job-Arten: `ingest_file`, `resolve_metadata`,
  `describe_figures`, `verify_claim`.
- **Eine Dienstschicht, zwei Türen**: REST (`/api/v1/agent/*`) und MCP (`/mcp`) rufen
  dieselben Werkzeugfunktionen in `sqa_papers.access.tools` auf, damit Grenzen, Budget und
  Protokoll für beide gelten.
- **Modelle** werden nur über den llm-proxy des Instituts erreicht. Jede Modellrolle außer
  Chat (Vision, Embeddings, Rerank) ist optional; Funktionen werden schwächer statt zu
  scheitern.
- **Router** in `sqa_papers/api/routes/` werden automatisch eingebunden (ein Modul, das
  sich nicht importieren lässt, verhindert den Start); jeder muss von einer
  Auth-Abhängigkeit abhängen (standardmäßig geschlossen).

## Eingebauter Chat

`sqa_papers/chat/` ist eine LangGraph-Schleife (Agent ⇄ Werkzeuge) **ohne
LangGraph-Checkpointer**: Der vollständige Verlauf liegt in `chat_messages` und wird dem
Graphen zu Beginn jedes Zugs übergeben; das Belegregister (stabile Nummern `[Source n]` /
`[Quelle n]`, adressiert als `ref#key` mit Locator) liegt in `chat_sources`. Alle Aufrufe
der Zugriffsschicht laufen über `chat/scope.py`. Nach jeder Antwort macht ein Prüfdurchlauf
aus belegenden Sätzen Aussagen, stuft „gestützt“ auf „teilweise“ herab, wenn eine Zahl im
belegten Text fehlt, lässt das schnelle Modell jede Aussage beurteilen und streicht nicht
gestützte Sätze (`~~…~~`).

`POST /api/projects/{id}/chats/{chat_id}/messages` streamt Server-Sent Events: `session`, `text`, `reasoning`,
`discard`, `tool`, `subagent`, `sources`, `ask_user`, `report`, `verify`, `answer_patch`,
`done`, `error` (Nutzdaten in `chat/engine.py` beschrieben). Grenzen: `AGENT_MAX_STEPS`,
`AGENT_MAX_SUBAGENTS`, `AGENT_CONTEXT_CHARS`; `CHAT_VERIFY=0` schaltet den Prüfdurchlauf
aus. Berichte lassen sich als Markdown, BibTeX oder LaTeX-Zip exportieren (`report.tex` mit
`\cite`, `references.bib`, `main.tex`; Schlüssel aus den verwalteten Schlüsseln des
Projekts, sonst erzeugt).

**Interaktive Züge zuerst.** Ein Chat-Zug und die Modellaufrufe des Workers im Hintergrund
(Embeddings, Abbildungsbeschreibungen, eingereihte `verify_claim`-Jobs) teilen sich den
llm-proxy. Solange ein Zug läuft (sein Thread in `chat/engine.py`, Prüfdurchlauf eingeschlossen),
hält `llm_priority.interactive_turn()` eine geteilte Postgres-Advisory-Sperre auf einer eigenen
Verbindung; Hintergrundcode ruft vor jeder Anfrage `llm_priority.yield_to_turns()` auf und
wartet, solange eine Sitzung der Datenbank diese Sperre hält, höchstens 20 s je Anfrage, dann
geht es weiter. Eine Sperre statt Zustand im Prozess, weil API und Worker getrennte Prozesse
(und Pods) sind; eine Sperre statt einer Tabellenzeile, weil Postgres sie freigibt, sobald der
Zug endet oder sein Prozess stirbt — kein Heartbeat, kein Ablauf zu pflegen. Laufende Anfragen
werden nicht unterbrochen; MCP- und REST-Aufrufe von Agenten sind keine Züge und halten die
Sperre nicht. Jeder Datenbankfehler lässt durch (kein Warten).

## Frontend-Gerüst: Leisten und Einstellungen

Zwei Leisten (`components/layout/`): die App-Leiste außerhalb von Projekten, die
Aktivitätsleiste des Projekts darin. Beide sind 48 px breit, jedes Element ein Quadrat von 40 px
mit einem Symbol von 20 px — dieselben Proportionen wie die Aktivitätsleiste von VS Code und
vergleichbare Workbenches; eine breitere Leiste nimmt nur dem Editor Platz. Die Maße stehen
einmal in `nav.ts` (`RAIL_*`).

**Ein Raster für Leiste und Seiten** (2026-12-11). Jede Seite im Gerüst – die Projekt-Workbench
wie die globalen Seiten – beginnt 4 px tiefer (Innenabstand der Leiste, `SHELL_PAD`) mit einer
**oberen Leiste** von 36 px (`TOP_BAR` in `components/layout/topBar.ts`, Bedienelemente h-7) und
lässt darunter den Abstand der Leiste von 4 px. Die Logo-Zelle der Leiste ist so hoch wie diese
obere Leiste: Logo, Seiten- oder Projekttitel und Leiste haben eine Mittellinie, und die Blätter
beginnen genau beim ersten Leisteneintrag (44 px). In der Workbench läuft die obere Leiste über
alle Spalten: der Projektname über dem Seitenpanel (Link zu den Projekteinstellungen), die
Werkzeugleiste des Hauptbereichs, der Chat-Schalter über dem Chat-Panel.

**Bänder und Reiterleisten** teilen sich Tokens (`index.css`): `--tab-band` (= `--panel-header`)
nur wenig dunkler als das Blatt, der aktive Reiter in `--tab-active` (dem Blatt), inaktive
Beschriftungen in `--tab-fg-muted`; keine farbigen Balken an Reitern. Editor-Reiter, PDF- und
Problemzeile, Köpfe von Seitenpanel und Chat-Dock, `Tabs` und `Segmented` nutzen sie alle.
**Reiter sind schwebende Pillen** (`ui/tabs/pill.ts`, der Look der Editor-Reiter von mdeo-cloud): die
Datei-Reiter des Editors und jeder `Tabs`-Schalter sitzen als h-7-Pillen auf ihrem h-10-Band, nie mit
dem Blatt darunter verbunden (zwischen Pille und Editor bleibt Band sichtbar); die aktive Pille hat die
Farbe des Blatts und eine Haarlinie `--tab-edge`, ein inaktiver Reiter ist gedämpfter Text und bekommt
beim Hover dieselbe Pille zu 60 % (`--tab-hover`). Die Editor-Leiste ist eine Tastatur-Tablist (Pfeile,
Pos1/Ende, Entf schließt). `Segmented`-Schalter bleiben segmentiert.

**Ziehgriffe** sind Sashes wie in VS Code (`ResizableHandle gap`): eine Fuge von 4 px mit 8 px
Trefferfläche, in Ruhe unsichtbar, nach 150 ms Hover und beim Ziehen im Fokus-Blau gefüllt, und
nur entlang der Blätter (`--sash-top` kürzt Griffe, deren Spalten mit der oberen Leiste beginnen).
**Verborgene Panels klappen ein, statt zu verschwinden**: Seitenpanel, Chat-Panel, Quelltext/PDF
des Layout-Schalters und der Review-Rand behalten ihren Inhalt (Monaco-Editoren, Gliederung, Zoom
und Scrollstand des PDFs, Eingabe im Dock); reka `collapse()`/`expand()` stellt die Aufteilung
wieder her.

Einstellungen sind **Dialoge, keine Seiten** (2026-12-11): Wer etwas umstellt, soll dafür nicht
das Manuskript oder Paper verlassen, an dem er gerade arbeitet. Die globalen Einstellungen
(`SettingsDialog`, einmal in `App.vue` eingehängt) und die Einstellungen eines Projekts
(`ProjectSettingsDialog`, von der Projektleiste innerhalb des Projekts eingehängt, wo der
Projektkontext liegt) öffnen sich beide über der aktuellen Seite. Ihr Zustand ist die Query
(`?settings=<bereich>`, `?projectSettings=<bereich>`, siehe `components/settings/dialogQuery.ts`),
so bleibt ein Dialog verlinkbar und übersteht ein Neuladen; die früheren Seitenadressen leiten
dorthin um. Sprache und Design stehen in den Einstellungen (Darstellung), nicht in der Leiste.

Der **Dateibaum** (`components/editor/tree/`) folgt dem Projekt-Dateibaum von mpa-corpus: EIN
Baum-Widget, keine rekursiven, in sich geschlossenen Zeilen. Welche Zeile die Pfeiltasten
erreichen, hängt davon ab, welche Zeilen gezeichnet sind; deshalb wird der Baum so flachgelegt,
wie er gezeichnet ist (`visibleRows` in `treeContext.ts`), und jede Frage nach Nachbarn (Pfeile,
Pos1/Ende, Tippsuche, die Zeile, in der ein neuer Eintrag benannt wird) an diese Liste gestellt;
jede Zeile zeichnet eine Führungslinie je geöffnetem Ordner, in dem sie hängt (`guideLeft`: ein
Icon, 14 px, je Ebene, die Linie durch die Mitte des Ordner-Chevrons). Zustand und Verhalten
liegen in `useFileTree.ts`/`treeKeys.ts` und erreichen die Zeilen per Injection (`fileTreeKey`).
Der Baum ist ein einziger Tab-Stopp (wandernder `tabindex`); der Fokus öffnet keine Dateien,
Enter tut es. Benennen (neue Einträge und Umbenennen) geschieht in der Zeile (`TreeNameInput`),
geprüft wie `normalise` auf dem Server; nur die Löschbestätigung ist ein Dialog. Anders als in
mpa-corpus ist der Baum nach Namen sortiert, ein Ablegen landet daher in einem ORDNER (eine
Dateizeile reicht es an ihren Ordner weiter, der hervorgehoben wird) statt zwischen Zeilen, und
es gibt keine Mehrfachauswahl und keine Virtualisierung (ein Manuskript hat Dutzende, nicht
Tausende Dateien).

**Jede andere Zeilenliste** (Literatur, Verify-Warteschlange, Suchergebnisse, Gliederung,
Projekte, Chats, Berichte, Quellen im Chat, die Strukturlisten des Paper-Readers, Historie,
Probleme) hat EIN Tastaturmodell, das von VS Code: Die Liste ist ein einziger Tab-Stopp
(wandernder `tabindex`), ↑/↓ bewegen den Fokus Zeile für Zeile, Pos1/Ende springen an die Enden,
Enter und Leertaste öffnen die Zeile, und die fokussierte Zeile wird ins Bild gescrollt.
`useRowListKeys` (`lib/rowList.ts`) liest die Zeilen aus dem DOM: Eine Zeile trägt `data-row`,
ihr Hauptlink `data-row-main`, wenn er in ihr liegt; andere Bedienelemente einer Zeile (Aktionen,
das Notizfeld) behalten ihre Tasten und verlassen in jeder Zeile außer der aktuellen die
Tab-Reihenfolge. Eine fokussierte Zeile zeigt `row-focus` (`index.css`): eine 1-px-Linie in
`--ring` knapp innerhalb des Zeilenrands, eine Outline, also ohne Halo, ohne geänderten Radius und
ohne Verschiebung; eine Zeile, deren Hauptlink fokussiert ist, wirkt fokussiert, der Link selbst
zeichnet nichts. Der 3-px-Ring gehört zu Bedienelementen (Buttons, Eingabefelder): Auf einer
Zeile war er ein dicker grauer Kasten in der Zeile, den jede Pfeiltaste nach einem Klick zum
Vorschein brachte (Chromes focus-visible). Hover-Aktionen liegen über dem Zeilenende, ohne den
Titel neu umzubrechen; in der fokussierten Zeile sind sie angeordnet, aber durchsichtig, bis Tab
eine davon erreicht, so verdeckt das Durchlaufen einer Liste mit den Pfeilen nie einen Titel. Der
Dateibaum behält sein eigenes Modell und trägt denselben Look.

## Lange PDFs und Ränder

Ein PDF mit 400 Seiten, eine Datei mit 300 Kommentaren oder eine Prüfliste mit 1000 Aussagen dürfen
nicht mehr kosten als das, was zu sehen ist. Gemessen an einem 400-seitigen PDF (Dev-Server): Der
Viewer setzte früher 400 Seitenkomponenten ein (400 Seiten-Proxies, Observer und Textebenen), las
beim Laden den Text aller Seiten und suchte in jedem Scroll-Frame die aktuelle Seite, indem er die
Seiten eine nach der anderen vermaß; die erste Seite erschien erst, als all das eingerichtet war
(Sekunden), und schnelles Scrollen verlor die meisten Bilder.

**PDF-Viewer** (`components/pdf/`). Jede Seite behält einen Kasten in der Spalte, damit Scrollhöhe
und Scrollleiste (`ScrollThumb`) vom ersten Bild an die des ganzen Dokuments sind, aber nur die
Seiten innerhalb von zwei Viewport-Höhen um die Ansicht sind `PdfPage`-Komponenten
(`pageWindow.ts`, `usePageWindow.ts`); die übrigen sind schlichte Kästen gleicher Größe und Optik
(`data-page`, `data-page-placeholder`). Das Fenster wird berechnet, nicht gemessen: Seitengrößen bei
Maßstab 1 (der Kasten von Seite 1, bis die eigene Größe einer Seite bekannt ist: aus ihrem Proxy,
sobald sie eingesetzt wird, oder aus dem Suchindex), Zoom, Abstand und Innenrand ergeben die
Oberkante jeder Seite (`pageTops`), eine binäre Suche liefert in jedem Scroll-Frame das Fenster und
die aktuelle Seite — ohne Layout-Abfragen. Die Seiten des Zitatfokus und des aktiven Suchtreffers
bleiben eingesetzt, wo immer der Leser ist (ihre Komponente merkt sich, dass sie schon dorthin
gescrollt hat). Eine eingesetzte Seite rastert weiterhin nur nahe der Ansicht und gibt das Raster
wieder ab, wenn sie sie verlässt (IntersectionObserver, 150 %). Der Suchindex (der Text aller Seiten)
entsteht, wenn die Suche zum ersten Mal geöffnet wird (`ensureText`), nicht beim Laden. pdf.js kennt
keinen billigeren Weg zu allen Seitengrößen als ein `getPage` je Seite; die Größen kommen deshalb mit
den Seiten.

**Eine Stelle zeigen** (`reveal.ts`, `revealGoals.ts`). Die Quellmarkierung des gewählten
Randeintrags oder Prüfsatzes und der Beleg eines Zitats werden in zwei Schritten ins Bild geholt, die
sich wiederholen, bis sie zur Ruhe kommen: erst zur Seite springen (ihr Kasten existiert auch, wenn
sie nicht eingesetzt ist), dann die Markierung finden — ihre SyncTeX-Kästen auf dem Seitenkasten,
ihre gemalten Kästen, sobald die Seite gerendert ist — und dorthin scrollen; nach 0,45, 0,9 und
1,6 s und bei jeder Änderung von Seitengrößen oder Zoom wird erneut geprüft und die Markierung
zurückgeholt, wenn das Layout sie um mehr als 48 px verschoben hat. Eine Markierung ganz am Rand der
Ansicht gilt als nicht gezeigt. Nur eigenes Mausrad, Wischen, Ziehen (ein Zeiger, der sich bewegt
hat, kein Klick) oder eine Scrolltaste des Lesers beendet das; die Tasten der Prüfliste (V/R/S/←/→,
während das PDF den Fokus hat) und das eigene Scrollen des Viewers nicht. Das späte Nachrichten eines
Seitensprungs weicht einer laufenden Anzeige, und ein Neubau prüft die Markierung erneut, sofern der
Leser seitdem nicht gescrollt hat.

**Prüfrand** (`ReviewMargin.vue`, `lib/annotations/marginWindow.ts`). Das Layout aller Einträge
bleibt (es ist rein und billig, und eine Karte weit unten schiebt die folgenden weiter), aber
gerendert werden nur die Karten bis eine Bildschirmhöhe über und unter dem sichtbaren Band, dazu die
fokussierte Karte, der Entwurf, die Karte, die neu verankert wird, und die Aussagenkarte unter einem
Ziehen. Kartenhöhen werden gemessen, sobald eine Karte gerendert ist, und je Eintrag und Zustand
behalten (`useCardHeights`: eingeklappt und aufgeklappt getrennt), damit der Stapel nicht springt,
wenn eine Karte zurückkommt; ungemessene Karten nutzen eine Schätzung. Das Layout ist über Zeilen und
Höhen der Einträge memoisiert (ein Tastendruck, der keine Karte verschiebt, rendert nichts neu), und
die gerenderte Menge ändert sich nur, wenn eine Karte das Band betritt oder verlässt; beim Scrollen
bewegt sich je Frame nur eine Transformation.

Wächter: vitest `onlyAWindowOfPdfPagesIsMountedAndPlaceholdersKeepTheHeight.test.ts`,
`aMarkIsScrolledIntoViewUntilItSettlesOrTheReaderTakesOver.test.ts`,
`marginCardsOutsideTheBandAreNotRenderedButTheFocusedOneIs.test.ts`; e2e
`long-pdfs-margins-and-queues-render-only-what-is-in-view.spec.ts` (Anzahlen, keine Zeiten:
begrenzte Seitenkomponenten bei 400 Seiten, begrenztes DOM des Prüfrands, die Markierung einer
späteren Seite im Prüfmodus im Bild).
