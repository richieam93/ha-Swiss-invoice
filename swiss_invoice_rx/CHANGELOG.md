# Änderungsprotokoll

## 2.15.0 – Zentrale Geschäfts- und Benutzerverwaltung

- Neues, rechtegeschütztes Register Zentrale Verwaltung mit Geschäftsübersicht, Benutzerrechten und Verwaltungsprotokoll.
- Hauptadministrator kann selbst erstellte Geschäfte anderer Benutzer gezielt freigeben und ohne Inhaberlogin öffnen.
- Feste Geschäftsrollen und optionale übergreifende Rollen für aktuelle und künftige Geschäfte. Rechteentzug berücksichtigt bestehende Zuordnungen.
- Sichere Passwort-Resets mit Bestätigung des Administratorpassworts, Passwort-Hashing, Session-Invalidierung und Aufhebung der Anmeldesperre. Optionale Delegation für geschützte Konten ausgeschlossen.
- Übergreifende Konten sind gegen Änderungen aus der lokalen Benutzerverwaltung geschützt. Neue zentrale Schreibaktionen prüfen Rolle, Sitzung und CSRF.
- Additive SQLite-Migration auf Schema 18, übergreifende Rechte standardmässig deaktiviert.
- Regressionstests für Geschäftswechsel, Passwortwiederherstellung, Rollen und Datenisolation.

## 2.14.1 – Korrekturen nach vertiefter Quellcodeprüfung

- Kundenkonto: offener Saldo über alle Belege, unabhängig von der Seitenansicht; Beleg- und Zahlungshistorie separat blätterbar, Stornos sichtbar.
- Rechnungseditor: Multipart-Formulare unterstützen auch die erlaubten 150 Positionen; fehlerhafte Datensatz-IDs führen zu kontrollierten Eingabefehlern.
- QR-Zahlteil: Schutz vor Zeilenumbrüchen und Steuerzeichen in Adressfeldern; konsistente Rappenrundung.
- Bankimport: XML-Parser verbietet DTD, Entitäten und externe Referenzen auch bei anderen XML-Zeichencodierungen.
- CSV-Import: verständliche Fehlermeldungen für ungültige Zeichencodierungen und CSV-Strukturen.
- Gesamtbackup: gemeinsam genutzte Web-/CLI-Implementierung, eindeutige Dateinamen, atomare Veröffentlichung und keine Sicherung von Symlink-Dateien.
- Offline-Restore: schützt Originaldateien bei unterbrochenem Austausch und weist mehrdeutige ZIP-Einträge ab.
- Neue Regressionstests für die gefundenen Fehler; keine Änderung der Datenbanktabellen erforderlich.

## 2.14.0 – Arbeitsbereiche und Bedienkomfort

- 21 Register: sechs thematische Arbeitsbereiche plus Dashboard, globale Suche und Hilfe; sichtbare aktive Seite, Pfadnavigation und kontextbezogene Registerleiste.
- Suchbare Seitenleiste, Schnellmenü zum Erstellen von Belegen, Kunden und Artikeln, mobile Navigation und Abschnittsübersichten für längere Formulare.
- Einheitliche Listen, Karten, Eingabefelder, Filter, Aktionen, Tastatur-Fokus und responsive Darstellung; zusätzliche Filter bleiben bei aktiver Auswahl geöffnet.
- Erweiterte Kunden- und Artikelsuche mit Kontakt, Ort, Telefon, PLZ, Barcode, Lagerort und Hersteller in der globalen Suche.
- Bankabgleich: 25 Buchungen pro Seite, vorberechnete Zuordnungsvorschläge, gezielte Rechnungssuche und Verknüpfung mit zugeordneten Rechnungen. Keine automatische Buchung.
- Wiederkehrende Rechnungen: 50 Pläne pro Seite, Filter für fällige Pläne und konsistente Intervalle von 1 bis 36 Monaten.
- Artikelliste und CSV: Filter für negative Bestände; Auswertungen mit Zeitraumauswahl und vergleichbaren Monatsbalken für Rechnungen, Zahlungen und Gutschriften.
- Vorlageneditor: Tastaturbedienung der Register und vereinheitlichte Darstellung; Einstellungen mit direkten Abschnittsverweisen.
- Zusätzliche Regressionstests für Register, Rechte, Suchfilter, Listen, Bankabgleich und Berichte. Keine neue Datenbankmigration erforderlich.

