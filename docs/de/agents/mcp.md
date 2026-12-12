# Agenten anbinden (MCP und REST)

Externe Agenten erreichen das SQA Paper Tool über **MCP** (Streamable HTTP, zustandslos)
unter `<base>/mcp` oder über den **REST-Spiegel** unter `<base>/api/v1/agent/*`. Beide bieten
dieselben Werkzeuge mit denselben Regeln; sie werden aus einer Registry erzeugt
(`backend/src/sqa_papers/access/tools.py`).

## Token

Ein Token gehört zu **einem Projekt**: Es wird im Projekt unter **Projekteinstellungen →
Agent-Tokens** erstellt (Rolle Editor oder Eigentümer). Das Geheimnis (`sqa_pat_…`) wird nur
einmal angezeigt. Das Token handelt in Ihrem Namen, **nur in diesem Projekt**: Es sieht dessen
Paper (nie die dort als vertraulich markierten), Dateien und Claims und sonst nichts – kein
Werkzeug nimmt ein Projekt als Argument. Es erlischt, wenn Sie das Projekt verlassen oder das
Token widerrufen wird. **Einstellungen → Agent-Tokens** listet alle Ihre Tokens über alle
Projekte (nur lesend). Tokens aus der Zeit vor den Projekten (ohne Projekt) wurden widerrufen
und werden abgewiesen. Scopes:

| Scope | Erlaubt |
|---|---|
| `read` | Paper des Projekts finden, Struktur, Abbildungen, Tabellen, Literatur, Suche, Passagen |
| `register` | die Literatur des Projekts verwalten (Rolle Bearbeiter): `register_paper` (ohne PDF erscheint es unter „Literatur“ als fehlend), `upload_paper_pdf`, `import_bibtex`, `set_paper_note`, `remove_project_paper` |
| `verify` | `verify_claim`, `verify_status` |
| `projects:read` | das Projekt: Infos, Dateien lesen, kompilieren, Diagnosen, Claims, BibTeX-Einträge der Paper; Suche, Gliederung, Kommentare, Vorschläge, Verlauf, SyncTeX |
| `projects:write` | Projektdateien direkt bearbeiten (`write_project_file`, `edit_project_file`), Belege an Claims hängen, Paper-Elemente zitieren (`cite_item`), BibTeX-Einträge und Schlüssel der Paper ändern (`set_paper_bibtex`, `reset_paper_bibtex`); Ordner, Uploads, Verschieben und Löschen, Ersetzen über Dateien, Kommentare, Vorschläge (vorschlagen, annehmen, ablehnen), Wiederherstellen, Versionen, Einstellungen |
| `git` | das Repository des Projekts über HTTP klonen/pushen (Benutzername + Token als Passwort) |

Gesendet wird es als `Authorization: Bearer <token>`. Jeder Aufruf wird mit dem Projekt
protokolliert und ist für Sie im Aufrufprotokoll des Tokens (Projekteinstellungen) sichtbar.

## Regeln, mit denen Agenten rechnen müssen

- **Nicht vertrauliche Paper ganz, vertrauliche in Auszügen** (Entscheidung 2026-12-11). Ein Paper,
  das das Projekt nicht vertraulich hält (z. B. ein öffentliches arXiv-Paper), lässt sich ganz lesen:
  `get_paper_text` (jedes Element in Lesereihenfolge, seitenweise) und `get_paper_pdf`; die
  Auszugswerkzeuge sind dafür nicht begrenzt. Ein im Projekt **vertraulich** markiertes Paper
  (`confidential: true` in `list_project_papers`; hochgeladene PDFs ohne DOI/arXiv-ID beginnen so)
  ist nur in Auszügen erreichbar: Textantworten enthalten höchstens `EXTERNAL_MAX_SENTENCES` Sätze
  und `EXTERNAL_MAX_CHARS` Zeichen (`truncated: true`, wenn gekürzt) und zählen gegen ein Budget pro
  Benutzer (alle seine Tokens), Paper und 24 h (`EXTERNAL_BUDGET_CHARS_PER_PAPER`); ist es
  verbraucht, antworten Aufrufe mit `budget_exhausted` (HTTP 429); Abbildungen, Tabellen,
  Gliederungen und Urteile werden nicht angerechnet; `get_paper_text` / `get_paper_pdf` antworten
  mit `confidential` (HTTP 403). Jeder Aufruf wird in beiden Fällen protokolliert.
