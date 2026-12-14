# Schulwissen – Neuaufbau als einfaches Schulwiki

Stand: 14.12.2026 · Status: Entwurf zur Freigabe (Builder-Check eingearbeitet)

## 1. Warum

Schulwissen soll das gesamte Wissen der GGS Niederkassel für das Kollegium
greifbar machen: Konzepte, Absprachen, Abläufe, Beschlüsse und bald die
Arbeitspläne. Die bisherige App ist fachlich gründlich, aber so sperrig in der
Einrichtung, dass sie nie produktiv genutzt wurde. Vor dem ersten Eintrag
müssen Rollen, Dokumenttypen, Wissensbereiche, Zugangsregeln (pro Dokument,
Person/Gruppe und Recht), Gremien sowie zwei getrennte Nextcloud-Verbindungen
und ein systemd-Timer eingerichtet werden. Inhalte gelten erst nach einem
Konferenzbeschluss in der App. Gewartet wird die App von Menschen aus der
Grundschule, nicht von IT-Fachleuten.

Der Neuaufbau ersetzt das durch ein freundliches Schulwiki: anmelden mit dem
Nextcloud-Konto, sofort lesen und schreiben, alles finden.

## 2. Ziele

- **Loslegen ohne Vorarbeit.** Eine Lehrkraft meldet sich mit ihrem
  Nextcloud-Konto an und kann ohne Anleitung eine Seite finden, lesen,
  bearbeiten und neu anlegen.
- **Betreuung ohne Terminal.** Nach dem Anlegen des ersten Kontos (einziger
  Terminalschritt, den die Schulplattform per `app-setup` übernimmt) erledigt
  die betreuende Person alles im Browser, geführt durch eine Checkliste.
  Zielgröße: Einrichtung in unter 15 Minuten.
- **Eine Suche für alles.** Seiten, hochgeladene Anhänge und Dateien aus
  freigegebenen Nextcloud-Ordnern.
- **Frischer, freundlicher Look** („Pausenhof“, siehe §6).
- **Beschlüsse sichtbar machen**, ohne dass sie Voraussetzung für Sichtbarkeit
  sind.
- **Zusatzfunktionen per Schalter.** Die erste ist der Arbeitsplan (§8). Die
  Arbeit am Arbeitsplan soll bald beginnen, deshalb folgt er direkt auf das
  Grundgerüst.

## 3. Nicht-Ziele (vorerst)

- Prozessgrafik/Prozesseditor, Schulfunktionen/Zuständigkeiten,
  Schulhandbuch nach Aufgaben, Formularverzeichnis, Wissenspflege
  (Gültigkeit/Wiedervorlage), persönliche Planung, PDF-/JSON-Export,
  Kommentare, Fassungsvergleich. Sie bleiben im Git-Verlauf und kommen nur
  zurück, wenn die Schule sie konkret braucht – dann als Zusatzfunktion.
- Feingranulare Rechte. Kein Rechte-Raster pro Dokument/Gruppe/Recht.
- Mehrschul-/Mandantenfähigkeit.
- Übernahme vorhandener Daten (siehe §10).

## 4. Anti-Ziele – daran wäre der Neuaufbau gescheitert, auch wenn er läuft

- Eine neue Kollegin sieht nach der Anmeldung leere Seiten oder „keine
  Berechtigung“.
- Die Betreuung muss für eine normale Aufgabe ins Terminal, in die
  Django-Verwaltung oder eine Konfigurationsdatei.
- Die Oberfläche spricht Fachjargon der App („Eintrag“, „Fassung“,
  „Zugangsregel“, „Dokumenttyp“, „Status abgestimmt“).
- Eine Zusatzfunktion macht das Grundgerüst komplizierter, wenn sie aus ist.

## 5. Vorgehen

### Betrachtete Wege

| Weg | Kern | Abgewogen |
| --- | --- | --- |
| 1. Bestehende App umbauen | Neuer Look, Einrichtungsassistent, Module verstecken | Nichts geht verloren, aber die Komplexität steckt im Datenmodell (Dokumenttypen, Zugangsregeln, Statusweg). Sie wäre nur versteckt, Betreuung stößt doch darauf, jede Änderung bleibt teuer. |
| **2. Neu aufsetzen, Bewährtes übernehmen** | Schlanke App mit „Seiten“ als Kern, gleiche Technik, gute Teile übernommen | Wirklich einfach; bisherige Arbeit fließt ein. Arbeitsplan erst im zweiten Schritt. |
| 3. Fertiges Wiki (Nextcloud Collectives) + kleine Arbeitsplan-App | Wiki aus der Nextcloud | Wenig Wartung, aber kein eigener Look, kein Beschluss-Siegel, keine gemeinsame Suche, zwei Orte. |

