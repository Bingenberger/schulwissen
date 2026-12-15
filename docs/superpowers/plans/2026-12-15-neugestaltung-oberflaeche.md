# Neugestaltung der Oberfläche – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Schulwissen bekommt Entwurf A, also eine Lesespalte mit Randspalte, eine Kopfleiste mit Hauptbereichen und die Schrift Nunito. Die Oberfläche nutzt die Bildschirmbreite, wird leichter und ruhiger, und Knöpfe überschneiden sich nie.

**Architecture:**
- `basis.html` bekommt zwei Grundformen:
  - Standard „mit Randspalte“: Block `rand`, Raster `.raster`.
  - „volle Breite“: Block `form` liefert `breit`.
- Eine neue Kontextvariable `hauptnavigation` füttert die Kopfleiste.
- `pausenhof.css` wird in Tokens, Schrift, Knöpfen und Layout überarbeitet. Danach werden die Vorlagen gruppenweise auf das Raster umgestellt.
- Eine Playwright-Abnahme unter `werkzeuge/abnahme/` prüft die Seiten auf Überlappung, waagerechtes Scrollen und Konsolenfehler und macht die Bildschirmfotos.

**Tech Stack:**
- Django 5.2 (Vorlagen in `vorlagen/`)
- handgeschriebenes CSS (`dateien/pausenhof.css`)
- HTMX und Alpine.js
- Nunito als woff2 (OFL)
- pytest-django
- Playwright (Node) für die Abnahme

**Spec:** `docs/superpowers/specs/2026-12-15-neugestaltung-oberflaeche-design.md`

## Global Constraints

- **Ausgangspunkt:** ein eigener Zweig `neugestaltung` von `main`, nachdem `vorschau-suchgruppen` übernommen ist.
- **Schrift Nunito, selbst ausgeliefert:**
  - Dateien unter `dateien/schrift/` (`nunito-latin-wght-normal.woff2`, `nunito-latin-ext-wght-normal.woff2`, `nunito-latin-wght-italic.woff2`) plus `OFL.txt`.
  - Quelle: `@fontsource-variable/nunito@5.3.0`, liegt lokal unter `/home/emrichschule/abgen/node_modules/.pnpm/@fontsource-variable+nunito@5.3.0/node_modules/@fontsource-variable/nunito/` (`files/` und `LICENSE`).
  - Einbindung mit `font-display: swap`. Kein Abruf von fremden Servern.
- **Schriftstärken:**
  - Fließtext 400.
  - Überschriften, Knöpfe und Marke 650.
  - Kleine Abschnittsüberschriften in der Randspalte 650, in Großbuchstaben, mit Sperrung.
  - In `pausenhof.css` kommen `font-weight: 700` und `800` nicht mehr vor.
- **Maße:**
  - Gesamtbreite höchstens `77.5rem` (1240 px).
  - Lesespalte höchstens `47.5rem` (760 px).
  - Randspalte `18.75rem` (300 px).
  - Spaltenabstand `3rem`.
  - Zwei Spalten ab `64rem` Fensterbreite, darunter eine.
- **Flach:**
  - Karten und Knöpfe ohne „Kante“ (kein `box-shadow` als Unterkante).
  - Rahmen höchstens `1px solid var(--linie)`. Neue Farbe `--linie: #eadccd`.
- **Knopfgruppen:**
  - Immer in `.knopfreihe` (Flex, `flex-wrap: wrap`, `gap: .5rem`).
  - Zwei Knöpfe stehen nie ohne Lücke unter- oder nebeneinander.
- **Farben bleiben:** `--grund`, `--text`, `--koralle`, `--pfirsich`, `--mint`, `--himmel`, `--vanille`, `--leise`, `--koralle-text`. Kontraste WCAG AA.
- **Bereichsfarben:**
  - Kleine Punkte `.farbpunkt--<farbe>` in der Reihenfolge `pfirsich, mint, himmel, vanille` (wie `{% cycle %}` heute).
  - Keine Modelländerung.
- **Inhalt der Kopfleiste**, für Angemeldete in dieser Reihenfolge:
  - Start (`start`), Bereiche (`seiten:bereiche`), Beschlüsse (`seiten:beschluesse`)
  - Dateien (`nextcloud:uebersicht`, nur wenn `Suchordner` existiert)
  - danach `zusatz_navigation`
  - dann Suche und Personenmenü
  - Anmelde- und Passwortseiten: nur die Marke.
- **Handy:**
  - Die Hauptnavigation steckt in `<details class="kopf__menue">` mit `<summary>` „Menü“ (☰). Sie funktioniert ohne JS.
  - Statt des Suchfelds gibt es einen Lupen-Link zu `suche:ergebnisse`.
  - Die Hauptaktion steht unter dem Titel.
