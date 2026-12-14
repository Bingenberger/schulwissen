# Schulwissen-Neuaufbau: Grundgerüst – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Die alte, sperrige App durch ein freundliches Schulwiki („Pausenhof“) ersetzen: Seiten mit Verlauf, Beschluss-Siegel, eine Suche über Seiten und Nextcloud-Ordner, Anmeldung per Nextcloud und eine Verwaltung ohne Terminal.

**Architecture:** Gleiches Repository und gleiche Technik (Django 5.2, PostgreSQL 16, HTMX/Alpine, Tiptap). Alte Fach-Apps werden entfernt, Migrationen beginnen neu. Neue Apps: `kern` (Personen, Einstellungen, Plattformvertrag, Anmeldung), `seiten`, `nextcloud`, `suche`, `verwaltung`. Hintergrundarbeit läuft als Unterprozess des Gunicorn-Masters im App-Container.

**Tech Stack:** Python 3.12, Django 5.2, psycopg 3, PostgreSQL-Volltext (`german`), nh3, authlib, httpx, cryptography (Fernet), pypdf/python-docx/odfpy, HTMX, Alpine.js, Tiptap (vorhandenes Bündel `dateien/vendor/editor.js`), pytest-django.

**Spec:** `docs/superpowers/specs/2026-12-14-neuaufbau-design.md` – das Grundgerüst (§1–§7, §9–§11). Die Arbeitspläne (§8) bekommen nach eigener Abstimmung einen eigenen Plan; hier entsteht nur der Mechanismus für Zusatzfunktionen.

## Global Constraints

- Plattformvertrag unverändert: Dienste `app` + `db`, Port 8000 im Container, `/health/live` (ohne DB) und `/health/ready` (DB + keine offenen Migrationen), `manage.py platform_migrate` mit Advisory-Lock, `manage.py admin_anlegen <email> [--name] [--kuerzel] [--passwort]` mit Ausgabe `Startpasswort: …`, Medien unter `/medien`, `SW_*`-Variablen mit `SW_*_FILE`-Variante (`schulwissen/umgebung.py`).
- Von der Plattform gesetzte Werte haben Vorrang: `SW_NEXTCLOUD_URL`, `SW_NEXTCLOUD_NUTZER`, `SW_NEXTCLOUD_PASSWORT(_FILE)`, `SW_OIDC_ISSUER`, `SW_OIDC_DISCOVERY_URL`, `SW_OIDC_CLIENT_ID`, `SW_OIDC_CLIENT_SECRET(_FILE)`. Leere Werte (auch leere Secret-Dateien) gelten als „nicht gesetzt“.
- Kein zusätzlicher Compose-Dienst, kein Host-Timer.
- Genau zwei Rollen: Kollegium (Standard) und Betreuung (`Nutzer.ist_betreuung`).
- Oberflächensprache Deutsch, Du-Form, alltagsnah. In Oberflächen für das Kollegium und die Verwaltung kommen die Wörter „Eintrag“, „Fassung“, „Zugangsregel“, „Dokumenttyp“, „abgestimmt“ nicht vor (Spec §4).
- Gestaltung „Pausenhof“ (Spec §6): Grund `#fff8ef`, Text `#3b2f2a`, Akzent `#ff8a5b`, Pastell Pfirsich `#ffe1d3`, Mint `#d9f2e4`, Himmel `#dfe9ff`, Vanille `#fff0b8`; Karten-Radius 14 px, Knöpfe und Suchfeld pillenförmig, Kanten-Schatten `0 4px 0 <dunklere Flächenfarbe>`; Systemschrift; mobil zuerst; WCAG AA; kein dunkler Modus.
- Seiteninhalt wird als bereinigtes HTML (nh3, Positivliste für die Tiptap-Elemente) gespeichert.
- Testlauf (Postgres nötig), im Folgenden `$T`:
  `docker-compose -f docker-compose.yml -f docker-compose.test.yml run --rm werkzeug`
  Beispiel: `$T pytest tests/test_seiten.py -v`. Lint: `$T ruff check .`
- Gemeinsame Fixtures gehören nach `tests/conftest.py`. Jede Task legt die von ihr eingeführten Fixtures dort an: `nc_zugang` (Task 8: gesetzter Nextcloud-Zugang in `Einstellungen`), `fake_dav` (Task 8: gefälschtes WebDAV mit Ordnern/Dateien/ETags), `suchordner` (Task 8: ein `Suchordner` „Kollegium“), `oidc_fake` (Task 11: authlib-Client mit vorgegebenen Claims), `test_zusatz` (Task 12: registrierte Testfunktion, nach dem Test wieder entfernt).
- Commits enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Aus Word eingefügter Inhalt** mit `<script>`, `style`-Attributen, `<o:p>`, `javascript:`-Links → wird still bereinigt, die Seite bleibt lesbar und speicherbar (Test in Task 4).
2. **Nextcloud nicht erreichbar oder Passwort falsch**, sei es beim Anmelden, beim Testen, beim Indexieren oder im Dateidialog → die App läuft weiter, die lokale Anmeldung funktioniert, die Meldung sagt in Alltagssprache, was zu tun ist (Tests in Task 8 und 11).
3. **`SW_SECRET_KEY` geändert**, sodass gespeicherte Passwörter nicht mehr zu entschlüsseln sind → kein Absturz. Die Verbindung gilt als „nicht eingerichtet“, und die Verwaltung bittet darum, das Passwort neu einzutragen (Test in Task 2).
4. **Link auf eine Seite im Papierkorb** → das Kollegium sieht „Diese Seite liegt im Papierkorb“ statt 404. Nach dem Wiederherstellen sind Seite und Verweise wieder da (Test in Task 4/5).
5. **Unlesbare oder zu große Datei hochgeladen** (verschlüsseltes PDF, 60 MB) → die Seite wird trotzdem gespeichert, der Anhang ist da (bzw. eine klare Größenmeldung erscheint), es gibt keinen Suchtext und keinen Serverfehler (Test in Task 7).

---

## Dateistruktur (Ergebnis)

```
schulwissen/            einstellungen.py, umgebung.py (bleibt), urls.py, wsgi.py
kern/                   models.py (Nutzer, OIDCIdentitaet, Einstellungen), geheim.py, konfig.py,
                        zusatz.py, rechte.py, health.py, proxy.py (bleiben), oidc.py,
                        anmeldung.py (Views), kontext.py, management/commands/{platform_migrate,
                        admin_anlegen}.py, migrations/0001_initial.py
seiten/                 models.py (Bereich, Gremium, Vorlage, Seite, Stand, Beschluss, Anhang, Verweis),
                        dienste.py, bereinigen.py, beschluesse.py, anhaenge.py, extraktion.py,
                        views.py, urls.py, migrations/ (0001 + 0002_startwerte)
nextcloud/              client.py, models.py (Suchordner, NextcloudDatei), indexierung.py,
                        views.py (Dateidialog), management/commands/hintergrund.py
suche/                  dienste.py, views.py, urls.py
verwaltung/             views.py, formulare.py, checkliste.py, urls.py
vorlagen/               basis.html, start.html, seiten/*, verwaltung/*, anmeldung/*, suche/*
dateien/                pausenhof.css, oberflaeche.js, vendor/ (bleibt)
docker/                 start.sh, gunicorn.conf.py
tests/                  conftest.py, test_*.py je Task
```

Entfernt werden: `eintragstypen/`, `fachdaten/`, `deutsch/`, alle alten `kern/*`-Module außer `health.py`, `proxy.py`, `extraktion.py` (wandert nach `seiten/`), `nextcloud.py` (wandert nach `nextcloud/client.py`), `oidc.py` (wird umgebaut); alte Templates und CSS; `werkzeuge/`, `deploy/schulwissen-nextcloud.*`; die Dokumente SPEC.md, ROADMAP.md, PHASE4.md, DEMO.md, DESIGN.md, JSON-IMPORT.md, PLATFORM.md, DEPLOYMENT.md, nextcloud-oidc-unter-plattform.md, `docs/AP*`, `docs/PRODUKTANALYSE_GRUNDSCHULE.md`, `docs/PROZESSWERKZEUG.md`, `docs/PRUEFUNG_*`, `docs/KOMPETENZDATEN.md`, `docs/protokoll-workflow.md`, `docs/design-bestandsaufnahme.md`, `docs/gestaltung*`, `docs/screenshots/`, `docs/beispiele/`; `Datenmodell_Arbeitsplan_Deutsch.xlsx`, `ps_lp_sammelband_2025_03_18_0.pdf`. **Bleiben:** `lehrplan/*.json` (für den späteren Arbeitsplan), `frontend/`, `dateien/vendor/`, `docs/superpowers/`.

