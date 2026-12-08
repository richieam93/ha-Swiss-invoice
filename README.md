# Swiss-invoice-RX

Lokale Schweizer Rechnungsverwaltung für Home Assistant. Version 2.15.0.

- Rechnungen, Offerten und Gutschriften mit Schweizer QR-Zahlteil
- Kunden, Artikel, Inventar, Zahlungen und Berichte
- PDF-Vorlagen, freier Designer, Rabatte und MWST
- Getrennte Geschäfte und Benutzerrechte, Autospeichern von Entwürfen
- Zentrale Geschäfts- und Benutzerverwaltung, übergreifende Rechte und Passwort-Reset
- 22 übersichtlich gruppierte Register, Schnellmenü, responsive Navigation, erweiterte Suche und Listenfilter

## Installation

1. In Home Assistant das Repository `https://github.com/richieam93/ha-Swiss-invoice` hinzufügen.
2. Swiss-invoice-RX installieren und starten.
3. Weboberfläche öffnen und das erste Geschäft einrichten.

Home Assistant mit Supervisor, amd64 oder aarch64. Optionaler LAN-Zugriff über Port 8765; standardmässig deaktiviert.

Alle Geschäftsdaten verbleiben im persistenten App-Datenverzeichnis. Es gibt keine voreingestellten Benutzer oder Zugangsdaten.

[Dokumentation](swiss_invoice_rx/DOCS.md) · [Änderungsprotokoll](swiss_invoice_rx/CHANGELOG.md)