- **Ohne Randspalte, volle Breite:**
  - Arbeitsplan-Übersichten, -Tabellen, Kompetenzauswahl und Vergleiche
  - Verlauf, Konflikt, Stand
  - Dateiübersicht, Suchergebnisse
- **Druck:** `arbeitsplan/drucken.html` und `@media print` bleiben, wie sie aussehen. Kopfleiste und Randspalte werden im Druck ausgeblendet.
- **Nicht-Ziele:**
  - keine neuen Funktionen
  - keine geänderten Abläufe
  - keine neuen Texte außer kurzen Beschriftungen der neuen Anordnung
  - Du-Form mit kleinem „du“
- **Technik:**
  - Keine Inline-Styles, keine Inline-Skripte.
  - Ohne JavaScript bleibt alles bedienbar.
  - `pausenhof.css` bleibt die einzige CSS-Datei (`test_nur_pausenhof_css_und_favicon_in_pausenfarbe`).
- **Tests:**
  - Bestehende Tests werden nur angepasst, wo sich ausschließlich die Anordnung ändert.
  - Eine geprüfte Aussage (Link, Text, Recht) bleibt geprüft.
- **Werkzeuge und Commits:**
  - Nur `ruff check .`, nie `ruff format`.
  - Test-Befehl: `$T` = `SW_DEBUG=true SW_SECRET_KEY=nur-fuer-tests SW_HINTERGRUND=false SW_DATABASE_URL=postgresql://schulwissen:test@127.0.0.1:55432/schulwissen .venv/bin/pytest`
  - Commit-Trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`

## Review Focus

1. **Lange Wörter und Titel:** Deutsche Komposita wie „Schuleingangsphasenkonzept“ und lange Dateinamen dürfen in der 300-px-Randspalte und bei 390 px nicht über den Rand laufen (`overflow-wrap: anywhere` in Rand, Listen und Kopf). Wird in Task 7 mit einer Testseite geprüft.
2. **Viele Einträge in der Kopfleiste:** Kopfleiste bei 1280 px mit Nextcloud und Arbeitsplänen aktiv (sechs Einträge plus Suche plus Profil): Nichts darf überlappen. Zwischen 64rem und ca. 80rem darf die Suche schmaler werden. Task 2 testet das Markup, Task 7 prüft im Browser bei 1280 px.
3. **Ohne JavaScript:**
   - Das ☰-Menü öffnet sich (details).
   - Formulare in der Randspalte, also Hochladen und „Aus der Nextcloud“, senden normal ab.
   - Task 2 und Task 4 prüfen das Markup (kein `x-`-Zwang für Sichtbarkeit), Task 7 prüft im Browser mit `javaScriptEnabled: false`.
4. **Randspalte am Handy unter dem Inhalt:**
   - Die Hauptaktion muss oberhalb des Textes erreichbar bleiben.
   - Die Lesereihenfolge (DOM) ist Inhalt → Rand, damit Screenreader und Tab-Reihenfolge stimmen.
   - Task 4 testet, dass „Bearbeiten“ im DOM vor dem Seitentext steht und dass das Rand-Element nach dem Inhalt kommt.
5. **Druck einer normalen Seite:**
   - Kopfleiste, ☰ und Randspalte sind im Druck verborgen.
   - Der Seitentext füllt die Breite.
   - Task 1 prüft die CSS-Regel textlich, Task 7 erzeugt ein Druck-PDF (`page.pdf`) einer Seite und eines Arbeitsplans und schaut es an.

---

### Task 1: Schrift, Gestaltungsgrundlagen und Raster

**Files:**
- Create:
  - `dateien/schrift/nunito-latin-wght-normal.woff2`
  - `dateien/schrift/nunito-latin-ext-wght-normal.woff2`
  - `dateien/schrift/nunito-latin-wght-italic.woff2`
  - `dateien/schrift/OFL.txt` (aus `LICENSE` des Pakets)
- Modify:
  - `dateien/pausenhof.css`: Tokens, `@font-face`, Grundlagen, Knöpfe, Karten, Kacheln, Raster, Druck
  - `vorlagen/basis.html`: Raster-Blöcke, Preload der Schrift
- Test: `tests/test_gestaltung.py` (neu), `tests/test_oberflaeche.py` (Bausteinliste anpassen)

**Interfaces:**
- Produces:
  - **Blöcke in `basis.html`:**
    - `{% block form %}rand{% endblock %}` mit den Werten `rand` und `breit`
    - `{% block inhalt %}` (Hauptspalte)
    - `{% block rand %}{% endblock %}` (Randspalte; leer heißt, es gibt kein `<aside>`)
  - **`<main id="inhalt">`:**
    - enthält bei `form=rand` mit nicht leerem Rand `<div class="raster"><div class="raster__haupt">…inhalt…</div><aside class="raster__rand" aria-label="Seitenleiste">…rand…</aside></div>`
    - bei `breit` oder leerem Rand nur `<div class="raster raster--breit"><div class="raster__haupt">…</div></div>`
    - Der Block `hauptklasse` bleibt für Sonderfälle wie die Anmeldung.
  - **CSS-Klassen:**
    - Raster: `.raster`, `.raster__haupt`, `.raster__rand`, `.raster--breit`
    - Lesespalte: `.lesespalte` (max. 47.5rem)
    - Randspalte: `.rand-abschnitt` mit `.rand-abschnitt__titel` (kleine Abschnittsüberschrift)
    - Knöpfe: `.knopfreihe`, `.knopf`, `.knopf-zweit`
    - `.liste-ruhig` (Liste mit Trennlinien, Zeilen `.liste-ruhig__zeile`, Nebenangaben `.liste-ruhig__neben`)
    - `.farbpunkt` und `.farbpunkt--pfirsich|mint|himmel|vanille`
    - `.titelzeile` (Titel links, `.knopfreihe` rechts, umbrechend)
  - **Token:** `--linie`, `--breite-gesamt: 77.5rem`, `--breite-lesen: 47.5rem`, `--breite-rand: 18.75rem`
  - **Schrift:** `--schrift: "Nunito", system-ui, …`

- [ ] **Step 1: Fehlende Tests schreiben** (`tests/test_gestaltung.py`)

```python
CSS = (settings.BASIS / "dateien" / "pausenhof.css").read_text()

