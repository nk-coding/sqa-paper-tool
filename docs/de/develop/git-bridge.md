# Git-Anbindung

Jedes Schreibprojekt wird in ein Bare-Repository `DATA_DIR/git/<project_id>.git` projiziert. Git
ist eine Projektion der Live-Yjs-Dokumente, nicht ihre Quelle: Die Anbindung committet den
Live-Stand und führt Pushes in ihn zurück. Code: `backend/src/sqa_papers/gitrepo/`,
`api/routes/git_http.py`, `api/routes/project_history.py`.

**Invariante.** `projects.git_head` ist der neueste Commit, dessen Baum dem Live-Stand zum
Zeitpunkt `projects.git_synced_upto` (eine `ydoc_updates`-ID) entspricht. Weicht
`refs/heads/main` davon ab, ist ein Push eingetroffen, der noch nicht angewandt ist, und
Snapshots warten.

## Snapshot

`snapshot(conn, project_id)` (`snapshot.py`) baut einen Baum mit Git-Plumbing (`hash-object`,
ein temporärer Index mit `update-index` + `write-tree`, `commit-tree`, `update-ref` mit dem alten
Wert als Prüfung), nie mit einem Working Tree:

- Inhalt: alle Text- und Binärdateien aus `projects.materialize` (generierte eingeschlossen) plus
  `.sqa/claims.json` aus `writing.sidecar.export_claims`. Klone verlassen die Plattform, daher ist
  der Baum die externe Sicht: `sqa-refs.bib` ohne vertrauliche Paper
  (`writing.refs.external_files`) und das Sidecar ohne deren Belege;
- ein Commit nur, wenn sich der Baum von dem in `main` unterscheidet;
- Autor: der erste Nutzer mit Live-Änderungen seit dem letzten Snapshot, die übrigen als
  `Co-authored-by`-Trailer (Gäste haben keinen Nutzer und werden nicht genannt); Committer
  „SQA Paper Tool“; Nachricht `Update <Pfad>` / `Update N files`, sofern keine angegeben ist.

Wann: Der Sweeper des Workers sieht alle 30 s nach `projects.dirty_at` und stellt je geändertem
Projekt einen `git_snapshot`-Job mit `run_after = dirty_at + GIT_SNAPSHOT_IDLE` (120 s) ein;
außerdem vor jedem Clone oder Fetch (`info/refs?service=git-upload-pack`), bei *Version benennen*
(dann mit Tag `v/<n>`), nach einem Push oder einer Wiederherstellung und über
`POST /api/projects/{id}/git/snapshot`. Scheitert der Snapshot vor einem Clone, wird das
protokolliert und der zuletzt committete Stand ausgeliefert.

## Smart HTTP

`/git/<slug>.git/…` und `/git/s/<Freigabe-Token>/<slug>.git/…` führen `git http-backend` als
CGI-Unterprozess aus (`smart_http.py`); der Request-Body fließt in dessen stdin, die Antwort
zurück. Bedient werden nur die Smart-Endpunkte (`info/refs`, `git-upload-pack`,
`git-receive-pack`).

Zugriff (`access.py`): HTTP Basic mit Benutzername + Agent-Token mit Scope `git` eines
Projektmitglieds (Rolle = Mitgliedschaft), oder Benutzer `share` + Freigabe-Token, oder das
Freigabe-Token im Pfad (Rolle = Linkrolle). `receive-pack` wird pro Anfrage (`http.receivepack`
über `GIT_CONFIG_*`) nur für Bearbeiten und Eigentümer freigeschaltet. Jeder Dienstaufruf landet
im `audit_log`; Freigabe-Tokens in Pfaden werden aus dem Access-Log entfernt. Ein 401 trägt
`WWW-Authenticate` (außer bei Pfad-Tokens), damit git nach Zugangsdaten fragt.

**Push-Regeln** liegen im Repository (`repo.ensure` schreibt sie bei jeder Nutzung neu):
`receive.denyNonFastForwards`, `receive.denyDeletes`, `receive.fsckObjects` und ein
`pre-receive`-Hook, der nur `refs/heads/main`, nur Fast-Forward, keinen Blob über 20 MB und keinen
Baum über 200 MB annimmt.

