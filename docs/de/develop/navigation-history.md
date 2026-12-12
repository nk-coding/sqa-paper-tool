# Navigationsverlauf

Zurück und vorwärts innerhalb eines Projekts, wie in VS Code (Benutzerhandbuch:
[Schreibprojekte](../guide/writing#zuruck-und-vorwarts)). Beim Prüfen von Aussagen und Papern
wechselt man ständig zwischen Editor, Literatur-Reader und Prüfansicht; der Verlauf bringt einen
zurück, wo man war, bis auf Datei und Zeile.

## Modell

`frontend/src/lib/navHistory.ts` (rein) und der Pinia-Store `stores/navHistory.ts`:

- Ein Verlauf pro Projekt, im Speicher des Browser-Tabs (Neuladen beginnt von vorn), höchstens
  50 Einträge. Wer ein anderes Projekt öffnet, behält den Verlauf des ersten im Store.
- Ein Eintrag ist ein **Ort**: die Route (Pfad + Query, ohne `?settings=` / `?projectSettings=`
  der Einstellungsdialoge) und im Manuskriptbereich (Dateien, Suche, Verlauf, Teilen: jeder
  Bereich ohne eigene Hauptansicht, eine Seite `editor`) die aktive Datei mit Cursor (Zeile,
  Spalte) und die Seite des Editor-PDFs.
- `index` zeigt auf den Eintrag, an dem man ist. Er folgt dem Nutzer: kleine Cursorbewegungen und
  Scrollen im PDF aktualisieren ihn an Ort und Stelle. Ein neuer Eintrag nach dem Zurückgehen
  verwirft die Vorwärts-Einträge.
- Wie eine Änderung aufgenommen wird (`RecordMode`):

| Modus | Wann | Wirkung |
|---|---|---|
| `auto` | Route-Push, Tab-Wechsel, Cursorbewegung, PDF-Seitenwechsel | neuer Eintrag, außer gleiche Seite und Datei und höchstens 10 Zeilen entfernt |
| `jump` | bewusste Sprünge | neuer Eintrag, außer gleiche Zeile und PDF-Seite |
| `track` | Bearbeitungen (Tippen, Einfügen, Rückgängig, Änderung eines anderen) | aktualisiert den aktuellen Eintrag bei gleicher Seite und Datei; nie ein neuer |
| `replace` | `router.replace` | überschreibt den aktuellen Eintrag |

## Woher Einträge kommen

- **Routen**: `router.afterEach` in der Shell-Anbindung (`components/layout/useNavHistoryBinding.ts`):
  ein Paper oder Element öffnen (`/related/:paperId?item=…`), Prüfen, Chat, Berichte, die Leiste.
  Ein Push ist `auto`, ein Replace (`history.state.replaced`) ist `replace`; so häufen sich weder
  die Suchanfrage des Readers noch die Weiterleitung auf den Standardbereich an.
- **Tabs und PDF-Seite**: Watcher auf die aktive Datei und die aktuelle Seite des Editor-PDFs.
- **Cursor**: `editor/monaco/navActions.ts` in jedem Editor; nur der aktive meldet. Ein
  Cursorereignis in derselben Task wie eine Inhaltsänderung ist `track`.
- **Sprünge**: `session.openFile(id, reveal)` legt das Aufdecken in `useNavHistory().jump(…)`;
  so ist jeder Aufrufer, der eine Stelle aufdeckt, ohne eigenen Code ein Sprung: Suchtreffer,
  Probleme, Gliederung, Literaturverzeichnis-Tab, Einträge des Prüfrands, die Aussagenübersicht,
  *E im Editor öffnen* beim Prüfen. Die Rückwärtssuche (`revealFromPdf`) ist ebenfalls ein Sprung;
  die Vorwärtssuche (`revealInPdf`) ruft `recordJump()`, und die PDF-Seite, auf der sie landet,
  wird der neue Eintrag. Ein Paper-Element öffnen ist ein Route-Push. Ein künftiges
  „Gehe zu Definition“ innerhalb einer Datei deckt die Cursorregel ab; eines, das eine andere
  Datei öffnet, sollte über `openFile` mit Reveal gehen.

## API für andere Teile

```ts
import { useNavHistory } from "@/stores/navHistory";
const nav = useNavHistory();
await nav.jump(() => revealSomething()); // verlassener und erreichter Ort, je ein Eintrag
nav.recordJump();                         // die nächste Ortsänderung (innerhalb 1,5 s) ist ein Sprung
nav.record("auto");                       // der Ort hat sich geändert
nav.back(); nav.forward(); nav.canBack; nav.canForward;
```

`jump` nimmt den verlassenen Ort auf, ignoriert alle Änderungen während die Aktion läuft
(Tab öffnen, Routenwechsel, Aufdecken; höchstens 4 s) und nimmt dann den erreichten Ort auf.
Wiederherstellen (`back`/`forward`) navigiert mit `router.replace` dorthin, öffnet den Tab, setzt
den Cursor (zentriert die Zeile, wenn sie außer Sicht ist) und scrollt das PDF auf die Seite, alles ohne Aufnahme.

## Tasten und Schaltflächen

Die Schaltflächen (`components/layout/NavHistoryButtons.vue`, Lucide `ArrowLeft`/`ArrowRight`)
stehen links in der oberen Leiste vor dem Projektnamen: über der Seitenleiste oder, wenn sie zu
ist, am Anfang der Hauptleiste (`WorkbenchBar`). An beiden Enden deaktiviert; Tooltips nennen die
Tasten.

- **Alt+← / Alt+→** unter Windows und Linux. Chrome und Firefox belegen sie mit dem
  Browserverlauf; die Shell nimmt sie in der Capture-Phase (window) und unterbindet die
  Browseraktion überall im Projekt, auch in Eingabefeldern und Monaco. Monaco belegt Alt+←/→ nur
  unter macOS (Wortsprünge).
- **Ctrl+- / Ctrl+Umschalt+-** unter macOS (die VS-Code-Tasten dort; Option+← bleibt Wortsprung).
- **Maustasten 4/5** (`button` 3/4): `mousedown` und `mouseup` werden unterbunden, `mouseup` navigiert.
- Monaco erhält die Aktionen *Zurück* / *Vorwärts* mit denselben Tasten (Befehlspalette).

## Browserverlauf (Entscheidung)

Im Projekt ist dieser Verlauf maßgeblich; der Browserverlauf bleibt nutzbar:

- Routenwechsel bleiben `router.push`; die Zurück-Taste des Browsers geht weiter durch die Seiten,
  jede Adresse bleibt ein Deep Link.
- Unser Zurück/Vorwärts stellt mit `router.replace` wieder her: keine neuen Browsereinträge, und
  die Adresszeile zeigt immer die Seite, auf der man ist.
- Das Zurück/Vorwärts des Browsers (popstate, über `router.options.history.listen`) setzt unseren
  Index auf den nächsten Eintrag der erreichten Seite in dieser Richtung, statt einen neuen
  anzulegen; Stellen innerhalb von Dateien haben keine Browsereinträge, Browser-Zurück überspringt sie.
- Das Projekt verlassen (Projektliste, anderes Projekt) ist normale Browsernavigation; der
  Verlauf eines Projekts wartet im Store, bis es wieder geöffnet wird.