---

### Task 1: Altbestand abräumen, neues Fundament mit Plattformvertrag

**Files:**
- Delete: siehe „Entfernt werden“
- Rewrite: `kern/models.py`, `kern/admin.py`, `kern/urls.py`, `kern/management/commands/platform_migrate.py`, `kern/management/commands/admin_anlegen.py`, `schulwissen/einstellungen.py`, `schulwissen/urls.py`, `tests/conftest.py`, `pyproject.toml`, `Dockerfile`
- Create: `kern/migrations/0001_initial.py` (alle alten `kern/migrations/*` löschen), `seiten/`, `nextcloud/`, `suche/`, `verwaltung/` als leere Apps mit `apps.py`
- Test: `tests/test_plattform.py`

**Interfaces:**
- Produces: `kern.models.Nutzer(email: EmailField unique, anzeigename: str, kuerzel: str, ist_betreuung: bool=False, is_active, is_staff, is_superuser)`, `USERNAME_FIELD="email"`, Property `vorname -> str` (erstes Wort von `anzeigename`, sonst Teil vor `@`). `kern.rechte.ist_betreuung(nutzer) -> bool` (angemeldet, aktiv, und `ist_betreuung` oder `is_superuser`).
- Fixtures in `tests/conftest.py`: `kollegin` (Nutzer „Anna Kaiser“, anna@example.org), `betreuung` (Nutzer mit `ist_betreuung=True`), `client_kollegin`, `client_betreuung` (eingeloggte `Client`).

- [ ] **Step 1: Alten Stand markieren**

Run: `git tag vor-neuaufbau && git tag --list vor-neuaufbau`
Expected: `vor-neuaufbau`

- [ ] **Step 2: Failing tests in `tests/test_plattform.py` schreiben**

```python
def test_live_ohne_datenbank(client): assert client.get("/health/live").status_code == 200
def test_ready_mit_datenbank(client, db): assert client.get("/health/ready").status_code == 200
def test_admin_anlegen_gibt_startpasswort_aus(db, capsys):
    call_command("admin_anlegen", "leitung@example.org", "--name", "Florian Beispiel")
    out = capsys.readouterr().out
    assert "Startpasswort:" in out
    n = Nutzer.objects.get(email="leitung@example.org")
    assert n.ist_betreuung and n.is_superuser and n.vorname == "Florian"
def test_admin_anlegen_vorhandenes_konto_wird_betreuung(db, kollegin): ...  # danach ist_betreuung True, Ausgabe "war vorhanden"
def test_platform_migrate_bricht_bei_altem_schema_ab(db):
    with connection.cursor() as c: c.execute("CREATE TABLE kern_dokument (id int)")
    with pytest.raises(CommandError, match="alten Schulwissen-Version"):
        call_command("platform_migrate")
def test_neues_konto_ist_kollegium(db): assert not Nutzer.objects.create_user("x@example.org", "pw-1234567890").ist_betreuung
def test_startseite_verlangt_anmeldung(client, db): assert client.get("/").status_code == 302
```

- [ ] **Step 3: Tests laufen lassen**

Run: `$T pytest tests/test_plattform.py -v`
Expected: FAIL (Import-/Modellfehler)

- [ ] **Step 4: Altbestand löschen, Fundament bauen**

`git rm -r` aller gelisteten Pfade. `INSTALLED_APPS`: `kern`, `seiten`, `nextcloud`, `suche`, `verwaltung`, Django-Contrib inkl. `postgres`. `pyproject.toml`: `openpyxl` und `weasyprint` entfernen, `cryptography>=43` aufnehmen, dann `uv lock`. Dockerfile: Pango/Fonts-Installation entfernen. `platform_migrate` behält Advisory-Lock. **Vor** `migrate` bricht es ab, wenn die Tabelle `kern_dokument` existiert oder `django_migrations` Zeilen der Apps `eintragstypen`, `fachdaten` oder `deutsch` hat. Meldung: „Diese Datenbank stammt aus der alten Schulwissen-Version. Bitte eine leere Datenbank verwenden (siehe README, Abschnitt Umstieg).“ Den Aufruf `rollen_einrichten` streichen. `admin_anlegen` setzt `ist_betreuung`, `is_staff` und `is_superuser`; die Ausgabe bleibt wie bisher. Die Startseite bekommt vorerst eine Platzhalter-View mit `login_required`. Die Django-Admin wandert nach `/notfall-admin/`.

- [ ] **Step 5: Tests und Lint**

Run: `$T pytest -v && $T ruff check .`
Expected: alle PASS, keine Lint-Fehler

- [ ] **Step 6: Commit** – `git commit -m "Neuaufbau: Altbestand entfernt, Fundament mit Plattformvertrag"`

---

### Task 2: Einstellungen, verschlüsselte Geheimnisse, wirksame Konfiguration

**Files:**
- Create: `kern/geheim.py`, `kern/konfig.py`
- Modify: `kern/models.py` (+ `Einstellungen`), neue Migration
- Test: `tests/test_konfig.py`

**Interfaces:**
- Produces:
  - `kern.models.Einstellungen` (Singleton, `pk=1`, `Einstellungen.laden() -> Einstellungen` legt bei Bedarf an). Felder: `schulname: str=""`, `logo: FileField(upload_to="schule/", blank)`, `nextcloud_url`, `nextcloud_nutzer`, `nextcloud_passwort_geheim` (Fernet-Token), `nextcloud_geprueft_am: datetime|None`, `oidc_issuer`, `oidc_discovery_url`, `oidc_client_id`, `oidc_client_secret_geheim`, `oidc_gruppe: str=""`, `oidc_gruppen_verfuegbar: bool|None`, `oidc_geprueft_am: datetime|None`, `zusatzfunktionen: JSONField(list[str])`, `uebersprungen: JSONField(list[str])`.
  - `kern.geheim.verschluesseln(klartext: str) -> str`, `kern.geheim.entschluesseln(token: str) -> str | None` (`None` bei leerem oder ungültigem Token). Der Schlüssel ist `urlsafe_b64encode(sha256(b"schulwissen-geheim:" + SECRET_KEY).digest())`.
  - `kern.konfig.NextcloudZugang(url: str, nutzer: str, passwort: str)` und `kern.konfig.nextcloud() -> NextcloudZugang | None`
  - `kern.konfig.OidcZugang(issuer, discovery_url, client_id, client_secret, gruppe)` und `kern.konfig.oidc() -> OidcZugang | None`
  - `kern.konfig.von_plattform() -> set[str]`: Namen der Einstellungs-Felder, die per Umgebung gesetzt sind und in der Verwaltung gesperrt werden
  - `kern.konfig.geheimnis_fehlt() -> set[str]`: Felder mit gespeichertem, aber nicht mehr entschlüsselbarem Token

Regeln: Feldweise gilt die Umgebung vor der Datenbank. Die Discovery-URL ist standardmäßig `issuer + "/.well-known/openid-configuration"`. Ein Zugang ist nur vollständig, wenn alle Teile nicht leer sind, sonst `None`. Die Settings-Konstanten `NEXTCLOUD_*`/`OIDC_*` lesen weiter die Umgebung; nur `konfig` kombiniert.

- [ ] **Step 1: Failing tests**

