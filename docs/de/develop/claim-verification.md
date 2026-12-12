# Prüfung von Aussagen

Eine **Aussage** (claim) verknüpft einen Satz des Manuskripts mit Belegen (`<paper ref>#<item key>`).
Diese Seite beschreibt, wie Menschen diese Verknüpfungen prüfen, wie der interne Prüfer sie vorab
beurteilt und wie Sätze ohne Beleg gefunden werden, die Agenten geschrieben haben. Sicht der
Nutzer: [Aussagen prüfen](../guide/verifying-claims); Sicht der Agenten:
[Belege beim Schreiben verknüpfen](../agents/mcp#belege-beim-schreiben-verknupfen).
Migration `013_claim_verification.sql`; Code in `backend/src/sqa_papers/writing/`.

## Datenmodell

| Wo | Was |
|---|---|
| `claims.review_state` | `unverified` \| `verified` \| `rejected`, mit `review_note`, `reviewed_by`, `reviewed_at` und `review_fingerprint` (was geprüft wurde) |
| `claim_review_log` | jede Entscheidung (Zustand, Notiz, Fingerabdruck, Person, Zeit) |
| `claims.check_result`, `check_fingerprint`, `checked_at` | das letzte Urteil des Prüfers und der Fingerabdruck, den er beurteilt hat |
| `claims.created_via`, `claim_evidence.added_via` | wer verknüpft hat: `user`, `guest`, `token`, `agent` (Projekt-Chat), `checker`, `git` |
| `projects.claims_changed_at`, `claims_checked_at` | die Entprellung des Prüfers |
| `written_statements` | von Agenten geschriebene Sätze (verankert), eingestuft `pending` → `literature` \| `other`, oder von einer Person `dismissed` |
| `suggestions.evidence` | `[{sentence, address}]`, die der Projekt-Chat einem Änderungsvorschlag mitgibt |

## Fingerabdruck und „seit der Prüfung geändert“

`review.fingerprint(quote, evidence_keys)` = sha256 über den verankerten Satz — LaTeX-Kommentare
entfernt, `~` und Leerraum zusammengefasst — und die sortierten Beleg-Schlüssel
`<paper id>#<item key>` (vertrauliche eingeschlossen). Eine Prüfung speichert den Fingerabdruck dieses
Moments. Bei jedem Lesen (`claims.list_claims` → `review.decorate`) wird der aktuelle Fingerabdruck
aus dem aufgelösten Anker berechnet; eine geprüfte Aussage mit anderem Fingerabdruck hat den
abgeleiteten Zustand **`changed`**. Gespeichert wird dafür nichts, also kann es nicht veralten:
Umformulieren, neu Verankern an anderem Text, Belege ergänzen oder entfernen zeigt sich, ein neu
umbrochener Absatz nicht. Ein verwaister Anker hat keinen Fingerabdruck (keine Prüfung, bis er neu
verankert ist).

Warum ein Fingerabdruck statt Zeitstempeln: `updated_at` ändert sich auch durch Dinge, die das
Geprüfte nicht ändern (Notizen, Prüferläufe, Art), und eine Änderung am Satz berührt die Zeile der
Aussage gar nicht (der Text liegt im Yjs-Dokument; Anker folgen ihm).

## Nur Menschen prüfen

`review.require_person(who)` akzeptiert nur `Who.origin == "user"` mit Person und ohne Token, ab der
Rolle Kommentieren: Agent-Tokens (auch über die REST-Route), Gäste geteilter Links und der
Projekt-Chat (Herkunft `agent`) erhalten 403. Kein Agenten- und kein Chat-Werkzeug ruft `set_review`
auf oder verwirft Aussagen (Wächter `test_verify_agents_can_read_but_never_set_verified.py`, der auch
`access/` und `chat/` durchsucht). Agenten lesen Zustände und Notizen über `list_claim_reviews`.
Parität: Zeile `claims.verify` unter [Agenten-Parität](./agent-parity).

## Der Prüfer

`link_check.check_claim(project_id, claim_id)`:

1. Liest den verankerten Satz (`latex.strip_cites`) und den Text jedes Belegs (Sätze, Bildunterschriften;
   vertrauliche Paper eingeschlossen — intern, hinter dem llm-proxy) in einer kurzen Transaktion.
2. Fragt den Richter (System-Prompt mit der Marke `VERIFY_JUDGE`, so antwortet das Offline-Mock über
   Wortüberlappung) mit den Belegen als nummerierte Kandidaten; `access.verify.parse_verdict` verwirft
   erfundene Schlüssel, `apply_number_check` stuft `supported` herab, wenn eine Zahl des Satzes fehlt.
   Die Labels werden zu `supports` / `partly` / `does_not_support` (`refuted` setzt `contradicted`);
   ohne verwertbaren Text `cannot_judge`. Der erste genannte Beleg ist der **entscheidende** (Adresse,
   Seite, Rechtecke).
3. **Reparatur**: Ist das Urteil nicht `supports`, hat keine Person die Aussage bestätigt und zitiert
   sie Paper des Projekts (höchstens 3), sucht `access.verify.verify` in jedem nach einem stützenden
   Satz; der erste noch nicht verknüpfte wird mit `added_via = 'checker'` (ohne Person) angehängt,
   das Urteil wird `supports`, `previous` bleibt erhalten. Der Prüfer entfernt nie Belege.
4. Speichert `check_result`, `check_fingerprint` (des gelesenen Satzes plus der Schlüssel nach seinen
   eigenen Ergänzungen, damit seine Reparatur die Aussage nicht wieder fällig macht) und überträgt das
   Urteil auf `status` der Aussage (`supported` / `partial` / `unsupported` / `unchecked`, `error` bei
   einem gescheiterten Aufruf).

Modellaufrufe laufen ohne gehaltene Pool-Verbindung.

**Wann er läuft.** `claims.changed()` (jede Änderung an Aussagen oder Belegen) setzt
`projects.claims_changed_at`; Dokumentänderungen setzen `projects.updated_at`. Der Worker importiert
`writing.check_worker`, dessen Thread alle 3 s `link_check.sweep_once()` aufruft: Ein `UPDATE … FOR
UPDATE SKIP LOCKED` nimmt ein Projekt, dessen letzte Änderung neuer als der letzte Durchgang und älter
als 8 s ist (oder dessen letzter Durchgang 60 s zurückliegt, während Änderungen weiterlaufen), und
reiht einen `claim_check`-Job ein (je Projekt nur einmal). Der Job prüft nur Aussagen, deren aktueller
Fingerabdruck von `check_fingerprint` abweicht (höchstens 40 je Job; der Rest macht das Projekt wieder
fällig), und stuft dann ausstehende Agentensätze ein. Vor jedem Modellaufruf ruft er
`llm_priority.yield_to_turns()`, damit ein laufender Chat-Turn vorgeht. Auf Anfrage: `POST
…/claims/{id}/check` (Mitglieder, synchron) und `request_claim_check` (Agenten, eingereiht).

## Aussagen ohne Beleg

`statements.record_diff` läuft nach jedem Schreiben eines Tokens (`edit_project_file`,
`write_project_file`) und `agent_evidence.on_accept`, wenn eine Person einen Vorschlag des
Projekt-Chats annimmt: Die Sätze, die der neue Text berührt (`latex.boundaries`, höchstens 200,
mindestens 5 Wörter, kein `\begin`/`\end`/Kommentar), werden verankert und als `pending`
gespeichert. Der Prüfjob stuft sie ein: Ein Satz mit Zitat ist Literatur; die übrigen gehen in
Gruppen zu 40 an das Modell (`STATEMENT_CLASSIFIER`), und liefert das Modell keine verwertbare
Antwort (das Mock nie), entscheidet eine Phrasen-Heuristik (`et al.`, „prior work“, „has been shown“,
…, nicht „We …“). Eine `literature`-Aussage ist **ohne Beleg**, solange keine Aussage mit Belegen
mindestens die Hälfte davon abdeckt (beim Lesen berechnet). Menschen verwerfen sie (`POST
…/statements/{id}/dismiss`); Agenten beheben sie mit `link_evidence`.

## Der Projekt-Chat verknüpft seine eigenen Belege

`propose_edit` nimmt `evidence: [{sentence, address}]` — die Sätze müssen im Ersatztext vorkommen
(`agent_evidence.validate`). Beim Annehmen wird jeder Satz zu einer Aussage (oder ergänzt die
Aussage, die ihn abdeckt) mit dem Beleg, `created_via = added_via = 'agent'`, `created_by` = Besitzer
des Chats. Eine ungültige Adresse wird protokolliert und übersprungen (Savepoint); sie macht das
Annehmen nie rückgängig.

## Sichtbarkeit

Jede Aussagen-Sicht — `GET /claims`, `GET /verify`, `list_project_claims`, `list_claim_reviews`, die
Antworten der Werkzeuge — entsteht aus `claims.list_claims` mit der Sicht des Aufrufers
`claims.views(who)` (Entscheidung 2026-12-11, `Who.hides_confidential` / `access.visibility`):

| Aufrufer | Vertrauliche Belege | Item-Text und Beleg-Notizen | Begründung und entscheidendes Zitat des Prüfers |
|---|---|---|---|
| Mitglied | ja | ja | ja |
| Agent-Token | ja: verknüpfen, zitieren, sehen, entfernen | Text nur offener Paper (vertrauliche als Adresse + Locator); keine Notizen (Freitext, der jedes Paper zitieren kann) | nur bei Aussagen, deren Belege alle offen sind, und nur solange das Ergebnis aktuell ist |
| Gast eines Links | nie (nicht gelistet, Anhängen/Entfernen ergibt 404) | nein | nie |

Warum Tokens die Begründung bekommen: Der externe Agent arbeitet mit dem Prüfer zusammen — er muss
erfahren, warum eine Verknüpfung nicht hält, um sie zu beheben —, und offene Paper darf er ohnehin
ganz lesen. Die Begründung ist Modelltext über alle Belege einer Aussage; eine Aussage mit
vertraulichem Beleg (oder ein veraltetes Ergebnis, das inzwischen entfernte Belege beschreiben kann)
behält sie zurück. Vertraulicher Item-Text erreicht Tokens nur über die begrenzten, budgetierten
Paper-Werkzeuge; für Aussagen-Sichten ist Adresse + Locator die einfache, einheitliche Wahl statt
eines zweiten begrenzten Kanals. Entscheidender Beleg und `added` erscheinen nur, wenn dieser Beleg
in der Sicht des Aufrufers liegt. Das alte `verdict` der manuellen Prüfung (Zitate aus beliebigen
zitierten Papern) und die interne Prüfroute bleiben Mitgliedern vorbehalten.

## Prüfliste

`verify_queue.queue` führt Aussagen und Aussagen ohne Beleg zusammen, sortiert sie in Lesereihenfolge
(`doc_order`: die Hauptdatei von oben, `\input`/`\include`/`\subfile`-Ziele an ihrer Stelle,
rekursiv; nie erreichte Dateien danach nach Pfad; Verwaiste zuletzt) und fügt einige Quellzeilen um
jeden Satz hinzu. Die Filter (`open`, `unverified`, `changed`, `rejected`, `verified`, `disagrees`,
`unsupported`, `all`) folgen auf Server und Client derselben Regel (`lib/annotations/review.ts`
`matchesFilter`).

### Große Prüflisten

Das Auflisten von Aussagen liest Anker, Belege und Prüfstand gebündelt (`claims.list_claims`: je
eine Abfrage; `anchored.as_json` löst nur die erfragten Anker auf, nicht die aller Kommentare des
Projekts), und die Kontexte zerlegen jede Datei nur einmal in Zeilen. `GET /verify?ids=…` (und
`list_claim_reviews(ids=…)`, höchstens 200) liefert nur die genannten Aussagen und Sätze, in
Lesereihenfolge, mit den Zahlen der ganzen Liste: Die Zahlen bleiben genau, weil „seit der Prüfung
geändert“ vom aktuellen Satz jeder Aussage abhängt. Seitenweises Laden gibt es nicht: 1000 Aussagen
sind beim Öffnen ein Abruf von etwa 2 MB; danach fragt die Seite nur, was sich geändert hat.

Im Browser (`useVerifyQueue`, `lib/annotations/verifyQueueUpdates.ts`) nennt ein `claims`-Ereignis
seine Aussage (oder seinen Satz); ein Schwall wird gesammelt (250 ms Entprellung, höchstens 1 s) und
in einer `ids`-Anfrage geholt, die Einträge werden an Ort und Stelle ersetzt. Ein neuer Eintrag, ein
Ereignis ohne Kennung (`*`) oder Zahlen, die nicht mehr aufgehen (`counts.all` ≠ gehaltene Einträge,
etwa ein Satz, den ein neuer Beleg abdeckt), laden die Liste neu. Immer nur eine Anfrage zugleich.
Die Liste (`QueueList.vue`, `lib/rowWindow.ts`) rendert nur die sichtbaren Zeilen und acht je Seite;
jede Zeile hat dieselbe Höhe (der Satz nimmt immer zwei Zeilen ein), Platzhalterzeilen darüber und
darunter halten die Scrollhöhe, zur aktuellen Zeile wird über ihren Index gescrollt, und Pos1/Ende
erreichen die Enden der ganzen Liste.

## Frontend

- `views/project/VerifyView.vue` (Leisten-Bereich `verify`, `components/verify/*`): Liste, Satz im
  Kontext, Belege mit `PdfViewer` (Fokus über `openAt` des PDF-Stores mit dem Locator des Belegs),
  Tastatur (`keyAction`).
- Editor: `annotations/editor/decorations.ts` setzt je Zeile mit Aussage eine Markierung im
  Glyphenrand `annot-vmark is-<state>` (Lucide-Symbol als CSS-Maske, Farbe aus `markerLook`; mehrere
  Aussagen einer Zeile zeigen die dringendste) und den Hover (vertrauenswürdiges Markdown mit
  `command:`-Links auf `sqa.claim.verify|reject|open`, einmal je Seite mit
  `monaco.editor.registerCommand` registriert). Unterstreichungen werden bei bestätigten Aussagen
  durchgezogen, bei abgelehnten wellig.
- Prüfrand und Aussagenübersicht: `parts/ReviewControls.vue` in `ClaimRow`.

## Wächter

`test_verify_a_changed_sentence_or_evidence_shows_as_changed_since_verified.py`,
`test_verify_agents_can_read_but_never_set_verified.py`,
`test_verify_queue_shows_callers_only_the_evidence_their_claims_view_allows.py`,
`test_verify_the_checker_runs_after_linking_and_stores_verdicts.py`,
`test_verify_agent_written_sentences_get_evidence_or_are_flagged.py`,
`test_verify_queue_updates_the_named_claims_and_keeps_counts_exact.py`, vitest
`verifyModeMarksStatesAndWalksTheQueueByKeyboard.test.ts`,
`verifyQueueRendersOnlyTheRowsInViewAndUpdatesItemsInPlace.test.ts`,
`aMarkIsScrolledIntoViewUntilItSettlesOrTheReaderTakesOver.test.ts` und
`annotationDecorationsMapAnchorsOntoMonacoRanges.test.ts`, e2e
`writing-verify-mode-walks-claims-by-keyboard.spec.ts` und
`long-pdfs-margins-and-queues-render-only-what-is-in-view.spec.ts`.
