# Literaturverzeichnis

Das Literaturverzeichnis entsteht aus den Papern des Projekts (Ansicht [Literatur](./related-work)). Der Reiter
**Literaturverzeichnis** der Ansicht Literatur hat drei Teile. Jedes Paper des Projekts kommt in die generierte
Datei `sqa-refs.bib`. Die Vorlage Artikel enthält bereits `\bibliography{sqa-refs}`; mit biblatex
`\addbibresource{sqa-refs.bib}` verwenden.

**Verwaltete Schlüssel** (`sqa-refs.bib`). Jedes Paper erhält seinen Zitierschlüssel einmal und
behält ihn – auch wenn sich seine Metadaten später ändern oder es aus dem Projekt entfernt und
wieder hinzugefügt wird. Verwendet wird der Schlüssel aus dem importierten BibTeX-Eintrag des
Papers, sofern er frei ist, sonst ein erzeugter der Form `<Autor><Jahr><Wort>`. Ändern können ihn
nur Sie, im BibTeX-Eintrag des Papers (siehe unten). Die Datei ist schreibgeschützt und wird vom
Werkzeug neu geschrieben; Änderungen daran gingen verloren, deshalb lässt der Editor sie nicht zu.
Jede Zeile bietet an, ein `\cite{…}` zu kopieren oder am Cursor der geöffneten Datei einzufügen.

**BibTeX-Eintrag eines Papers.** *BibTeX* im Kopf des Papers (oder das Klammer-Symbol, wenn Sie
in der Literaturliste über ein Paper fahren) zeigt den Eintrag genau so, wie `sqa-refs.bib` ihn
enthält, mit Kopier-Knopf. Bearbeitende ändern ihn direkt dort: Typ, Felder, Klammern (`{{BERT}}`
bleibt wie geschrieben) und den Schlüssel; *Speichern* prüft, dass der Text genau ein Eintrag ist,
und markiert die Zeile eines Fehlers („Line 3: …“). Der bearbeitete Eintrag gilt **nur in diesem
Projekt**: Andere Projekte mit demselben Paper behalten ihren, und er bleibt, wenn sich die
Metadaten des Papers später ändern. *Auf erzeugten Eintrag zurücksetzen* verwirft ihn; der Eintrag
entsteht dann wieder aus den Metadaten (der Schlüssel bleibt; ein importierter Eintrag zählt als
bearbeitet und wird ebenfalls verworfen). Lesende und Gäste sehen den Eintrag nur, und bei
vertraulichen Papern gar nicht.

- **Ein neuer Schlüssel** muss frei sein: kein Schlüssel eines anderen Papers (auch keiner, der für
  ein entferntes Paper reserviert bleibt) und kein Eintrag einer `.bib`-Datei.
- **Ein im Manuskript zitierter Schlüssel** ändert sich nur, wenn Sie *Alle Zitate … ebenfalls
  umbenennen* ankreuzen: Jedes `\cite` des alten Schlüssels in jeder `.tex`-Datei wird umgeschrieben
  (Kommentare bleiben unberührt), live in geöffneten Editoren, und Aussagen ziehen mit. Ohne das
  ändert sich nichts, und die Meldung nennt die Dateien.
- **Ein über Ihre eigene .bib-Datei zitiertes Paper** zeigt diesen Eintrag schreibgeschützt, mit
  *Datei öffnen*, um ihn dort zu bearbeiten.

Agenten mit Projekt-Token lesen den Eintrag mit `get_paper_bibtex` und ändern ihn mit
`projects:write` über `set_paper_bibtex` (`rename_citations` für einen zitierten Schlüssel) und
`reset_paper_bibtex` ([MCP](../agents/mcp)).

**Eigene .bib-Dateien** funktionieren weiter: BibTeX sieht jede `.bib`-Datei, die zitiert wird.
Ihre Einträge werden mit den Papern des Projekts abgeglichen – über DOI, dann arXiv-ID, dann Titel
(und Jahr) –, und das Ergebnis wird angezeigt (*DOI-Treffer*, *arXiv-Treffer*, *Titel-Treffer*,
*nicht unter den Papern des Projekts*). Abgeglichene Einträge zählen für Aussagen und Prüfung wie verwaltete.
Steht ein Schlüssel sowohl in `sqa-refs.bib` als auch in einer eigenen Datei, gilt im Werkzeug
der verwaltete.

**Unaufgelöste Zitate.** `\cite`-Schlüssel, die keine `.bib`-Datei des Projekts definiert, mit
allen Fundstellen (Klick springt hin). Die *Schnellkorrektur* (Rolle Bearbeiten, nicht für Gäste)
löst einen auf:

- *Paper unter den Papern des Projekts finden …* gibt diesem Paper den Schlüssel, oder
- DOI, arXiv-ID oder Titel eingeben und *Registrieren*: Das Paper kommt ins Projekt (unter
  [Literatur](./related-work) als „PDF fehlt“, bis eines hochgeladen ist).

In beiden Fällen kommt das Paper **unter dem bereits zitierten Schlüssel** in `sqa-refs.bib`; der
Text muss nicht geändert werden. Das schlägt fehl, wenn der Schlüssel schon zu einer anderen
Quelle gehört oder das Paper bereits unter einem anderen Schlüssel zitiert wird (diesen Schlüssel
dann im BibTeX-Eintrag des Papers ändern); die Meldung sagt, was zutrifft.
