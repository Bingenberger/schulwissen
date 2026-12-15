# Vorschaufenster für Anhänge und gruppierte Suche – Entwurf

Stand: 15.12.2026, vom Nutzer freigegeben („Ja, das passt.“)

## Worum es geht und warum

Das Kollegium öffnet Anhänge heute in neuen Tabs (PDF, Bilder), als Download
(Word, Excel …) oder in der Nextcloud-Oberfläche (Nextcloud-Anhänge). Das reißt
aus der Seite heraus. Wunsch: Anhänge – hochgeladene und aus der Nextcloud –
öffnen sich **in einem Fenster über der Seite**.

Die Suche liefert heute eine flache Liste (Seiten, dann Nextcloud-Dateien), in
den Vorschlägen unter dem Suchfeld ebenso ohne Überschriften. Wunsch: Treffer
**gruppiert**, in den Vorschlägen und auf der Ergebnisseite.

## Ziele

1. **Vorschaufenster** (Klick, nicht Maus-Hover – auf Tablet/Handy gibt es kein Hover):
   - Öffnet über der Seite; schließen mit ✕, Esc oder Klick daneben; auf dem
     Handy bildschirmfüllend. Fokus bleibt im Fenster und kehrt danach zum Link zurück.
   - **PDF und Bilder** werden direkt angezeigt – auch Nextcloud-Dateien.
   - **Andere Dateien** (Word, Excel, PowerPoint, Text …): der ausgelesene Text
     (den Schulwissen für die Suche schon hat), dazu „Herunterladen“ bzw.
     „In der Nextcloud öffnen“. Ohne ausgelesenen Text ein kurzer Hinweis.
   - Immer im Fenster: Dateiname, „Herunterladen“ (hochgeladen) bzw.
     „In der Nextcloud öffnen“ (Nextcloud), „In neuem Tab öffnen“ für PDF/Bilder.
   - Gilt für die Anhänge auf Seiten (auch Arbeitsplan-Seiten) und für
     Nextcloud-Dateien in den Suchergebnissen und Vorschlägen.
   - Ohne JavaScript bleiben die bisherigen Links (Tab/Download/Nextcloud) – die
     Vorschau ist eine Verbesserung obendrauf.
2. **Gruppierte Suche nach Art**:
   - Gruppen in dieser Reihenfolge, leere Gruppen entfallen:
     „Seiten“, „Arbeitspläne“ (Seiten in Bereichen einer Seitenerweiterung, nur
     wenn eingeschaltet), „In angehängten Dateien“ (Seiten, die nur über den
     Text eines Anhangs gefunden wurden), „Nextcloud“.
   - Ergebnisseite: Überschrift je Gruppe mit Anzahl, z. B. „Seiten (5)“; je
     Gruppe zunächst bis zu 10 Treffer, darunter „weitere anzeigen“ (zeigt die
     ganze Gruppe; ohne JS ein Link, der nur diese Gruppe sucht).
   - Vorschläge unter dem Suchfeld: dieselben Gruppen mit kleinen Überschriften,
     höchstens 4 je Gruppe, darunter wie bisher „Alle Treffer zeigen“.
   - Tastaturbedienung der Vorschläge bleibt; Gruppenüberschriften sind nicht
     anwählbar.
3. **Suche und Vorschläge finden dasselbe**: Was die Vorschläge per Wortanfang
   finden („Kamishibai“ → „Kamishibais“), findet auch die volle Suche.

## Nicht-Ziele

- Keine Bearbeitung von Dateien im Fenster, keine Umwandlung von Office-Dateien
  in PDF (bräuchte LibreOffice im Container – zu schwer).
- Keine Einbettung der Nextcloud-Oberfläche (die Nextcloud verbietet das
  Einbetten, und man müsste dort eigens angemeldet sein).
- Keine Gruppierung nach Bereich.

## Was es auf keinen Fall werden darf

- Kein Weg, über die Vorschau Nextcloud-Dateien außerhalb der freigegebenen
  Ordner oder Anhänge unsichtbarer Seiten zu sehen.
- Keine Ausführung von Inhalten aus Dateien in unserer Seite (Skripte in PDFs/SVG,
  HTML-Dateien).
- Nicht spürbar langsamere Suche.

## Rahmen

- Django 5.2, HTMX, Alpine, Pausenhof-Gestaltung, Du-Form, keine Inline-Styles,
  WCAG AA, mobil zuerst.
- Hochgeladene Dateien liefert `seiten:anhang_laden` heute schon mit
  `Content-Security-Policy: sandbox` und `nosniff` aus; PDF/Bilder inline.
- Nextcloud-Dateien holt Schulwissen über sein technisches WebDAV-Konto
  (`nextcloud.client.herunterladen`, begrenzt durch `NEXTCLOUD_MAX_BYTES`).
- Ausgelesene Texte: `Anhang.suchtext` (hochgeladen), `NextcloudDatei.suchtext`
  (Nextcloud, je Pfad).

## Wege

| Weg | Vorschau Nextcloud | Bewertung |
|---|---|---|
| **A: Schulwissen holt die Datei und zeigt sie selbst** (gewählt) | eigener Abruf über WebDAV, nur innerhalb freigegebener Ordner, gestreamt mit Größengrenze | funktioniert ohne Nextcloud-Anmeldung im Browser; Rechte bleiben bei Schulwissen |
| B: Nextcloud-Oberfläche einbetten | iframe auf die Nextcloud | scheitert an Einbett-Verbot und Anmeldung |
| C: Nextcloud-Vorschaubilder (Preview-API) | nur PNG der ersten Seite, nicht für alle Typen | zu wenig für „öffnen“ |

Gruppierung: nach Art (gewählt) statt nach Bereich – man sieht sofort, ob man
eine Seite oder eine Datei vor sich hat.

## Entscheidungen des Builders (vom Entwurf vorgegeben)

- Vorschau als ein gemeinsames Fenster (`<dialog>`), Inhalt per HTMX/fetch aus
  einer Vorschau-Ansicht je Anhang bzw. je Nextcloud-Datei.
- Nextcloud-Inhalte nur für Pfade, die in einem Suchordner liegen
  (`pfad_im_ordner`) und – bei Anhängen – an einer sichtbaren Seite hängen;
  Nextcloud-Treffer der Suche nur für indexierte `NextcloudDatei`-Pfade.
- Auslieferung wie bei `anhang_laden`: inline nur PDF/Bilder (feste Liste),
  `sandbox`-CSP, `nosniff`; alles andere nur als Text-Vorschau oder Download.
- Suche: die volle Suche nimmt zusätzlich die Wortanfänge (wie die Vorschläge)
  hinzu, gewichtet niedriger als exakte Treffer.

## Dem Builder überlassen

Genaue Fenstergröße, Text-Kürzung der Vorschau, ob Nextcloud-Inhalte kurz
zwischengespeichert werden, Gestaltung der Gruppenüberschriften im Pausenhof-Stil.
