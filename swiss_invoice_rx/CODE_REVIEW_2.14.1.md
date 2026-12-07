# Swiss-invoice-RX – zweite Quellcodeprüfung

Basis: ausgeliefertes ZIP Swiss-invoice-RX_HA_2.14.0.zip. Korrekturstand: 2.14.1.

## Prüfumfang und Nachweis

- 84 Anwendungsdateien: 22 Python-Module, 43 Jinja/HTML-Vorlagen, 12 JavaScript-Dateien, 6 CSS-Dateien und 1 SVG; zusätzlich drei Python-CLI-Programme, Dockerfile, Startskript, Home-Assistant-Konfiguration und Tests.
- Alle Python- und JavaScript-Dateien auf Syntax geprüft, alle Jinja-Vorlagen geparst, CSS-Stylesheets auf Syntaxfehler auf oberster Ebene geprüft, SVG geparst.
- 139 deklarierte GET-/POST-Routen in app/main.py und app/inventory.py strukturell abgeglichen. Alle 74 POST-Routen rufen die gemeinsame CSRF-Formularprüfung auf. Die Ausnahmen zur direkten current()-Rollenprüfung (z. B. Login, Einrichtung, Onboarding und Health) sind getrennte Abläufe. Dieser strukturelle Nachweis ersetzt keine umfassende Prüfung der Autorisierungslogik jeder einzelnen Operation.
- Gezielte manuelle Prüfung insbesondere von Mandantenauswahl, Belegerstellung und -korrektur, Rechnungsbeträgen, offenen Posten, Kundenhistorie, Lagerbewegungen, QR-Erzeugung, Bankimport, CSV-Import, Backup und Restore.
- Bestehende Regressionstests umfassen die 21 Register sowie Rollen, Mandantentrennung, Migration, PDF, QR, Import, Inventur und Belegabläufe. Zehn neue Regressionstests decken die gefundenen Fehler ab.

**Abschliessender Testlauf:** 327 Tests und 65 Untertests bestanden (93.00 Sekunden). 10 neue Regressionstests enthalten.

## Behobene Befunde

| Priorität | Befund | Änderung | Nachweis |
| --- | --- | --- | --- |
| Hoch | Kundensaldo basierte auf maximal 200 Belegen | Saldo über alle ausgestellten, nicht stornierten Rechnungen, getrennt CHF/EUR; separate Historien-Seiten mit je 25 Einträgen | 205 Rechnungen, 101 Zahlungen; identischer Saldo auf erster/letzter Seite |
| Hoch | Offline-Restore konnte bei einem Fehler im ersten Dateiaustausch auch unberührte Originaldaten entfernen | Nur tatsächlich neu installierte Pfade beim Rollback entfernen; Rettungskopie eindeutig benennen | Fehler während Sicherungs- und Installationsphase simuliert |
| Hoch | XML-Schutz war von der Bytecodierung abhängig | Defusedxml-Parser mit DTD-, Entitäten- und externem Referenzverbot | Gültiges UTF-16-CAMT akzeptiert; DTD in UTF-16 abgewiesen |
| Mittel | Multipart-Autosave stieß bei vielen Positionen auf Feldlimit | Feldlimit 2500, bestehendes fachliches Limit von 150 Positionen bleibt | 150 Positionen, 150.00 CHF, exakt 150 gespeicherte Zeilen |
| Mittel | QR-Adressfelder konnten Steuerzeichen enthalten | Steuerzeichen in Adressen abweisen; Betrag mit kaufmännischer Rappenrundung | Mehrzeilige Adressen und Kleinstbeträge; 1.005 wird 1.01 |
| Mittel | Backup-ZIP-Name nur sekundengenau; ZIP direkt geschrieben | Zufallssuffix, gemeinsame CLI-/Web-Implementierung, temporäre Datei und atomarer Austausch, Symlink-Dateien auslassen | Zwei unabhängige, CRC-geprüfte Backups |
| Mittel | Nichtnumerische/überlange IDs konnten HTTP 500 auslösen | Kontrollierte ID-Prüfung in ausgewählten Formularen; SQLite-ID-Bereich beachten | Sechs Endpunkte mit ungültigen, negativen und übergroßen IDs |
| Mittel | Ungültiges CSV konnte Parserfehler auslösen | Kontrollierte CSV-/Zeichencodierungsfehler, striktes Parsing | Drei ungültige Dateien |
| Mittel | Mehrdeutige ZIP-Pfade beim Offline-Restore | Doppelte normalisierte Pfade und verschlüsselte Einträge ablehnen, Dateizahl begrenzen | Doppelte Pfadvarianten abgewiesen |
| Bedienung | Stornierte Zahlungen waren in der Kundenhistorie nicht ersichtlich | Storniert-Kennzeichnung und durchgestrichener Betrag | Historientest |

