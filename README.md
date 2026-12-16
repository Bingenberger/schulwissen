# Schulwissen

Das Schulwiki der GGS Niederkassel. Konzepte, Absprachen, Abläufe und
Beschlüsse stehen als **Seiten** im Browser – mit Verlauf, Papierkorb und einem
Siegel, wenn die Konferenz etwas beschlossen hat. **Eine Suche** findet Seiten,
angehängte Dateien und Dateien aus freigegebenen Nextcloud-Ordnern, nach
Art gruppiert und mit Vorschau im Fenster über der Seite. Das
Kollegium meldet sich mit dem Nextcloud-Konto an.

Es gibt genau zwei Rollen: das **Kollegium** (lesen, schreiben, neu anlegen)
und die **Betreuung** (zusätzlich die Verwaltung). Die Betreuung richtet alles
im Browser ein, geführt durch eine Checkliste. Wie das geht, steht in
**[BETREUUNG.md](BETREUUNG.md)** – in Alltagssprache, ohne Terminal.

Als Zusatzfunktion gibt es **Arbeitspläne**: Jede Fachkonferenz schreibt,
beschließt und druckt ihren Arbeitsplan nach QUA-LiS-Gliederung, mit
Unterrichtsvorhaben, Ritualen und den Kompetenzerwartungen des Lehrplans
(Beschreibung: [docs/superpowers/specs/2026-12-15-arbeitsplan-design.md](docs/superpowers/specs/2026-12-15-arbeitsplan-design.md)).

Bildschirmfotos der Abnahme liegen in [docs/screenshots/](docs/screenshots/),
die Beschreibung des Neuaufbaus in
[docs/superpowers/specs/2026-12-14-neuaufbau-design.md](docs/superpowers/specs/2026-12-14-neuaufbau-design.md).

Die aktuelle Oberfläche (Lesespalte mit Randspalte, Schrift Nunito; Beschreibung:
[docs/superpowers/specs/2026-12-15-neugestaltung-oberflaeche-design.md](docs/superpowers/specs/2026-12-15-neugestaltung-oberflaeche-design.md))
am großen Bildschirm und am Handy, mit Beispieldaten:

| Seite | 1920 px | 390 px |
|---|---|---|
| Start | [Bild](docs/screenshots/neu-start-1920.png) | [Bild](docs/screenshots/neu-start-390.png) |
| Bereich | [Bild](docs/screenshots/neu-bereich-1920.png) | [Bild](docs/screenshots/neu-bereich-390.png) |
| Seite | [Bild](docs/screenshots/neu-seite-1920.png) | [Bild](docs/screenshots/neu-seite-390.png) |
| Bearbeiten | [Bild](docs/screenshots/neu-bearbeiten-1920.png) | [Bild](docs/screenshots/neu-bearbeiten-390.png) |
| Suche | [Bild](docs/screenshots/neu-suche-1920.png) | [Bild](docs/screenshots/neu-suche-390.png) |
| Dateien | [Bild](docs/screenshots/neu-dateien-1920.png) | [Bild](docs/screenshots/neu-dateien-390.png) |
| Arbeitsplan | [Bild](docs/screenshots/neu-arbeitsplan-1920.png) | [Bild](docs/screenshots/neu-arbeitsplan-390.png) |
| Verwaltung | [Bild](docs/screenshots/neu-verwaltung-1920.png) | [Bild](docs/screenshots/neu-verwaltung-390.png) |
| Konzept mit Kapiteln | [Bild](docs/screenshots/neu-konzept-1920.png) | [Bild](docs/screenshots/neu-konzept-390.png) |

Die Fotos und die Prüfung im Browser (Überlappung, waagerechtes Scrollen,
Konsolenfehler, Bedienung ohne JavaScript, Druck) erzeugt
[werkzeuge/abnahme/](werkzeuge/abnahme/LIESMICH.md).

<!-- schulplattform:installation -->
## Installation

### Im Rahmen der Schulplattform