- **Es gibt nur die Paper des Projekts.** Paper anderer Projekte – auch Ihrer eigenen – sind
  `not_found`, auch wenn ein anderes Projekt dasselbe Paper offen hält.
- **Paper müssen analysiert sein.** Sonst liefern Werkzeuge `not_ready` (HTTP 409) mit
  Hinweis; `paper_status` nennt den Zustand.
- **Per Adresse zitieren.** Jedes Stück hat eine `address` wie `arxiv:2401.01234#fig:3` und
  einen `link`, der den Reader des Projekts mit hervorgehobenem Element öffnet; geben Sie den
  Link an den Menschen weiter.

## Werkzeuge

| Werkzeug | Scope | Argumente | Ergebnis |
|---|---|---|---|
| `find_paper` | read | `query`, `limit` | Paper des Projekts (ref, Titel, Autoren, Jahr, Zustand, Link) |
| `register_paper` | register | `identifier` | fügt das Paper dem Projekt hinzu: Paper, `created`, Hinweis |
| `paper_status` | read | `paper` | Zustand, Hinweis |
| `paper_overview` | read | `paper` | Metadaten, Abstract, Gliederung, Anzahl der Elemente |
| `list_figures` / `list_tables` / `list_equations` | read | `paper` | Schlüssel, Label, Bildunterschrift/LaTeX, Seite |
| `list_references` | read | `paper` | geparste Literatur, `in_project`-ref |
| `get_figure` | read | `paper`, `figure` (`3`, `Figure 3`, `fig:3`) | PNG + Bildunterschrift, Seite, Link |
| `get_table` | read | `paper`, `table`, `include_image` | Markdown-Zellen + Unterschrift (+ PNG) |
| `get_reference` | read | `paper`, `ref` | ein Literatureintrag |
| `search_paper` | read | `paper`, `query`, `k` | passende Sätze (begrenzt) |
| `get_passage` | read | `paper`, `item` (`s:412` oder `sec:2.1`), `around` | Sätze (begrenzt) |
| `find_statement` | read | `paper`, `text` | Fundstelle eines zitierten Satzes (Schlüssel, Seite, Link) |
| `verify_claim` | verify | `paper`, `claim` | `supported`/`partially`/`refuted`/`not_found`, Begründung, Belegzitate mit Links; oder `job_id` nach ~60 s |
| `verify_status` | verify | `job_id` | das fertige Urteil oder der Job-Zustand |
| `search_papers` | read | `query`, `k` | beste Sätze über die analysierten Paper des Projekts (begrenzt) |

`paper` akzeptiert DOI, arXiv-ID, `sqa:`-ID, Paper-UUID, DOI-/arXiv-URL oder den exakten Titel.

## Das Projekt

Projektwerkzeuge arbeiten im Projekt des Tokens und nehmen kein Argument `project`. Das Token
handelt als sein Benutzer mit dessen aktueller Rolle dort; Schreiben verlangt die Rolle
**Editor**. Datei- und Build-Werkzeuge brauchen ein Manuskript: Ein Projekt „nur
Literatur“ antwortet mit `no_manuscript` (HTTP 409). Änderungen wirken **direkt** auf das Live-Dokument (ohne Review), sind dem Token
zugeordnet (Herkunft `token`) und erscheinen in der Git-Historie des Projekts. Jeder Aufruf wird
mit seiner `project_id` protokolliert. Projekttext ist der eigene Text des Benutzers und zählt
nicht gegen das Paper-Budget; Belege von Claims kommen nur als Adressen (ohne Papertext, ohne
Beleg-Notizen: die sind intern), vertrauliche Paper bleiben unsichtbar (auch in `sqa-refs.bib`,
das die Paper des Projekts aufführt, wie `read_project_file` und ein Git-Klon es liefern). Belege
können nur Elemente der Paper des Projekts nennen.

