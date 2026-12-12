# Agent-API und Freigabegrenzen

Externe Agenten erreichen dieselben Werkzeuge über MCP (`/mcp`, Streamable HTTP, zustandslos)
und REST (`/api/v1/agent/*`). Beide authentifizieren mit
`Authorization: Bearer sqa_pat_<prefix>_<secret>`.

Ein Token gehört zu einem Projekt (`api_tokens.project_id`, angelegt über
`POST /api/projects/{id}/tokens` von Mitgliedern mit Rolle ≥ Editor). Der Principal trägt diese
`project_id` (`auth.models.Principal`), `access.tools.Viewer` erhält sie, und jedes Werkzeug
leitet das Projekt aus dem Token ab: Paper-Werkzeuge sehen die Paper des Projekts
(`access.visibility`; vertrauliche nur als begrenzte Auszüge), Projektwerkzeuge nehmen kein `project`-Argument. Das Token handelt
als sein Benutzer mit dessen aktueller Rolle im Projekt; wer das Projekt verlässt, beendet damit
auch das Token. Alte kontoweite Tokens (ohne `project_id`) hat Migration 009 widerrufen; sie
werden abgewiesen.

| Werkzeug | Berechtigung |
|---|---|
| `find_paper`, `paper_status`, `paper_overview` | read |
| `list_figures`, `list_tables`, `list_equations`, `list_references`, `get_reference` | read |
| `get_figure` (PNG-Bild), `get_table` (Zellen + optionales Bild) | read |
| `search_paper`, `search_papers` (über das Projekt), `get_passage`, `find_statement` | read |
| `register_paper` (fügt ein Projektpaper hinzu; ohne PDF, bis eines hochgeladen wird) | register |
| `verify_claim`, `verify_status` | verify |
| `get_project`, `list_project_files`, `read_project_file`, `compile_project`, `get_project_build`, `get_project_diagnostics`, `get_project_build_log`, `get_project_pdf`, `list_compile_targets`, `get_project_word_count`, `list_project_claims`, `get_paper_bibtex` | projects:read |
| `write_project_file`, `edit_project_file`, `set_project_main_file`, `add_claim_evidence`, `cite_item`, `set_paper_bibtex`, `reset_paper_bibtex` | projects:write |

Jedes Ergebnis trägt Eintragsadressen und einen Deep-Link, über den ein Mensch nachprüfen kann.

## Freigabegrenzen

Entscheidung 2026-12-11 (docs/PLAN.md §10): Ein Token darf ein Paper, das sein Projekt **nicht
vertraulich** hält, ganz bekommen; ein **vertrauliches** darf es nie wieder zusammensetzen können.
`access.visibility.whole_paper_allowed(conn, viewer, paper_id)` entscheidet (interne Nutzer: immer;
Tokens: nicht vertrauliche Projektpaper; Gäste von Freigabelinks: nie), `access.budget.caps_for` und
`remaining_chars` folgen dem.

- **Nicht vertrauliche Projektpaper**: `get_paper_text` (alle Elemente in Lesereihenfolge,
  seitenweise), `get_paper_pdf` / `GET /api/v1/agent/paper.pdf` und unbegrenzte Auszugswerkzeuge;
  kein Budget. Aufrufe werden mit ihren Zeichen protokolliert.
- **Vertrauliche Projektpaper**, je Antwort: höchstens `EXTERNAL_MAX_SENTENCES` (10) Sätze und
  `EXTERNAL_MAX_CHARS` (4000) Zeichen Papertext; je Benutzer (alle seine Tokens) und Paper:
  `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000) Zeichen in 24 h, berechnet aus `audit_log`.
  Abbildungen, Tabellen, Metadaten und Urteile zählen nur mit ihrem Text. Kein PDF, kein Volltext
  (`confidential`, 403).
- Paper anderer Projekte existieren für Tokens nicht (`not_found`), auch wenn ein anderes Projekt
  dasselbe Paper offen hält. Gäste von Freigabelinks sehen vertrauliche Paper nie
  (`visibility.hides_confidential`).
- Das kompilierte Manuskript-PDF und sein Log können vertrauliche Literatureinträge enthalten; das
  ist gewollt (das Manuskript ist die eigene Ausgabe des Projekts). Git-Klone, Zip-Downloads und
  `sqa-refs.bib` als Datei bleiben die externe Sicht ohne sie.
- Neue Uploads: `project_papers.starts_confidential` – ein PDF ohne öffentliche Kennung (DOI,
  arXiv-ID) beginnt vertraulich; per Kennung hinzugefügte Paper beginnen offen. Tokens schalten die
  Markierung nie um.
- Jeder Aufruf schreibt eine Zeile in `audit_log` mit seiner `project_id`, sichtbar für den
  Token-Besitzer (Aufrufprotokoll des Tokens in den Projekteinstellungen) und Administratoren.

## Aussagenprüfung

`verify_claim(paper, claim)`: hybride Suche im Paper → der LLM-Richter liefert striktes
JSON (`supported | partially | refuted | not_found`, Belegsatz-IDs, Begründung) → der Code
prüft, dass die Beleg-IDs existieren und jede Zahl der Aussage im Beleg vorkommt. Der Aufruf
wartet bis zu `VERIFY_WAIT_SECONDS` (60) und liefert sonst eine `job_id` für `verify_status`.

Client-Einrichtung: [Agenten verbinden](../agents/connect), [MCP-Werkzeuge](../agents/mcp).
