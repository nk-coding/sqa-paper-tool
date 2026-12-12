# Einführung

In SQA Paper Tool ist das **Projekt** die Einheit: Es hält seine Literatur (die Paper),
optional ein LaTeX-Manuskript, Chats, Berichte, Aussagen, Kommentare und Agenten-Tokens.
Jedes PDF wird einmal für das ganze Haus in **Einträge** zerlegt: Abschnitte, Sätze, Abbildungen, Tabellen, Formeln und
Referenzen, jeweils mit einer Adresse wie `arxiv:2401.01234#fig:3` und ihrer Position auf
der Seite.

Drei Arten, damit zu arbeiten:

- **Im Browser** — je Projekt [Literatur](./related-work) mit Reader und
  Strukturleiste, ein [Chat](./chat), der Berichte mit prüfbaren Belegen schreibt, und
  das Manuskript.
- **Aus einem externen Agenten** — Claude Code, Codex, Cursor, OpenCode, Pi oder ein anderer
  MCP-Client ([verbinden](../agents/connect)) fragt mit einem
  Token des Projekts (es sieht nur dieses Projekt) nach einer Abbildung, einer Passage oder einer Aussagenprüfung. Die
  offenen Paper des Projekts darf er ganz lesen, vertrauliche nur in begrenzten Auszügen.
- **Aus Skripten** — dieselben Werkzeuge als REST unter `/api/v1/agent/`.

Paper gehören den Projekten, die sie halten; ein schon vorhandenes Paper wird beim
Hinzufügen zur Wiederverwendung angeboten, ohne zu verraten, woher es stammt. Chats sind
privat; Berichte teilen Sie mit dem Projekt.

> Stand: im Aufbau. Noch nicht gebaute Funktionen sind als *geplant* markiert.