```python
def test_geheimnis_rundreise(settings): assert entschluesseln(verschluesseln("abc")) == "abc"
def test_geheimnis_nach_schluesselwechsel(settings):
    t = verschluesseln("abc"); settings.SECRET_KEY = "anders"; assert entschluesseln(t) is None
def test_nextcloud_aus_verwaltung(db): ...  # Felder in Einstellungen → nextcloud() liefert Zugang
def test_umgebung_hat_vorrang_und_sperrt(db, settings, monkeypatch):
    # settings.NEXTCLOUD_URL="https://cloud.plattform" gesetzt, DB hat andere URL
    assert konfig.nextcloud().url == "https://cloud.plattform"
    assert "nextcloud_url" in konfig.von_plattform()
def test_unvollstaendig_ist_none(db): assert konfig.oidc() is None
def test_kaputtes_geheimnis_meldet_sich(db, settings): ...  # nach Schlüsselwechsel: nextcloud() is None, "nextcloud_passwort_geheim" in geheimnis_fehlt()
```

- [ ] **Step 2: Laufen lassen** – `$T pytest tests/test_konfig.py -v` → FAIL
- [ ] **Step 3: Implementieren** (Modelle, Migration, `geheim.py`, `konfig.py`)
- [ ] **Step 4: Laufen lassen** – PASS
- [ ] **Step 5: Commit** – `"Einstellungen mit verschlüsselten Geheimnissen und Vorrang der Plattform"`

---

### Task 3: Pausenhof-Gerüst und lokale Anmeldung

**Files:**
- Create: `dateien/pausenhof.css`, `vorlagen/basis.html`, `vorlagen/anmeldung/{anmelden,passwort_vergessen,passwort_neu,passwort_aendern}.html`, `kern/anmeldung.py`, `kern/kontext.py`
- Delete: alte CSS-Dateien in `dateien/` außer `vendor/`, `favicon.svg`
- Test: `tests/test_oberflaeche.py`

**Interfaces:**
- Produces: das Template `basis.html` mit den Blöcken `titel`, `inhalt`, `kopf_extra`. Der Kopf zeigt Logo, Schulname, ein kleines Suchfeld (`name="q"`, Ziel `suche:ergebnisse`) und das Personenmenü (Mein Konto, bei Betreuung „Verwaltung“, Abmelden). Kontextprozessor `kern.kontext.oberflaeche(request) -> dict` mit `schule` (Einstellungen), `ist_betreuung` und `zusatz_kacheln` (aus Task 12, bis dahin leere Liste).
- URL-Namen: `kern:anmelden`, `kern:abmelden`, `kern:passwort_vergessen`, `kern:passwort_neu`, `kern:passwort_aendern`, `kern:konto`.

CSS: Farb-Tokens als Custom Properties aus den Global Constraints, dazu die Komponenten `.karte`, `.knopf` (Koralle), `.knopf-zweit`, `.siegel`, `.kachel` mit den Farbvarianten `--pfirsich/--mint/--himmel/--vanille`, `.suchfeld`, `.schlagwort`, `.hinweis` und `.leer` (freundlicher Leerzustand). Auf der Anmeldeseite steht ein großer Knopf „Mit Nextcloud anmelden“ (nur wenn `konfig.oidc()` gesetzt ist). Darunter, eingeklappt, „Mit Passwort anmelden“; ohne OIDC ist dieser Teil aufgeklappt.

- [ ] **Step 1: Failing tests**

```python
def test_anmeldeseite_zeigt_nextcloud_nur_wenn_eingerichtet(client, db): ...
def test_anmelden_mit_passwort(client, kollegin): ...  # POST → 302 auf "/"
def test_passwort_vergessen_schickt_mail(client, kollegin, mailoutbox): ...
def test_verwaltungslink_nur_fuer_betreuung(client_kollegin, client_betreuung): ...
def test_kein_jargon_auf_anmeldeseite(client, db):
    html = client.get(reverse("kern:anmelden")).content.decode()
    for wort in ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt"): assert wort not in html
```

- [ ] **Step 2–4:** laufen lassen (FAIL), implementieren, laufen lassen (PASS)
- [ ] **Step 5: Kontrast prüfen** – für jede Kombination aus Text und Fläche in `pausenhof.css` das WCAG-Verhältnis berechnen (kleines Skript im Scratchpad). Erwartet: ≥ 4,5 für Fließtext, ≥ 3 für großen fetten Text (Koralle mit weißer Schrift nur ab 18,66 px fett, sonst `#b4532a`-Text auf Pfirsich).
- [ ] **Step 6: Commit** – `"Pausenhof-Gestaltung und Anmeldung"`

---

### Task 4: Seiten – Modell, Speichern, Verlauf, Konflikt, Papierkorb

**Files:**
- Create: `seiten/models.py`, `seiten/dienste.py`, `seiten/bereinigen.py`, `seiten/rechte.py`, `seiten/migrations/0001_initial.py`, `seiten/migrations/0002_startwerte.py`
- Test: `tests/test_seiten_dienste.py`

**Interfaces:**
- Produces (Modelle):
  - `Bereich(name, eltern: FK self null SET_NULL, reihenfolge: int)`; `clean()` verbietet, dass ein Unterbereich selbst ein Elternteil hat (höchstens eine Unterebene)
  - `Vorlage(name, inhalt: str (HTML), reihenfolge)`
  - `Seite(titel, inhalt, schlagworte: ArrayField(str), bereich: FK null SET_NULL, nur_betreuung: bool, aktueller_stand: FK Stand null, geloescht_am: datetime|None, geloescht_von: FK Nutzer null, suchvektor: SearchVectorField + GinIndex, erstellt, geaendert)`
  - `Stand(seite FK, titel, inhalt, schlagworte, autor FK Nutzer, erstellt)` – Name in der Oberfläche: „früherer Stand“ bzw. „Verlauf“
  - `Verweis(von: FK Seite, nach: FK Seite, von_hand: bool)` unique (von, nach)
- Produces (Dienste in `seiten/dienste.py`):
  - `class Konflikt(Exception)` mit dem Attribut `aktuell: Stand`
  - `anlegen(autor, titel, inhalt, *, bereich=None, schlagworte=(), nur_betreuung=False) -> Seite`
  - `speichern(seite, autor, *, titel, inhalt, schlagworte, bereich, nur_betreuung, basis_stand_id: int | None, trotzdem: bool = False) -> Stand`. Wirft `Konflikt`, wenn `basis_stand_id != seite.aktueller_stand_id` und `trotzdem` falsch ist. Ein Speichern ohne inhaltliche Änderung erzeugt keinen neuen Stand.
  - `wiederherstellen(seite, stand, autor) -> Stand` (neuer Stand mit altem Inhalt)
  - `in_papierkorb(seite, nutzer) -> None`, `aus_papierkorb(seite) -> None`, `endgueltig_loeschen(seite) -> None`
  - `verweise_aktualisieren(seite) -> None`: liest `href="/seiten/<id>/…"` aus dem Inhalt und ersetzt dabei nur Verweise mit `von_hand=False`
  - `verwandte(seite, nutzer) -> list[Seite]`: in beide Richtungen, nur sichtbare und nicht gelöschte Seiten
- `seiten/bereinigen.py`: `html_bereinigen(html: str) -> str` (nh3; erlaubt sind `p h2 h3 h4 ul ol li strong em u s a blockquote table thead tbody tr th td br hr code pre`; bei `a` nur `href` mit `http/https/mailto/relativ`; dazu `rel="noopener"`)
- `seiten/rechte.py`: `sichtbare_seiten(nutzer) -> QuerySet[Seite]` (nicht gelöscht; `nur_betreuung` nur für Betreuung sichtbar), `darf_bearbeiten(nutzer, seite) -> bool`
- `0002_startwerte`: legt die Bereiche Konzepte, Abläufe, Beschlüsse & Protokolle, Organisation und Unterricht an, dazu die Vorlagen:
  - Leere Seite: leer
  - Konzept: „Worum geht es?“, „Ziele“, „Was wir vereinbart haben“, „Zuständig“, „Material“
  - Ablauf: „Wann?“, „Wer ist zuständig?“, „Schritt für Schritt“, „Was tun, wenn …?“, „Material & Vorlagen“
  - Protokoll: „Datum & Anwesende“, „Tagesordnung“, „Beschlüsse“, „Aufgaben (Wer? Was? Bis wann?)“
  - Elterninfo: „Worum geht es?“, „Was Eltern tun sollen“, „Ansprechpersonen“

  Jede Vorlage ist als `<h2>`-Abschnitte mit leerem `<p>` aufgebaut.

