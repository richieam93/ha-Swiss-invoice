# Swiss-invoice-RX

## Einrichtung

Beim ersten Start ein Administratorkonto und Geschäft anlegen. Unter **Firmendaten** Adresse, Logo, Bankverbindung und MWST konfigurieren. Es werden keine Benutzer, Rechnungen oder Kundendaten mitgeliefert.

## Verwaltung

- **Verkauf:** Rechnungen, Offerten, Gutschriften, Entwürfe und Zahlungen.
- **Kunden & Artikel:** Adressen, Artikel, Lager und Jahresinventur.
- **Finanzen:** Offene Posten, Bankabgleich und Auswertungen.
- **Gestaltung:** Rechnungsvorlagen, PDF-Designer und QR-Testzentrum.
- **Administration:** Firmendaten, Benutzerrechte, Aktivitäten und Sicherungen. Neue Benutzer können ein eigenes Geschäft einrichten, ohne Zugriff auf andere Geschäfte zu erhalten.

## Netzwerk und Daten

Zugriff über Home Assistant Ingress. Optional Port 8765 unter **Netzwerk** aktivieren. Direkten HTTP-Zugriff nur im vertrauenswürdigen LAN verwenden; keine öffentliche Portweiterleitung.

Datenbank, Bilder und PDF-Archiv liegen im persistenten Verzeichnis `/data`. Vor Updates eine Home-Assistant-Sicherung erstellen. Unvollständige Editor-Eingaben können im aktuellen Browser-Tab zwischengespeichert werden; beim Abmelden wird dieser Zwischenspeicher gelöscht. Vollständige Entwürfe werden serverseitig gespeichert.

Keine Laufzeitdaten, Sicherungen, Zugangsdaten oder Schlüssel in Git einchecken.
