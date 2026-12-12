# Datenmodell

Migrationen sind nummerierte SQL-Dateien in `backend/src/sqa_papers/migrations/`.

## Paper

`papers` hat eine UUID `id` (für Browser-URLs) und eine kanonische `ref`:
`doi:10.xxx/yyy` (kleingeschrieben), `arxiv:2401.01234` oder `sqa:<ulid>`. `paper_aliases`
ordnet jede bekannte Kennung (DOI, arXiv, Semantic Scholar, OpenAlex, normalisierter Titel,
BibTeX-Schlüssel) einem Paper zu. `paper_files` hält PDF-Versionen (sha256, Seitenzahl,
Status). Status: `registered → pdf_uploaded → processing → ready | failed`.

## Einträge (Items)

Alles Belegbare ist eine Zeile in `items`, je Datei verschlüsselt:

| Schlüssel | Art |
|---|---|
| `page:5` | Seite |
| `sec:2.1` | Abschnitt (nummeriert, sonst `sec:<ordinal>`); `sec:abstract`, `sec:references` |
| `p:37` / `s:412` | Absatz / Satz |
| `fig:3`, `tab:1`, `eq:4` | Abbildung, Tabelle, Formel (ohne Nummer: `eq:u<n>`) |
| `cap:fig:3` | Bildunterschrift |
| `ref:12` | Literaturangabe |

Ein Schlüssel, der sich innerhalb einer Datei wiederholen würde, erhält den Zusatz `-2`
(`-3`, …). Literaturangaben stehen unter `sec:references`.

`locator` ist `{"page": 5, "rects": [[x0, y0, x1, y1], …]}` in PDF-Punkten, Ursprung oben
links, Seiten ab 1. `data` trägt Tabellenzellen, LaTeX, geparste Referenzen oder
Abbildungsbeschreibungen. `item_links` verbindet Einträge (`caption_of`, `cites`,
`refers_to`, `in_section`). `chunks` sind abschnittsbewusste Suchpassagen mit gespeichertem
`tsvector` und optionalem Embedding.

## Adressen

Die öffentliche Adresse eines Eintrags ist `<paper ref>#<item key>`, z. B.
`arxiv:2401.01234#fig:3`. Der Deep-Link für Menschen ist `/p/<paper uuid>?item=<key>`.

## Projekte halten die Paper, Protokoll

`009_projects_own_everything.sql`: Die Paper-Tabellen oben sind ein verborgener gemeinsamer
Bestand, der nach DOI, arXiv-ID und Datei-sha256 dedupliziert. Menschen sehen Paper nur über
`project_papers` (`project_id`, `paper_id`, `source`, `confidential`, `note`, importierter
BibTeX-`bibtex_key`/`entry`): Mitglieder sehen die Paper ihrer Projekte, Agent-Tokens
(`api_tokens.project_id`) alle Paper ihres Projekts (vertrauliche nur als begrenzte Auszüge) und
Gäste eines Freigabelinks nur die nicht vertraulichen (`sqa_papers.access.visibility`). Ein Projekt darf ein vorhandenes Paper nur
verknüpfen, wenn ein Projekt es nicht vertraulich hält (oder es reine Metadaten ohne Halter
sind); sonst bekommt es eine eigene Kopie (neue `sqa:`-ref, gleiche DOI/arXiv-ID in den
Spalten), sodass ein vertrauliches PDF nie in ein anderes Projekt gelangt und nichts verrät,
wer das Original hält. Ein Projekt-Paper ohne fertiges PDF erscheint als *PDF fehlt*
(früher „gesucht“).
`projects.manuscript = false` kennzeichnet ein Projekt nur mit Literatur.
`audit_log` hat eine Zeile je Agent-Aufruf (Token, Werkzeug, Paper, Eintrag, gelieferte
Zeichen, Projekt; die Paper-ref steht in `detail`).

Die Migration hat jede Sammlung in ein Projekt nur mit Literatur umgewandelt
(Besitzer und Bearbeiter bleiben), Schreibprojekten die Paper ihrer verknüpften Sammlungen
gegeben, Chats und Berichte in Projekte verschoben und Paper ohne Halter in ein Projekt
„Library (migrated)“ ihrer hochladenden Person gelegt. `010_drop_pre_project_tables.sql` hat
danach `collections`, `collection_editors`, `collection_papers`, `paper_requests`,
`project_collections`, `chats.collection_id`, `reports.collection_id` und `papers.confidential`
entfernt (vertraulich ist nur noch `project_papers`; Guard
`test_reorg_core_no_code_refers_to_dropped_tables.py`).

## Chats und Berichte

`004_chats.sql`: `chats`, `chat_turns`, `chat_messages` (der vollständige Modellverlauf —
es gibt keinen LangGraph-Checkpointer), `chat_sources` (Belegregister), `reports`
(Markdown mit Quellen; privat, mit Konten oder über `shared_all` mit allen geteilt).