- [ ] **Step 1: Failing tests**

```python
def test_anlegen_erzeugt_ersten_stand(kollegin): ...
def test_speichern_erzeugt_stand_und_verlauf(kollegin): ...  # 2 Stände, aktueller_stand = neuer
def test_speichern_ohne_aenderung_kein_neuer_stand(kollegin): ...
def test_veraltete_grundlage_gibt_konflikt(kollegin, betreuung):
    s = anlegen(kollegin, "A", "<p>1</p>"); alt = s.aktueller_stand_id
    speichern(s, betreuung, ..., basis_stand_id=alt)
    with pytest.raises(Konflikt): speichern(s, kollegin, ..., basis_stand_id=alt)
    speichern(s, kollegin, ..., basis_stand_id=alt, trotzdem=True)  # klappt
def test_wiederherstellen_erzeugt_neuen_stand(kollegin): ...
def test_word_html_wird_bereinigt():
    roh = '<p style="mso-x:1">Hi<o:p></o:p><script>x</script><a href="javascript:alert(1)">l</a></p>'
    sauber = html_bereinigen(roh)
    assert "script" not in sauber and "javascript" not in sauber and "style" not in sauber and "Hi" in sauber
def test_nur_betreuung_unsichtbar_fuer_kollegium(kollegin, betreuung): ...
def test_papierkorb_versteckt_und_stellt_wieder_her(kollegin): ...  # Verweise bleiben erhalten
def test_verweise_aus_links(kollegin): ...  # Link auf /seiten/<id>/ → verwandte() in beide Richtungen
def test_bereich_hoechstens_eine_unterebene(db): ...  # ValidationError
def test_startwerte_vorhanden(db): assert Vorlage.objects.filter(name="Ablauf").exists()
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS (`$T pytest tests/test_seiten_dienste.py -v`)
- [ ] **Step 5: Commit** – `"Seiten mit Verlauf, Konfliktschutz und Papierkorb"`

---

### Task 5: Seiten – Oberfläche

**Files:**
- Create: `seiten/views.py`, `seiten/urls.py` (Namespace `seiten`), `seiten/formulare.py`, `vorlagen/seiten/{ansehen,bearbeiten,neu,verlauf,stand,konflikt,papierkorb_hinweis,bereiche,bereich}.html`, `dateien/oberflaeche.js` (Editor-Anbindung, Schlagwort-Eingabe)
- Test: `tests/test_seiten_views.py`

**Interfaces:**
- Consumes: Dienste und Rechte aus Task 4
- Produces: URL-Namen `seiten:neu` (`/seiten/neu?vorlage=<id>&bereich=<id>`), `seiten:ansehen` (`/seiten/<id>/`), `seiten:bearbeiten`, `seiten:verlauf`, `seiten:stand` (`/seiten/<id>/verlauf/<stand_id>/`), `seiten:wiederherstellen` (POST), `seiten:loeschen` (POST), `seiten:bereiche`, `seiten:bereich` (`/bereiche/<id>/`), `seiten:schlagworte` (JSON-Vorschläge `?q=`). Das Template `seiten/ansehen.html` bindet die Blöcke `siegel` (Task 6) und `anhaenge` (Task 7) ein.

Die Ansicht entspricht dem Entwurf `seite-und-verwaltung.html`, linke Hälfte:
- Brotkrumen aus Bereich und Oberbereich
- Titel und Siegel
- „Zuletzt geändert von X vor Y · Verlauf“
- Inhalt als Karte, darunter Schlagworte als Vanille-Pillen
- Anhänge, dann „Verwandte Seiten“
- Knopf „Bearbeiten“

Das Bearbeitungsformular trägt im versteckten Feld `basis_stand_id` den Stand, auf dem bearbeitet wird. Bei `Konflikt` zeigt es `konflikt.html` mit beiden Ständen und zwei Knöpfen: „Meine Änderungen trotzdem speichern“ (sendet `trotzdem=1`) und „Verwerfen und neuen Stand ansehen“. Gelöschte Seiten liefern für alle `papierkorb_hinweis.html` mit Status 410. Die Betreuung sieht dort zusätzlich „Wiederherstellen“.

- [ ] **Step 1: Failing tests**

```python
def test_neue_seite_aus_vorlage(client_kollegin): ...  # GET /seiten/neu?vorlage=<Ablauf> enthält "Schritt für Schritt"
def test_seite_anlegen_und_ansehen(client_kollegin): ...
def test_bearbeiten_konflikt_zeigt_beide_staende(client_kollegin, betreuung): ...
def test_verlauf_und_wiederherstellen(client_kollegin): ...
def test_geloeschte_seite_zeigt_hinweis_410(client_kollegin, kollegin): ...
def test_nur_betreuung_seite_404_fuer_kollegium(client_kollegin, betreuung): ...
def test_bereichsseite_listet_seiten(client_kollegin): ...
def test_kein_jargon_in_seitenansichten(client_kollegin): ...  # ansehen, bearbeiten, verlauf
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Im Browser ansehen** – `$T python manage.py runserver 0.0.0.0:8000` (oder Compose-Dienst) bei 390 px und 1440 px Breite: Seite anlegen, bearbeiten, Verlauf. Darstellung mit `seite-und-verwaltung.html` vergleichen.
- [ ] **Step 6: Commit** – `"Seiten ansehen, anlegen, bearbeiten und Verlauf"`

---

### Task 6: Beschlüsse und Siegel

**Files:**
- Modify: `seiten/models.py` (+ `Gremium`, `Beschluss`), Migration inkl. Startwerten für Gremien
- Create: `seiten/beschluesse.py`, `vorlagen/seiten/{beschluss_formular,beschluesse,_siegel}.html`
- Test: `tests/test_beschluesse.py`

**Interfaces:**
- Produces:
  - `Gremium(name unique, reihenfolge)`. Startwerte: Lehrerkonferenz, Schulkonferenz, Fachkonferenz Deutsch, Fachkonferenz Mathematik, Fachkonferenz Sachunterricht, Fachkonferenz Englisch, Fachkonferenz Sport, Fachkonferenz Kunst, Fachkonferenz Musik, Fachkonferenz Religion
  - `Beschluss(seite FK, gremium FK PROTECT, datum: date, stand FK Stand PROTECT, protokoll_seite FK Seite null, protokoll_link: URL blank, eingetragen_von FK, erstellt)`
  - `beschluesse.eintragen(seite, nutzer, *, gremium, datum, protokoll_seite=None, protokoll_link="") -> Beschluss` – nutzt `seite.aktueller_stand`
  - `beschluesse.stand_fuer(seite) -> BeschlussStand | None`, wobei `BeschlussStand(beschluss: Beschluss, seitdem_geaendert: bool)` den jüngsten Beschluss nach `datum`, dann `erstellt` meint
  - URL-Namen `seiten:beschluss_eintragen` (`/seiten/<id>/beschluss`), `seiten:beschluesse` (`/beschluesse/?gremium=<id>`)

Text des Siegels:
- `„✓ Beschlossen · {gremium} {datum:j.n.Y}“`
- bei `seitdem_geaendert` zusätzlich `„· seit dem Beschluss geändert“` mit Link auf `seiten:stand` des beschlossenen Stands

Das Siegel ist mintgrün. Ist die Seite seitdem geändert worden, bekommt es einen Vanille-Hinweis.

- [ ] **Step 1: Failing tests**

```python
def test_beschluss_haengt_am_aktuellen_stand(kollegin): ...
def test_aenderung_nach_beschluss_markiert(kollegin): ...  # seitdem_geaendert True
def test_neuer_beschluss_setzt_zurueck(kollegin): ...
def test_siegeltext(client_kollegin): ...  # "Beschlossen · Lehrerkonferenz 2.11.2026"
def test_uebersicht_filtert_nach_gremium(client_kollegin): ...
def test_nicht_beschlossene_seite_voll_sichtbar(client_kollegin): ...
def test_gremium_in_benutzung_nicht_loeschbar(db): ...  # ProtectedError
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Beschluss-Siegel und Beschlussübersicht"`

