# Abnahme im Browser

Zwei Werkzeuge für die Abnahme der Oberfläche auf dem Entwicklungsrechner. Sie
laufen **nie** gegen den Echtbetrieb, sondern gegen eine eigene, leere Datenbank.

`daten.py` überschreibt Schulname und Nextcloud-Zugang, schaltet die Arbeitspläne
ein und legt ein Betreuungskonto mit bekanntem Passwort an. Darum bricht es
(über `schutz.py`) vor jedem Schreiben ab,

- wenn `SW_DEBUG` nicht `true` ist, und
- wenn der Name der Datenbank nicht „abnahme“ enthält (etwa `sw_neu_abnahme`).

- `daten.py` legt Beispieldaten an: das Testkonto `abnahme@example.org`
  (Betreuung), je Bereich zwei Seiten, Unterbereiche, eine Seite mit langem
  Kompositum-Titel, drei Schlagworten, zwei Anhängen und einer Nextcloud-Datei,
  zwei Protokolle mit Datum, einen Beschluss, das „Förderkonzept“ mit Kapiteln
  und Unterkapiteln und einem Beschluss für das ganze Konzept, einen freigegebenen
  Nextcloud-Ordner mit Dateien und den Arbeitsplan Mathematik mit Kapiteln,
  Vorhaben und Ritualen. Das Skript lässt sich mehrfach ausführen, ohne etwas
  doppelt anzulegen.
- `pruefen.mjs` öffnet die wichtigsten Seiten in 1920, 1280 und 390 px Breite
  und prüft:
  - keine Überlappung zwischen Bedienelementen (`a, button, summary, input,
    select, textarea`, sichtbar, nicht ineinander, Schnitt > 2 px; verglichen
    werden die einzelnen Zeilenstücke, umbrechender Linktext ist also kein Fehler),
  - keine Knöpfe ohne Lücke: knopfartige Elemente (`button`, Absende-Felder,
    `.knopf`, `.knopf-zweit`, `summary` und `a` mit sichtbarem Rahmen), die
    sich in einer Richtung überdecken und in der anderen weniger als 4 px
    auseinander liegen (auch sich berührende oder um ≤ 2 px überlappende),
  - kein waagerechtes Scrollen, kein Text, der in Kopf, Randspalte, Listen oder
    Überschriften über seinen Kasten läuft,
  - keine Konsolenfehler, Status 200,
  - Kontrast der kleinen Randüberschriften mindestens 4,5:1,
  - am Handy: Randspalte im DOM nach dem Inhalt, „Bearbeiten“ über dem Text.

  Dazu ein Durchlauf **ohne JavaScript** (☰-Menü geht auf, Hochladen in der
  Randspalte schickt ab; die Probedatei wird danach wieder entfernt) und
  **Druck-PDFs** einer Seite (hoch und quer), des Arbeitsplans Mathematik und
  des ganzen Förderkonzepts (Kapitel nummeriert, Seitenumbruch vor jedem Kapitel),
  jeweils mit der Prüfung, dass Kopfleiste, ☰, Randspalte und Aktionsknöpfe im
  Druck verborgen sind und der Text die Breite füllt. Der Nextcloud-Dateidialog
  braucht JavaScript und wird ohne JavaScript nicht geprüft.

  Bildschirmfotos `neu-<seite>-<breite>.png` entstehen für Start, Bereich,
  Seite, Bearbeiten, Suche, Dateien, Arbeitsplan, Verwaltung und das
  Unterkapitel „Lesepaten“ des Förderkonzepts (`konzept`) in 1920 und
  390 px; mit `--alle-fotos` für jede Seite in jeder Breite.

## Ablauf

Mit dem Test-Postgres aus der Entwicklung (Port 55432) und einem freien Port für
den eigenen Server:

```sh
export SW_DEBUG=true SW_SECRET_KEY=nur-fuer-abnahme SW_HINTERGRUND=false
export SW_DATABASE_URL=postgresql://schulwissen:test@127.0.0.1:55432/sw_neu_abnahme
export SW_MEDIEN_VERZEICHNIS=/tmp/sw-abnahme-medien
export SW_ABNAHME_PASSWORT=…            # mindestens 10 Zeichen, frei gewählt

PGPASSWORD=test createdb -h 127.0.0.1 -p 55432 -U schulwissen sw_neu_abnahme
.venv/bin/python manage.py migrate
.venv/bin/python manage.py shell < werkzeuge/abnahme/daten.py
.venv/bin/python manage.py runserver 127.0.0.1:8047 --noreload &   # PID merken

PLAYWRIGHT_PFAD=/pfad/zu/node_modules/playwright CHROMIUM_PFAD=/usr/bin/chromium \
  node werkzeuge/abnahme/pruefen.mjs --basis http://127.0.0.1:8047 --aus docs/screenshots

kill <PID>
PGPASSWORD=test dropdb -h 127.0.0.1 -p 55432 -U schulwissen sw_neu_abnahme
```

- `PLAYWRIGHT_PFAD` zeigt auf den Ordner des npm-Pakets `playwright`; ohne ihn
  wird `playwright` normal aufgelöst.
- `CHROMIUM_PFAD` ist optional; ohne ihn nimmt Playwright seinen eigenen Browser.
- `--druck <ordner>` legt die Druck-PDFs dort ab (sonst in einem temporären
  Ordner, den das Skript am Ende nennt).
- Die Nextcloud ist nur eingetragen (`cloud.example.org`), nicht erreichbar:
  Dateien und der Nextcloud-Anhang stehen als Einträge in der Datenbank.
- Nach Änderungen an Vorlagen den Server neu starten (`--noreload` hält die
  Vorlagen im Zwischenspeicher).

Das Skript endet mit Exit-Code 0, wenn alles in Ordnung ist, sonst mit 1 und
einer Liste aller Fehler.