def test_nunito_selbst_ausgeliefert():
    assert '@font-face' in CSS and '"Nunito"' in CSS and "font-display: swap" in CSS
    for name in ("nunito-latin-wght-normal.woff2", "nunito-latin-ext-wght-normal.woff2",
                 "nunito-latin-wght-italic.woff2", "OFL.txt"):
        assert (settings.BASIS / "dateien" / "schrift" / name).exists()
    assert "fonts.googleapis" not in CSS and "http" not in CSS.split("@font-face", 1)[1].split("}")[0]

def test_keine_schweren_schriftstaerken():
    assert not re.search(r"font-weight:\s*(700|800|bold)", CSS)

def test_raster_masse():
    for wert in ("--breite-gesamt: 77.5rem", "--breite-lesen: 47.5rem", "--breite-rand: 18.75rem",
                 "--linie: #eadccd", ".raster__rand", ".knopfreihe", ".farbpunkt--vanille"):
        assert wert in CSS

def test_druck_blendet_kopf_und_rand_aus():
    druck = CSS.split("@media print", 1)[1]
    assert ".kopf" in druck and ".raster__rand" in druck and "display: none" in druck

def test_seite_mit_rand_hat_aside(client_kollegin, seite):  # seite: vorhandene Fixture
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert 'class="raster"' in html and '<aside class="raster__rand"' in html

def test_breite_form_ohne_aside(client_kollegin):
    html = client_kollegin.get(reverse("suche:ergebnisse") + "?q=x").content.decode()
    assert "raster--breit" in html and "raster__rand" not in html