---

### Task 7: Anhänge (Upload) mit Textauslese

**Files:**
- Move: `kern/extraktion.py` → `seiten/extraktion.py` (Schnittstelle `ist_lesbar`, `text_holen`, `NichtLesbar` bleibt)
- Modify: `seiten/models.py` (+ `Anhang`), Migration
- Create: `seiten/anhaenge.py`, `vorlagen/seiten/_anhaenge.html`
- Test: `tests/test_anhaenge.py`

**Interfaces:**
- Produces:
  - `Anhang(seite FK CASCADE, art: "upload"|"nextcloud", name, datei: FileField(upload_to="anhaenge/%Y/") blank, nextcloud_pfad: str blank, groesse: int, suchtext: str, suchvektor + GinIndex, hochgeladen_von FK, erstellt)`
  - `anhaenge.hochladen(seite, nutzer, datei: UploadedFile) -> Anhang`: Höchstgröße `SW_ANHANG_MAX_MB` (Vorgabe 25). Bei Überschreitung `ValidationError("Die Datei ist größer als 25 MB. Lege große Dateien bitte in die Nextcloud und verknüpfe sie.")`. Ist die Datei nicht lesbar, bleibt `suchtext` leer und es gibt keinen Fehler.
  - `anhaenge.entfernen(anhang, nutzer) -> None`
  - URL-Namen `seiten:anhang_hochladen` (POST, HTMX-Teilantwort `_anhaenge.html`), `seiten:anhang_laden` (`/anhaenge/<id>/`, nur wenn die Seite sichtbar ist, `Content-Disposition` mit Dateinamen), `seiten:anhang_entfernen`

Das Hochladen geht auch im Bearbeitungsformular einer neuen, noch ungespeicherten Seite. Die Datei wird dann beim ersten Speichern übernommen; es gibt keine verwaisten Dateien.

- [ ] **Step 1: Failing tests**

```python
def test_pdf_text_landet_im_suchtext(kollegin, tmp_path): ...
def test_verschluesseltes_pdf_ohne_fehler(kollegin): ...  # Anhang da, suchtext == ""
def test_zu_grosse_datei_wird_abgelehnt(kollegin, settings): ...  # Meldung enthält "Nextcloud"
def test_anhang_nur_wenn_seite_sichtbar(client_kollegin, betreuung): ...  # nur_betreuung → 404
def test_anhang_beim_ersten_speichern(client_kollegin): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Dateianhänge mit Textauslese"`

---

### Task 8: Nextcloud – Zugriff, Suchordner, Indexierung, Hintergrundlauf

**Files:**
- Move/Rewrite: `kern/nextcloud.py` → `nextcloud/client.py`, liest den Zugang aus `kern.konfig.nextcloud()` statt aus den Settings; `kern/nextcloud_ordner.py` und `kern/nextcloud_index.py` → `nextcloud/indexierung.py`
- Create: `nextcloud/models.py`, `nextcloud/management/commands/hintergrund.py`, `docker/gunicorn.conf.py`
- Modify: `docker/start.sh` (`gunicorn -c /app/docker/gunicorn.conf.py …`)
- Test: `tests/test_nextcloud.py`

**Interfaces:**
- Produces:
  - `nextcloud.client`:
    - `NextcloudFehler(text, status)` und `Eintrag` wie bisher
    - `auflisten(pfad="", zeitgrenze=15.0) -> list[Eintrag]`, `herunterladen(pfad, ziel, etag="") -> Download`, `weblink(pfad) -> str`
    - `verbindung_pruefen() -> str | None`: `None` heißt OK, sonst eine Meldung in Alltagssprache
    - `fehler_in_worten(f: NextcloudFehler) -> str`: 401 → „Benutzername oder App-Passwort stimmen nicht.“, 404 → „Diesen Ordner gibt es in der Nextcloud nicht (mehr).“, Netzwerk → „Die Nextcloud ist gerade nicht erreichbar. Später noch einmal versuchen.“
  - `Suchordner(name, pfad unique, unterordner: bool=True, sofort: bool=False, zuletzt_geprueft: datetime|None, fehler: str, dateizahl: int)`
  - `NextcloudDatei(ordner FK CASCADE, pfad unique, name, etag, geaendert, suchtext, suchvektor + GinIndex, geprueft_am, fehler)`
  - `indexierung.lauf(dateibudget: int = 50, ordnerbudget: int = 10, erzwingen: bool = False) -> Laufbericht(ordner: int, dateien: int, fehler: int)`. Übernimmt Inventur, ETag-Logik, Grenzen (500 Ordner, 10.000 Dateien, ~60 s je Inventur) und das Entfernen von Treffern bei 403/404/410 aus dem bisherigen Code. Ordner mit `sofort=True` kommen zuerst und werden danach zurückgesetzt.
  - `indexierung.SPERRE = 724311` (Advisory-Lock-Schlüssel)
  - `manage.py hintergrund [--einmal]`: Schleife mit 60 s Pause. Bei jedem Durchgang `pg_try_advisory_lock(SPERRE)`. `lauf()` startet, wenn seit dem letzten Lauf ≥ 15 min vergangen sind oder ein Ordner `sofort` hat. Ohne Zugang (`konfig.nextcloud() is None`) passiert nichts. Fehler werden protokolliert, die Schleife läuft weiter.
  - `docker/gunicorn.conf.py`: `when_ready(server)` startet `python manage.py hintergrund` als Unterprozess, außer wenn `SW_HINTERGRUND=false`. `on_exit(server)` beendet ihn per SIGTERM. Liest `SW_WORKER` (Vorgabe 2), `timeout=120` und `worker_tmp_dir="/tmp"` wie bisher.

- [ ] **Step 1: Failing tests** (WebDAV mit `httpx.MockTransport` bzw. monkeypatch auf `client.auflisten/herunterladen`)

```python
def test_verbindung_pruefen_falsches_passwort(db, nc_zugang, monkeypatch): ...  # "App-Passwort stimmen nicht"
def test_verbindung_nicht_erreichbar(db, nc_zugang, monkeypatch): ...  # "nicht erreichbar"
def test_lauf_inventur_und_text(db, nc_zugang, fake_dav): ...  # NextcloudDatei mit suchtext
def test_lauf_ueberspringt_unveraenderte_per_etag(db, nc_zugang, fake_dav): ...
def test_geloeschte_datei_verschwindet_aus_suche(db, nc_zugang, fake_dav): ...  # 404 → Datei entfernt
def test_lauf_ohne_zugang_tut_nichts(db): assert lauf().ordner == 0
def test_sofort_ordner_zuerst_und_zurueckgesetzt(db, nc_zugang, fake_dav): ...
def test_hintergrund_einmal_mit_sperre(db, nc_zugang, fake_dav): call_command("hintergrund", "--einmal")
def test_gunicorn_konfig_respektiert_schalter(monkeypatch): ...  # SW_HINTERGRUND=false → when_ready startet nichts
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Im Container prüfen** – `docker-compose up -d --build app` und dann `docker-compose exec app ps aux`. Erwartet: ein Prozess `manage.py hintergrund` neben dem Gunicorn-Master und 2 Workern. `/health/ready` liefert 200.
- [ ] **Step 6: Commit** – `"Nextcloud-Suchordner mit Indexierung im App-Container"`

---

### Task 9: Nextcloud-Dateien an Seiten hängen

**Files:**
- Create: `nextcloud/views.py`, `nextcloud/urls.py` (Namespace `nextcloud`), `vorlagen/nextcloud/dateidialog.html`
- Modify: `seiten/anhaenge.py` (+ `verknuepfen`), `vorlagen/seiten/_anhaenge.html`
- Test: `tests/test_dateidialog.py`

**Interfaces:**
- Consumes: `Suchordner`, `client.auflisten`, `client.weblink`, `Anhang`
- Produces:
  - `nextcloud.views.dateidialog(request, ordner_id: int, pfad: str = "")`, URL `nextcloud:dialog` (HTMX-Teil)
  - `nextcloud.zugriff.pfad_im_ordner(ordner: Suchordner, pfad: str) -> str` normalisiert den Pfad und wirft `PermissionDenied` bei `..`, absoluten Pfaden oder Pfaden außerhalb von `ordner.pfad`, ebenso bei Unterordnern, wenn `unterordner=False`
  - `anhaenge.verknuepfen(seite, nutzer, ordner: Suchordner, pfad: str) -> Anhang` (`art="nextcloud"`)
  - In der Anzeige öffnen Nextcloud-Anhänge `client.weblink(pfad)` in einem neuen Tab, mit dem Zusatz „aus der Nextcloud“.

Ohne Zugang oder ohne Suchordner zeigt der Dialog: „Die Betreuung hat noch keine Nextcloud-Ordner freigegeben.“ Ist die Nextcloud nicht erreichbar, erscheint der Text aus `fehler_in_worten`.

- [ ] **Step 1: Failing tests**

```python
def test_dialog_zeigt_nur_freigegebene_ordner(client_kollegin, nc_zugang, suchordner): ...
@pytest.mark.parametrize("pfad", ["../Personal", "/Personal", "Kollegium/../../Personal"])
def test_ausbruch_aus_ordner_verboten(client_kollegin, suchordner, pfad): ...  # 403
def test_unterordner_aus_wenn_abgeschaltet(...): ...
def test_verknuepfen_erzeugt_anhang_mit_weblink(client_kollegin, suchordner, monkeypatch): ...
def test_dialog_ohne_ordner_freundlicher_hinweis(client_kollegin): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Nextcloud-Dateien aus freigegebenen Ordnern verknüpfen"`

