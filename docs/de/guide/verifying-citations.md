# Belege prüfen

Jede Aussage des Tools über ein Paper zeigt auf eine Eintragsadresse wie
`doi:10.1145/1234567#s:412` und eine Position auf einer Seite.

- **Im Browser** öffnet ein Beleg den Leser an dieser Seite und hebt Satz, Abbildung oder
  Tabelle hervor.
- **Nach jeder Chat-Antwort** prüft ein zweiter Durchgang jeden Satz, der eine Quelle
  belegt: Ein schnelles Modell beurteilt ihn am belegten Text, und jede Zahl des Satzes muss
  dort vorkommen (sonst wird aus „belegt“ „teilweise belegt“). Ein Schritt *Belege
  geprüft* unter der Antwort zählt die Urteile (belegt, teilweise, nicht belegt, ungeprüft)
  und klappt zu jedem Satz mit Urteil und Begründung auf. Belege nehmen die Farbe des
  schlechtesten Urteils der Sätze an, die sie zitieren; nicht belegte Sätze werden in der
  Antwort durchgestrichen. Ist das prüfende Modell nicht erreichbar, bleibt die Antwort
  unverändert und die Sätze gelten als ungeprüft; ein Administrator kann den Durchgang mit
  `CHAT_VERIFY=0` abschalten.
- **Externe Agenten** können `verify_claim(paper, claim)` aufrufen. Die Antwort lautet
  *supported*, *partially*, *refuted* oder *not found*, mit den Belegsätzen und einem Link
  in den Leser, damit ein Mensch nachprüfen kann. Eine langsame Prüfung liefert nach etwa
  einer Minute eine Job-ID.

Aussagen im Manuskript (ein Satz ↔ seine Belege) prüft eine Person im Prüfmodus, ein automatischer
Prüfer vorab: siehe [Aussagen prüfen](./verifying-claims).