**Gewählt: Weg 2** (Entscheidung der Schule am 14.12.2026). Es gibt
keine echten Daten zu verlieren, und nur so verschwindet die Komplexität.

### Technik und Betrieb (unverändert, damit die Schulplattform weiter passt)

- Django 5.2, PostgreSQL 16, HTMX + Alpine.js, Tiptap-Editor (Quelle in
  `frontend/`), WhiteNoise, gleiche Dockerfile-/Compose-Struktur, Release-Image
  auf GHCR über Versions-Tags.
- **Plattformvertrag bleibt erhalten:** Dienste `app` und `db` in
  `docker-compose.yml`, Port 8000 im Container, `/health/live` und
  `/health/ready`, `manage.py platform_migrate` (Advisory-Lock) und
  `manage.py admin_anlegen <email>` mit gleicher Aufrufform und Ausgabe des
  Startpassworts, Medien unter `/medien`, `SW_*`-Variablen mit `SW_*_FILE`-
  Variante. Die Plattform liefert die Secrets `wissen-oidc` und
  `wissen-nextcloud` als Dateien; sie dürfen leer sein.
- Es gibt **keinen zusätzlichen Dienst und keinen Host-Timer.** Hintergrundarbeit
  (Nextcloud-Indexierung) läuft im App-Container (§7.6).
- Gleiches Repository. Vor dem Umbau wird der alte Stand mit dem Git-Tag
  `vor-neuaufbau` markiert. Der alte Code wird aus `main` entfernt, nicht
  parallel weitergepflegt. Die zahlreichen alten Planungsdokumente (SPEC.md,
  ROADMAP.md, PHASE4.md, `docs/AP*` …) werden entfernt; README und eine kurze
  Betreuungsanleitung ersetzen sie.

### Was übernommen wird (angepasst, nicht 1:1)

- Nextcloud-WebDAV-Zugriff, Ordnerinventur und Indexierung mit ETag
  (`kern/nextcloud.py`, `kern/nextcloud_ordner.py`, `kern/nextcloud_index.py`)
- OIDC-Anmeldung über Nextcloud (`kern/oidc.py`)
- Textextraktion aus PDF/DOCX/ODT (`kern/extraktion.py`)
- PostgreSQL-Volltextsuche mit deutscher Konfiguration und Autovervollständigung
  (`suche/`)
- Tiptap-Editor-Bündel (`frontend/`, `dateien/vendor/editor.js`)
- Die 927 Kompetenzerwartungen aller Fächer (`lehrplan/*.json`) und ihr Import
  (`fachdaten/`) – erst für §8 nötig
- Gesundheitsendpunkte, Proxy-Härtung, `platform_migrate`, Einstellungen mit
  `_FILE`-Unterstützung

## 6. Gestaltung – „Pausenhof“

Ausgewählt anhand von Entwürfen (`.superpowers/brainstorm/…/stil-startseite.html`,
Variante A, und `seite-und-verwaltung.html`).

- Warmer Cremegrund (`#fff8ef`), dunkles Warmbraun für Text (`#3b2f2a`),
  Akzent Koralle (`#ff8a5b`) für Hauptaktionen, Pastellflächen für Kacheln
  (Pfirsich `#ffe1d3`, Mint `#d9f2e4`, Himmel `#dfe9ff`, Vanille `#fff0b8`).
- Große Rundungen (Karten ~14 px, Knöpfe und Suchfeld pillenförmig), leichte
  „Kanten“-Schatten (z. B. `0 4px 0` in Pfirsichbeige) statt weicher Schlagschatten.
- Persönliche Ansprache („Hallo Anna!“), Duzen wie bisher in der App.
- Systemschrift, fett für Überschriften. Symbole: Builder wählt eine einheitliche
  Symbolquelle (Emoji in den Entwürfen waren nur Platzhalter).
- Mobil zuerst gut bedienbar (Lehrkräfte schauen am Handy nach).
- Kontraste nach WCAG AA; Koralle nur mit ausreichend dunklem Text oder als
  Fläche mit weißem fettem Text in ausreichender Größe prüfen.
- Ein dunkler Modus ist kein Ziel.

## 7. Grundgerüst

### 7.1 Personen und Rechte