| Werkzeug | Scope | Argumente | Ergebnis |
|---|---|---|---|
| `get_project` | projects:read | – | das Projekt (id, Slug, Titel, Ihre Rolle, `manuscript`, Anzahl Paper, `git_clone_url`) |
| `list_project_files` | projects:read | – | Dateien (Pfad, Art, `generated` = schreibgeschützt) |
| `read_project_file` | projects:read | `path`, `start_line`, `end_line` | Zeilen (ab 1, inklusive; höchstens 400 Zeilen / 40k Zeichen pro Aufruf), `total_lines`, `sha256` (Version der Datei) |
| `write_project_file` | projects:write | `path`, `content`, `expected_sha256` | ersetzt die ganze Datei (legt sie bei Bedarf an) als minimalen Diff, Kommentare und Claims bleiben erhalten; mit `expected_sha256` antwortet eine seit dem Lesen geänderte Datei mit `conflict` (HTTP 409), statt überschrieben zu werden |
| `edit_project_file` | projects:write | `path`, `find`, `replace`, `expected_sha256` | exaktes Suchen/Ersetzen; `find` muss genau einmal vorkommen (`no_match` / `ambiguous`, HTTP 409, nichts ändert sich); Änderungen an anderer Stelle bleiben, `expected_sha256` lehnt jede Änderung seit dem Lesen ab |
| `compile_project` | projects:read | `main_path`, `wait` | kompiliert die Hauptdatei oder das Wurzeldokument `main_path`; `wait` true (Standard) wartet bis ~90 s und liefert den Build (Status, Zähler, Diagnosen), false liefert sofort den laufenden Build (mit `get_project_build` abfragen); unveränderte Quellen liefern den vorhandenen Build |
| `get_project_build` | projects:read | `number`, `main_path` | ein Build: Status (`running`, `success`, `failed`, `error`, `timeout`), Zähler, Diagnosen, Artefakt-URLs; standardmäßig der neueste Build der Hauptdatei oder von `main_path` |
| `get_project_diagnostics` | projects:read | `main_path` | Fehler und Warnungen des letzten Builds der Hauptdatei oder von `main_path` |
| `get_project_build_log` | projects:read | `number`, `main_path`, `offset` | das Roh-Log (`.log`, `.blg`, latexmk-Ausgabe), 100k Zeichen pro Aufruf; `next_offset` setzt fort |
| `get_project_pdf` | projects:read | `number`, `main_path` | das kompilierte PDF des Manuskripts, base64 (höchstens 25 MB; größere über REST `pdf_url`) |
| `list_compile_targets` | projects:read | – | Wurzeldokumente: die Hauptdatei (`main: true`) und jede andere `.tex`-Datei mit `\documentclass` |
| `set_project_main_file` | projects:write | `path` | macht ein Wurzeldokument zur Hauptdatei des Projekts (Rolle Bearbeiten) |
| `get_project_word_count` | projects:read | `main_path` | texcount der Hauptdatei oder von `main_path` samt Includes |
| `list_project_claims` | projects:read | – | Claims: verankerte Stelle (Pfad, Zitat), Art, Zitierschlüssel, Status, Beleg-Adressen |
| `add_claim_evidence` | projects:write | `claim`, `paper`, `item_key`, `note` | hängt ein Element eines Projekt-Papers (`arxiv:…#s:12` oder `paper` + `item_key`) als Beleg an einen Claim |
| `get_paper_bibtex` | projects:read | `paper` | BibTeX-Eintrag des Papers genau wie in `sqa-refs.bib` (`mode` managed) oder sein Eintrag in einer eigenen .bib (`mode` user, `bib_path`, `line`, schreibgeschützt); `key`, `overridden`, `cited` |
| `set_paper_bibtex` | projects:write | `paper`, `bibtex`, `rename_citations` | ersetzt den Eintrag für dieses Projekt (genau ein Eintrag; `invalid_bibtex` mit `Line N:`); ein neuer Schlüssel muss frei sein (`key_taken`); ein zitierter Schlüssel braucht `rename_citations=true`, das seine `\cite`s in jeder .tex-Datei umschreibt (sonst `key_cited`, nichts ändert sich) |
| `reset_paper_bibtex` | projects:write | `paper` | verwirft den Eintrag des Projekts: wieder aus den Metadaten erzeugt, gleicher Schlüssel |
| `cite_item` | projects:write | `path`, `paper`, `item_key`, `after` oder `offset`, `quote` | zitiert ein Element eines Projekt-Papers in einer `.tex`-Datei in einem Aufruf: vergibt den BibTeX-Schlüssel, setzt `\cite{key}` direkt hinter den eindeutigen Text `after` (oder an `offset`; steht dort schon ein `\cite`, wird der Schlüssel angehängt statt verschachtelt) und legt den Satz als Zitat-Claim mit dem Element als Beleg an (ein Claim, der die Stelle schon abdeckt, bekommt den Beleg). `quote: true` fügt den Text des Elements als Zitat ein (`\enquote{…}` mit csquotes, sonst ``` ``…'' ```, höchstens 400 Zeichen) und zählt gegen das Auszugsbudget. Liefert `key`, `claim_id`, den eingefügten Bereich `range` und `claim_range` |
| `link_evidence` | projects:write | `path`, `quote` (oder `start`/`end`), `evidence` (Liste von Adressen), `note` | verknüpft einen geschriebenen Satz mit seinen Belegen: `quote` ist der genaue, in der Datei eindeutige Text des Satzes; legt die Aussage an (oder ergänzt die Aussage, die ihn schon abdeckt) und reiht den Prüfer ein. Liefert die Aussage mit `review` und `check` |
| `list_claim_reviews` | projects:read | `filter`, `path` | die Prüfliste in Lesereihenfolge: je Aussage Satz, Beleg-Adressen, der Prüfzustand der Menschen (`unverified`, `verified`, `rejected`, `changed` = seit der Prüfung geändert; `note`, wer, wann) und das Urteil des Prüfers (`supports`, `partly`, `does_not_support`, `cannot_judge`, entscheidende Adresse); dazu Aussagen ohne Beleg. `filter`: `open` (Standard), `unverified`, `changed`, `rejected`, `verified`, `disagrees`, `unsupported`, `all` |
| `request_claim_check` | projects:write | `claims` | reiht den Prüfer für diese Aussagen ein (leer: jede Aussage, deren Satz oder Belege sich geändert haben); Urteile danach mit `list_claim_reviews` lesen |
| `replace_claim_evidence` | projects:write | `claim`, `evidence` | setzt die Belege der Aussage genau auf diese Adressen |
| `remove_claim_evidence` | projects:write | `claim`, `address` | entfernt einen Beleg |
| `update_claim` | projects:write | `claim`, `kind`, `cite_keys`, `note` | ändert Art, Zitierschlüssel oder Notiz |
| `delete_claim` | projects:write | `claim` | löscht die Aussage (der Text bleibt) |
| `reattach_claim` | projects:write | `claim`, `path`, `quote` | verankert die Aussage am Satz `quote` (genau, eindeutig) neu; die Belege bleiben |

