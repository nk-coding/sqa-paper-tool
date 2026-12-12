# Schreibprojekte: Literatur, Annotationen und Agenten

Backend-Paket `sqa_papers.writing` (Stream F des Schreib-Ausbaus, siehe `docs/WRITING.md`; die
projektzentrierte Struktur aus `docs/REORG.md` hat Vorrang). Es verbindet das optionale
LaTeX-Manuskript eines Projekts mit den eigenen Papern des Projekts (seiner Literatur,
`project_papers`): Literatur kommt aus den Projektpapern, Claims im Text verweisen auf
Belegelemente dieser Paper, und Agenten lesen, schlagen vor oder bearbeiten.
Andere Streams werden nur über `writing/_ext.py` erreicht (verzögerte Importe von `projects`,
`ydocs`, `anchors`, `builds`).

## Literatur

- Alle Paper des Projekts (`project_papers`, hinzugefügt unter „Literatur“, von einem
  Agenten oder über `POST /bib/add`, das das Paper dem Projekt hinzufügt) landen in der
  generierten, schreibgeschützten `sqa-refs.bib` (`project_files.generated = 'sqa-refs'`,
  geschrieben mit Herkunft `system`). Ein Projekt ohne Manuskript hat keine Dateien und keine
  `sqa-refs.bib`; wird später ein Manuskript hinzugefügt, wird sie gefüllt.
- **Verwaltete Schlüssel ändern sich nie von selbst.** Ein Paper bekommt seinen Schlüssel einmal
  (`project_bib_keys`, Quelle `managed`): den Schlüssel seines importierten BibTeX-Eintrags
  (`project_papers.bibtex_key`), wenn frei, sonst `<nachname><jahr><wort>` mit a/b-Suffixen
  (`bibtex.make_key`). Metadatenänderungen schreiben den Eintrag neu, nicht den Schlüssel; wird ein
  Paper aus dem Projekt entfernt, verschwindet es aus der Datei, sein Schlüssel bleibt reserviert
  und kehrt unverändert zurück. Die einzige andere Änderung ist eine ausdrückliche durch
  Bearbeitende (nächster Punkt).
- **Der Eintrag eines Papers ist Projektdatum** (`writing/paper_bib.py`, Wächter
  `test_writing_an_edited_paper_entry_lands_in_sqa_refs_bib.py`,
  `test_writing_a_paper_key_changes_only_to_a_free_key.py`,
  `test_writing_paper_bibtex_follows_roles_and_hides_confidential_papers_from_guests.py`).
  `GET|PUT|DELETE /projects/{id}/papers/{paper_id}/bibtex` und die Werkzeuge `get_paper_bibtex`,
  `set_paper_bibtex`, `reset_paper_bibtex` (eine Implementierung). Der Eintrag in `sqa-refs.bib`
  ist `project_papers.entry` (`{type, fields, order}`; jsonb verliert die Reihenfolge, `order` hält
  die getippte Feldfolge) oder, ohne ihn, aus den Metadaten in `papers` erzeugt. Warum auf
  `project_papers`: Die Paper-Zeile teilen sich alle Projekte, die das Paper halten, und die
  BibTeX-Vorlieben eines Projekts (Schreibweise von booktitle, geschützte Großbuchstaben) dürfen
  weder in ein anderes durchsickern noch von ihm überschrieben werden. `PUT` nimmt genau einen
  Eintrag (`bibtex.parse_one`: Werte wie geschrieben ohne äußere Begrenzer, Leerraum
  zusammengefasst; `422 invalid_bibtex` mit `Line N:` bei Parser-Abbruch, doppelten oder
  unbalancierten Feldern, Text außerhalb, `@string`/`@preamble`); ein Eintrag gleich dem erzeugten
  wird als NULL gespeichert und folgt so weiter den Metadaten. `DELETE` setzt NULL (verwirft auch
  einen importierten Eintrag). Speichern pinnt den Schlüssel (ein behaltener Platzhalter
  `anonpaper…` wird nicht mehr neu abgeleitet). Ein neuer Schlüssel muss frei sein von jeder Zeile
  in `project_bib_keys` (reservierte eingeschlossen) und jedem .bib-Eintrag (`409 key_taken`); ein
  Schlüssel, den ein `\cite` nutzt (`latex.cite_key_spans`, Kommentare ausgeblendet), braucht
  `rename_citations`, sonst `409 key_cited` mit den Dateien. Umbenennen ist ein
  `ydocs.apply_edits` je .tex-Datei mit `expect` auf jeder Stelle (eine gleichzeitige Änderung →
  `409 conflict`, die Transaktion wird zurückgerollt); geöffnete Editoren folgen live, Anker
  bleiben, `claims.cite_keys` ziehen per `array_replace` mit. Einer eigenen .bib zugeordnete Paper
  (Quelle `user`) sind hier schreibgeschützt (`mode: user`, Pfad und Zeile;
  `409 defined_in_user_bib`). Lesende lesen, Bearbeitende schreiben, Gäste über Freigabelinks
  schreiben nie (wie bei jeder Paper-Änderung); externe Aufrufer bekommen 404 für vertrauliche Paper.
