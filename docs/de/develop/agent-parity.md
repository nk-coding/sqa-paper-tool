# Agenten-Parität

Der ganze Schreibprozess eines Papers muss sich mit einem **externen Agenten** erledigen lassen, der
ein Projekt-Token hält – typischerweise Claude Code in einer VM neben dem Code, über den das Paper
geschrieben wird –, nicht nur von Menschen im Browser und vom internen Projekt-Chat. Regel
(CLAUDE.md, Invarianten):

> Jede Schreibfähigkeit, die ein Projektmitglied in der Oberfläche hat, steht auch Agenten mit
> Projekt-Token zur Verfügung (MCP + REST aus `access/tools.py`), außer diese Seite führt sie
> begründet als bewusst ausgeschlossen. Eine neue Fähigkeit der Oberfläche kommt mit ihrem Werkzeug,
> ihrer Matrixzeile und ihrem Wächter im selben Commit.

## Wie das durchgesetzt wird

- **Eine Quelle.** `backend/src/sqa_papers/access/agent_parity.py` (`ROWS`) führt jede Fähigkeit
  mit Status, den Werkzeugen und Projektrouten dahinter und dem Grund. Die Tabelle unten wird daraus
  erzeugt (`cd backend && uv run python -m sqa_papers.access.agent_parity` schreibt beide Sprachen neu).
- **Wächter** `test_every_writing_route_is_reachable_by_agents_or_listed_as_excluded.py` geht
  `api_routes(app)` durch und schlägt fehl, wenn eine Route unter `/api/projects/{project_id}` in
  keiner Zeile steht, eine Zeile eine nicht vorhandene Route oder ein nicht registriertes Werkzeug
  nennt, ein registriertes Werkzeug keine Zeile hat, die Route einer „nur REST“-Zeile für Tokens
  geschlossen ist, die Route einer ausgeschlossenen Zeile für Tokens offen ist, ohne dass ein
  benannter Test die Ablehnung beweist, oder diese Seite von der erzeugten Tabelle abweicht.
- **Wächter** `test_every_agent_tool_is_documented_in_both_languages.py`: Jedes Werkzeug der Registry
  steht mit seinem Scope in [MCP und REST](../agents/mcp) und dessen englischer Fassung.
- **Beweis** `test_a_claude_code_agent_writes_a_paper_with_only_a_project_token.py`: Nur mit einem
  Token schreibt ein Agent `main.tex` und einen Abschnitt, lädt eine Abbildung hoch, fügt ein Paper
  per arXiv-ID hinzu und lädt sein PDF hoch, findet Belege innerhalb der Grenzen, zitiert sie
  (`\cite` + Behauptung mit Beleg), kompiliert, liest Diagnosen, PDF und SyncTeX, legt ein zweites
  Wurzeldokument an, kompiliert es als Ziel und macht es zur Hauptdatei, beantwortet und erledigt
  einen Kommentar, kann eine parallele Änderung nicht überschreiben, lädt das Zip – und klont, pusht
  und sieht den Push im Live-Text mit demselben Token.
- **Ausschlüsse mit offenen Routen** beweist `test_tokens_are_refused_what_agent_parity_excludes.py`
  (und der Prüf-Wächter für „nur Menschen prüfen“).

So wird das Tor gelesen: `projects.access.project_viewer(…, tokens_ok=…)` markiert seine
Abhängigkeit mit `__tokens_ok__`; Agenten-Tore (`agent_principal`, `require_scope`) sind per
Definition Token-Tore.

## Eine Fähigkeit hinzufügen

1. Oberfläche und Route wie gewohnt bauen.
2. Das Werkzeug ergänzen (`access/tools.py` oder ein Modul in `access/project_tools/`), mit dem
   Scope, der zur Rolle passt (`projects:read` lesend, `projects:write` ändernd, `register` Literatur).
3. Die Zeile in `agent_parity.py` ergänzen; diese Seite neu erzeugen; das Werkzeug in
   `docs/agents/mcp.md` (EN + DE) beschreiben.
4. Sollen Agenten es nicht dürfen: Status `no`, ein Grund, und entweder bleibt die Route für Tokens
   zu (`tokens_ok=False`) oder der Handler lehnt ab und `guard` nennt den Test.

## Entscheidungen

