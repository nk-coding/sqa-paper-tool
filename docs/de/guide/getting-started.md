# Erste Schritte

## Orientierung

Alles passiert in einem **Projekt**: seine Literatur (Paper), ein optionales
LaTeX-Manuskript, Chats, Berichte, Aussagen, Kommentare und Agent-Tokens. Außerhalb eines
Projekts gibt es nur die Projektliste, die eigenen Einstellungen und (für Administratoren) die
Benutzerverwaltung.

Die App zeigt keinen Produktnamen, nur ihr Zeichen (ein Quadrat mit Verlauf von Türkis nach
Blau, darin LaTeX-Klammern um einen Punkt) oben in der **Navigationsleiste** links; ein Klick
darauf öffnet die Projektliste. Außerhalb eines Projekts hat die Leiste **Projekte** und
**Benutzer** (nur für Administratoren); unten das Zahnrad der **Einstellungen** und das eigene
Konto.

In einem Projekt wird die Leiste zur **Aktivitätsleiste** des Projekts, wie in VS Code:

| Symbol | Öffnet |
|---|---|
| **Dateien** | Dateibaum und Gliederung neben dem Editor |
| **Suchen & ersetzen** | die Projektsuche neben dem Editor (auch Strg+Umschalt+F) |
| **Literatur** | die Paper des Projekts: hinzufügen, suchen, lesen, Schlüssel und Aussagen |
| **Chat** | den Projekt-Chat und seine Berichte |
| **Git & Verlauf** | Clone-URL, benannte Versionen, Commits mit Unterschieden und Wiederherstellen |
| **Teilen & Mitglieder** | Mitglieder und ihre Rollen, Freigabelinks, Git-Clone für Mitglieder |

Dateien, Suchen, Git & Verlauf und Teilen & Mitglieder öffnen eine **Seitenleiste** neben dem
Editor; ein erneuter Klick auf das hervorgehobene Symbol blendet sie aus und wieder ein.
Literatur und Chat füllen den Hauptbereich. Unten in der Leiste liegen die
**Projekteinstellungen** (Titel, Kopie, Engine, Hauptdatei, automatisches Kompilieren,
Rechtschreibprüfung, Agent-Tokens, Archivieren und Löschen), die globalen **Einstellungen** und
das eigene Konto; das Zeichen oben führt zurück zu den Projekten.

Beide Einstellungen öffnen sich als **Dialog** über der aktuellen Seite, ihre Bereiche links.
Die globalen **Einstellungen** enthalten *Konto* (Benutzername, Anzeigename, Passwort),
*Darstellung* (helles oder dunkles Design, Sprache Deutsch/English) und *Agenten-Tokens* (alle
eigenen Tokens, nur lesend; ein Klick auf das Projekt eines Tokens öffnet dessen
Projekteinstellungen bei den Tokens). Ein offener Dialog steht in der Adresse
(`?settings=appearance`, `?projectSettings=tokens`) und lässt sich so als Lesezeichen ablegen oder
verschicken; die alten Adressen `/settings` und `/p/<id>/settings` öffnen die Dialoge.

Die Leiste zeigt nur Symbole: Den Namen sieht man, wenn man mit der Maus darüberfährt oder das
Symbol mit der Tastatur fokussiert. Das aktuelle Symbol ist hervorgehoben, und der Browser-Tab
trägt seinen Namen. Ein Projekt ohne Manuskript („Nur Literatur“) hat weder Dateien
noch Suchen noch Git & Verlauf.

## Die ersten Schritte

1. Mit **Mit SQA anmelden** anmelden (das Institutskonto; siehe [Anmelden](./sign-in)). Auf
   einer Entwicklungsinstallation ohne Keycloak das lokale Konto nutzen, das ein Administrator
   angelegt hat.
2. Design und Sprache unter **Einstellungen → Darstellung** wählen (lokale Konten ändern ihr
   Passwort unter **Einstellungen → Konto**).
3. Mit **Neues Projekt** ein Projekt anlegen: eine LaTeX-Vorlage wählen oder *Nur Literatur*, um
   Paper ohne Manuskript zu sammeln und zu analysieren (ein Manuskript lässt sich
   später in den Projekteinstellungen hinzufügen).
4. **Literatur** öffnen und Paper per DOI, arXiv-ID oder Titel, aus einer BibTeX-Datei
   oder durch Ablegen von PDFs hinzufügen. Das Tool holt die Metadaten und analysiert das PDF;
   der Status wechselt von *in Analyse* zu *bereit*. Ein Paper, das schon für ein anderes
   Projekt analysiert wurde, wird zur Wiederverwendung angeboten.
5. Ein Paper öffnen. Der Leser zeigt das PDF, die Leiste daneben Gliederung, Abbildungen,
   Tabellen, Formeln und Referenzen. Ein Klick springt zum Eintrag und hebt ihn hervor.
6. Damit ein Agent mit dem Projekt arbeiten kann, in den **Projekteinstellungen → Agent-Tokens**
   ein Token anlegen; es sieht nur dieses Projekt ([Agent-Tokens und MCP](./agent-tokens)).