## Registerbezogener Prüfplan

| Register | Prüfschwerpunkt |
| --- | --- |
| Dashboard | Kennzahlen, Währungstrennung, Lager, offene Rechnungen |
| Globale Suche | Mandantenfilter, Suchtext-Escaping, Trefferlinks |
| Rechnungen | Decimal-Rechnung, Entwürfe, Autosave, Nummern, Freigabe, Zahlung |
| Offerten | Belegtyp, Status, PDF, Übernahme in Rechnung |
| Gutschriften | Vorzeichen, Belegtyp, Dokumenthistorie |
| Wiederkehrend | Intervall, Aktiv/Pause, Fälligkeit, Seitennavigation |
| Kunden | Stammdaten, Saldo, Zahlungs- und Belegverlauf, Kontoauszug |
| Artikel & Dienstleistungen | Stammdaten, Lagergrenzen, Lieferanten, Import/Export |
| Inventur | Snapshot, Auswahl, Revision, Bewertung, Abschluss, Export |
| Offene Posten | Restbetrag, Fälligkeitsgruppen, Währung, Export |
| Bankabgleich | XML-Import, Kontozuordnung, Dubletten, manuelle Zuordnung |
| PDF-Archiv | Mandantenfilter, Dateipfade und Prüfsummen, ZIP-Export |
| Auswertungen | Zeitraum, Beleg- und Zahlungsdatum, Währung, Gutschriften separat |
| Vorlagen | Validierung, Layout-Snapshot, PDF-Vorschau, Designer |
| QR-Testzentrum | IBAN, Referenz, Betrag, strukturierte Adresse |
| Firmendaten | Rollen, Einstellungen, MWST, Nummernkreise |
| Benutzer | Mitgliedschaft, Berechtigung, Session, Passwort |
| Aktivitäten | Rollen, Mandantenfilter und Zeitraum |
| Sicherung | Superadmin-Rechte, SQLite-Snapshot, ZIP, Offline-Wiederherstellung |
| Systemcheck | Datenbankprüfung, Archivhashes, Backup und Speicherplatz |
| Hilfe & Einstieg | Erreichbarkeit, Navigation und Dokumentation |

Die Matrix beschreibt die Prüfschwerpunkte aus Quellcode und vorhandenen Tests, nicht eine unabhängige Vollabnahme sämtlicher möglicher Bedienabläufe.

## Entscheidungen und Grenzen

- Die neue Version ist ein konservatives Fehlerkorrektur-Release. Die Oberfläche 2.14.0, die bisherigen 21 Register und die bestehenden finanziellen Grundregeln bleiben erhalten. Keine neue Datenbanktabellen-Migration. Zusätzliche Laufzeitabhängigkeit: defusedxml (sicherer XML-Parser).
- Die Quellcodeprüfung ist keine lückenlose manuelle Zeile-für-Zeile-Abnahme aller rund 17.000 Zeilen einschließlich Testcode. Die automatisierten Prüfungen und fokussierten manuellen Analysen sind nachvollziehbar, aber nicht gleichbedeutend mit Fehlerfreiheit.
- Ein spezialisierter externer Sicherheits-Scanner konnte in der bereitgestellten lokalen Umgebung nicht ausgeführt werden. Keine Aussage über vollständige Schwachstellenfreiheit oder aktuelle Abhängigkeits-CVEs.
- Die erneute Live-Browserprüfung wurde durch die Browser-Sicherheitsrichtlinie der Umgebung blockiert. Serverseitige Seitentests, Syntaxprüfungen und bestehende Regressionstests wurden davon unabhängig durchgeführt. Keine neue visuelle Abnahme des Patch-Standes im echten Browser.
- Kein realer Home-Assistant-Supervisor, Docker-Build auf amd64/aarch64, produktiver Datenbestand oder Bank-App-Scan. Update zunächst mit Sicherung in einer Testinstallation prüfen. Eine technische QR-Prüfung ist keine Bankzertifizierung.
- Backup/Restore schützen bei getesteten Dateiaustauschfehlern; kein Nachweis gegen alle Stromausfall-, Datenträger- oder Dateisystemfehler. Regelmässige externe Sicherungen bleiben notwendig.