## 2.13.0

- Einheitliche, responsive Weboberfläche und Navigation
- Korrekturen für Editor-Skripte, Geschäftswechsel und Fehlermeldungen
- Datenschutzfreundliche Browser-Zwischenspeicherung und kompakte Dokumentation

## 2.12.12 – Mehrzeilige Positionstexte

- Korrekte Absätze und Leerzeilen in PDFs; keine Vierecke durch Windows-Zeilenumbrüche
- Klarere Darstellung von Positionsüberschriften und ergänzenden Leistungstexten in beiden PDF-Layouts
- Bereinigung eingefügter Steuerzeichen und bessere Unterstützung für Sonderzeichen
- Verbesserte Eingabehilfe für Freitext im Rechnungseditor

## 2.11.0 – Rabatte, MWST und Einheitenauswahl

- Positionsrabatte sowie Gesamtrabatt im Editor, in der Detailansicht und in beiden PDF-Layouts sichtbar
- Ein- und Ausschalten der MWST je Geschäft; ausgeblendete MWST-Felder und steuerfreie Entwurfsberechnung bei deaktivierter Registrierung
- Einheitenauswahl im Rechnungseditor als Dropdown mit Unterstützung bestehender benutzerdefinierter Einheiten


## 2.10.0 – Layoutgestaltung und Rechnungseditor

- Firmenlogos im PDF-Designer frei skalieren und über den A4-Rand hinaus platzieren
- Vorlagen-Studio: Breite, Höhe, Position und Bildanpassung für Rechnungslogos
- Artikel direkt im Rechnungseditor anlegen und als Position übernehmen
- Automatisches Speichern bearbeitbarer Rechnungsentwürfe; lokale Zwischenspeicherung unvollständiger Eingaben

## 2.9.2 – Benutzerkonten vollständig löschen

- Letzter Geschäftszugriff entfernt: Benutzerkonto wird gelöscht, E-Mail erneut verwendbar
- Bereits verwaiste Konten können bei der Neuanlage wiederverwendet werden
- Geschäftsübergreifende Mitgliedschaften bleiben erhalten
- Sitzungsbindung verhindert Zugriff mit alten Sitzungen nach Neuanlage
- Bestehende Rechnungen und Aktivitäten bleiben erhalten


## 2.9.1 – Redaktionelle Überarbeitung

- Einheitliche, sachliche Sprache in Dokumentation und Weboberfläche
- Kürzere Projektbeschreibung und strukturierte Installationshinweise
- Keine Änderungen an Datenbank, Rechnungsberechnung oder Zugriffsrechten

## 2.9.0 – Eigene Geschäftseinrichtung

- Fehler beim Speichern von „Eigenes Geschäft erstellen“ behoben
- Geführte Einrichtung und separate Administratorrechte pro Geschäft
- Nachträgliche Umstellung einzelner Benutzer auf eine eigene Geschäftseinrichtung

## 2.8.0 – Lokaler Netzwerkzugriff

- Optionaler Host-Port für direkten LAN-Zugriff
- Home Assistant Ingress bleibt verfügbar; eigene Anmeldung erforderlich

## 2.7.0 – Entwürfe löschen

- Entwürfe in Listen und Details endgültig entfernen
- Serverseitige Rechteprüfung und Protokollierung

## 2.6.0 – Benutzer mit eigenem Geschäft

- Geschäftseinrichtung beim ersten Login
- Separate Geschäftsart und MWST-Registrierung

## 2.5.0 – Logo und Entwurfs-PDF

- Logo im Vorlagen-Studio, Designer und Rechnungs-PDF
- Optionale Entwurfskennzeichnung

## 2.4.0 – Individuelles Branding

- Oberflächenlogo je Geschäft und allgemeines Anmeldelogo

## 2.3.0 – Home-Assistant-Version

- Ingress-Oberfläche, lokale Speicherung, getrennte Geschäftsbereiche