Empfohlen für den Schulserver: Die [Schulplattform](https://github.com/Bingenberger/schulplattform) installiert diese App zusammen mit den
anderen Schul-Apps auf einem leeren Ubuntu-24.04-Server, mit eigener Subdomain, TLS-Zertifikat, Mailversand,
Sicherung und Dashboard. Sie verwendet das signierte Release-Image `ghcr.io/bingenberger/schulwissen`
und die unveränderte `docker-compose.yml` dieses Repositorys plus eine Override-Datei.

1. In der Plattformkonfiguration (`./install.sh configure` bzw. `/etc/schulplattform/platform.toml`)
   unter `[apps.schulwissen]` `enabled = true` und den Hostnamen setzen, z. B. `wissen.ihre-schule.de`,
   und beim DNS-Provider einen A-Eintrag auf den Server anlegen.
2. `./install.sh apply …` installiert die App. Migration (`manage.py platform_migrate`), Proxy, Zertifikat
   und Sicherung übernimmt die Plattform.
3. `./install.sh app-setup schulwissen` legt das erste Konto per E-Mail-Adresse an (`manage.py admin_anlegen`);
   das Startpasswort erscheint nur am Terminal. Dieses Konto gehört zur Betreuung.
4. Alles Weitere erledigt die Betreuung im Browser: [BETREUUNG.md](BETREUUNG.md).

Setzt die Plattform den Nextcloud-Zugang (`SW_NEXTCLOUD_*`) oder die Anmeldung mit Nextcloud (`SW_OIDC_*`),
haben diese Werte Vorrang. Die Felder sind in der Verwaltung dann gesperrt („von der Schulplattform gesetzt“).
Die Hintergrundarbeit (Nextcloud-Ordner durchsuchen) läuft im App-Container; die Plattform kann zusätzlich
`manage.py nextcloud_indexieren --anzahl 50` aus ihrem eigenen Timer aufrufen und mit `SW_HINTERGRUND=false`
die eingebaute abschalten.

### Standalone mit Docker Compose

Ohne Plattform, z. B. zum Ausprobieren oder für einen eigenen Server mit eigenem Proxy.
Benötigt Docker Engine mit Compose v2 (amd64). Die App lauscht danach nur auf `http://127.0.0.1:8001`.

```sh
cp .env.example .env && chmod 600 .env   # SW_SECRET_KEY, POSTGRES_PASSWORD und SW_ALLOWED_HOSTS setzen
docker compose build
docker compose run --rm app python manage.py platform_migrate
docker compose up -d
docker compose exec app python manage.py admin_anlegen deine@adresse.de
```

Die Migration läuft nicht beim Containerstart, sondern ausdrücklich über `platform_migrate`.
`admin_anlegen` gibt eine Zeile `Startpasswort: …` aus; damit meldest du dich an.

Zum Ausprobieren ohne HTTPS auf dem eigenen Rechner zusätzlich in `.env`:
`SW_ALLOWED_HOSTS=localhost,127.0.0.1`, `SW_OEFFENTLICHE_URL=http://127.0.0.1:8001` und
`SW_COOKIE_SECURE=false` – sonst schickt der Browser das Anmelde-Cookie nicht und die Anmeldung scheitert.
Im Echtbetrieb steht davor ein Proxy mit HTTPS (Beispiel: `deploy/nginx-schulwissen.conf`).

Statt selbst zu bauen, kann das veröffentlichte Image verwendet werden (dann `docker compose build` weglassen):

```sh
docker pull ghcr.io/bingenberger/schulwissen:0.4.0 && docker tag ghcr.io/bingenberger/schulwissen:0.4.0 schulwissen:0.1.0-dev
```
<!-- /schulplattform:installation -->

## Umstieg von der alten Version

Die neue Version beginnt mit einer **leeren Datenbank**. Inhalte der alten
Version (bisher nur Testdaten) werden nicht übernommen. `platform_migrate`
erkennt eine alte Datenbank und bricht mit einem Hinweis auf diesen Abschnitt
ab, statt halb zu migrieren.

**Standalone (Docker Compose):** Im Ordner des Repositorys, noch mit der alten Version.

*Schritt 1 – alte Datenbank sichern.* Die Datenbank muss dafür laufen:

```sh
docker compose up -d db
docker compose exec -T db pg_dump -U schulwissen schulwissen > schulwissen-alt.sql
```

*Schritt 2 – Sicherung prüfen.* Das musst du selbst ansehen:

```sh
ls -lh schulwissen-alt.sql
head -n 3 schulwissen-alt.sql
```

Die Datei muss größer als 0 sein, und in den ersten Zeilen muss
`PostgreSQL database dump` stehen.
**Ist die Datei leer oder fehlt die Zeile, hier aufhören** und erst den Fehler beheben (läuft der Container `db`? stimmt `.env`?).

*Schritt 3 – Ab hier wird gelöscht.* Erst den Namen des Datenbank-Volumes
heraussuchen; er beginnt mit dem Namen des Compose-Projekts, meist dem Ordnernamen.
Im Löschbefehl ersetze DEIN_VOLUME_NAME durch den Namen aus der Zeile darüber:

```sh
docker compose down
docker volume ls | grep pgdaten          # zeigt z. B. schulwissen_pgdaten
docker volume rm DEIN_VOLUME_NAME
# Alte Anhänge werden auch nicht mehr gebraucht (optional, Name genauso suchen):
# docker volume ls | grep medien
```

*Schritt 4 – neue Version bauen, migrieren, starten, erstes Konto anlegen:*

```sh
git pull                                 # bzw. die neue Version holen
docker compose build
docker compose run --rm app python manage.py platform_migrate
docker compose up -d
docker compose exec app python manage.py admin_anlegen deine@adresse.de
```

Die Sicherung ist eine SQL-Datei und passt nur zur **alten** Version. Wer zurück
will: alte Version auschecken, leeres Volume, `docker compose up -d db`, dann
`docker compose exec -T db psql -U schulwissen schulwissen < schulwissen-alt.sql`.

Prüf vorher `.env` gegen die neue `.env.example`: Einige alte Variablen gibt
es nicht mehr, neu sind z. B. `SW_ANHANG_MAX_MB` und `SW_HINTERGRUND`. Den
früheren systemd-Timer für die Nextcloud brauchst du nicht mehr – die
Hintergrundarbeit läuft jetzt im App-Container. Ein alter Timer
(`schulwissen-nextcloud.timer`) kann weg:
`sudo systemctl disable --now schulwissen-nextcloud.timer`.

**Schulplattform:** Auf dem Server im Ordner der Schulplattform, nach dem
Holen der neuen Plattformversion:

```sh
./install.sh schulwissen-umstieg   # sichert Schulwissen, fragt nach und leert dann Datenbank und Anhänge
./install.sh apply --bundle … --trusted-key … --reconfigure
./install.sh app-setup schulwissen # erstes Konto (admin_anlegen)
```

`schulwissen-umstieg` fragt vorher nach und tut nichts, wenn die Datenbank schon
zur neuen Version gehört. Wer zuerst `apply` aufruft, bekommt einen Hinweis auf
den Befehl; die alte Version läuft bis dahin weiter. Die Sicherung passt nur
zur alten Version.

Danach richtet die Betreuung alles im Browser ein: [BETREUUNG.md](BETREUUNG.md).

## Betrieb

- **Einstellungen** kommen aus `SW_*`-Variablen, jede auch als `SW_*_FILE`
  (Wert in einer Datei, z. B. für Docker-Secrets). Alle gültigen Variablen mit
  Erklärung stehen in [.env.example](.env.example). Leere Werte gelten als
  „nicht gesetzt“.
- **`SW_SECRET_KEY` nicht ändern.** Mit ihm sind die in der Verwaltung
  gespeicherten Passwörter verschlüsselt. Wird er doch geändert, läuft die App
  weiter; die Verwaltung bittet dann, App-Passwort und Client-Geheimnis neu
  einzutragen.
- **Gesundheit:** `/health/live` (Prozess läuft, ohne Datenbank) und
  `/health/ready` (Datenbank erreichbar, keine offenen Migrationen).
- **Hintergrundarbeit:** Gunicorn startet `manage.py hintergrund` als
  Unterprozess. Er durchsucht die ausgewählten Nextcloud-Ordner etwa alle
  15 Minuten und liest neue oder geänderte Dateien für die Suche ein.
  `SW_HINTERGRUND=false` schaltet das ab. Von Hand:
  `docker compose exec app python manage.py nextcloud_indexieren --anzahl 50`.
- **Anhänge** liegen im Volume `medien` (in der App unter `/medien`). Die
  Größengrenze je Datei setzt `SW_ANHANG_MAX_MB` (Vorgabe 25). Den Text für die
  Suche liest die App direkt beim Hochladen (PDF, DOCX, ODT, Text).
- **Sicherung:** Datenbank (`pg_dump`) und das Volume `medien`. Auf der
  Plattform erledigt das die Plattform.
- **Mail** („Passwort vergessen“) braucht `SW_SMTP_HOST`. Ohne landen die
  Mails nur im Protokoll (`docker compose logs app`).
- **Notfall:** Hat niemand mehr Zugang zur Verwaltung, macht
  `docker compose exec app python manage.py admin_anlegen adresse@schule.de`
  ein Konto (wieder) zur Betreuung; ein neues Konto bekommt ein Startpasswort.
  Ein vorhandenes Konto wird dabei wieder aktiviert; mit `--passwort …` bekommt
  es auch ein neues Passwort.

## Entwicklung und Tests

```bash
# Tests (eigenes Abbild mit pytest und ruff, braucht PostgreSQL)
docker compose -f docker-compose.yml -f docker-compose.test.yml \
    run --rm werkzeug pytest

# Linter
docker compose -f docker-compose.yml -f docker-compose.test.yml \
    run --rm werkzeug ruff check .

# Neue Migrationen nach Modelländerungen
docker compose -f docker-compose.yml -f docker-compose.test.yml \
    run --rm werkzeug python manage.py makemigrations
```

Abhängigkeiten stehen in `pyproject.toml` und `uv.lock` (`uv lock && uv sync`).
Der Rich-Text-Editor ist gebündelt und liegt als `dateien/vendor/editor.js` im
Repository; für den Betrieb wird kein npm gebraucht. Nur wenn der Editor
geändert werden soll:

```bash
cd frontend && npm install && npm run build
```

## Aufbau

| Verzeichnis | Inhalt |
| --- | --- |
| `schulwissen/` | Einstellungen, URLs, WSGI, Lesen der `SW_*`-Variablen |
| `kern/` | Personen, Einstellungen der Schule, Anmeldung (Passwort und Nextcloud), Health, Zusatzfunktionen |
| `seiten/` | Seiten, Verlauf, Beschlüsse, Anhänge, Bereiche, Vorlagen, Papierkorb |
| `nextcloud/` | Zugriff auf die Nextcloud, Suchordner, Hintergrundarbeit, Dateidialog |
| `suche/` | Eine Suche über Seiten, Anhänge und Nextcloud-Dateien (PostgreSQL-Volltext, deutsch) |
| `verwaltung/` | Verwaltung für die Betreuung mit Einrichtungs-Checkliste |
| `vorlagen/`, `dateien/` | HTML-Vorlagen, Gestaltung „Pausenhof“ (`pausenhof.css`), Skripte |
| `docker/` | Startskript und Gunicorn-Konfiguration |
| `lehrplan/` | Kompetenzerwartungen für den späteren Arbeitsplan |
| `frontend/` | Quelle des Rich-Text-Editors (für den Betrieb **nicht** nötig) |

## Was die App nicht tut

- **Keine Schüler- oder Elterndaten.** Die App kennt nur Konten des Kollegiums.
- Sie ersetzt die Nextcloud nicht als Dateiablage; große Dateien gehören
  dorthin und werden über die Suche gefunden.
- Sie bietet kein gleichzeitiges Bearbeiten wie Google Docs. Speichern zwei
  Personen dieselbe Seite, zeigt die App beide Stände und niemand verliert
  etwas.
