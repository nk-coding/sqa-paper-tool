# Chat und Berichte

Der Eintrag **Chat** in der Leiste eines Projekts öffnet den Recherche-Chat über die
Literatur des Projekts. Ein neuer Chat liest **alle Paper** des Projekts oder einige
**ausgewählte Paper**; der Agent liest nur Paper in seinem Umfang (vertrauliche
eingeschlossen – der Chat läuft im Haus).

Die Werkbank hat drei Spalten:

- **Quellen | Chats | Berichte** – die belegten Stellen des offenen Chats je Paper, die
  Chats des Projekts (nur für Sie sichtbar) und die Berichte des Projekts.
- **Chat** – fragen; `#` nennt ein Paper aus dem Umfang. Der Agent sucht, liest Abschnitte,
  sieht sich Abbildungen und Tabellen an und antwortet mit nummerierten Belegen `[n]`. Eine
  Prüfung danach markiert jeden belegenden Satz als gestützt, teilweise gestützt oder nicht
  gestützt.
- **Reader** – ein Beleg oder eine Quellenzeile öffnet das zitierte Paper am belegten Satz
  oder an der Abbildung. Sein Titel öffnet den vollständigen Reader unter
  [Literatur](./related-work).

## Berichte

*Letzte Antwort als Bericht speichern* (oder der Agent schreibt einen) macht aus einer
Antwort einen Bericht: Markdown, dessen `[Quelle n]`-Marker mit den belegten Stellen
verknüpft bleiben. Die Autorin bearbeitet ihn, teilt ihn mit dem Projekt und löscht ihn;
alle, die ihn lesen dürfen, exportieren ihn als Markdown, BibTeX (die zitierten Paper)
oder LaTeX (`.tex` mit `\cite`-Schlüsseln plus `.bib`). Berichte öffnen sich aus dem
Reiter *Berichte* des Chats.

Wie die Prüfung funktioniert, steht unter [Belege prüfen](./verifying-citations).