- Genau zwei Rollen: **Kollegium** und **Betreuung**.
- **Kollegium** darf alle Seiten lesen, bearbeiten, anlegen, Dateien anhängen
  und Beschlüsse eintragen. Löschen ist ein Verschieben in einen Papierkorb,
  den die Betreuung leeren oder aus dem sie wiederherstellen kann.
- **Betreuung** darf zusätzlich alles in der Verwaltung.
- Anmeldung vorrangig über Nextcloud (OIDC). Wer sich zum ersten Mal über
  Nextcloud anmeldet, wird automatisch als Kollegium angelegt. Optional kann die
  Betreuung eine Nextcloud-Gruppe festlegen (z. B. „Lehrkräfte“); dann werden
  nur deren Mitglieder zugelassen (Gruppen-Claim des OIDC-Tokens). Ohne
  Festlegung sind alle Nextcloud-Konten zugelassen. In der Nextcloud der
  GGS Niederkassel gibt es nur Lehrkräfte (Auskunft der Schule, 14.12.2026),
  die Beschränkung ist daher optional und standardmäßig aus.
- **Keine Zusammenführung allein über die E-Mail-Adresse** (Übernahmegefahr,
  wie bisher in `kern/oidc.py`). Stattdessen verbindet man ein lokales Konto
  ausdrücklich mit Nextcloud: angemeldet unter „Mein Konto → Mit Nextcloud
  verbinden“. Der Checklistenschritt „Anmeldung mit Nextcloud einrichten“ endet
  mit genau diesem Knopf für die Betreuungsperson selbst, damit sie danach
  nicht versehentlich ein zweites, einfaches Konto bekommt. *(Builder-Check,
  eigene Entscheidung.)*
- Lokale Konten mit Passwort bleiben möglich (erstes Betreuungskonto; Notzugang,
  falls Nextcloud nicht erreichbar; Kolleginnen ohne Nextcloud). Die Betreuung
  legt sie in der Verwaltung an; „Passwort vergessen“ per Mail wie bisher.
- Die Betreuung kann Personen deaktivieren und zur Betreuung machen.

### 7.2 Seiten

Eine Seite hat:

- Titel, Inhalt (Rich Text aus Tiptap: Überschriften, Listen, Tabellen, Links)
- **Bereich** (für die Brotkrumen „Konzepte › Unterricht“): Bereiche sind eine
  einfache Liste mit höchstens einer Unterebene, von der Betreuung gepflegt.
  Voreingestellt: Konzepte, Abläufe, Beschlüsse & Protokolle, Organisation,
  Unterricht. Eine Seite ohne Bereich ist erlaubt.
- Schlagworte (frei, mit Vorschlägen aus vorhandenen)
- Anhänge: hochgeladene Dateien oder Verweise auf Nextcloud-Dateien. Der
  Nextcloud-Dateidialog zeigt **nur die von der Betreuung freigegebenen
  Ordner** (dieselbe Liste wie für die Suche, §7.5), nie den ganzen Baum des
  technischen Kontos. Verlinkte Dateien liegen damit ohnehin in der Suche.
  *(Builder-Check, eigene Entscheidung.)*
- Verwandte Seiten: automatisch aus Links im Text plus von Hand ergänzbar;
  angezeigt in beide Richtungen
- Optional einen **Beschluss** (§7.3)
- Sichtbarkeit: Standard „Kollegium“. Einzige Ausnahme: „Nur Betreuung“ für
  Entwürfe heikler Themen. *(Builder-Entscheidung möglich, das ganz
  wegzulassen, falls es das Datenmodell verkompliziert – dann Notiz in der
  Übergabe.)*

**Verlauf:** Jede Speicherung legt eine Fassung an (wer, wann, Inhalt). Über
„Verlauf“ sieht man frühere Fassungen und kann eine wiederherstellen (erzeugt
eine neue Fassung). Kein Diff-Vergleich nötig.

**Gleichzeitiges Bearbeiten:** Speichert jemand auf einer veralteten Grundlage,
wird nicht still überschrieben, sondern ein Hinweis mit beiden Ständen gezeigt.

**Vorlagen:** Beim Anlegen kann man eine Vorlage wählen (leer, Konzept, Ablauf,
Protokoll, Elterninfo). Eine Vorlage ist nur vorbefüllter Inhalt mit
Zwischenüberschriften, keine Pflichtfelder. Die Betreuung kann Vorlagen in der
Verwaltung bearbeiten und ergänzen.

### 7.3 Beschlüsse

- Eine Seite kann als beschlossen markiert werden: **Gremium** (Auswahl aus
  einer von der Betreuung pflegbaren Liste, voreingestellt Lehrerkonferenz,
  Schulkonferenz, Fachkonferenz Deutsch/Mathematik/…), **Datum**, optional
  Verweis auf eine Protokollseite oder -datei.
