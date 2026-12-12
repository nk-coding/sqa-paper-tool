# Claude Code in einer VM

Die typische Einrichtung: Claude Code läuft in einer VM neben dem Code-Projekt, über das das Paper
geht, und schreibt das Paper auf dieser Plattform – Dateien, Literatur, Zitate mit Belegen,
Kompilieren, Prüfung – mit einem **Projekt-Token**. Alles, was ein Mitglied im Editor kann, geht
damit, außer was die [Agenten-Parität](../develop/agent-parity) bewusst ausschließt (Mitglieder,
Freigabelinks, Tokens, Projekt löschen, Vertraulich-Markierungen, vertrauliche Paper im Ganzen,
der interne Chat).

## 1. Token

Im Projekt: **Projekteinstellungen → Agent-Tokens → Neues Token** (Rolle Bearbeiter oder
Eigentümer). Zum Schreiben eines Papers die Scopes `read`, `register`, `verify`, `projects:read`,
`projects:write` und `git` wählen. Das Geheimnis wird einmal angezeigt; legen Sie es mit Ihrem
Benutzernamen für git in die Umgebung der VM:

```bash
export SQA_PAPERS_TOKEN=sqa_pat_...
export SQA_PAPERS_USER=<Ihr Benutzername>
export SQA_PAPERS_URL=https://<host>
```

Das Token gilt nur in diesem Projekt, handelt als Sie mit Ihrer aktuellen Rolle, und jeder Aufruf
steht im Aufrufprotokoll des Tokens (Projekteinstellungen).

## 2. MCP-Server

```bash
claude mcp add --transport http --scope project sqa-papers "$SQA_PAPERS_URL/mcp" \
  --header 'Authorization: Bearer ${SQA_PAPERS_TOKEN}'
```

Das schreibt `.mcp.json` ins Code-Projekt, die eingecheckt werden kann (die einfachen
Anführungszeichen erhalten die Variable, Claude Code setzt sie aus der Umgebung ein, das Geheimnis
bleibt aus der Datei):

```json
{
  "mcpServers": {
    "sqa-papers": {
      "type": "http",
      "url": "https://<host>/mcp",
      "headers": { "Authorization": "Bearer ${SQA_PAPERS_TOKEN}" }
    }
  }
}
```

Prüfen mit `/mcp` in Claude Code: Der Server listet seine Werkzeuge; `get_project` nennt das
Projekt. Ohne MCP ist jedes Werkzeug auch `POST $SQA_PAPERS_URL/api/v1/agent/tools/<name>` mit
JSON-Body.
Mit Codex, Cursor, OpenCode oder Pi geht dieselbe Einrichtung; nur dieser Schritt ist anders, siehe
[Agenten verbinden](connect).

## 3. Git für Massenarbeit

Das Paper neben den Code klonen, ohne das Token in `.git/config` zu schreiben:

```bash
git -c credential.helper='!f() { echo "username=$SQA_PAPERS_USER"; echo "password=$SQA_PAPERS_TOKEN"; }; f' \
  clone "$SQA_PAPERS_URL/git/<slug>.git" paper
cd paper && git config credential.helper \
  '!f() { echo "username=$SQA_PAPERS_USER"; echo "password=$SQA_PAPERS_TOKEN"; }; f'
```

`get_project` liefert die `git_clone_url`. Ein Push wird dreiseitig in die Live-Dokumente gemischt,
parallele Änderungen der Koautoren bleiben erhalten; ein Push ohne Fast-Forward wird abgelehnt
(vorher pullen). Jedes Klonen oder Holen sichert zuerst den Live-Stand, git zeigt also immer, was
die Menschen sehen.

## 4. Empfohlener Ablauf

