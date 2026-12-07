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

- Über **Erstellen** lassen sich Rechnungen, Offerten, Gutschriften, Kunden und Artikel direkt erfassen (ab Bearbeiter-Rolle).
- Das Suchfeld in der Seitenleiste filtert die Register; die globale Suche (`Strg+K`) durchsucht Geschäftsdaten des aktiven Geschäfts. Suchtexte bleiben lokal im aktuellen Seitenzustand.
- Lange Formulare zeigen Abschnittsverweise, ohne Eingabefelder auszublenden. Erweiterte Listenfilter bleiben geöffnet, wenn sie verwendet werden.
- Das Kundenkonto berechnet den offenen Saldo aus allen freigegebenen Rechnungen; Beleg- und Zahlungshistorie haben eigene Seitenwechsel mit 25 Einträgen. Stornierte Zahlungen bleiben sichtbar und werden gekennzeichnet.
- Der Bankabgleich zeigt 25 Buchungen pro Seite. Die Rechnungssuche im Bankfilter beschränkt die möglichen Zuordnungen nach Rechnungsnummer oder Kunde; sie ändert nicht die Auswahl der Bankbuchungen. Zuordnungen und Zahlungsstornos bleiben manuell und rechtegeschützt.
- Wiederkehrende Rechnungen lassen sich nach fälligen, aktiven oder pausierten Plänen filtern. Je Seite erscheinen 50 Pläne; Intervalle von 1–36 Monaten werden unterstützt. Die Erzeugung erfolgt weiterhin als Entwurf.
- Die Artikelliste und ihr CSV-Export unterstützen negative Bestände als Filter. Auswertungen bieten Zeitraumauswahl und vergleichbare Monatsbalken je ausgewählter Währung.
- Vorlageneditor: Pfeiltasten, Pos1 und Ende wechseln zwischen den Vorlagenregistern. Der freie PDF-Designer und QR-Test bleiben verfügbar.
- Administratoren verwalten Firmendaten, Rechte, Aktivitäten, Sicherungen und Systemcheck. Berechtigte neue Benutzer können ein eigenes Geschäft einrichten, ohne Zugriff auf fremde Geschäfte zu erhalten.

## Update von 2.13.0 oder 2.14.0

Vor dem Update eine vollständige Home-Assistant-Sicherung erstellen und den enthaltenen Repository-Ordner aktualisieren. Die neue Version in Home Assistant installieren bzw. aktualisieren und starten. Die vorhandenen Daten im persistenten `/data`-Verzeichnis werden weiterverwendet; eine Neueinrichtung ist nicht erforderlich. Version 2.14.1 ändert das Datenbankschema nicht. Bei einer lokalen Installation ohne Supervisor den bisherigen Datenpfad beibehalten.

## Netzwerk und Daten

Zugriff über Home Assistant Ingress. Optional Port 8765 unter **Netzwerk** aktivieren. Direkten HTTP-Zugriff nur im vertrauenswürdigen LAN verwenden; keine öffentliche Portweiterleitung.

Datenbank, Bilder und PDF-Archiv liegen im persistenten Verzeichnis `/data`. Vor Updates eine Home-Assistant-Sicherung erstellen. Unvollständige Editor-Eingaben können im aktuellen Browser-Tab zwischengespeichert werden; beim Abmelden wird dieser Zwischenspeicher gelöscht. Vollständige Entwürfe werden serverseitig gespeichert.

Keine Laufzeitdaten, Sicherungen, Zugangsdaten oder Schlüssel in Git einchecken.