- `POST /bib/add` mit `key` vergibt genau diesen Schlüssel (Schnellkorrektur für ein
  unaufgelöstes `\cite`): `409 key_taken`, wenn ein anderes Paper oder eine .bib-Datei ihn hat,
  `409 paper_has_key`, wenn das Paper schon unter einem anderen Schlüssel zitiert wird.
- Eigene .bib-Dateien werden den Papern des Projekts zugeordnet: DOI → arXiv-ID → normalisierter Titel
  + Jahr (Quelle `user`, `match` = `doi|arxiv|title|NULL`); ein verwalteter Schlüssel hat Vorrang.
- `GET /bib` erzeugt `sqa-refs.bib` neu, wenn sie veraltet ist (sonst kostet es fast nichts);
  dem Projekt hinzugefügte Paper erscheinen so ohne Hook im Code der Literatur.
- **Vertrauliche Paper** bleiben in der verwalteten Datei (Mitglieder müssen kompilieren), externe
  Aufrufer – Agent-Tokens und Gäste über Freigabelinks (`Who.is_external`) – sehen sie aber nie:
  `read_project_file`, die Raw-Route, die Projektsuche und ZIP-Downloads liefern `sqa-refs.bib`
  ohne ihre Einträge (`refs.external_bib`, ein Kommentar im Kopf zählt die weggelassenen), Gäste
  und Tokens betreten ihren Live-Raum nie (Close-Code 4403), `GET /bib`, die Paperliste des
  Projekts und `GET /claims` lassen sie weg, und ein solches Paper als Literatur oder Beleg
  hinzuzufügen ergibt 404. Claims erreichen sie nur mit Adressen und Locators: kein Item-Text,
  kein Urteil. Die ungedeckelten internen Routen `verify` / `suggest-evidence` lehnen sie ab.
  Auch Git-Klone verlassen die Plattform, daher ist jeder Snapshot die externe Sicht
  (`refs.external_files`; das Sidecar ohne vertrauliche Belege), und ein gepushtes Sidecar
  entfernt nie Belege, die es gar nicht enthalten konnte.
  *Seit 2026-12-11 (docs/PLAN.md §10)* sehen Agent-Tokens vertrauliche Paper in der Paperliste, den
  Literatur-Werkzeugen und ihren BibTeX-Einträgen (`Who.hides_confidential` gilt nur für Gäste; wie
  viel Text sie bekommen, entscheidet `access.visibility.whole_paper_allowed`) und schalten die
  Markierung nie um. Die Dateien oben (`sqa-refs.bib` als Datei, ZIP, git) bleiben auch für Tokens
  die externe Sicht; das kompilierte PDF und das Log können vertrauliche Paper zitieren, gewollt.
  Claims (`claims.views(who)`):
  Tokens verknüpfen, zitieren, sehen und entfernen Belege vertraulicher Paper; deren Item-Text bleibt
  zurückgehalten (Adresse und Locator; der Text nur über die begrenzten Paper-Werkzeuge), Belege
  offener Paper kommen mit Text, Beleg-Notizen bleiben bei allen Papern intern. Gäste behalten die
  oben beschriebene Sicht ([Prüfung von Aussagen](./claim-verification#sichtbarkeit)).

## Anker, Kommentare, Claims, Vorschläge

Jede Annotation hängt an einem Anker von Stream B (haftende Yjs-Positionen + TextQuote als
Rückfall). Routen nehmen Offsets (`start`, `end`) oder die RelativePositions des Browsers
(`rel_start`/`rel_end`, base64); kann der Server diese noch nicht einordnen (Client-Update noch
nicht gespeichert), werden die Offsets verwendet, ohne Offsets lautet die Antwort
`409 positions_unknown`.

- **Claims**: `citation`-Claims sitzen auf einem Satz mit `\cite` (`cite_keys` aus dem
  verankerten Text), `free`-Claims überall. Belege müssen ein vorhandenes Element eines
  analysierten Papers nennen und speichern dessen aktuelle Datei (`claim_evidence.file_id`), damit
  das Zitat die PDF-Version trägt. `GET /claims/scan` listet jede Zitierstelle (natbib, biblatex,
  Sternformen, Multicites; Kommentare übersprungen) mit Satz und abdeckendem Claim. `verify` ruft
  `access.verify` je zitiertem/angehängtem Paper auf (interner Aufrufer: vertrauliche Paper
  erlaubt, kein Budget); Status = bestes Urteil je Paper (supported > partial > contradicted >
  unsupported), herabgestuft auf `partial`, wenn eine Zahl des Claims in den angehängten Belegen
  fehlt. `suggest-evidence` nutzt die hybride Suche über die zitierten Paper (freie Claims: alle
  Paper des Projekts).
- **Vorschläge** speichern den ersetzten Text (`original`). Annehmen (Editor) wendet ihn über
  `ydocs.service.apply_edits(expect={start: original})` an; ist der Anker verwaist oder der Text
  dort geändert, wird der Vorschlag `stale` und die Antwort ist `409 stale`. Leere Bereiche sind
  Einfügungen. `turn_id` nennt den Chat-Zug, der ihn vorgeschlagen hat („alle aus diesem Zug
  annehmen“).
- **Sidecar** `.sqa/claims.json` (`writing.sidecar`, von der Git-Brücke aufgerufen): stabiles JSON
  aller Claims (Anker-Zitat/Präfix/Suffix/Pfad/pos_hint, Art, Zitierschlüssel, Status,
  Beleg-Adressen). Der Import aktualisiert nach id und verankert über das Zitat neu; fehlende Claims
  bleiben erhalten, nur ids unter `deleted` werden gelöscht; `status` wird nie aus der Datei
  übernommen.
- **Element zitieren** (Drag & Drop im Editor, `cite_item` für Agenten): Schlüssel über `refs.add`,
  dann `\cite{key}` (oder Zitat + Zitierbefehl) an der Stelle, an ein `\cite` direkt davor angehängt;
  der Claim, der die Stelle abdeckte, bekommt das Element als Beleg, sonst entsteht ein
  `citation`-Claim auf dem Satz um den Zitierbefehl. Die Textregeln gibt es absichtlich zweimal:
  `writing/citing.py` (Server, ein Aufruf für Agenten) und `components/editor/latex/citeDrop.ts`
  (der Browser führt die Änderung selbst aus, damit sie ein lokaler Undo-Schritt über die
  Yjs-Bindung ist, was ein Server-Schreibvorgang nicht wäre). Ihre Wächter
  (`test_writing_an_agent_cites_an_item_and_links_its_claim_in_one_call.py`,
  `droppedEvidenceBecomesACiteOrAQuotation.test.ts`) prüfen dieselben Fälle; beide zusammen ändern.
  Der Browser legt den Claim erst an, wenn `GET /claims/context` denselben Satz liefert, den er
  sieht (der Server hat die Änderung), damit der Anker nie auf veraltete Offsets zurückfällt. Die
  Drag-Nutzlast (`application/x-sqa-evidence+json`) trägt die Adresse eines Elements und seinen Text
  (gekappt), nie mehr.

Rollen: Lesen braucht `viewer`; Kommentare, Claims, Belege, Prüfung und Vorschlagsmodus brauchen
`commenter`; Vorschläge annehmen/ablehnen, Projektpaper hinzufügen oder entfernen und Literatur hinzufügen
braucht `editor`. Jede Änderung sendet ein Projektereignis (`comments`, `claims`, `suggestions`, `refs`).

## Projekt-Chat (Agent in der Plattform)

Jeder Chat gehört zu einem Projekt: `POST /api/projects/{id}/chats` (Mitglied ≥ viewer) legt
einen an, dessen Umfang die Paper des Projekts sind (vertrauliche eingeschlossen: der Chat ist
intern); `GET /api/projects/{id}/chats` listet sie (privat für ihren Besitzer, bis sie mit den
Mitgliedern geteilt werden). Einen globalen Chat gibt es nicht. Hat das Projekt ein Manuskript,
bekommt der Agent neben den Paper-Werkzeugen (`chat/project_tools.py`):

| Werkzeug | Rolle | Tut |
|---|---|---|
| `list_project_files` | viewer | Dateibaum (generierte Dateien als schreibgeschützt markiert) |
| `read_project_file` | viewer | nummerierte Zeilen `start_line..end_line`, ≤ 400 Zeilen / 40k Zeichen |
| `search_project` | viewer | grep (Regex ohne Groß-/Kleinschreibung, sonst wörtlich) → `pfad:zeile: text` |
| `get_diagnostics` / `compile` | viewer | letzter Build / jetzt bauen, mit Diagnosen |
| `list_claims` | viewer | Claims mit Status, Zitierschlüsseln, Beleg-Adressen |
| `attach_evidence` | commenter | Belegelement an einen Claim (per id oder `path` + eindeutigem `quote`; legt den Claim an) |
| `propose_edit` | commenter | eindeutiges exaktes `find` → `replace` als **Vorschlag**, nie direktes Schreiben; `evidence` `[{sentence, address}]` wird beim Annehmen als Aussagen verknüpft ([Prüfung von Aussagen](./claim-verification)) |

Ein Schreibwerkzeug gibt es bewusst nicht (Guard
`test_writing_the_project_agent_cannot_write_directly.py`). Die Mitgliedschaft wird bei jedem
Aufruf neu geprüft.

**SSE**: Zusätzlich zu den Chat-Ereignissen (`chat/engine.py`) sendet ein Chat
eines Projekts mit Manuskript `{"type": "suggestion", "id", "path", "status": "pending", "turn_id"}`, wenn
`propose_edit` einen Vorschlag angelegt hat, damit der Review-Rand neu lädt. Das Ereignis ist nur
live (nicht in den Schritten des Zugs gespeichert; der Werkzeugschritt `propose_edit` schon) und
wird vom Chat-Reducer ignoriert. Der Projekt-Ereignisstrom sendet zusätzlich
`suggestions`.

## Externe Agenten

Agent-Tokens werden in einem Projekt angelegt und gelten nur dort (`api_tokens.project_id`); die
Projektwerkzeuge (`access/tools.py`, Scopes `projects:read` / `projects:write`) nehmen kein
Projekt als Argument und stehen unter [Agenten anbinden](../agents/mcp.md). Sie bearbeiten direkt
(Herkunft `token`), brauchen die Mitgliedschaft des Token-Kontos (Editor fürs Schreiben) und
werden mit `audit_log.project_id` protokolliert.
