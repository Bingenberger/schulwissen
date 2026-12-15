# Neugestaltung der Oberfläche – Entwurf A mit Nunito

Stand: 15.12.2026 · freigegeben in den Grundzügen (Entwurf, Schrift, Übersicht, Weg 1)

## Anlass und Ziel

Die GGS Niederkassel findet die neue Fassung schon übersichtlicher als die alte. Sie nennt aber drei Probleme:

1. Der Inhalt nutzt nur etwa die Hälfte des Bildschirms. Er ist auf 62rem begrenzt, Seiten und Verwaltung sogar auf 46rem, also etwa 960 bzw. 740 px auf einem 1920er-Bildschirm.
2. Knöpfe kleben aneinander und wirken wie überschnitten, zum Beispiel „Hochladen“ über „Datei aus der Nextcloud wählen“, ohne Abstand und mit dicken Unterkanten.
3. Die Schrift ist zu schwer. Es gibt 49 Stellen mit `font-weight` 700/800, dazu die wechselnde Systemschrift.

Ziel: Das Kollegium soll im Alltag schnell finden, was es sucht, ohne dass die Seite „schreit“. Ruhiger, aufgeräumter und breiter, mit leichterer Schrift.

## Entscheidungen der Schule

Die Entwürfe stehen in `.superpowers/brainstorm/…/content/`: `layout.html`, `schrift.html`, `a-uebersicht.html`.

- **Entwurf A, Lesespalte mit Randspalte:**
  - Der Inhalt steht links in angenehmer Lesebreite (Text höchstens ca. 760 px).
  - Rechts steht eine Randspalte (ca. 300 px) mit allem Bedienbaren und Zusätzlichen: Knöpfe, Dateien, Schlagworte, verwandte Seiten, Bereiche.
  - Die Gesamtbreite beträgt bis ca. 1240 px.
- **Schrift Nunito:**
  - Fließtext 400, Überschriften, Knöpfe und Marke etwa 650. Kein 800 mehr.
  - Die Schrift wird selbst ausgeliefert (woff2, variabel, SIL OFL), ohne Abruf bei Google o. Ä.
- **Kopfleiste auf jeder Seite:**
  - Inhalt: Logo, Hauptbereiche (Start, Bereiche, Beschlüsse, Dateien, Arbeitspläne; letztere nur, wenn die Erweiterung aktiv ist), Suche, Profil.
  - Am Handy wandern die Hauptbereiche hinter ein Menü (☰). Die Suche wird dort ein Lupen-Knopf.
- **Startseite:**
  - Links: Begrüßung, große Suche, Einrichtungshinweis, „Zuletzt geändert“ als ruhige Liste mit Bereich und Zeit.
  - Rechts: „Neue Seite“, Bereiche mit Farbpunkt und Seitenzahl, neueste Beschlüsse.
  - Die großen Farbkacheln entfallen.
- **Bereich:**
  - Links: Seitenliste, Seiten mit Datum zuerst und mit Datum vorn.
  - Rechts: „Neue Seite hier“ und andere Bereiche.
- **Seite:**
  - Links: Text.
  - Rechts: Bearbeiten, Beschluss eintragen, Dateien mit Hochladen und Nextcloud, Schlagworte, verwandte Seiten.
- **Handy (390 px):** Die Randspalte rutscht unter den Inhalt. Es gibt kein waagerechtes Scrollen.
- **Bleibt:** Pausenhof-Farben (Koralle, Pfirsich, Mint, Himmel, Vanille), Du-Form, Bereichsfarben (jetzt als kleine Punkte).
- **Fällt weg:**
  - dicke Schattenkanten unter Karten und Knöpfen; stattdessen dünne Linien (1px) und flache Flächen
  - fast alles Fett
- **Weg 1:** alles in einem Zug auf einem eigenen Zweig. Vor dem Übernehmen gibt es Bildschirmfotos aller Seiten (1920/1280/390 px) zur Abnahme durch die Schule.

## Ansätze

1. **In einem Zug umstellen** (gewählt):
   - Alle Vorlagen und `pausenhof.css` werden auf einem Zweig umgebaut und zusammen übernommen.
   - Es gibt keinen Mischzustand.
   - Rückmeldung kommt erst am Ende, über Bildschirmfotos.
2. **Stückweise:**
   - Zuerst Grundlagen (Kopfleiste, Schrift, Breite, Abstände), dann Seite für Seite.
   - Rückmeldung kommt früher, aber eine Weile gibt es einen sichtbaren Mischzustand.
   - Von der Schule verworfen.
3. (Verworfen, ohne vorgelegt zu werden) Ein CSS-Framework einführen. Es würde den eigenen Pausenhof-Stil verdrängen und eine neue Abhängigkeit bringen.

## Ziele, Nicht-Ziele, Anti-Ziele

**Ziele**
- Die Breite wird genutzt: zweispaltiges Raster ab ca. 64rem Fensterbreite, darunter einspaltig.
- Knöpfe haben immer einen Abstand. Gruppen von Knöpfen stehen in einem Flex-Container mit `gap`, nie direkt übereinander ohne Lücke. Eine automatische Prüfung findet keine überlappenden Bedienelemente.
- Leichtere Schrift (Nunito 400/650) mit einer klaren, flachen Optik.
- Gleiche Seitenstruktur überall: Inhalt links, Bedienbares rechts. Das gilt auch für Bearbeiten, Neue Seite, Suche, Dateien, Verlauf, Beschlüsse, Arbeitspläne, Verwaltung und Anmeldung, sinngemäß.

**Nicht-Ziele**
- keine neuen Funktionen und keine geänderten Abläufe oder Texte (außer kurzen Beschriftungen, die die neue Anordnung braucht)
- kein Dunkelmodus
- keine neue Farbpalette