Generierte Dateien wie `sqa-refs.bib` sind schreibgeschützt (`read_only`, HTTP 409). Typischer
Ablauf: `read_project_file` → `edit_project_file` mit eindeutigem `find` → `compile_project` →
gemeldete Diagnosen beheben (`get_project_build_log` für das ganze Log, `get_project_pdf` für das
Ergebnis). PDF und Log sind die eigene Ausgabe des Projekts, kein Literaturtext, und werden daher
nicht auf das Paper-Budget angerechnet.


### Belege beim Schreiben verknüpfen

Eine Person prüft jeden Satz über die Literatur im [Prüfmodus](../guide/verifying-claims) gegen seine
Belege. So hilfst du dabei:

1. **Verknüpfe jeden Satz, den du schreibst und der etwas über die Literatur aussagt** — was andere
   Arbeiten getan, gefunden oder behauptet haben —, ob er zitiert oder nicht. Finde die Belege mit
   `search_papers` (der Satz als Anfrage), `search_paper` oder `find_statement`; dann `link_evidence`
   mit dem genauen Text des Satzes und den Adressen, oder `cite_item`, das `\cite` einfügt und in
   einem Aufruf verknüpft. Verknüpfe den ganzen Satz, einen Beleg je Aussage darin.
2. Der **Prüfer** (ein internes Modell) beurteilt jede Verknüpfung wenige Sekunden später:
   `supports`, `partly`, `does_not_support`, `cannot_judge`. Er kann selbst bessere Belege aus den
   zitierten Papern ergänzen (`added_via: checker`). Von dir geschriebene Sätze, die nach Aussagen
   über die Literatur klingen, aber keinen Beleg haben, erscheinen als *Aussagen ohne Beleg* —
   verknüpfe sie.
3. Lies `list_claim_reviews` (`filter: rejected`, `changed`, `disagrees`, `unsupported`): Behebe, was
   die Notizen der Prüfenden sagen — Satz umschreiben (`edit_project_file`) oder
   `replace_claim_evidence` — und rufe dann `request_claim_check` auf. Eine behobene Aussage
   erscheint der prüfenden Person als *geändert*.
4. Einen Prüfzustand kannst du nie setzen: Nur Menschen prüfen (`verified` / `rejected`).