- **Scopes.** Projekt lesen: `projects:read`. Jede Änderung an Text, Dateien, Kommentaren,
  Vorschlägen, Verlauf und Einstellungen: `projects:write`, mit der aktuellen Rolle des
  Token-Nutzers (Bearbeiter zum Schreiben, Kommentator für Kommentare). Literatur verwalten
  (hinzufügen, PDF hochladen, BibTeX importieren, Notiz, entfernen): `register` plus Bearbeiter-Rolle.
  Paper-Inhalte: `read`, immer begrenzt und budgetiert.
- **Direkt bearbeiten, aber sicher.** Werkzeuge schreiben in dasselbe Live-Yjs-Dokument wie die
  Editoren (minimaler Diff oder exaktes Suchen/Ersetzen); Menschen sehen Agenten-Änderungen live,
  Kommentare und Behauptungen bleiben verankert. `read_project_file` liefert den `sha256` der Datei;
  `write_project_file`/`edit_project_file` nehmen ihn als `expected_sha256` und antworten mit
  `conflict`, statt eine parallele menschliche Änderung zu überschreiben. `propose_edit` ist für
  Änderungen da, die eine Person freigeben soll.
- **Binäre Uploads.** `upload_project_file` / `upload_paper_pdf` nehmen Base64 (≤ 25 MB); größere
  Dateien gehen mit demselben Token über die Multipart-Routen. Beide zählen gegen ein Kontingent von
  120 Uploads pro Nutzer und Stunde (alle Tokens), aus `audit_log`.
- **Offene Paper ganz, vertrauliche begrenzt** (Entscheidung 2026-12-11, docs/PLAN.md §10). Ein
  Paper, das das Projekt nicht vertraulich hält, lässt sich ganz lesen (`get_paper_text`,
  `get_paper_pdf`, unbegrenzte Auszüge); ein vertrauliches nur in begrenzten, budgetierten Auszügen
  und einzelnen Abbildungen/Tabellen. Die Reader-Routen der Mitglieder bleiben für Tokens zu; nur
  Mitglieder setzen die Markierung; Gäste von Freigabelinks sehen vertrauliche Paper nie.
- **SyncTeX auf dem Server.** Agenten können nicht ins PDF klicken: `find_pdf_for_source` und
  `find_source_for_pdf` antworten in beide Richtungen aus der `output.synctex.gz` des Builds (eine
  Portierung des Browser-Parsers).
- **Eigentümer-Dinge bleiben bei Menschen**: Mitglieder, Freigabelinks, Tokens und ihr
  Aufrufprotokoll, Archivieren, Löschen und Kopieren des Projekts. Der interne Chat und seine
  Berichte sind nicht für Tokens (unbegrenzter, vertraulicher Text); ein externer Agent ist selbst
  der Agent.
- **Git oder Werkzeuge.** Massenarbeit an Dateien (viele Dateien, Binärdateien, Umbauten) geht am
  einfachsten über git mit einem Token mit Scope `git`: Ein Push wird dreiseitig in die
  Live-Dokumente gemischt. Literatur, Behauptungen, Kommentare, Kompilieren und SyncTeX sind Werkzeuge.

## Offene Punkte

- Zeilen *in Arbeit* baut ein anderer Strang; sie werden `tool` oder `no`, wenn er fertig ist.

## Matrix