**Anti-Ziele** (wäre ein Fehlschlag, auch wenn es „funktioniert“)
- Ein Ablauf geht ohne JavaScript nicht mehr. Die Seiten funktionieren heute ohne JS weitgehend; das muss bleiben.
- Die Lesbarkeit verschlechtert sich: Kontrast unter WCAG AA, Fließtext kleiner als heute, Zeilen über ca. 80 Zeichen.
- Druckansichten brechen. Das gilt besonders für den Arbeitsplan-Druck (`arbeitsplan/drucken.html`) und `@media print`.
- Schriften oder andere Inhalte werden von fremden Servern geladen.

## Rahmenbedingungen

- Django-Vorlagen in `vorlagen/`, eine CSS-Datei `dateien/pausenhof.css` (ca. 1140 Zeilen), HTMX und Alpine.js.
- Es gibt keine Build-Kette, die CSS bleibt handgeschrieben.
- Keine Inline-Styles und keine Inline-Skripte außerhalb des Bestehenden (CSP).
- Bestehende Tests prüfen Markup an vielen Stellen. Sie werden angepasst, wo sich nur die Anordnung ändert, nie so, dass Verhalten ungeprüft bleibt.
- Die Schriftdatei stammt aus `@fontsource-variable/nunito` (latin, und latin-ext für Namen mit Sonderzeichen), liegt unter `dateien/schrift/` und wird mit `font-display: swap` eingebunden. Die OFL-Lizenzdatei liegt daneben.
- Die Vorschau-Funktion (Zweig `vorschau-suchgruppen`) wird vorher übernommen. Die Neugestaltung baut darauf auf, einschließlich des Vorschaufensters und der Suchgruppen.

## Festlegungen nach der Bauprüfung (eigene Entscheidungen, zur Kontrolle)

1. **Breite Inhalte ohne Randspalte:**
   - Diese Seiten nutzen die volle Breite (1240px) und haben keine Randspalte:
     - Arbeitsplan-Übersichten und -Tabellen, Kompetenzauswahl und Vergleiche
     - Verlauf und Konflikt (Gegenüberstellungen)
     - Dateiübersicht und Suchergebnisse
   - Ihre Knöpfe stehen in einer Zeile über dem Inhalt.
   - Es gibt also zwei Grundformen: „mit Randspalte“ und „volle Breite“, wählbar je Vorlage über einen Block in `basis.html`.
2. **Druck:**
   - `arbeitsplan/drucken.html` und `@media print` behalten ihr Aussehen.
   - Kopfleiste und Randspalte werden im Druck ausgeblendet. Nunito darf im Druck verwendet werden.
3. **Kopfleiste:**
   - Die Ziele gibt es schon:
     - Start (`start`)
     - Bereiche (`seiten:bereiche`)
     - Beschlüsse (`seiten:beschluesse`, schulweite Liste)
     - Dateien (`nextcloud:uebersicht`; nur zeigen, wenn die Nextcloud eingerichtet ist, wie heute die Kachel)
     - Arbeitspläne (bisherige `zusatz_navigation`)
   - Anmelde- und Passwortseiten bekommen nur das Logo.
   - Bestehende Blöcke (`kopf`, `kopf_suche`, `hauptklasse`) bleiben nutzbar. Alle Seiten laufen über dieselbe Grundvorlage.
4. **Ausgangspunkt:** Zweig von `main`, nachdem `vorschau-suchgruppen` übernommen ist.
5. **Überlappungsprüfung:**
   - Neu im Repo als Playwright-Skript unter `werkzeuge/abnahme/`.
   - Es legt Testdaten an und meldet sich mit einem Testkonto an.
   - Es läuft von Hand vor dem Übernehmen und gehört nicht zur pytest-Suite.
6. **Bildschirmfotos:**
   - Die acht genannten Seiten sind das Minimum für die Schule.
   - Anmeldung, Verlauf, Beschlüsse und Neue Seite prüft nur das Skript.
7. **Bereichsfarben:**
   - Sie sind heute nicht gespeichert, sondern reihum vergeben (`{% cycle %}`).
   - Die Farbpunkte nutzen dieselbe Reihenfolge. Es gibt keine Modelländerung.
8. **Handy:**
   - ☰ öffnet die Hauptbereiche über `<details>` (ohne JS).
   - Die Lupe ist ein Link zur Suchseite.
   - Die Hauptaktion (Bearbeiten bzw. Neue Seite) steht am Handy als kleine Knopfzeile direkt unter dem Titel. Dateien, Schlagworte und Ähnliches rutschen unter den Text.

## Was dem Bauenden überlassen bleibt

- genaue Abstände, Größen und Brüche, im Rahmen der obigen Werte
- wie die Randspalte in Formularen (Bearbeiten, Neue Seite, Verwaltung) gefüllt wird, z. B. Speichern/Abbrechen und Hinweise rechts, Felder links
- wie die Hauptnavigation am Handy umgesetzt wird (`<details>` oder Alpine, aber ohne JS mindestens erreichbar)
- die Reihenfolge der Umsetzung innerhalb des Zweigs

## Abnahme

- Die Test-Suite ist grün.
- Playwright läuft über alle Hauptseiten bei 1920, 1280 und 390 px:
  - keine überlappenden Bedienelemente
  - kein waagerechtes Scrollen bei 390 px
  - keine Konsolenfehler
- Die Schule bekommt Bildschirmfotos von Startseite, Bereich, Seite, Bearbeiten, Suche, Dateien, Arbeitsplan und Verwaltung und gibt frei, bevor übernommen wird.