| Aufgabe | Mittel |
|---|---|
| Viele Dateien, neue Abschnitte, aus dem Code erzeugte Abbildungen, Umbauten | git: im Klon bearbeiten, committen, pushen |
| Kleine Änderungen, während Menschen schreiben | `read_project_file` → `edit_project_file` (eindeutiges `find`) oder `write_project_file` mit `expected_sha256` |
| Abbildungen aus der VM ohne git | `upload_project_file` (Base64, ≤ 25 MB) oder Multipart `POST /api/projects/{id}/files/upload` |
| Literatur | `list_project_papers`, `register_paper` (DOI/arXiv/Titel), `upload_paper_pdf`, `import_bibtex`, `set_paper_note` |
| Belege für einen Satz | `search_papers` mit dem Satz; das Umfeld mit `get_passage` oder das ganze offene Paper mit `get_paper_text` / `get_paper_pdf` lesen (vertrauliche Papers: nur begrenzte Auszüge) |
| Zitieren | `cite_item` (fügt `\cite` ein, vergibt den Schlüssel, verknüpft die Behauptung mit dem Element) oder `link_evidence` |
| Kompilieren und beheben | `compile_project` → `get_project_diagnostics` / `get_project_build_log` → `find_pdf_for_source` / `find_source_for_pdf` → `get_project_pdf` |
| Andere Fassungen des Papers | weiteres Wurzel-`.tex` schreiben, `list_compile_targets`, `compile_project(main_path=…)`, `set_project_main_file` |
| Prüfung | `list_comments`, `reply_comment`, `resolve_comment`; `propose_edit` für Änderungen, die eine Person freigeben soll; `review_suggestion` |
| Behauptungen | `list_claim_reviews`, `request_claim_check`; Verknüpfungen mit `replace_claim_evidence` korrigieren – nur Menschen bestätigen eine Behauptung |
| Verlauf | `list_history`, `get_history_diff`, `read_file_at_version`, `restore_version`, `create_version` |

Eine kurze Anweisung für die `CLAUDE.md` des Code-Projekts (Englisch, wie der Code):

```markdown
The paper lives in the sqa-papers MCP server (one project). Bulk edits go through the git clone in
./paper (pull before, push after); quick edits through edit_project_file with a unique find. Every
factual sentence about related work cites an item found with search_papers (cite_item). Compile
after changes and fix every error get_project_diagnostics reports. Never mark claims verified.
```

## 5. Grenzen und warum

- **Offene Papers ganz, vertrauliche in Auszügen** (Entscheidung 2026-12-11). Papers, die das
  Projekt offen hält (z. B. öffentliche arXiv-Papers), darf der Agent ganz lesen: `get_paper_text`,
  `get_paper_pdf`, unbegrenzte Auszüge. Als **vertraulich** markierte Papers (unveröffentlicht oder
  in Begutachtung; ein ohne DOI/arXiv-ID hochgeladenes PDF beginnt so) kommen nur als Auszüge von
  höchstens `EXTERNAL_MAX_SENTENCES` (10) Sätzen / `EXTERNAL_MAX_CHARS` (4000) Zeichen, angerechnet
  auf ein Budget pro Nutzer und Paper von `EXTERNAL_BUDGET_CHARS_PER_PAPER` (20000) Zeichen in 24 h,
  und nie als PDF oder Volltext: Die Plattform garantiert, dass sie nie ganz hinausgehen.
  `sqa-refs.bib` als Datei und git-Klone lassen sie aus; das kompilierte PDF zitiert sie (gewollt).
- **Uploads**: 120 pro Nutzer und Stunde über alle Tokens; **Prüfungen**: `VERIFY_PER_HOUR`;
  Kompilieren unterhalb der Bearbeiter-Rolle ist wie in der Oberfläche begrenzt.
- **Eigentümer-Entscheidungen bleiben bei Menschen** (Mitglieder, Links, Tokens, Archivieren), und
  nur Menschen bestätigen Behauptungen.
- Alles wird mit dem Projekt protokolliert; Ihr eigener Manuskripttext zählt gegen kein Budget.

Die vollständige Werkzeugliste mit Argumenten: [MCP und REST](mcp) (von einem Wächter-Test vollständig
gehalten) oder `GET $SQA_PAPERS_URL/api/v1/agent/tools`.