`repo.ensure` darf parallel laufen (die ersten Anfragen an ein neues Projekt, API und Worker):
Anlegen und Konfigurieren des Repositorys laufen unter einem exklusiven `flock` auf
`DATA_DIR/git/.locks/<project_id>.lock`, jeder Schritt ist idempotent (Konfigurationswerte werden
nur geschrieben, wenn sie abweichen), und der Hook – zuletzt und atomar geschrieben – markiert ein
fertiges Repository, sodass der schnelle Weg ohne Sperre auskommt. Es ist eine Dateisperre und
nicht die Advisory-Sperre des Projekts, weil Aufrufer diese schon auf einer anderen
Datenbankverbindung halten können.

## Einen Push anwenden

`receive-pack` läuft, während die Anfrage die Git-Sperre des Projekts hält. Hat sich `main`
bewegt, läuft `apply_push(old, new)` (`apply.py`), bevor die Antwort hinausgeht:

- je geändertem Pfad (`git diff-tree -M --raw`): Text → dreiseitiges Zusammenführen von (alter
  Fassung, gepushter Fassung, Live-Text) mit `git merge-file`, das Ergebnis über
  `ydocs.service.replace_text` (Origin `git`) als minimaler Diff geschrieben, sodass Anker und
  gleichzeitige Änderungen überleben; hinzugefügt → anlegen (Text nach Name + UTF-8, sonst binär);
  gelöscht → löschen; umbenannt → umbenennen (+ zusammenführen, wenn sich auch der Inhalt änderte);
- **Konfliktregel**: Abschnitte, die beide Seiten unterschiedlich geändert haben, nehmen die
  gepushte Seite (`merge-file --theirs`); die Pfade werden protokolliert und als Projektereignis
  `git` mit `warning: "conflicts"` veröffentlicht (der Editor zeigt es noch nicht an);
- generierte Dateien, Symlinks und Submodule werden ignoriert; eine Änderung, die der Store
  ablehnt, wird als ignoriert gemeldet, statt den Push scheitern zu lassen;
- `.sqa/claims.json` → `writing.sidecar.import_claims` (Upsert nach ID, Löschen nur über
  `"deleted"`, Status wird ignoriert; wer pusht, ist extern, vertrauliche Belege werden also
  weder angehängt noch entfernt);
- danach `anchors.reanchor_project` und ein Snapshot auf dem gepushten Commit („Merge live edits
  into push …“), damit `main` wieder dem Live-Stand entspricht.

Der Push selbst ist zu diesem Zeitpunkt schon gelungen; scheitert das Anwenden, wiederholt ein
`git_apply_push`-Job es (und überspringt, wenn `main` inzwischen darüber hinaus ist).

## Sperren

Eine Advisory-Sperre pro Projekt (`hashtext('sqa-git:<id>')`, `lock.py`) teilen sich Snapshots,
Pushes und Wiederherstellungen. Snapshots nehmen sie transaktionsweit. Die Push-Verarbeitung hält
sie sessionweit auf einer eigenen Verbindung von vor dem Start von `receive-pack` bis der Push
angewandt ist, und erledigt ihre Datenbankarbeit auf dieser Verbindung (Advisory-Sperren sind pro
Session wiedereintrittsfähig). So kann zwischen Ref-Update und Zusammenführen kein Snapshot
committen.

## Verlauf, Wiederherstellen, Versionen

`history.py`: `git log` mit Autoren aus `Co-authored-by`, Diffs je Commit, Datei zu einem Commit.
**Wiederherstellen** schreibt den alten Inhalt als Live-Änderung (Origin `system`, minimaler Diff),
löscht bei einem ganzen Commit Dateien, die es damals nicht gab (außer generierten und
`.sqa/claims.json`), verankert neu und erstellt einen Snapshot. **Versionen** erstellen einen
Snapshot, setzen das Tag `refs/tags/v/<n>` und vermerken es in `project_versions`.

## Warum eine Projektion

Die Live-Dokumente müssen Änderungen aus Browsern, von Agenten und aus Git gleichzeitig annehmen.
Wäre Git die Quelle, bräuchte jedes Projekt einen Working Tree und Sperren um jeden Tastendruck;
ist Yjs die Quelle, lässt sich Git jederzeit neu aufbauen, und ein Push ist nur ein weiterer
Schreiber, der denselben Minimal-Diff-Weg nimmt wie ein Agent. Nur Fast-Forward hält das
Zusammenführen an einer Stelle: Der Server führt Live-Änderungen zusammen, der Client mit
`git pull`.
