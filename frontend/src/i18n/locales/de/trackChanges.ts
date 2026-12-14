export default {
    label: "Nachverfolgte Änderung",
    toggle: {
        label: "Änderungen nachverfolgen",
        on: "Nachverfolgen",
        turnOn: "Änderungen nachverfolgen: Was du tippst, wird zu Vorschlägen, die jemand mit Bearbeitungsrecht annimmt oder ablehnt",
        turnOff: "Nachverfolgen beenden: Was du tippst, ändert den Text direkt",
        forced: {
            project: "In diesem Projekt werden alle Änderungen nachverfolgt (Projekteinstellungen)",
            role: "Mit der Rolle „Kommentieren“ wird alles, was du tippst, nachverfolgt",
        },
    },
    all: {
        title: "Alle annehmen oder ablehnen",
        thisFile: "Diese Datei ({n})",
        project: "Ganzes Projekt ({n})",
        accept: "Alle annehmen",
        reject: "Alle ablehnen",
        acceptOf: "Alle dieser Person annehmen",
        rejectOf: "Alle dieser Person ablehnen",
        stale: "{n} Änderung bezog sich auf geänderten Text und blieb (veraltet) | {n} Änderungen bezogen sich auf geänderten Text und blieben (veraltet)",
    },
    settings: {
        everyone: "Änderungen aller nachverfolgen",
        everyoneHint: "Tippen erzeugt Vorschläge; Bearbeitende nehmen sie an",
    },
};
