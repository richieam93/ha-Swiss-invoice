# Swiss-invoice-RX

## Einrichtung

Beim ersten Start ein Administratorkonto und Geschäft anlegen. Unter **Firmendaten** Adresse, Logo, Bankverbindung und MWST konfigurieren. Es werden keine Benutzer, Rechnungen oder Kundendaten mitgeliefert.

## Arbeitsbereiche und Register

Die Seitenleiste zeigt nur die für die aktuelle Rolle verfügbaren Register. Auf kleineren Geräten lässt sie sich über die Menüschaltfläche öffnen. Innerhalb einer Gruppe erscheinen die zugehörigen Register direkt über dem Seiteninhalt.

| Bereich | Register |
| --- | --- |
| Einstieg | Dashboard, Globale Suche, Hilfe & Einstieg |
| Verkauf | Rechnungen, Offerten, Gutschriften, Wiederkehrend |
| Kunden & Artikel | Kunden, Artikel & Dienstleistungen, Inventur |
| Finanzen | Offene Posten, Bankabgleich |
| Dokumente & Berichte | PDF-Archiv, Auswertungen |
| Gestaltung & QR | Vorlagen, QR-Testzentrum |
| Einstellungen & System | Firmendaten, Benutzer, Aktivitäten, Sicherung, Systemcheck |
| Installation | Zentrale Verwaltung (nur berechtigte Konten) |

- Über **Erstellen** lassen sich Rechnungen, Offerten, Gutschriften, Kunden und Artikel direkt erfassen (ab Bearbeiter-Rolle).
- Das Suchfeld in der Seitenleiste filtert die Register; die globale Suche (`Strg+K`) durchsucht Geschäftsdaten des aktiven Geschäfts. Suchtexte bleiben lokal im aktuellen Seitenzustand.
- Lange Formulare zeigen Abschnittsverweise, ohne Eingabefelder auszublenden. Erweiterte Listenfilter bleiben geöffnet, wenn sie verwendet werden.
- Das Kundenkonto berechnet den offenen Saldo aus allen freigegebenen Rechnungen; Beleg- und Zahlungshistorie haben eigene Seitenwechsel mit 25 Einträgen. Stornierte Zahlungen bleiben sichtbar und werden gekennzeichnet.
- Der Bankabgleich zeigt 25 Buchungen pro Seite. Die Rechnungssuche im Bankfilter beschränkt die möglichen Zuordnungen nach Rechnungsnummer oder Kunde; sie ändert nicht die Auswahl der Bankbuchungen. Zuordnungen und Zahlungsstornos bleiben manuell und rechtegeschützt.
- Wiederkehrende Rechnungen lassen sich nach fälligen, aktiven oder pausierten Plänen filtern. Je Seite erscheinen 50 Pläne; Intervalle von 1–36 Monaten werden unterstützt. Die Erzeugung erfolgt weiterhin als Entwurf.
- Die Artikelliste und ihr CSV-Export unterstützen negative Bestände als Filter. Auswertungen bieten Zeitraumauswahl und vergleichbare Monatsbalken je ausgewählter Währung.
- Vorlageneditor: Pfeiltasten, Pos1 und Ende wechseln zwischen den Vorlagenregistern. Der freie PDF-Designer und QR-Test bleiben verfügbar.
- Administratoren verwalten Firmendaten, Rechte, Aktivitäten, Sicherungen und Systemcheck. Berechtigte neue Benutzer können ein eigenes Geschäft einrichten, ohne Zugriff auf fremde Geschäfte zu erhalten.

## Zentrale Verwaltung (ab 2.15.0)

Der bei der Ersteinrichtung angelegte Hauptadministrator sieht das Register **Zentrale Verwaltung**. Es gibt drei Bereiche:

1. **Geschäfte:** Alle aktiven und archivierten Geschäfte sind sichtbar, auch solche, die andere Benutzer selbst eingerichtet haben. Bei einem aktiven Geschäft ohne ausreichenden Zugriff kann der Hauptadministrator **Vollzugriff freigeben & öffnen** wählen. Dadurch erhält er eine feste Administratorzuordnung und wechselt mit seinem eigenen Konto in das Geschäft. Der Inhaber behält sein Konto und seine Rechte.
2. **Benutzer & Rechte:** Ein Konto auswählen. Unter **Einzelne Geschäftsrechte** lassen sich Rollen pro Geschäft zuweisen und wieder entziehen. Unter **Übergreifende Rechte** gilt die gewählte Rolle zusätzlich für alle aktiven sowie künftigen Geschäfte. Die höhere der festen und übergreifenden Rollen gilt. Der Entzug übergreifender Rechte stellt die bestehenden festen Zuordnungen wieder her. Wer selbst auf alle Geschäfte zugreifen möchte, wählt sein eigenes Konto und die Rolle **Geschäftsleitung** für alle Geschäfte; zur Bestätigung das eigene Passwort eingeben. Ein bisher exklusiv zugeordnetes Konto kann gezielt für ein zweites Geschäft geöffnet werden; eventuell vorhandene unwirksame Altzuordnungen ausserhalb dieser beiden Geschäfte werden dabei entfernt, statt ungewollt aktiviert. Der letzte feste Geschäftsadministrator und die letzte feste Kontozuordnung bleiben geschützt.
3. **Verwaltungsprotokoll:** Die letzten 200 zentralen Geschäftsöffnungen, Rechteänderungen und Passwort-Resets werden mit Administrator, Zeitpunkt und Details angezeigt. Passwörter werden nicht protokolliert.

