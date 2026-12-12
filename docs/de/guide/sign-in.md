# Anmelden

## Mit SQA anmelden

Die Anmeldeseite zeigt **Mit SQA anmelden**. Damit gelangen Sie zur Anmeldeseite des Instituts
(Keycloak), wo Sie Ihr gewohntes SQA-Konto verwenden, und danach zurück zu der Seite, die Sie
öffnen wollten. Ihr Konto im Werkzeug entsteht bei der ersten Anmeldung; Name und E-Mail kommen
aus dem Institutskonto und werden bei jeder Anmeldung aktualisiert.

- **Administratoren** sind die Mitglieder einer Gruppe im Benutzerverzeichnis des Instituts. Ein
  Eintritt in die Gruppe oder ein Austritt wirkt bei der nächsten Anmeldung.
- **Abmelden** (Kontomenü) beendet Ihre Session im Werkzeug. Ist die Institutsanmeldung im
  Browser noch offen, meldet **Mit SQA anmelden** Sie unter Umständen sofort wieder an, ohne nach
  dem Passwort zu fragen; schließen Sie den Browser, um auch diese zu beenden, sofern Ihre
  Installation Sie dort nicht ebenfalls abmeldet.
- Ein so angemeldetes Konto hat im Werkzeug **kein Passwort**: Ändern Sie es im Institutskonto,
  nicht unter *Einstellungen*.
- **Agent-Tokens** und **Freigabelinks** hängen nicht von der Anmeldung ab; sie funktionieren
  weiter.

Schlägt die Anmeldung fehl, nennt die Anmeldeseite den Grund allgemein (abgelaufener Versuch,
abgebrochen, Konto gesperrt, Anmeldedienst nicht erreichbar). Beginnen Sie erneut auf der
Anmeldeseite; ein Versuch gilt zehn Minuten und nur in dem Browser, der ihn begonnen hat.

## Lokale Konten

Entwicklungs- und Testinstallationen können lokale Konten (Benutzername und Passwort, von einem
Administrator angelegt) statt der Institutsanmeldung oder daneben nutzen. Auf einer regulären
Installation ist das Passwortformular ausgeblendet. Nur im Notfall, wenn die Institutsanmeldung
gestört ist, kann ein Administrator den *Notfallzugang* einschalten: Das Formular erscheint dann
unter dem Knopf und lässt nur lokale Administratorkonten ein.

## Installationen ohne HTTPS

Eine Installation, die nur über eine IP-Adresse mit reinem `http://` erreichbar ist, funktioniert,
aber Browser behandeln sie als unsicher: Die App wird nicht für die Offline-Nutzung vorgehalten
(kein Service Worker, jeder Besuch lädt vom Server), Kopier-Knöpfe, die die Zwischenablage nutzen,
funktionieren unter Umständen nicht, und alles, was Sie senden, auch die Anmeldung, geht
unverschlüsselt über das Netz. Nutzen Sie eine solche Installation nur in einem vertrauenswürdigen
Netz.