Auch Belege vertraulicher Paper lassen sich verknüpfen und zitieren; Aussagen-Sichten zeigen sie als
Adresse und Seitenposition (ihren Text nur über die begrenzten Paper-Werkzeuge). Urteile und
Beleg-Adressen stehen immer da, die Begründung des Prüfers nur bei Aussagen, deren Belege alle
nicht vertraulich sind.

## Dateien, Prüfung, Verlauf und Einstellungen

Alles, was ein Mitglied im Editor tut, hat ein Werkzeug ([Agenten-Parität](../develop/agent-parity)
führt jede Fähigkeit auf, auch was bewusst ausgeschlossen ist). Passagen werden über `path` und ein
`quote` benannt, das genau einmal in der Datei vorkommt. Binärdateien reisen als Base64 (höchstens
25 MB; größere als Multipart `POST /api/projects/{id}/files/upload` mit demselben Token); Uploads
zählen gegen 120 pro Nutzer und Stunde.

| Werkzeug | Scope | Argumente | Ergebnis |
|---|---|---|---|
| `create_project_folder` | projects:write | `path` | legt den Ordner samt fehlender Elternordner an |
| `upload_project_file` | projects:write | `path`, `content_base64`, `filename` | speichert eine Binär- oder Textdatei unter `path` (ersetzt eine vorhandene); ein `.zip` wird unter `path` entpackt, außer `path` endet auf `.zip` |
| `move_project_file` | projects:write | `path`, `new_path` | benennt eine Datei oder einen Ordner um bzw. verschiebt sie (die Hauptdatei-Einstellung folgt) |
| `delete_project_file` | projects:write | `path` | löscht eine Datei oder einen Ordner mit Inhalt |
| `search_project` | projects:read | `query`, `regex`, `case`, `word`, `include`, `exclude`, `max_matches` | Treffer je Datei mit Zeile und Kontext (wie die Suchleiste) |
| `replace_in_project` | projects:write | `query`, `replacement`, `regex`, `case`, `word`, `include`, `exclude`, `expected_total` | ersetzt in allen Dateien oder keiner; `expected_total` schützt vor Änderungen seit der Suche |
| `project_outline` | projects:read | `main_path` | Überschriften in Lesereihenfolge über `\input`/`\include` mit Pfad, Zeile, Label |
| `find_pdf_for_source` | projects:read | `path`, `line`, `main_path`, `build` | SyncTeX vorwärts: Seite, x, y und Rechteck (PDF-Punkte, Ursprung oben links); `exact` {start, end} des Zeilentexts, sobald der Positions-Build des Builds fertig ist |
| `find_source_for_pdf` | projects:read | `page`, `x`, `y`, `main_path`, `build` | SyncTeX rückwärts: Quellpfad und Zeile unter einem Punkt des PDFs |
| `update_project_settings` | projects:write | `title`, `description`, `spell_language`, `engine`, `auto_compile` | ändert die angegebenen Einstellungen (Hauptdatei: `set_project_main_file`) |
| `add_spelling_words` | projects:write | `words` | ergänzt das Wörterbuch der Rechtschreibprüfung des Projekts |
| `list_comments` | projects:read | `resolved`, `path` | Kommentar-Diskussionen mit Passage und Kommentaren (Standard: offene) |
| `add_comment` | projects:write | `path`, `quote`, `body` | eröffnet eine Diskussion an der Passage |
| `reply_comment` | projects:write | `thread`, `body` | antwortet in einer Diskussion |
| `resolve_comment` | projects:write | `thread`, `reopen` | erledigt eine Diskussion (oder öffnet sie wieder) |
| `update_comment` | projects:write | `comment`, `body`, `delete` | ändert oder löscht einen eigenen Kommentar |
| `reattach_comment` | projects:write | `thread`, `path`, `quote` | verankert eine Diskussion neu, deren Passage verloren ging |
| `list_suggestions` | projects:read | `status` | Änderungsvorschläge (Standard: offene) |
| `propose_edit` | projects:write | `path`, `find`, `replace`, `rationale` | ein Vorschlag, den eine Person annimmt, statt direkt zu ändern |
| `review_suggestion` | projects:write | `suggestion`, `decision` (`accept` \| `reject`) | übernimmt oder verwirft einen Vorschlag; geänderter Text macht ihn `stale` |
| `reattach_suggestion` | projects:write | `suggestion`, `path`, `quote` | verankert einen offenen oder veralteten Vorschlag neu |
| `list_history` | projects:read | `limit`, `path` | Stände, neueste zuerst, mit geänderten Dateien |
| `get_history_diff` | projects:read | `sha`, `path` | der Unified Diff des Stands (gekürzt) |
| `read_file_at_version` | projects:read | `sha`, `path`, `start_line`, `end_line` | eine Textdatei, wie sie in diesem Stand war |
| `restore_version` | projects:write | `sha`, `paths` | holt Dateien (oder das ganze Projekt) als Live-Änderungen zurück; selbst ein Stand |
| `list_versions` | projects:read | – | benannte Versionen (Git-Tags `v/1`, `v/2`, …) |
| `create_version` | projects:write | `label` | sichert jetzt einen Stand und benennt ihn |