- Anzeige: grünes Siegel „✓ Beschlossen · Lehrerkonferenz 2.11.2026“ direkt
  unter dem Titel.
- Der Beschluss bezieht sich auf die Fassung, die beim Markieren aktuell war.
  Wird die Seite danach geändert, zeigt das Siegel „seit dem Beschluss
  geändert“ mit Link zur beschlossenen Fassung. Ein erneuter Beschluss setzt
  das zurück.
- Eine Übersicht „Beschlüsse“ listet alle beschlossenen Seiten nach Datum,
  filterbar nach Gremium.
- Beschlüsse sind kein Tor: Nicht beschlossene Seiten sind voll sichtbar und
  nutzbar.

### 7.4 Startseite (Kollegium)

Entspricht Entwurf A: Begrüßung mit Vornamen, großes Suchfeld mit Fokus, vier
Kacheln (Neue Seite, Beschlüsse, Bereiche/Abläufe, Dateien), darunter
„Zuletzt geändert“ mit Siegel und relativer Zeitangabe. Ist eine
Zusatzfunktion an, darf sie eine Kachel ergänzen (z. B. Arbeitspläne).

Ist die App noch ganz leer, zeigt die Startseite statt der leeren Liste eine
freundliche Einladung, die erste Seite anzulegen.

### 7.5 Suche

- Ein Suchfeld oben auf jeder Seite plus großes Feld auf der Startseite,
  Vorschläge beim Tippen.
- Durchsucht Seiten (Titel, Inhalt, Schlagworte), Text aus Anhängen und Dateien
  aus den freigegebenen Nextcloud-Ordnern. PostgreSQL-Volltext, deutsch.
- Ergebnisse gruppiert: Seiten zuerst, dann Dateien. Nextcloud-Dateien öffnen
  in der Nextcloud (Weblink).
- Dateien aus freigegebenen Ordnern sieht das ganze Kollegium. Darauf weist die
  Ordnerauswahl in der Verwaltung hin.

### 7.6 Nextcloud im Hintergrund

- Die Betreuung trägt in der Verwaltung ein: Nextcloud-Adresse, technisches
  Konto + App-Passwort (Knopf „Verbindung testen“), OIDC-Client-ID und -Secret
  (mit kopierbarer Redirect-URI und Schritt-für-Schritt-Hilfe für die
  Nextcloud-Seite, „Anmeldung testen“). Intern bleiben Datei-Adresse und
  OIDC-Issuer/Discovery getrennte Werte wie in der Plattform
  (`nextcloud_files_url`, `nextcloud_issuer`, `nextcloud_discovery_url`); die
  Oberfläche fragt eine Adresse ab und leitet die anderen ab, mit
  „Erweitert“ zum Abweichen.
- Gruppenbeschränkung (§7.1) nutzt den `groups`-Claim, sofern der
  OIDC-Provider ihn liefert. „Anmeldung testen“ zeigt, ob Gruppen ankommen;
  wenn nicht, ist die Option mit einem Hinweis zur Provider-Einstellung
  deaktiviert. *(Builder-Check, eigene Entscheidung.)*
- Gespeichert in der Datenbank, Secrets verschlüsselt (Schlüssel aus
  `SW_SECRET_KEY` abgeleitet). Sind entsprechende `SW_*`-Variablen oder
  Plattform-Secrets gesetzt, haben sie Vorrang und das Feld wird in der
  Verwaltung als „von der Schulplattform gesetzt“ gesperrt angezeigt.
- Die Indexierung der Ordner läuft regelmäßig (etwa alle 15 Minuten, mit
  Budget pro Lauf wie bisher) **innerhalb des App-Containers**. Mechanismus ist
  Builder-Entscheidung; Bedingungen: funktioniert mit der unveränderten
  Plattform-Compose-Datei (nur `app` und `db`), läuft bei zwei Gunicorn-Workern
  nur einmal gleichzeitig (z. B. PostgreSQL-Advisory-Lock), bremst Webanfragen
  nicht spürbar.
- In der Verwaltung: Status je Ordner (Dateizahl, letzte Prüfung, Fehler in
  verständlichen Worten) und „Jetzt aktualisieren“.

### 7.7 Verwaltung (Betreuung)

Eigene, im Pausenhof-Look gestaltete Oberfläche – nicht die Django-Verwaltung
(die darf für Notfälle unter einer unauffälligen Adresse bestehen bleiben).