---

### Task 10: Suche

**Files:**
- Rewrite: `suche/dienste.py`, `suche/views.py`, `suche/urls.py` (Namespace `suche`); alte Inhalte entfernen
- Create: `vorlagen/suche/{ergebnisse,_vorschlaege}.html`
- Test: `tests/test_suche.py`

**Interfaces:**
- Consumes: `sichtbare_seiten`, `Anhang`, `NextcloudDatei`, `Seite.suchvektor`
- Produces:
  - `suche.dienste.Treffer(art: "seite"|"anhang"|"datei", titel, auszug_html, url, bereich: str, siegel: bool)`
  - `suche.dienste.suchen(nutzer, begriff: str, grenze: int = 30) -> list[Treffer]`: Seiten zuerst, dann Dateien. Der Auszug kommt aus `ts_headline`, Rang und Gewichte sind Titel A, Schlagworte A, Inhalt B, Anhangstext C.
  - `suche.dienste.vorschlaege(nutzer, anfang: str, grenze: int = 8) -> list[Treffer]` mit Präfixsuche (`to_tsquery('german', '<wort>:*')`, Eingabe vorher bereinigen)
  - `suche.dienste.quellen_registrieren(fn: Callable[[Nutzer, str, int], list[Treffer]])` für Zusatzfunktionen (Task 12)
  - URL-Namen `suche:ergebnisse` (`/suche/?q=`) und `suche:vorschlaege` (HTMX)
  - Der Suchvektor einer Seite wird bei jedem Speichern, Hochladen oder Entfernen von Anhängen neu berechnet (in `seiten.dienste` bzw. `seiten.anhaenge`).

Ein Anhangstreffer verweist auf seine Seite, nur wenn diese sichtbar ist. Nextcloud-Dateitreffer zeigen den Ordnernamen und öffnen per Weblink. Bei leerer Suche erscheint ein freundlicher Leerzustand mit Beispielbegriffen aus den häufigsten Schlagworten.

- [ ] **Step 1: Failing tests**

```python
def test_findet_seite_ueber_flexion(kollegin): ...  # Seite "Märchen" findet "Märchens"
def test_findet_text_im_anhang_und_zeigt_seite(kollegin): ...
def test_findet_nextcloud_datei(kollegin, suchordner): ...
def test_nur_betreuung_seite_nicht_in_treffern(kollegin, betreuung): ...
def test_papierkorb_nicht_in_treffern(kollegin): ...
def test_vorschlaege_mit_praefix(kollegin): ...  # "Märch" → Märchen
def test_sonderzeichen_brechen_nichts(client_kollegin): ...  # q="a & | ! :*(" → 200
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Eine Suche über Seiten, Anhänge und Nextcloud-Ordner"`

---

### Task 11: Anmeldung mit Nextcloud (OIDC)

**Files:**
- Rewrite: `kern/oidc.py` (liest `konfig.oidc()`), `kern/models.py` (`OIDCIdentitaet(nutzer FK, issuer, subject)`, unique (issuer, subject)), Migration
- Modify: `kern/urls.py`, `vorlagen/anmeldung/anmelden.html`, `vorlagen/anmeldung/konto.html`
- Test: `tests/test_oidc.py`

**Interfaces:**
- Produces: URL-Namen `kern:oidc_anmelden` (`/anmelden/nextcloud`), `kern:oidc_callback` (`/anmelden/nextcloud/callback`, Pfad unverändert wegen registrierter Redirect-URI), `kern:oidc_verbinden` (POST, angemeldet). `kern.oidc.redirect_uri() -> str` gibt `OEFFENTLICHE_URL + "/anmelden/nextcloud/callback"` zurück.
- Verhalten:
  - Erste Anmeldung mit unbekanntem `(iss, sub)` → neues Konto als Kollegium (E-Mail aus dem Claim `email`, Anzeigename aus `name`). Gibt es schon ein **lokales Konto mit derselben E-Mail**, wird es **nicht** übernommen. Stattdessen erscheint: „Zu dieser E-Mail-Adresse gibt es schon ein Konto. Melde dich einmal mit Passwort an und verbinde es unter ‚Mein Konto‘ mit der Nextcloud.“
  - `verbinden`: Die angemeldete Person durchläuft den Ablauf mit `verknuepfen=True`; danach gehört die Identität zu ihrem Konto. Läuft der Ablauf für eine Betreuungsperson, setzt der Callback `Einstellungen.oidc_geprueft_am` und `oidc_gruppen_verfuegbar = "groups" in claims`.
  - Ist `oidc_gruppe` gesetzt: Zutritt nur, wenn `oidc_gruppe in claims.get("groups", [])`. Sonst erscheint „Dein Nextcloud-Konto gehört nicht zur Gruppe ‚{gruppe}‘. Wende dich an die Betreuung.“ Fehlt der Claim ganz: „Die Nextcloud meldet keine Gruppen. Die Betreuung muss die Gruppenbeschränkung prüfen.“
  - Deaktivierte Konten werden abgewiesen.
  - Die Prüfungen von Issuer, Nonce und PKCE bleiben wie im bisherigen Code.
  - Ist die Nextcloud nicht erreichbar (Discovery schlägt fehl), führt das zurück zur Anmeldeseite mit Hinweis, und die Passwortanmeldung ist aufgeklappt.

- [ ] **Step 1: Failing tests** (authlib-Client mit monkeypatch, Claims vorgeben)

```python
def test_neue_person_wird_kollegium(client, db, oidc_fake): ...
def test_gleiche_email_wird_nicht_uebernommen(client, kollegin, oidc_fake): ...
def test_verbinden_verknuepft_eigenes_konto(client_betreuung, betreuung, oidc_fake): ...  # + oidc_geprueft_am gesetzt
def test_gruppe_erforderlich(client, db, oidc_fake): ...
def test_fehlender_gruppenclaim_klare_meldung(client, db, oidc_fake): ...
def test_nextcloud_down_fuehrt_zur_passwortanmeldung(client, db, monkeypatch): ...
def test_deaktiviertes_konto_abgewiesen(client, kollegin, oidc_fake): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Anmeldung mit Nextcloud ohne stille Kontoübernahme"`

---

### Task 12: Zusatzfunktionen-Mechanismus

**Files:**
- Create: `kern/zusatz.py`
- Modify: `kern/kontext.py` (`zusatz_kacheln`), `suche/dienste.py` (aktive Quellen)
- Test: `tests/test_zusatz.py`

