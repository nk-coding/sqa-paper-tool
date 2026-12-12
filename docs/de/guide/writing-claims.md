# Aussagen

Eine Aussage verknüpft eine Passage des Textes mit **Belegen**: Items der Paper des Projekts
(ein Satz, eine Abbildung, eine Tabelle, eine Formel), adressiert wie überall im Werkzeug als
`<Paper-Ref>#<Item-Schlüssel>`. Wer liest, kann jeden Beleg im Reader öffnen und prüfen. Die
`.tex`-Dateien bleiben sauber: Aussagen werden neben dem Text gespeichert, nicht als Makros darin.

## Zwei Arten

- **Zitat-Aussage**: eine Passage mit `\cite{…}`. Ihre Zitierschlüssel werden aus der Passage
  übernommen; Prüfung und Belegvorschläge suchen zuerst in den zitierten Papern.
- **Freie Aussage**: eine beliebige Passage, etwa eine Behauptung ohne Zitat. Belegvorschläge
  durchsuchen die Paper des Projekts.

Zum Anlegen Text markieren und im Menü über der Auswahl *Aussage verknüpfen …* wählen (Rolle
Bearbeiten). Der [Review-Rand](./writing-review#der-review-rand) öffnet dann auf dieser Zeile eine
Karte *Neue Aussage*, schon passend zum Text drumherum eingestellt:

- Die Auswahl enthält `\cite`-artige Befehle (`\cite`, `\citep`, `\parencite`, `\textcite`, …;
  nicht `\nocite`, nicht auskommentiert): Art *Zitat-Aussage*, die Zitierschlüssel sind
  eingetragen.
- Die Auswahl zitiert nicht, aber ihr Satz: ebenfalls *Zitat-Aussage* mit den Schlüsseln dieses
  Satzes, und *Ganzer Satz (mit seinem Zitat)* ist eingeschaltet, damit die Aussage den Satz samt
  Zitat abdeckt (ausschalten, um nur die Auswahl zu behalten).
- Sonst ist es eine *Freie Aussage*; *Zitat-Aussage* mit von Hand eingetragenen Schlüsseln geht
  trotzdem.

Art und Schlüssel (mit Komma getrennt) lassen sich ändern. Bei einer Zitat-Aussage heißt der
Knopf *Speichern & Belege vorschlagen*: Beim Speichern werden sofort die zitierten Paper nach
Belegen durchsucht und die Kandidaten unter der Aussage gelistet.

## Belege

Aussagen erscheinen an zwei Stellen:

- **Im Review-Rand** neben dem Text als Karte auf der Zeile der Aussage: Status, Zitierschlüssel
  und eine einzeilige Zusammenfassung der Belege (wie viele, das erste Paper). Ein Klick auf die
  gepunktete Unterstreichung oder die Karte fokussiert sie; die fokussierte Karte zeigt das
  Urteil, jeden Beleg (Satztext, Abbildung oder Tabelle) und die Aktionen unten.
- **Im Reiter *Aussagen* unter [Literatur](./related-work)**: alle Aussagen des
  Projekts mit Datei und zitierter Passage, filterbar nach Status und Datei, darunter die
  unverknüpften Zitate und die verwaisten Aussagen.

Pro Aussage:

- *Belege vorschlagen*: durchsucht die zitierten Paper (bei freien Aussagen alle Paper des
  Projekts) nach passenden Items; *Als Beleg hinzufügen* übernimmt eines.
- *Beleg von Hand hinzufügen*: eines der Paper des Projekts wählen und seine Sätze durchsuchen,
  oder die Suche leer lassen, um Abbildungen und Tabellen aufzulisten.
- *Im Reader öffnen* zeigt das Item in seinem PDF unter Literatur; *Im Quelltext zeigen*
  (Reiter Aussagen) springt zur Passage.
- *Drag & Drop*: ein Element aus der Literatur (Reader, Suchtreffer) auf der Karte der Aussage
  ablegen; im Text abgelegt, wird es zitiert und der Satz als Aussage mit dem Element als Beleg
  verknüpft (siehe [Zitieren per Drag & Drop](./writing#zitieren-per-drag-drop)).

Ein Beleg hält immer die Version des PDFs fest, aus der er stammt. Belege können nur von
analysierten Papern kommen.

## Prüfung

Ob ein Mensch eine Aussage geprüft hat (bestätigt / abgelehnt mit Notiz), hält der **Prüfmodus**
fest; ein automatischer Prüfer beurteilt jede Verknüpfung vorab. Siehe [Aussagen prüfen](./verifying-claims).

*Gegen die Belege prüfen* lässt das Modell die Aussage gegen jedes zitierte oder angehängte Paper
beurteilen, wie bei [Belege prüfen](./verifying-citations):

| Status | Bedeutung |
|---|---|
| ungeprüft | noch nicht geprüft |
| belegt | ein Paper stützt die Aussage |
| teilweise | teilweise gestützt, oder eine Zahl der Aussage kommt in den angehängten Belegen nicht vor |
| nicht belegt | nichts gefunden, das sie stützt |
| widerlegt | ein Paper sagt etwas anderes |
| Prüfung fehlgeschlagen | die Prüfung konnte nicht laufen (etwa weil kein analysiertes Paper zitiert oder angehängt ist) |

Es zählt das beste Urteil über alle Paper. Das Urteil nennt außerdem Zitierschlüssel ohne
Paper im Projekt. Die Prüfung läuft mit den eigenen Rechten, vertrauliche Paper zählen also mit;
Agent-Tokens und Gäste über Freigabelinks können sie hier nicht starten (Agenten haben ihr
eigenes, begrenztes `verify_claim`).

## Gäste und Agent-Tokens

Gäste über Freigabelinks und Agent-Tokens sind extern (siehe
[Teilen](./writing-sharing#gaste-und-tokens-sind-extern)); sie können weder *Gegen die Belege
prüfen* noch *Belege vorschlagen* nutzen und sehen die Begründungen des Projekt-Agenten zu seinen
Vorschlägen nicht (siehe [Vorschläge](./writing-review#vorschlage)).

- **Gäste** sehen den Status jeder Aussage und ihre Belege als Adressen und Seitenpositionen, aber
  keinen Text der Items und kein Urteil. Belege vertraulicher Paper sind für sie verborgen; sie
  können sie weder anhängen noch entfernen.
- **Agent-Tokens** (seit 2026-12-11) dürfen Belege aus allen Papern des Projekts verknüpfen,
  zitieren, sehen und entfernen, auch aus vertraulichen. Belege offener Paper kommen mit Text,
  vertraulicher nur als Adresse und Seitenposition — deren Text erreicht Agenten nur über die
  begrenzten, budgetierten und protokollierten Agent-Werkzeuge.

## Unverknüpfte Zitate

Im Reiter Aussagen listet unter den Aussagen *Unverknüpfte Zitate* jede `\cite`-Stelle ohne Aussage mit ihrem Satz.
*Aussage anlegen* macht daraus mit einem Klick eine Zitat-Aussage und schlägt Belege vor.

## Verwaiste Aussagen

Aussagen (ebenso Kommentare und Vorschläge) sind an ihrer Passage verankert und wandern mit ihr,
während jemand schreibt. Sie überstehen auch Änderungen von außen – einen Git-Push, eine
Wiederherstellung, einen Agenten –, weil das Werkzeug die Passage dann neu sucht: erst an der
alten Stelle, dann in derselben Datei, dann in den übrigen Dateien des Projekts.

Eine Passage, die nur über Ähnlichkeit wiedergefunden wurde, hat eine **ungefähre Position**: Der
Editor unterstreicht sie gestrichelt, die fokussierte Karte zeigt *ungefähre Position · NN %* und zwei Knöpfe:

- *Position bestätigen*: Die gefundene Passage ist die richtige; ein Klick macht die Position exakt.
- *Neu verankern*: eine andere Passage wählen (unten).

**Verwaist** ist eine Aussage, wenn ihre Passage nicht mehr zu finden ist: Der Text wurde
gelöscht oder so stark umgeschrieben, dass er dem ursprünglichen Zitat nicht mehr ähnelt.
Verwaiste Aussagen stehen unter *Verwaist* mit ihrem ursprünglichen Wortlaut – oben angeheftet im
Review-Rand ihrer Datei und am Ende des Reiters Aussagen – und behalten ihre Belege. Nach dem nächsten Push oder der nächsten Wiederherstellung wird erneut nach ihnen gesucht
(eine zurückgekehrte Passage wird dann gefunden).

**Neu verankern** setzt eine verwaiste oder ungefähre Aussage auf den neuen Wortlaut: *Neu
verankern* klicken, die Passage im Editor markieren (in jeder Datei des Projekts; das Auswahlmenü
bleibt so lange zu), ursprünglichen Wortlaut und neue Stelle im Review-Rand prüfen und *Hier
verankern* klicken. *Neu verankern* im Reiter Aussagen öffnet zuerst die Datei der Aussage. Die Aussage behält ihre Belege und ihre Id. Eine Zitat-Aussage übernimmt die
Zitierschlüssel der neuen Passage; weicht der Text vom alten Wortlaut ab, geht der Status zurück
auf *ungeprüft* (das letzte Urteil galt anderen Worten). Neu verankern braucht die Rolle
Bearbeiten.

## In Git

Die Aussagen werden als `.sqa/claims.json` ins Repository gespiegelt (siehe
[Teilen, Git und Verlauf](./writing-sharing#aussagen-in-git)). Belege vertraulicher Paper fehlen in
dieser Datei, und ein Push entfernt sie nie.