- **Checkliste „Einrichtung“** oben, bis alles erledigt ist:
  1. Schulname & Logo
  2. Mit der Nextcloud verbinden (technisches Konto)
  3. Anmeldung mit Nextcloud einrichten (OIDC, optional Gruppe)
  4. Ordner für die Suche auswählen (Ordnerbaum aus der Nextcloud, je Ordner
     „Unterordner einbeziehen“)
  Jeder Schritt ist einzeln überspringbar; die App funktioniert ohne Nextcloud
  mit lokalen Konten.
- **Personen:** Liste, Rolle umschalten, deaktivieren, lokales Konto anlegen.
- **Bereiche, Gremien, Vorlagen** pflegen.
- **Zusatzfunktionen:** Liste mit Schalter und einem Satz Erklärung je Funktion.
- **Papierkorb.**
- Sprache durchgehend alltagsnah; Fehlermeldungen sagen, was zu tun ist.

## 8. Erste Zusatzfunktion: Arbeitspläne (zweiter Schritt)

Folgt direkt auf das Grundgerüst. Vor dem Bau gibt es dazu eine eigene kurze
Abstimmung mit der Schule, weil die Fachkonferenzen die Form mitbestimmen.
Rahmen schon jetzt:

- Für **jedes Fach** (nicht nur Deutsch) ein Arbeitsplan mit der
  QUA-LiS-Gliederung; Unterrichtsvorhaben als strukturierte Einträge mit den
  bisherigen Feldern (`deutsch/eintragstypen.py` als fachliche Vorlage) und
  Kompetenzauswahl aus `lehrplan/*.json`.
- Der Arbeitsplan nutzt Verlauf, Beschluss-Siegel, Suche und Anhänge des
  Grundgerüsts.
- Ausgeschaltet verschwindet er vollständig aus Navigation, Suche und
  Startseite.

Das Grundgerüst muss dafür nur einen einfachen Mechanismus für Zusatzfunktionen
bereitstellen: an/aus speichern, Kachel/Navigation/Suchquelle anmelden. Kein
Plugin-System darüber hinaus.

## 9. Erfolg

- Eine Betreuungsperson ohne IT-Hintergrund richtet eine frische Installation
  im Browser in unter 15 Minuten ein (Probe mit einer echten Person).
- Eine Lehrkraft meldet sich an und legt ohne Erklärung eine Seite an, findet
  sie über die Suche wieder und trägt einen Beschluss ein.
- Keine Ansicht zeigt nach der Anmeldung „keine Berechtigung“ oder eine leere
  Seite ohne Hinweis, was zu tun ist.

## 10. Daten und Umstieg

- **Schulplattform:** Deren Prüfskripte (`scripts/schulwissen_fixture.py`,
  `verify_schulwissen_restore_http.py`, `check_schulwissen_runtime.py`,
  `verify_schulwissen_standalone.py`, ggf. `appsetup.py`) greifen auf alte
  Modelle und Rollen zu. Sie werden im Plattform-Repository (gleiche
  Betreuung) an das neue Modell angepasst. Das ist Teil dieses Projekts, als
  eigener Schritt vor dem ersten Plattform-Release mit dem neuen Image. Keine
  Kompatibilitätsschicht mit alten Namen. *(Builder-Check, eigene Entscheidung.)*

- Es werden keine Inhalte aus der alten App übernommen (bisher nur Testdaten).
- Migrationen beginnen neu. Bestehende Installationen (Testserver, Plattform)
  bekommen eine leere Datenbank: Der Umstieg ist im Betreuungs-/Release-Hinweis
  beschrieben (Datenbank-Volume leeren bzw. Datenbank neu anlegen). Ein
  automatischer Umstieg aus dem alten Schema ist nicht nötig, aber
  `platform_migrate` muss bei einem erkennbar alten Schema mit einer klaren
  Meldung abbrechen statt halb zu migrieren.

## 11. Dem Builder überlassen

- Datenmodell im Detail, App-/Modulaufteilung, URL-Schema.
- Mechanismus der Hintergrund-Indexierung (innerhalb der Bedingungen in §7.6).
- Symbolquelle, genaue Abstände und Typografie innerhalb von §6.
- Speicherformat des Inhalts (HTML aus Tiptap vs. Tiptap-JSON), solange Suche
  und Verlauf funktionieren.
- Testumfang; Erwartung: Tests für Rechte, Verlauf/Konflikt, Beschluss-Siegel,
  Suche, Einrichtungscheckliste und Plattformvertrag (Health, Migration,
  `admin_anlegen`).