**Interfaces:**
- Produces:
  - `Kachel(titel: str, url_name: str, farbe: Literal["pfirsich","mint","himmel","vanille"], symbol: str)`
  - `Zusatzfunktion(schluessel: str, name: str, beschreibung: str, kachel: Kachel | None = None, navigation: list[tuple[str, str]] = (), suchquelle: Callable | None = None)`
  - `registrieren(z: Zusatzfunktion) -> None` (aufgerufen in `AppConfig.ready()` der jeweiligen App), `alle() -> list[Zusatzfunktion]`, `ist_an(schluessel) -> bool` (aus `Einstellungen.zusatzfunktionen`), `aktive() -> list[Zusatzfunktion]`, `schalten(schluessel, an: bool) -> None`
  - Decorator `zusatz_noetig(schluessel)` für Views: 404, wenn die Funktion aus ist

In diesem Plan wird keine echte Zusatzfunktion registriert. Die Tests registrieren eine Testfunktion.

- [ ] **Step 1: Failing tests**

```python
def test_aus_ist_unsichtbar(client_kollegin, test_zusatz): ...  # keine Kachel, View 404, keine Suchtreffer
def test_an_zeigt_kachel_und_treffer(client_kollegin, test_zusatz): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Schalter für Zusatzfunktionen"`

---

### Task 13: Verwaltung – Einrichtungs-Checkliste und Nextcloud

**Files:**
- Create: `verwaltung/checkliste.py`, `verwaltung/views.py`, `verwaltung/formulare.py`, `verwaltung/urls.py` (Namespace `verwaltung`, Präfix `/verwaltung/`), `vorlagen/verwaltung/{basis,start,schule,nextcloud,anmeldung,ordner,_ordnerbaum}.html`
- Test: `tests/test_verwaltung_einrichtung.py`

**Interfaces:**
- Consumes: `Einstellungen`, `konfig.*`, `client.verbindung_pruefen`, `client.auflisten`, `Suchordner`, `oidc.redirect_uri`
- Produces:
  - `checkliste.schritte(nutzer) -> list[Schritt]` mit `Schritt(schluessel, titel, erledigt: bool, uebersprungen: bool, url_name)` in der Reihenfolge:
    1. `schule` – erledigt, wenn ein Schulname gesetzt ist
    2. `nextcloud` – erledigt, wenn `nextcloud_geprueft_am` gesetzt ist und ein Zugang besteht
    3. `anmeldung` – erledigt, wenn `konfig.oidc()` gesetzt ist und das eigene Konto eine `OIDCIdentitaet` hat
    4. `ordner` – erledigt, wenn es mindestens einen Suchordner gibt
  - `checkliste.ueberspringen(schluessel)`
  - URL-Namen `verwaltung:start`, `verwaltung:schule`, `verwaltung:nextcloud` (+ POST `…/testen`), `verwaltung:anmeldung`, `verwaltung:ordner` (+ `…/baum?pfad=` HTMX, `…/<id>/aktualisieren` setzt `sofort`, `…/<id>/entfernen`)
  - Zugriff nur für `ist_betreuung`, sonst 403 mit freundlicher Seite.

Die Startseite der Verwaltung entspricht dem Entwurf (rechte Hälfte von `seite-und-verwaltung.html`):
- „Fast geschafft! 🎉 Noch N Schritte …“, die Schritte nummeriert mit Häkchen
- sind alle erledigt, steht stattdessen „Alles eingerichtet“ und die Checkliste klappt zu

Formulare:
- Felder aus `konfig.von_plattform()` sind gesperrt und mit „von der Schulplattform gesetzt“ beschriftet.
- Passwortfelder werden nie vorausgefüllt; leer lassen heißt „unverändert“.
- Bei `geheimnis_fehlt()` erscheint der Hinweis „Bitte App-Passwort neu eintragen“.

Seite „Anmeldung“:
- zeigt die Redirect-URI mit Kopierknopf und eine nummerierte Anleitung für die Nextcloud-App „OpenID Connect Provider“ (Client anlegen, Typ vertraulich, Redirect-URI einfügen, Client-ID/-Geheimnis hier eintragen)
- Die Oberfläche fragt die Nextcloud-Adresse ab und leitet daraus Issuer und Discovery-URL ab (`<url>` bzw. `<url>/index.php/apps/oidc/openid-configuration`). Unter „Erweitert“ lassen sich beide abweichend eintragen.
- Abschluss: Knopf „Mein Konto mit Nextcloud verbinden und testen“ (`kern:oidc_verbinden`)
- Gruppenfeld: deaktiviert mit Hinweis, solange `oidc_gruppen_verfuegbar` nicht wahr ist

Ordner:
- Baum aus `client.auflisten` (nur Ordner), dazu Hinweis: „Dateien in freigegebenen Ordnern kann das ganze Kollegium finden.“
- Liste der Ordner mit Dateizahl, letzter Prüfung, Fehler (in Worten) und „Jetzt aktualisieren“

- [ ] **Step 1: Failing tests**

```python
def test_kollegium_kommt_nicht_in_verwaltung(client_kollegin): ...  # 403
def test_checkliste_frisch(client_betreuung): ...  # 4 offene Schritte, "Fast geschafft" bzw. "Noch 4 Schritte"
def test_schritt_ueberspringen(client_betreuung): ...
def test_nextcloud_speichern_und_testen(client_betreuung, monkeypatch): ...  # Passwort verschlüsselt gespeichert, geprueft_am gesetzt
def test_nextcloud_test_fehler_in_worten(client_betreuung, monkeypatch): ...
def test_plattformwerte_gesperrt(client_betreuung, settings): ...  # Feld disabled, POST ändert nichts
def test_passwort_leer_heisst_unveraendert(client_betreuung): ...
def test_anmeldung_leitet_issuer_ab(client_betreuung): ...
def test_ordner_hinzufuegen_und_sofort(client_betreuung, nc_zugang, monkeypatch): ...
def test_kein_jargon_in_verwaltung(client_betreuung): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Verwaltung: Einrichtung mit Checkliste und Nextcloud"`

---

### Task 14: Verwaltung – Personen, Listen, Zusatzfunktionen, Papierkorb

**Files:**
- Modify: `verwaltung/views.py`, `verwaltung/urls.py`, `verwaltung/formulare.py`
- Create: `vorlagen/verwaltung/{personen,person_neu,bereiche,gremien,vorlagen,zusatz,papierkorb}.html`
- Test: `tests/test_verwaltung_pflege.py`

**Interfaces:**
- Consumes: `Nutzer`, `Bereich`, `Gremium`, `Vorlage`, `zusatz.*`, `seiten.dienste.{aus_papierkorb,endgueltig_loeschen}`
- Produces: URL-Namen `verwaltung:personen`, `verwaltung:person_neu`, `verwaltung:person_rolle` (POST), `verwaltung:person_aktiv` (POST), `verwaltung:bereiche`, `verwaltung:gremien`, `verwaltung:vorlagen`, `verwaltung:zusatz`, `verwaltung:papierkorb`

Personen:
- Die Liste zeigt Name, E-Mail, „mit Nextcloud verbunden“ und Rolle (Kollegium/Betreuung).
- Anzeige oben: „Kollegium: alle mit Schulkonto · N Personen“.
- Die letzte aktive Betreuungsperson kann weder zurückgestuft noch deaktiviert werden. Meldung: „Es muss mindestens eine Person die Betreuung übernehmen.“
- Ein lokales Konto anlegen verschickt eine Mail mit einem Link zum Setzen des Passworts (Django-Token, kein Passwort im Klartext).

Listen:
- Bereiche, Gremien und Vorlagen lassen sich anlegen, umbenennen, sortieren (Hoch/Runter-Knöpfe) und löschen.
- Ein Bereich in Benutzung wird gelöscht, die Seiten bleiben ohne Bereich. Vorher fragt die App nach: „N Seiten verlieren ihren Bereich“.
- Ein Gremium in Benutzung lässt sich nicht löschen. Meldung: „Wird von N Beschlüssen verwendet.“
- Vorlagen werden mit demselben Editor bearbeitet wie Seiten.

