# Aussagen prüfen

Schreibt ein Agent (oder eine Mitautorin) den Related-Work-Teil, sollte jeder Satz über die Literatur
mit der Stelle verknüpft sein, die ihn stützt, und ein Mensch sollte jede Verknüpfung geprüft haben.
Das Tool führt darüber Buch: Je **Aussage** (ein Satz ↔ seine Belege) hält es fest, ob eine Person sie
bestätigt, abgelehnt oder noch nicht angesehen hat — gemeinsam für alle im Projekt.

Diese Seite behandelt Aussagen im Manuskript. Für die Belege der Chat-Antworten siehe
[Belege prüfen](./verifying-citations); wie man Aussagen von Hand anlegt, steht unter
[Aussagen](./writing-claims).

## Woher Verknüpfungen kommen

- **Externe Agenten** verknüpfen beim Schreiben: Sie suchen Belege mit den begrenzten Suchwerkzeugen
  und hängen sie an den Satz (`link_evidence`, `cite_item`;
  [Agenten-Anleitung](../agents/mcp#belege-beim-schreiben-verknupfen)). Sie sollen jeden Satz
  verknüpfen, der etwas über die Literatur aussagt, ob er zitiert oder nicht.
- **Der Projekt-Chat** nennt zu jedem Satz einer vorgeschlagenen Änderung den Beleg; nimmst du den
  Vorschlag an, werden die Sätze zu Aussagen mit diesen Belegen.
- **Personen** verknüpfen im Editor (*Aussage verknüpfen…*) oder ziehen einen Eintrag aus dem Leser
  in den Text.

## Der Prüfer

Wenige Sekunden nachdem eine Verknüpfung entsteht oder sich ändert, liest ein internes Modell (der
**Prüfer**) den Satz und die verknüpften Stellen und beurteilt die Verknüpfung:

| Urteil | Bedeutung |
|---|---|
| stützt | die Stellen sagen, was der Satz sagt (auch die Zahlen) |
| stützt teilweise | manches steht da, anderes fehlt oder ist schwächer |
| stützt nicht | die Stellen sagen das nicht oder widersprechen |
| nicht beurteilbar | kein Beleg, oder Belege ohne Text |

Er nennt die **entscheidende** Stelle (mit Stern) und eine kurze Begründung. Hält eine Verknüpfung
nicht und zitiert der Satz Paper des Projekts, sucht der Prüfer dort eine bessere Stelle und
verknüpft sie selbst (angezeigt als *vom Prüfer verknüpft*). Er entfernt nie Belege und ändert nie
eine Verknüpfung, die eine Person bestätigt hat. *Jetzt prüfen* startet ihn erneut.

Der Prüfer liest auch die Sätze, die Agenten geschrieben haben: Ein Satz, der nach einer Aussage über
andere Arbeiten klingt, aber keinen Beleg hat, erscheint als **Aussage ohne Beleg**.

## Prüfmodus

**Aussagen prüfen** in der Projektleiste (das Listen-mit-Häkchen-Symbol) öffnet die Prüfliste: alle
Aussagen und Aussagen ohne Beleg in Lesereihenfolge (die Hauptdatei von oben, `\input`-Dateien dort,
wo sie eingebunden sind).

- **Links**: die Liste mit Filter — *Zu prüfen* (ungeprüft oder geändert), *Ungeprüft*, *Geändert*,
  *Abgelehnt*, *Geprüft*, *Prüfer widerspricht*, *Ohne Beleg* (ohne Belege, dazu die Aussagen ohne
  Beleg), *Alle* — und der Fortschritt (*12 von 40 geprüft*).
- **Mitte**: der Satz in seiner Quelle, einige Zeilen davor und danach mit markiertem Satz, Datei und
  Zeile; Urteil und Begründung des Prüfers; die bisherige Prüfung (wer, wann, Notiz). Der Schalter
  *LaTeX | PDF* im Kopf des Bereichs zeigt den Satz stattdessen im kompilierten Manuskript, seine
  Wörter markiert, und folgt der Warteschlange beim Durchgehen; die Wahl merkt sich dieser Browser.
  Ohne Build mit PDF und SyncTeX-Daten zum Satz erscheint die Quelle mit einem Hinweis.
- **Rechts**: die Belege — Paper, Eintrag, Seite, wer verknüpft hat — und die PDF-Seite des gewählten
  Belegs mit hervorgehobener Stelle.

Tasten (nicht beim Tippen in einem Feld):

| Taste | Aktion |
|---|---|
| V | Verknüpfung bestätigen, weiter zur nächsten |
| R | ablehnen: Notiz eingeben (was stimmt nicht, was soll sich ändern), Strg+Enter |
| S oder → | überspringen |
| ← | zurück |
| E | Satz im Editor öffnen |
| A | Beleg hinzufügen: Paper des Projekts durchsuchen, Eintrag wählen |
| D | (Aussage ohne Beleg) verwerfen: braucht keinen Beleg |

Ablehnen ist nicht das Ende: Die Notiz sehen auch Agenten (`list_claim_reviews`), so kann ein Agent
den Satz umschreiben oder die Belege ersetzen.

## Seit der Prüfung geändert

Eine Prüfung gilt genau für das, was du gesehen hast. Mit der Entscheidung speichert das Tool einen
Fingerabdruck des Satzes (ohne Leerraum-Unterschiede) und der Belege. Wird der Satz danach
umgeschrieben oder ein Beleg ergänzt oder entfernt, erscheint die Aussage als **seit der Prüfung
geändert** und steht wieder unter *Zu prüfen*.

## Im Editor

Jede Zeile mit einer Aussage hat eine Markierung am Rand; Symbol und Farbe zeigen den Zustand:

| Symbol | Zustand |
|---|---|
| leerer Kreis (grau) | ungeprüft |
| Kreis mit Häkchen (grün) | geprüft |
| Kreis mit Kreuz (rot) | abgelehnt (die Unterstreichung wird wellig) |
| Uhr mit Pfeil (blau) | seit der Prüfung geändert |
| Dreieck (gelb) | ungeprüft, und der Prüfer zweifelt an der Verknüpfung |

Fährt man über die Markierung oder die Aussage, erscheinen Zustand, Urteil und Belege mit
*Bestätigen*, *Ablehnen* und *Karte zeigen*. Die Karten im Prüfrand zeigen denselben Zustand mit
Knöpfen zum Bestätigen und Ablehnen und der Notiz.

## Wer prüfen darf

Angemeldete Projektmitglieder ab der Rolle Kommentieren. Gäste eines geteilten Links und Agenten
lesen Zustände und Notizen, können sie aber nicht setzen: Nur Menschen prüfen.