<!-- parity:begin (generated from access/agent_parity.py) -->
| Bereich | Fähigkeit (Oberfläche) | Agent | Scope | Werkzeuge | Warum |
|---|---|---|---|---|---|
| Project | Projekt öffnen (Titel, Rolle, Manuskript, Git-URL) | Werkzeug | projects:read | `get_project` | Einstieg jeder Sitzung. |
| Project | Projekteinstellungen → Allgemein: Titel, Beschreibung, Rechtschreibsprache | Werkzeug | projects:write | `update_project_settings` | Einstellungen auf Bearbeiter-Ebene. |
| Project | Manuskript (Vorlage) zu einem reinen Literaturprojekt hinzufügen | nur REST | projects:write | – | Einmalige Einrichtung beim Anlegen; PATCH {manuscript: true, template} mit projects:write steht Agenten offen. |
| Project | Projekt archivieren oder löschen | ausgeschlossen | – | – | Über den Lebenszyklus entscheiden Menschen; ein Token darf sein eigenes Projekt nicht entfernen. |
| Project | Projekt kopieren | ausgeschlossen | – | – | Legt ein Projekt außerhalb des einen Projekts des Tokens an. |
| Project | Mitglieder sehen | nur REST | projects:read | – | Nur Namen und Rollen; GET members mit dem Token genügt. |
| Project | Mitglieder hinzufügen, ändern, entfernen | ausgeschlossen | – | – | Wer das Projekt sieht, bestimmt der Eigentümer; ein Token kann den Zugang nicht erweitern. |
| Project | Freigabelinks für Gäste | ausgeschlossen | – | – | Ein Token darf keinen Zugang an Personen außerhalb des Projekts vergeben. |
| Project | Agenten-Tokens und ihr Aufrufprotokoll | ausgeschlossen | – | – | Keine Selbst-Erweiterung; das Aufrufprotokoll ist die Aufsicht der Menschen über Agenten. |
| Project | Live-Aktualisierungen des Projekts (Ereignisstrom) | nur REST | projects:read | – | Server-Sent Events; MCP kennt keine Ströme, Agenten lesen erneut. |
| Files | Dateibaum | Werkzeug | projects:read | `list_project_files` | Orientierung. |
| Files | Datei öffnen | Werkzeug | projects:read | `read_project_file` | Text zeilenweise mit Version (sha256); Binärdateien über die Raw-Route. |
| Files | Im Editor schreiben | Werkzeug | projects:write | `write_project_file`, `edit_project_file` | Schreiben fließt in das Live-Dokument (minimaler Diff oder exaktes Suchen/Ersetzen); expected_sha256 verhindert das Überschreiben paralleler Änderungen. |
| Files | Live-Zusammenarbeit, Cursor, Anwesenheit | nur REST | projects:read | – | Werkzeug-Änderungen erreichen jeden offenen Editor live; der Yjs-Websocket ist für Browser. |
| Files | Neue Datei, neuer Ordner | Werkzeug | projects:write | `write_project_file`, `create_project_folder` | write_project_file legt fehlende Dateien an. |
| Files | Dateien, Bilder, Zips hochladen | Werkzeug | projects:write | `upload_project_file` | Base64 über das Werkzeug (≤ 25 MB) oder Multipart-REST; je Nutzer begrenzt. |
| Files | Umbenennen oder verschieben | Werkzeug | projects:write | `move_project_file` | Strukturarbeit. |
| Files | Dateien und Ordner löschen | Werkzeug | projects:write | `delete_project_file` | Der Verlauf behält jeden Stand. |
| Files | Projekt durchsuchen | Werkzeug | projects:read | `search_project` | Gleiche Regeln wie die Suchleiste. |
| Files | Im Projekt ersetzen | Werkzeug | projects:write | `replace_in_project` | Alle Dateien oder keine; expected_total schützt vor Änderungen seit der Suche. |
| Files | Gliederung | Werkzeug | projects:read | `project_outline` | Im Browser berechnet; das Werkzeug macht dasselbe auf dem Server. |
| Files | Quellen als Zip herunterladen | nur REST | projects:read | – | Binärer Massen-Download; Agenten nutzen git clone für dieselben Dateien. |
| Files | Projekt mit git klonen, holen, pushen | git | git | – | Massenarbeit an Dateien: mit dem Token klonen (Scope git), Push wird ins Live-Dokument gemischt. |
| Files | Rechtschreibprüfung, Wort ins Wörterbuch | Werkzeug | projects:write | `add_spelling_words`, `update_project_settings` | Die Prüfung nimmt Wörter (POST spellcheck); Wörterbuch und Sprache sind Werkzeuge. |
| Literature | Literaturliste mit Zustand, Schlüsseln, Notizen | Werkzeug | read | `list_project_papers`, `find_paper`, `paper_status` | `confidential` kennzeichnet Paper, die Tokens nur als begrenzte Auszüge bekommen. |
| Literature | Per DOI, arXiv-ID oder Titel hinzufügen (Wiederverwendung) | Werkzeug | register | `register_paper` | Wiederverwendung geschieht automatisch; nur Kennungen verlassen das Haus. |
| Literature | PDF eines Papers hochladen | Werkzeug | register | `upload_paper_pdf` | Je Nutzer begrenzt; ein PDF ohne DOI/arXiv-ID beginnt vertraulich. |
| Literature | BibTeX importieren | Werkzeug | register | `import_bibtex` | Mehrdeutige Einträge werden übersprungen (eine Person klärt sie im Dialog). |
| Literature | Notiz zu einem Paper | Werkzeug | register | `set_paper_note` | Projekttext, kein Papertext. |
| Literature | Paper als vertraulich markieren | ausgeschlossen | – | – | Bestimmt, was Agenten ganz bekommen und Gäste sehen, daher nur durch Mitglieder. |
| Literature | Paper entfernen | Werkzeug | register | `remove_project_paper` | Sein Schlüssel bleibt reserviert. |
| Literature | BibTeX-Eintrag eines Papers bearbeiten | Werkzeug | projects:read, projects:write | `get_paper_bibtex`, `set_paper_bibtex`, `reset_paper_bibtex` | Gleiche Regeln wie der Dialog (freie Schlüssel, zitierte nur mit Umbenennen). |
| Literature | Paper im Reader lesen (Gliederung, Abbildungen, Tabellen, Passagen) | Werkzeug | read | `get_paper_text`, `paper_overview`, `list_figures`, `list_tables`, `list_equations`, `list_references`, `get_figure`, `get_table`, `get_reference`, `get_passage`, `search_paper`, `find_statement` | Offene Paper ganz (Volltext in Lesereihenfolge); vertrauliche nur in begrenzten, budgetierten Auszügen. Die Reader-Routen sind für Mitglieder. |
| Literature | PDF eines Papers öffnen | Werkzeug | read | `get_paper_pdf` | Nur nicht vertrauliche Paper (Entscheidung 2026-12-11); ein vertrauliches verlässt das Haus nie ganz. |
| Literature | Literatur durchsuchen / Belege für einen Satz finden | Werkzeug | read | `search_papers` | Hybride Suche über die Paper des Projekts; Auszüge vertraulicher sind begrenzt und budgetiert. |
| Literature | Aussage an einem Paper prüfen | Werkzeug | verify | `verify_claim`, `verify_status` | LLM-Urteil mit Belegzitaten (begrenzt); nicht die menschliche Prüfung einer Behauptung. |
| References | Referenzen: Schlüssel und das verwaltete sqa-refs.bib | Werkzeug | projects:read, read | `list_project_papers`, `read_project_file` | Schlüssel stehen in der Literaturliste; die Datei liest sich wie jede andere (ohne vertrauliche). |
| References | Nicht aufgelöste \cite-Schlüssel und ihre Schnellkorrektur | Werkzeug | projects:read, projects:write | `list_unresolved_citations`, `assign_citation_key` | Stellen auflisten, dann einem Paper genau diesen Schlüssel geben. |
| Claims | Beleg in den Text ziehen: \cite + Behauptung mit Beleg | Werkzeug | projects:write | `cite_item` | Ein Aufruf: Schlüssel, Zitat und Behauptung. |
| Claims | Behauptungsübersicht, Zitierstellen | Werkzeug | projects:read | `list_project_claims` | Vertrauliche Belege nur als Adresse und Fundstelle; Elemente offener Paper mit Text. |
| Claims | Behauptungen anlegen, bearbeiten, löschen, neu verankern | Werkzeug | projects:write | `link_evidence`, `update_claim`, `delete_claim`, `reattach_claim` | link_evidence legt die Behauptung an einem Satz an. |
| Claims | Belege anhängen, ersetzen oder entfernen | Werkzeug | projects:write | `link_evidence`, `add_claim_evidence`, `replace_claim_evidence`, `remove_claim_evidence` | Jedes Element eines Projektpapers, auch vertraulicher (Gäste geteilter Links: nie vertrauliche). |
| Claims | Verknüpfungen prüfen (Urteile), Prüfliste, Prüfzustände | Werkzeug | projects:read, projects:write | `request_claim_check`, `list_claim_reviews` | Agenten fordern Prüfungen an und lesen Urteile und die Prüfzustände der Menschen. |
| Claims | Behauptung prüfen (bestätigt / abgelehnt mit Notiz) | ausgeschlossen | – | – | Nur Menschen prüfen: Agenten setzen nie einen Prüfzustand und verwerfen keine Aussage ohne Beleg (kein Werkzeug; die Routen verweigern Tokens). |
| Review | Kommentare lesen | Werkzeug | projects:read | `list_comments` | Prüfrand. |
| Review | Passage kommentieren, antworten | Werkzeug | projects:write | `add_comment`, `reply_comment` | Passagen über Pfad + eindeutiges Zitat. |
| Review | Eigene Kommentare ändern oder löschen | Werkzeug | projects:write | `update_comment` | Nur eigene. |
| Review | Diskussion erledigen oder öffnen | Werkzeug | projects:write | `resolve_comment` | Schließt die Rückmeldung ab. |
| Review | Verlorenen Kommentar neu verankern | Werkzeug | projects:write | `reattach_comment` | Verwaiste oder unscharfe Anker. |
| Review | Vorschläge lesen | Werkzeug | projects:read | `list_suggestions` | Begründungen des internen Agenten bleiben Tokens verborgen (können Papers zitieren). |
| Review | Änderung vorschlagen | Werkzeug | projects:write | `propose_edit` | Für Änderungen, die eine Person freigeben soll. |
| Review | Vorschläge annehmen oder ablehnen | Werkzeug | projects:write | `review_suggestion` | Bearbeiter-Rolle wie im Rand. |
| Review | Veralteten Vorschlag neu verankern | Werkzeug | projects:write | `reattach_suggestion` | Die neue Passage wird ersetzt. |
| Compile | Kompilieren (Hauptdatei oder anderes Wurzeldokument) | Werkzeug | projects:read | `compile_project` | Wartet oder kehrt sofort zurück; Betrachter sind wie in der Oberfläche begrenzt. |
| Compile | Kompilierziele | Werkzeug | projects:read | `list_compile_targets` | Wurzeldokumente. |
| Compile | Build-Status und Probleme | Werkzeug | projects:read | `get_project_build`, `get_project_diagnostics` | Diagnosen zeigen auf Projektdateien und Zeilen. |
| Compile | Rohes Protokoll | Werkzeug | projects:read | `get_project_build_log` | Seitenweise. |
| Compile | Kompiliertes PDF (ansehen, laden) | Werkzeug | projects:read | `get_project_pdf` | Die eigene Ausgabe des Projekts, keine Literatur. |
| Compile | SyncTeX und genaue Positionen: Quellzeile ↔ PDF-Position | Werkzeug | projects:read | `find_pdf_for_source`, `find_source_for_pdf` | Agenten können nicht klicken; die Werkzeuge antworten in beide Richtungen (mit dem genauen Punkt des Positions-Builds). |
| Compile | Hauptdatei wechseln | Werkzeug | projects:write | `set_project_main_file` | Bearbeiter-Rolle. |
| Compile | Engine und automatisches Kompilieren | Werkzeug | projects:write | `update_project_settings` | Projekteinstellungen → Manuskript. |
| Compile | Wortzahl | Werkzeug | projects:read | `get_project_word_count` | texcount. |
| History | Git-Klon-URL und Zustand | Werkzeug | projects:read | `get_project` | get_project enthält die Klon-URL. |
| History | Jetzt einen Stand sichern | nur REST | projects:write | – | Geschieht automatisch vor jedem Klonen, Holen und jeder Version. |
| History | Verlauf, Diffs, Datei zu einem Stand | Werkzeug | projects:read | `list_history`, `get_history_diff`, `read_file_at_version` | Stände sind die externe Sicht (keine vertraulichen Referenzen). |
| History | Dateien oder Projekt wiederherstellen | Werkzeug | projects:write | `restore_version` | Die Wiederherstellung ist selbst ein Stand. |
| History | Benannte Versionen | Werkzeug | projects:read, projects:write | `list_versions`, `create_version` | Git-Tags v/1, v/2, … |
| Internal agent | Projekt-Chat | ausgeschlossen | – | – | Der interne Agent liest vertrauliche Papers und unbegrenzten Text; ein externer Agent ist selbst der Agent. |
| Internal agent | Berichte | ausgeschlossen | – | – | Aus Chats mit unbegrenztem Papertext geschrieben. |

69 → Werkzeug: 53, nur REST: 6, git: 1, ausgeschlossen: 9, in Arbeit: 0
<!-- parity:end -->