Weitere Bereiche:
- Zusatzfunktionen: eine Liste aus `zusatz.alle()` mit Schalter und Beschreibung. Ist die Liste leer: „Noch keine Zusatzfunktionen installiert.“
- Papierkorb: gelöschte Seiten mit Datum und Person, „Wiederherstellen“ und „Endgültig löschen“ (mit Nachfrage).

- [ ] **Step 1: Failing tests**

```python
def test_rolle_umschalten(client_betreuung, kollegin): ...
def test_letzte_betreuung_bleibt(client_betreuung, betreuung): ...
def test_lokales_konto_bekommt_einladungsmail(client_betreuung, mailoutbox): ...
def test_bereich_loeschen_seiten_bleiben(client_betreuung, kollegin): ...
def test_gremium_in_benutzung_meldung(client_betreuung, kollegin): ...
def test_zusatz_schalten(client_betreuung, test_zusatz): ...
def test_papierkorb_wiederherstellen_und_endgueltig(client_betreuung, kollegin): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Verwaltung: Personen, Listen, Zusatzfunktionen, Papierkorb"`

---

### Task 15: Startseite und Dateiübersicht

**Files:**
- Create: `kern/views.py` (`startseite`), `vorlagen/start.html`, `nextcloud/views.py` (+ `uebersicht`), `vorlagen/nextcloud/uebersicht.html`
- Test: `tests/test_startseite.py`

**Interfaces:**
- Consumes: `sichtbare_seiten`, `beschluesse.stand_fuer`, `zusatz.aktive`, `Suchordner`, `NextcloudDatei`
- Produces: URL-Namen `kern:startseite` (`/`) und `nextcloud:uebersicht` (`/dateien/`)

Aufbau wie in Entwurf A:
- „Hallo {vorname}! 👋“, darunter „Was möchtest du heute nachschlagen?“
- großes Suchfeld mit Fokus und Vorschlägen (`suche:vorschlaege`)
- Kacheln: Neue Seite (Pfirsich), Beschlüsse (Mint), Bereiche (Himmel), Dateien (Vanille; nur wenn es Suchordner gibt), dahinter die Kacheln aktiver Zusatzfunktionen
- „Zuletzt geändert“: die 8 zuletzt geänderten sichtbaren Seiten mit Siegel-Pille bzw. relativer Zeit („gestern“, „vor 3 Tagen“)

Gibt es noch keine Seite, ersetzt eine Karte die Liste: „Hier ist noch alles leer. Leg die erste Seite an – zum Beispiel euer Hausaufgabenkonzept.“ mit Knopf. Für die Betreuung kommt ein Hinweis auf die Checkliste dazu, solange sie nicht erledigt ist.

Die Dateiübersicht zeigt die freigegebenen Ordner mit den zuletzt geänderten Dateien (Weblinks) und ein Suchfeld, das auf Dateien eingeschränkt ist (`/suche/?q=&nur=dateien`; `suchen()` bekommt dafür den Parameter `nur: str | None`).

- [ ] **Step 1: Failing tests**

```python
def test_begruessung_mit_vorname(client_kollegin): ...  # "Hallo Anna!"
def test_leerzustand(client_kollegin): ...
def test_betreuung_sieht_checklistenhinweis(client_betreuung): ...
def test_zuletzt_geaendert_mit_siegel(client_kollegin, kollegin): ...
def test_dateikachel_nur_mit_ordnern(client_kollegin, suchordner): ...
def test_kein_jargon_auf_startseite(client_kollegin): ...
```

- [ ] **Step 2–4:** FAIL → implementieren → PASS
- [ ] **Step 5: Commit** – `"Startseite im Pausenhof-Look"`

---

### Task 16: Doku, Betrieb, Abnahme im Browser

**Files:**
- Rewrite: `README.md` (kurz: was die App ist, Installation über die Schulplattform und standalone, Entwicklung und Tests, **Umstieg von der alten Version:** Datenbank sichern, dann leere Datenbank verwenden – standalone `docker-compose down` + Volume `pgdaten` entfernen, auf der Plattform Datenbank neu anlegen; `platform_migrate`; `admin_anlegen`). Der Abschnitt zwischen `<!-- schulplattform:installation -->`-Markern bleibt als Marker erhalten.
- Create: `BETREUUNG.md`. Anleitung in Alltagssprache für die betreuende Person: die Checkliste Schritt für Schritt, mit den Nextcloud-Klickwegen für App-Passwort und OIDC-Client.
- Rewrite: `.env.example` (nur noch gültige Variablen, inkl. `SW_ANHANG_MAX_MB`, `SW_HINTERGRUND`), `docker-compose.yml`-Kommentare
- Test: `tests/test_doku.py`

- [ ] **Step 1: Test** – Jede in `schulwissen/einstellungen.py` gelesene `SW_*`-Variable steht in `.env.example`, und `README.md` verweist auf keine gelöschte Datei (alle relativen Markdown-Links existieren).
- [ ] **Step 2: FAIL → schreiben → PASS**
- [ ] **Step 3: Gesamtlauf** – `$T pytest -v && $T ruff check .` → alles grün
- [ ] **Step 4: Frische Installation durchspielen** – Volumes leer, `docker-compose build`, `docker-compose run --rm app python manage.py platform_migrate`, `docker-compose up -d`, `docker-compose exec app python manage.py admin_anlegen test@example.org`. Dann im Browser bei 390 px und 1440 px: anmelden, die Checkliste ohne Nextcloud durch Überspringen bis „Alles eingerichtet“, eine Seite aus der Vorlage „Ablauf“ anlegen, PDF anhängen, über die Suche wiederfinden, Beschluss eintragen, Seite ändern (Siegel zeigt „seit dem Beschluss geändert“), Verlauf wiederherstellen, löschen und aus dem Papierkorb holen. Bildschirmfotos nach `docs/screenshots/` (neu).
- [ ] **Step 5: Commit** – `"Doku für Betreuung und Umstieg"`

---

### Task 17: Prüfskripte der Schulplattform anpassen (Repository `/home/emrichschule/schulplattform`)

**Files (im Plattform-Repo):**
- Modify: `scripts/schulwissen_fixture.py`, `scripts/verify_schulwissen_restore_http.py`, `scripts/verify_pilot_restore.py`, `scripts/check_schulwissen_runtime.py`, `scripts/verify_schulwissen_standalone.py` (wo nötig)

**Interfaces:**
- Consumes: `kern.models.Nutzer` (Tabelle `kern_nutzer`, Spalte `ist_betreuung`), `seiten.models.{Seite, Anhang}`, `seiten.dienste.anlegen`, `kern.health`, `kern.proxy`

Anpassungen:
- **Fixture:** erzeugt eine Betreuungsperson, zwei Kollegiumskonten, eine Seite mit `nur_betreuung=True` und einen Upload-Anhang. Die HTTP-Prüfung erwartet: eine Person aus dem Kollegium bekommt für diese Seite 404, die Betreuung 200.
- **`verify_pilot_restore`:** fragt `SELECT id,email,ist_betreuung FROM kern_nutzer …` statt Gruppen ab.
- **`check_schulwissen_runtime`:** die Prüfung von `kern.export_limit` entfällt (es gibt keine PDF-Exporte mehr).

- [ ] **Step 1:** Skripte lesen und jede Stelle mit alten Namen auflisten (`grep -n "ROLLE_\|Dokument\|Zugangsregel\|kern_nutzer_groups\|export_limit" scripts/*`)
- [ ] **Step 2:** Anpassen
- [ ] **Step 3:** Die Standalone- und Restore-Prüfung der Plattform gegen ein lokal gebautes Image ausführen (Befehle laut `scripts/verify_schulwissen_standalone.py --help` bzw. `UPGRADE.md`). Erwartet: alle Prüfungen bestehen.
- [ ] **Step 4: Commit im Plattform-Repo** – `"Prüfskripte an Schulwissen-Neuaufbau angepasst"` (kein Release; das veröffentlicht die Betreuung)