## Die Literatur des Projekts

Literatur-Werkzeuge sehen alle Papers des Projekts (`confidential` kennzeichnet die nur in
begrenzten Auszügen lesbaren); nur Mitglieder setzen diese Markierung. Hinzufügen und Ändern braucht
den Scope `register` und die Rolle Bearbeiter.

| Werkzeug | Scope | Argumente | Ergebnis |
|---|---|---|---|
| `get_paper_text` | read | `paper`, `start`, `limit` | der Volltext eines nicht vertraulichen Papers: jedes Element (Abschnitte, Sätze, Abbildungen, Tabellen, Formeln, Literatur) in Lesereihenfolge mit Schlüssel, Seite, Adresse; `next_start` setzt fort |
| `get_paper_pdf` | read | `paper` | das PDF eines nicht vertraulichen Papers, Base64 (≤ 50 MB); auch `GET /api/v1/agent/paper.pdf?paper=…` |


| Werkzeug | Scope | Argumente | Ergebnis |
|---|---|---|---|
| `list_project_papers` | read | `state`, `q` | die Literatur: ref, Titel, Autoren, Jahr, Zustand (`registered` = PDF fehlt), BibTeX-Schlüssel, Notiz, Anzahl Behauptungen |
| `upload_paper_pdf` | register | `content_base64`, `paper` | das PDF eines Projektpapers (`paper`) oder ein neues/zugeordnetes Paper; die Analyse läuft im Hintergrund (`paper_status`) |
| `import_bibtex` | register | `text` | verknüpft zugeordnete Papers, registriert neue (ohne PDF), überspringt mehrdeutige; Zähler |
| `set_paper_note` | register | `paper`, `note` | die Notiz des Projekts zu einem Paper |
| `remove_project_paper` | register | `paper` | entfernt das Paper aus dem Projekt (sein Schlüssel bleibt reserviert) |
| `list_unresolved_citations` | projects:read | – | `\cite`-Schlüssel, die keine .bib-Datei definiert, mit ihren Stellen (Pfad, Zeile) |
| `assign_citation_key` | projects:write | `paper`, `key` | gibt einem Projektpaper (oder einer DOI/arXiv-ID, die zur Literatur hinzukommt) seinen Schlüssel in `sqa-refs.bib`; `key` verlangt genau diesen Schlüssel (`key_taken`, `paper_has_key`: HTTP 409) |

Belege für einen Satz finden: `search_papers` mit dem Satz als `query` (begrenzt, budgetiert), dann
`cite_item` oder `link_evidence` mit der Adresse. Papers als vertraulich markieren und die
Reader-Seiten bleiben bei den Mitgliedern ([warum](../develop/agent-parity)).

## Einen Client verbinden

Die Konfiguration für Claude Code, Codex, Cursor, OpenCode, Pi und jeden anderen MCP-Client steht
unter [Agenten verbinden](connect); für Claude Code in einer VM neben dem Code, über den Ihr Paper
geht: [Claude Code in einer VM](claude-code).

## REST-Spiegel

```bash
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" https://<host>/api/v1/agent/tools
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -H 'Content-Type: application/json' \
  -d '{"paper": "arxiv:1706.03762", "claim": "The Transformer uses no recurrence."}' \
  https://<host>/api/v1/agent/tools/verify_claim
curl -s -H "Authorization: Bearer $SQA_PAPERS_TOKEN" -o fig3.png \
  "https://<host>/api/v1/agent/figure?paper=arxiv:1706.03762&figure=1"
```

`POST /api/v1/agent/tools/{name}` nimmt die Argumente des Werkzeugs als JSON-Objekt; Bilder
kommen base64-kodiert in `image_png` zurück. `GET /api/v1/agent/ping` prüft ein Token und nennt
seine `project_id`.