def test_schrift_wird_vorgeladen(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert 'rel="preload"' in html and "nunito-latin-wght-normal.woff2" in html
```

(`test_seite_mit_rand_hat_aside` wird erst in Task 4 grün. Er wird hier mit `@pytest.mark.xfail(strict=True, reason="Task 4")` angelegt, und Task 4 entfernt die Markierung.)

- [ ] **Step 2:** `$T tests/test_gestaltung.py -q` muss fehlschlagen, wegen fehlender Dateien und Regeln.
- [ ] **Step 3: Schrift kopieren** (drei woff2 und die LICENSE als `OFL.txt`).
  - `@font-face` für normal (latin und latin-ext, jeweils mit `unicode-range` aus `wght.css` des Pakets) und kursiv (latin).
  - `font-weight: 200 1000`, `font-display: swap`.
  - In `basis.html`: `<link rel="preload" href="{% static 'schrift/nunito-latin-wght-normal.woff2' %}" as="font" type="font/woff2" crossorigin>`.
- [ ] **Step 4: `pausenhof.css` überarbeiten:**
  - Tokens wie in den Global Constraints. Alle 700/800 werden 650, Fließtext 400.
  - `.knopf` und `.knopf-zweit` flach: Radius `10px`, `padding: .5rem .9rem`, Koralle mit `--text` darauf bzw. Weiß mit `1px var(--linie)`, Fokusring bleibt.
  - `.karte` flach mit `1px var(--linie)`.
  - Kanten-Tokens (`--*-kante`) entfernen, soweit nicht mehr benutzt.
  - Neues Raster: `.raster` mit `max-width: var(--breite-gesamt)`, Grid ab `64rem`: `minmax(0,1fr) var(--breite-rand)`, `gap: 3rem`.
  - `.raster__rand` ab 64rem mit `border-left: 1px solid var(--linie); padding-left: 1.75rem`, darunter `border-top`.
  - `.rahmen` (Kopf) auf `--breite-gesamt`. `.seite` und `.verwaltung` verlieren ihre 46rem-Grenze; `.lesespalte` übernimmt sie.
  - `overflow-wrap: anywhere` für `.raster__rand`, `.liste-ruhig`, Titel.
  - Druckregeln ergänzen.
  - `.kachel` bleibt vorerst erhalten (Task 3 nutzt sie nicht mehr; Task 7 entfernt Reste).
  - `test_pausenhof_css_hat_farben_und_bausteine` anpassen:
    - Die Farbwerte bleiben.
    - `.kachel` wird durch `.farbpunkt` ersetzt.
    - `"14px"` bleibt nur, wenn noch genutzt; sonst die Zusicherung auf `--radius` umstellen.
- [ ] **Step 5: `basis.html`** bekommt die Blöcke `form` (Standard `breit`) und `rand` und die Raster-Hülle wie im Interfaces-Block.
  - Das `<aside>` wird nur bei `form == "rand"` ausgegeben, denn Django kann nicht prüfen, ob ein Block leer ist.
  - Vorlagen mit Randspalte setzen `{% block form %}rand{% endblock %}`.
  - Alle noch nicht umgestellten Vorlagen bleiben dadurch einspaltig (`breit`).
- [ ] **Step 6:**
  - `$T -q` und `ruff check .` müssen grün sein (bis auf den xfail).
  - Kurz im Browser schauen: Startseite und eine Seite bei 1440 und 390 px, kein waagerechtes Scrollen.
- [ ] **Step 7: Commit:** `"Gestaltung: Nunito, flache Knöpfe und Raster mit Randspalte"`

---

### Task 2: Kopfleiste mit Hauptbereichen

**Files:**
- Modify:
  - `kern/kontext.py`: `hauptnavigation`
  - `vorlagen/basis.html`: Kopf
  - `vorlagen/teile/marke.html` nur bei Bedarf
  - `dateien/pausenhof.css`: `.kopf`, `.kopf__nav`, `.kopf__menue`, `.kopf__lupe`
  - die Anmeldevorlagen `vorlagen/anmeldung/*.html`: nur Marke
- Test: `tests/test_kopfleiste.py` (neu)

**Interfaces:**
- Produces:
  - **Kontextvariable `hauptnavigation`:** `list[NavEintrag]`. Der Dataclass `NavEintrag(titel: str, url: str, aktiv: bool)` liegt in `kern/kontext.py`.
    - Nur für Angemeldete, sonst `[]`.
    - Reihenfolge: Start, Bereiche, Beschlüsse, Dateien (nur wenn `Suchordner.objects.exists()`), dann jeder Eintrag aus `zusatz_navigation`.
    - Die DB-Abfrage für Dateien läuft lazy und höchstens einmal je Anfrage.
  - **`aktiv`:**
    - Start bei `url_name == "start"`.
    - Bereiche bei `seiten:bereiche`, `seiten:bereich` und `seiten:ansehen`/`bearbeiten` einer Seite. Für Seiten genügt `bereiche|bereich`; Seiten markieren nichts.
    - Beschlüsse bei `seiten:beschluesse`.
    - Dateien bei `nextcloud:uebersicht`.
    - Zusatz, wenn `request.path` mit seiner URL beginnt.
  - Aktive Einträge bekommen `aria-current="page"`.

- [ ] **Step 1: Fehlende Tests**

```python
def test_reihenfolge_ohne_dateien(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    nav = html.split('<nav class="kopf__nav"', 1)[1].split("</nav>", 1)[0]
    titel = re.findall(r">([^<>]+)</a>", nav)
    assert titel == ["Start", "Bereiche", "Beschlüsse"]

def test_dateien_nur_mit_suchordner(client_kollegin, suchordner):
    assert ">Dateien</a>" in client_kollegin.get("/").content.decode().split('class="kopf__nav"')[1]

def test_zusatz_nach_dateien(client_kollegin, test_zusatz_an):  # vorhandene Zusatz-Fixture
    ...  # Titel der Zusatznavigation steht als letzter Eintrag

def test_aktiv_markiert(client_kollegin):
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert re.search(r'aria-current="page"[^>]*>Bereiche<|>Bereiche</a>', html)
    assert html.count('aria-current="page"') == 1

def test_menue_ohne_js(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert '<details class="kopf__menue"' in html and "<summary" in html
    assert 'class="kopf__lupe"' in html and reverse("suche:ergebnisse") in html

def test_anmeldung_nur_marke(client):
    html = client.get(reverse("kern:anmelden")).content.decode()
    assert "kopf__nav" not in html and "kopf__menue" not in html

def test_navigation_kostet_hoechstens_eine_abfrage(client_kollegin, django_assert_max_num_queries):
    ...  # Startseite vorher/nachher: Kopfleiste fügt ≤ 1 Abfrage hinzu
```

- [ ] **Step 2:** Die Tests müssen fehlschlagen.
- [ ] **Step 3: `hauptnavigation` in `kern/kontext.py`** (als `SimpleLazyObject` oder Liste mit lazy `Suchordner`-Prüfung).
  - Kopf in `basis.html`:
    - Marke
    - `<nav class="kopf__nav" aria-label="Hauptbereiche">` mit Links; ab 64rem sichtbar
    - `<details class="kopf__menue">`, nur unter 64rem sichtbar, darin dieselben Links
    - Suchfeld; unter 64rem ersetzt durch `<a class="kopf__lupe" href="{% url 'suche:ergebnisse' %}" aria-label="Suchen">`
    - Personenmenü
  - Die bisherige Ausgabe von `zusatz_navigation` als `.kopf__zusatz` entfällt, weil sie jetzt in `hauptnavigation` steckt.
  - Die Startseite zeigt die Kopfsuche weiterhin nicht (`kopf_suche` leer). Die Lupe bleibt.
- [ ] **Step 4:**
  - Die Anmeldevorlagen überschreiben `kopf` mit einem Kopf, der nur die Marke enthält (Block `kopf_nur_marke` oder direkt).
  - CSS: Bei schmaler Breite schrumpft das Suchfeld (`flex: 1 1 12rem; min-width: 0`). Die Navigation umbricht nicht, sondern wird bei < 64rem zum Menü.
- [ ] **Step 5:** `$T -q` und `ruff check .` müssen grün sein.
- [ ] **Step 6: Commit:** `"Kopfleiste: Hauptbereiche, Menü am Handy, Lupe"`

---

### Task 3: Startseite, Bereiche und Bereich

**Files:**
- Modify:
  - `kern/views.py` (`startseite`): Bereiche mit Anzahl und neueste Beschlüsse
  - `seiten/views.py` (`bereiche`, `bereich`, `beschluesse`): Zeilenbau in Dienst auslagern
  - `seiten/beschluesse.py`: `zeilen_fuer(nutzer, gremium=None) -> list[BeschlussZeile]`
  - `seiten/bereichsliste.py` (neu): `bereiche_mit_anzahl(nutzer) -> list[dict]`
  - Vorlagen: `vorlagen/start.html`, `vorlagen/seiten/bereiche.html`, `vorlagen/seiten/bereich.html`, `vorlagen/seiten/_seitenliste.html`, `vorlagen/seiten/_bereichsliste.html` (neu: Randspalten-Liste mit Farbpunkten)
- Test: `tests/test_startseite.py`, `tests/test_seiten_views.py` (Kachel-Zusicherungen umstellen), `tests/test_beschluesse.py`

**Interfaces:**
- Consumes: Raster-Blöcke und Klassen aus Task 1.
- Produces:
  - `seiten.beschluesse.zeilen_fuer(nutzer, gremium=None) -> list[erweiterung.BeschlussZeile]`: dieselbe Logik wie heute in `views.beschluesse`, absteigend sortiert. Die View nutzt sie.
  - `seiten.bereichsliste.bereiche_mit_anzahl(nutzer) -> list[{"bereich", "unter", "anzahl", "farbe"}]`
    - `farbe` reihum aus `("pfirsich","mint","himmel","vanille")`
    - Die View `bereiche` nutzt die Funktion, ebenso Start und Bereich.
  - `vorlagen/seiten/_bereichsliste.html` mit dem Parameter `aktuell` (Bereich-pk oder None): Liste von Links mit `.farbpunkt--{{ farbe }}` und Anzahl. Der aktuelle Bereich wird ausgelassen.

- [ ] **Step 1: Fehlende Tests**

```python
def test_start_rand_hat_neue_seite_bereiche_beschluesse(client_kollegin, bereich, beschluss):
    html = client_kollegin.get("/").content.decode()
    rand = html.split('<aside class="raster__rand"', 1)[1]
    assert reverse("seiten:neu") in rand and bereich.name in rand and "farbpunkt--" in rand
    assert beschluss.seite.titel in rand  # neueste Beschlüsse, höchstens 3

def test_start_ohne_kacheln(client_kollegin):
    assert 'class="kachel' not in client_kollegin.get("/").content.decode()

def test_zuletzt_geaendert_zeigt_bereich(client_kollegin, seite_in_bereich):
    html = client_kollegin.get("/").content.decode()
    assert seite_in_bereich.bereich.name in html.split("Zuletzt geändert", 1)[1]

def test_neueste_beschluesse_respektieren_sichtbarkeit(client_kollegin, beschluss_nur_betreuung):
    assert beschluss_nur_betreuung.seite.titel not in client_kollegin.get("/").content.decode()

def test_bereich_rand_neue_seite_hier_und_andere(client_kollegin, bereich, zweiter_bereich):
    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    rand = html.split('<aside class="raster__rand"', 1)[1]
    assert f"?bereich={bereich.pk}" in rand and zweiter_bereich.name in rand and bereich.name not in rand

def test_bereich_datum_vorn(client_kollegin, protokoll_mit_datum):
    ...  # <time> steht in der Zeile vor dem Titel

def test_beschluesse_view_unveraendert(client_kollegin, ...):  # vorhandene Tests in test_beschluesse.py bleiben grün
```

Die Fixtures, die es noch nicht gibt, entstehen in `tests/conftest.py` nach dem Muster der vorhandenen. Wie „Neue Seite hier“ den Bereich vorbelegt, steht in `seiten:neu` (Parameter prüfen; falls es keinen gibt, ist der Link ohne Vorbelegung, und dieser Test prüft nur den Link).

- [ ] **Step 2:** Die Tests müssen fehlschlagen.
- [ ] **Step 3: Dienste auslagern** (`zeilen_fuer`, `bereiche_mit_anzahl`). Die Views nutzen sie, und die bestehenden Tests bleiben grün.
- [ ] **Step 4: Vorlagen umbauen:**
  - **Startseite:**
    - Hauptspalte: Gruß, große Suche, Einrichtungshinweis, „Zuletzt geändert“ als `.liste-ruhig` mit Bereich und Zeit.
    - Rand: `.knopfreihe` mit „Neue Seite“, dann die Abschnitte „Bereiche“ (`_bereichsliste`), „Neueste Beschlüsse“ (≤ 3, Link „Alle Beschlüsse“) und Zusatzkacheln als Links im Abschnitt „Zusatzfunktionen“, falls vorhanden.
  - **Bereiche:** Die Übersicht wird zu einer Liste in der Hauptspalte mit Farbpunkt, Name, Unterbereichen und Anzahl. Der Rand enthält „Neue Seite“.
  - **Bereich:** Die Hauptspalte zeigt die Seitenliste mit Datum vorn. Der Rand enthält „Neue Seite hier“ und die anderen Bereiche.
- [ ] **Step 5:** `$T -q` und `ruff check .` müssen grün sein.
- [ ] **Step 6: Commit:** `"Startseite und Bereiche: Liste links, Bereiche und Aktionen rechts"`

---

### Task 4: Seite ansehen, Bearbeiten, Neue Seite, Beschluss eintragen

**Files:**
- Modify:
  - `vorlagen/seiten/ansehen.html`, `_anhaenge.html`, `bearbeiten.html`, `neu.html`, `_formular.html`, `beschluss_formular.html`, `_siegel.html` (nur Platzierung)
  - `vorlagen/seiten/papierkorb_hinweis.html`
  - `dateien/pausenhof.css` (Seiten-Abschnitt)
  - xfail aus Task 1 entfernen
- Test: `tests/test_seiten_views.py`, `tests/test_anhaenge.py`, `tests/test_neu_nextcloud.py`, `tests/test_datum.py` (nur Anordnungs-Zusicherungen), `tests/test_gestaltung.py`

**Interfaces:**
- Consumes: Raster aus Task 1.
- Produces:
  - Seite: Hauptspalte `.lesespalte` mit Brotkrumen, Titel, Datum, Meta, einer `.knopfreihe.seite__aktionen` (Bearbeiten und Beschluss) und dem Text.
  - Rand mit den Abschnitten „Dateien“ (`_anhaenge.html`, inklusive Hochladen und Nextcloud), „Schlagworte“ und „Verwandte Seiten“.
  - Ab 64rem steht `.seite__aktionen` im Rand oben (per CSS-Grid-Bereich oder als doppelte Ausgabe mit `hidden`-Steuerung über CSS). Die gewählte Technik muss die DOM-Reihenfolge „Aktionen vor Text“ behalten und darf Knöpfe nicht doppelt für Screenreader anbieten.

- [ ] **Step 1: Fehlende Tests**

```python
def test_aktionen_vor_text_und_rand_nach_inhalt(client_kollegin, seite_mit_text):
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite_mit_text.pk])).content.decode()
    assert html.index("Bearbeiten") < html.index('class="text"') < html.index('class="raster__rand"')

def test_dateien_im_rand_mit_abstand(client_kollegin, seite_mit_anhang):
    html = ...
    rand = html.split('<aside class="raster__rand"', 1)[1]
    assert "Hochladen" in rand and "Nextcloud" in rand
    assert re.search(r'class="knopfreihe[^"]*"[^>]*>(?:(?!</div>).)*Hochladen(?:(?!</div>).)*Nextcloud', rand, re.S)

def test_knoepfe_nur_einmal(client_kollegin, seite_mit_text):
    assert html.count(reverse("seiten:bearbeiten", args=[seite_mit_text.pk])) == 1

def test_bearbeiten_felder_links_speichern_rechts(client_kollegin, seite):
    html = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk])).content.decode()
    assert html.index('name="inhalt"') < html.index('class="raster__rand"') < html.index('type="submit"')
```

Hinweis zu `test_bearbeiten_felder_links_speichern_rechts`:
- Speichern/Abbrechen gehören zum Formular. Die Randspalte liegt deshalb innerhalb des `<form>`, oder der Knopf nutzt `form="…"`.
- `<form>` umschließt das ganze Raster. Dafür bekommt `basis.html` einen Block `raster_huelle_anfang`/`ende` oder die Vorlage setzt `form=breit` und baut das Raster selbst. Die zweite Variante ist einfacher und wird empfohlen.
- Ohne JavaScript muss das Absenden funktionieren.

- [ ] **Step 2:** Die Tests müssen fehlschlagen.
- [ ] **Step 3:** Vorlagen umbauen und CSS anpassen. Die alten `.karte`-Hüllen um den Seitentext entfallen; der Text steht ohne Kasten auf dem Grund.
- [ ] **Step 4:** Bearbeiten und Neue Seite:
  - Felder in der Hauptspalte.
  - Im Rand: Speichern, Abbrechen, Vorlage/Bereich/Datum (bei Neu), Nextcloud-Auswahl (bei Neu) und Hinweise.
  - Konflikt bleibt in voller Breite.
- [ ] **Step 5:** `$T -q` und `ruff check .` müssen grün sein, ohne den xfail aus Task 1.
- [ ] **Step 6: Commit:** `"Seiten: Text links, Dateien und Aktionen in der Randspalte"`

---

### Task 5: Suche, Dateien, Beschlüsse, Verlauf, Verwaltung, Konto

**Files:**
- Modify:
  - `vorlagen/suche/ergebnisse.html` (breit)
  - `vorlagen/nextcloud/uebersicht.html` (breit)
  - `vorlagen/seiten/beschluesse.html` (Rand: Gremienfilter)
  - `vorlagen/seiten/verlauf.html`, `stand.html`, `konflikt.html` (breit)
  - `vorlagen/verwaltung/basis.html` (Rand: Verwaltungsnavigation) und die Verwaltungsvorlagen, soweit Knopfgruppen
  - `vorlagen/anmeldung/konto.html`, `passwort_aendern.html`
  - CSS-Abschnitte Suche, Verwaltung, Pflege-Listen
- Test: `tests/test_suche_gruppen.py`, `tests/test_verwaltung_*.py`, `tests/test_beschluesse.py` (nur Anordnung)

**Interfaces:**
- Consumes: Raster und Klassen aus Task 1.

- [ ] **Step 1: Fehlende Tests:**
  - `test_verwaltung_nav_im_rand`: Die Links der `verwaltung-nav` stehen im `<aside class="raster__rand"`, `aria-current` bleibt.
  - `test_beschluesse_filter_im_rand`: Das Gremien-Formular steht im Rand und funktioniert per GET.
  - `test_suche_breit`: `raster--breit` und kein `raster__rand`.
  - `test_verlauf_breit`: dasselbe für den Verlauf.
- [ ] **Step 2:** Die Tests müssen fehlschlagen.
- [ ] **Step 3: Umbau:**
  - In allen Pflege-Listen und Formularen stehen Knopfgruppen in `.knopfreihe`.
  - Die Checkliste „Einrichtung“ bleibt inhaltlich gleich und wird flach gezeichnet.
- [ ] **Step 4:** `$T -q` und `ruff check .` müssen grün sein.
- [ ] **Step 5: Commit:** `"Suche, Dateien, Beschlüsse, Verlauf und Verwaltung im neuen Raster"`

---

### Task 6: Arbeitspläne

**Files:**
- Modify:
  - `vorlagen/arbeitsplan/*.html` außer `drucken.html` und `_drucken_*.html`
  - CSS-Abschnitt Arbeitspläne
- Test: `tests/test_ap_*.py` (nur Anordnung)

**Interfaces:**
- Consumes: Raster und Klassen aus Task 1.
- Liste, Übersicht, Kapitel und Vorhaben-Formular verwenden `form=breit`, mit Aktionen in einer `.titelzeile .knopfreihe` über dem Inhalt.
- Beschließen und Einrichten verwenden `form=rand` (Formularfelder links, Bestätigung rechts) nach dem Muster von Task 4.

- [ ] **Step 1: Fehlender Test** `test_druck_unveraendert`:
  - Die Druckseite enthält weder `kopf__nav` noch `raster__rand`.
  - Ihr bisheriger Inhaltstest (vorhandene Tests in `test_ap_*`) bleibt grün.
  - Plus `test_uebersicht_breit`.
- [ ] **Step 2:** Die Tests müssen fehlschlagen.
- [ ] **Step 3:** Umbau. Pillen, Steckbriefe und Filter werden flach, ohne Kanten. `.ap-texte` und `.vergleich` nutzen die volle Breite.
- [ ] **Step 4:** `$T -q` und `ruff check .` müssen grün sein.
- [ ] **Step 5: Commit:** `"Arbeitspläne im neuen Raster"`

---

### Task 7: Abnahme-Werkzeug, Aufräumen, Bildschirmfotos

**Files:**
- Create:
  - `werkzeuge/abnahme/daten.py` (Beispieldaten, ausgeführt mit `manage.py shell < werkzeuge/abnahme/daten.py`)
  - `werkzeuge/abnahme/pruefen.mjs`
  - `werkzeuge/abnahme/LIESMICH.md`
  - `docs/screenshots/neu-<seite>-<breite>.png`
- Modify: `dateien/pausenhof.css` (ungenutzte Regeln entfernen: `.kachel*`, Kanten), `README.md` (Screenshots verlinken)

**Interfaces:**
- **Beispieldaten (`daten.py`):**
  - Testkonto `abnahme@example.org` mit Passwort aus `SW_ABNAHME_PASSWORT` (Pflicht), Rolle Betreuung.
  - Je Bereich zwei Seiten.
  - Eine Seite mit langem Kompositum-Titel, drei Schlagworten, zwei Anhängen und einem Nextcloud-Anhang.
  - Ein Protokoll mit Datum, ein Beschluss, ein Arbeitsplan mit einem Vorhaben.
  - Mehrfach ausführbar, ohne doppelte Einträge.
- **Prüfskript (`pruefen.mjs`):**
  - Aufruf: `node werkzeuge/abnahme/pruefen.mjs --basis http://127.0.0.1:PORT --aus docs/screenshots`
  - Playwright über `PLAYWRIGHT_PFAD`, sonst `playwright`.
  - Seiten: Start, Bereiche, Bereich, Seite, Bearbeiten, Neue Seite, Verlauf, Beschlüsse, Suche, Dateien, Arbeitsplan-Übersicht, Verwaltung, Anmeldung.
  - Breiten 1920, 1280 und 390.
  - Je Seite prüft es:
    - keine Überlappung zwischen `a, button, summary, input, select, textarea` (sichtbar, nicht ineinander verschachtelt, Schnitt > 2 px)
    - `scrollWidth <= innerWidth`
    - keine Konsolenfehler, Status 200
  - Ein Durchlauf mit `javaScriptEnabled: false` prüft, dass ☰ aufgeht und das Hochladen-Formular abschickbar ist.
  - Druck-PDF einer Seite und eines Arbeitsplans.
  - Der Exit-Code ist ungleich 0 bei jedem Fehler, mit einer Liste der Fehler.

- [ ] **Step 1:** `daten.py` und `pruefen.mjs` schreiben. Gegen eine frische Datenbank im Testcontainer laufen lassen:
  - `createdb sw_neu_abnahme`, eigener runserver auf einem freien Port.
  - Danach `dropdb` und den Server über seine PID stoppen.
- [ ] **Step 2:** Jede gemeldete Überlappung, jedes waagerechte Scrollen und jeden Konsolenfehler in CSS oder Vorlagen beheben und das Skript erneut laufen lassen, bis es grün ist.
- [ ] **Step 3:** Die Druck-PDFs und die Bildschirmfotos bei 1920 und 390 px ansehen. Prüfpunkte:
  - Lesbarkeit
  - Review-Focus-Punkte 1 bis 5
  - Kontrast der kleinen Randüberschriften (≥ 4,5:1)
- [ ] **Step 4:** Ungenutzte CSS-Regeln entfernen (`grep` nach Klassen in `vorlagen/` und `dateien/oberflaeche.js`). `$T -q` und `ruff check .` müssen grün sein.
- [ ] **Step 5: Commit:** `"Neugestaltung: Abnahme-Werkzeug, Aufräumen und Bildschirmfotos"`