**Passwort vergessen:** Im zentralen Benutzerbereich das betroffene Konto auswählen. Neues Passwort (10–256 Zeichen) zweimal und das eigene Administratorpasswort eingeben. Der Reset ersetzt nur das Passwort, hebt die Anmeldesperre auf und invalidiert bestehende Sitzungen des betroffenen Kontos. Das Geschäft, die Daten und die Rollen bleiben erhalten. Das neue Passwort über einen sicheren Kanal mitteilen; der Benutzer kann es unter **Mein Konto** selbst ändern. Alte Passwörter sind nicht auslesbar. Eigene Passwörter werden weiterhin unter **Mein Konto** geändert. Weitere Hauptadministratorkonten sind geschützt.

**Delegation:** Geschäftsleitung für alle Geschäfte kann das zentrale Geschäftsregister öffnen und die lokalen Geschäftsfunktionen nutzen. Nur zusammen mit dieser Rolle kann der Hauptadministrator die zusätzliche **Passwortverwaltung** erlauben. Delegierte Passwortverwalter dürfen gewöhnliche Benutzerkonten zurücksetzen, nicht ihr eigenes Konto, Hauptadministratoren oder andere Konten mit übergreifenden Rechten. Die Vergabe installationsweiter Rechte, Gesamtbackups und die endgültige Geschäftsarchivierung/-löschung bleiben dem Hauptadministrator vorbehalten. Die zentrale Rechtevergabe setzt eine abgeschlossene Geschäftseinrichtung voraus; offene Einladungen können trotzdem ein neues Startpasswort erhalten.

**Datenschutz nach dem Update:** Übergreifende Rechte werden nicht automatisch aktiviert. Der Hauptadministrator erhält das zentrale Verzeichnis und die Möglichkeit zur expliziten Freigabe. Bestehende Benutzer, Geschäftszuordnungen und Daten bleiben unverändert; normale Benutzer erhalten keinen zusätzlichen Zugriff. Freigaben sind nur für vertrauenswürdige Administratoren vorzusehen. Ein Benutzer mit Geschäftsleitungsrechten kann entsprechend seiner Rolle Geschäftsdaten und lokale Benutzer verwalten.

## Update von 2.13.0, 2.14.0 oder 2.14.1

Vor dem Update eine vollständige Home-Assistant-Sicherung erstellen und den enthaltenen Repository-Ordner aktualisieren. Die neue Version in Home Assistant installieren bzw. aktualisieren und starten. Die vorhandenen Daten im persistenten `/data`-Verzeichnis werden weiterverwendet; eine Neueinrichtung ist nicht erforderlich. Version 2.15.0 ergänzt die Benutzertabelle automatisch um zwei Berechtigungsfelder (SQLite-Schema 18). Bestehende Geschäftsdaten und Benutzerkonten werden nicht gelöscht. Bei einer lokalen Installation ohne Supervisor den bisherigen Datenpfad beibehalten. Nach dem Start als Hauptadministrator anmelden und unter **Zentrale Verwaltung** die gewünschten Rechte aktivieren.

## Netzwerk und Daten

Zugriff über Home Assistant Ingress. Optional Port 8765 unter **Netzwerk** aktivieren. Direkten HTTP-Zugriff nur im vertrauenswürdigen LAN verwenden; keine öffentliche Portweiterleitung.

Datenbank, Bilder und PDF-Archiv liegen im persistenten Verzeichnis `/data`. Vor Updates eine Home-Assistant-Sicherung erstellen. Unvollständige Editor-Eingaben können im aktuellen Browser-Tab zwischengespeichert werden; beim Abmelden wird dieser Zwischenspeicher gelöscht. Vollständige Entwürfe werden serverseitig gespeichert.

Keine Laufzeitdaten, Sicherungen, Zugangsdaten oder Schlüssel in Git einchecken.
