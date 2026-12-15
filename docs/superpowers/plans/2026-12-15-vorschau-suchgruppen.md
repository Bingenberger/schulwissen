# Vorschaufenster und gruppierte Suche – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anhänge (hochgeladen und Nextcloud) öffnen sich in einem Fenster über der Seite; Suchergebnisse und Vorschläge sind nach Art gruppiert; die volle Suche findet auch Wortanfänge.

**Architecture:** Die Suche liefert Treffer mit einer Gruppe (`Treffer.gruppe`) und fasst sie mit `gruppieren()` zu `Gruppe`-Objekten zusammen; Seitenerweiterungen benennen ihre Gruppe über ein neues Attribut `suchgruppe`. Für die Vorschau gibt es serverseitig je Anhang bzw. je Nextcloud-Datei eine HTML-Teilansicht („vorschau“) und für Nextcloud-Dateien einen abgesicherten Abruf („inhalt“); im Browser öffnet ein gemeinsames `<dialog>` diese Teilansicht.

**Tech Stack:** Django 5.2, PostgreSQL 16 (FTS `german`), HTMX, Alpine.js, natives `<dialog>`, pytest-django, Playwright (Abnahme).

**Spec:** docs/superpowers/specs/2026-12-15-vorschau-und-suchgruppen-design.md

## Global Constraints

- Oberfläche Deutsch, Du-Form (klein „du“); die Wörter „Eintrag“, „Fassung“, „Zugangsregel“, „Dokumenttyp“, „abgestimmt“ kommen in UI-Texten nicht vor.
- Pausenhof-Gestaltung (`dateien/pausenhof.css`), keine Inline-Styles, mobil zuerst, WCAG AA.
- Ohne JavaScript bleiben die bisherigen Links (Tab/Download/Nextcloud) funktionsfähig.
- Inline ausgeliefert werden nur PDF und Bilder aus der festen Liste `_INLINE` (`seiten/views.py`); immer mit `Content-Security-Policy: sandbox` und `X-Content-Type-Options: nosniff`. Alles andere nur als Text-Vorschau oder Download (`Content-Disposition: attachment`).
- Nextcloud-Inhalte nur für Pfade innerhalb eines `Suchordner` (`nextcloud.zugriff.pfad_im_ordner`), bei Anhängen nur für Anhänge sichtbarer Seiten (`seiten.rechte.sichtbare_seiten`); Größengrenze `settings.NEXTCLOUD_MAX_BYTES`.
- Gruppen in dieser Reihenfolge, leere entfallen: „Seiten“, je eingeschaltete Seitenerweiterung mit `suchgruppe` (z. B. „Arbeitspläne“), „In angehängten Dateien“, „Nextcloud“.
- Ergebnisseite: bis zu 10 Treffer je Gruppe, Überschrift „<Titel> (<Anzahl>)“, darunter „weitere anzeigen“. Vorschläge: höchstens 4 je Gruppe, darunter „Alle Treffer zeigen“.
- Implementer führen nie `ruff format` aus, nur `ruff check .`.
- Tests: `$T` = `SW_DEBUG=true SW_SECRET_KEY=nur-fuer-tests SW_HINTERGRUND=false SW_DATABASE_URL=postgresql://schulwissen:test@127.0.0.1:55432/schulwissen .venv/bin/pytest` (Test-DB-Container `sw-ap-testdb`).
- Commit-Trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`

## Review Focus

1. Nextcloud-Anhang, dessen Pfad in keinem Suchordner (mehr) liegt → Vorschau und Inhalt 404, kein Abruf bei der Nextcloud. (Task 3)
2. Anhang einer unsichtbaren Seite (nur Betreuung, Papierkorb, ausgeschaltete Arbeitspläne) → Vorschau und Inhalt 404. (Task 3)
3. Hochgeladene `.html`/`.svg` → nie inline; Text-Vorschau escaped. (Task 3)
4. Nextcloud nicht erreichbar / Datei weg / zu groß → Vorschau zeigt verständlichen Hinweis mit „In der Nextcloud öffnen“, kein 500. (Task 3)
5. Mehr als 10 Treffer in einer Gruppe → „weitere anzeigen“ zeigt die ganze Gruppe; Treffer einer Gruppe verdrängen keine andere Gruppe. (Task 1/2)

---

### Task 1: Suche gruppiert und mit Wortanfängen (Dienst)

**Files:**
- Modify: `suche/dienste.py`, `seiten/erweiterung.py` (Attribut `suchgruppe`), `arbeitsplan/erweiterung.py` (`suchgruppe = "Arbeitspläne"`)
- Test: `tests/test_suche_gruppen.py` (neu); bestehende `tests/test_suche.py`, `tests/test_startseite.py`, `tests/test_ap_vorhaben.py` bleiben grün

**Interfaces:**
- Produces:
  - `Treffer.gruppe: str = ""` (neues Feld, Default leer). Schlüssel: `"seiten"`, Erweiterungs-`schluessel` (z. B. `"arbeitsplaene"`), `"anhaenge"`, `"nextcloud"`.
  - `Treffer.datei_id: int | None = None` (Nextcloud-Treffer: pk der `NextcloudDatei`, für die Vorschau in Task 4).
  - `@dataclass(frozen=True) class Gruppe: schluessel: str; titel: str; treffer: list[Treffer]; anzahl: int; mehr: bool`
  - `gruppieren(treffer: list[Treffer], je_gruppe: int | None) -> list[Gruppe]` – feste Reihenfolge laut Global Constraints; `anzahl` = alle Treffer der Gruppe, `treffer` = die ersten `je_gruppe` (alle bei `None`), `mehr` = `anzahl > len(treffer)`.
  - `suchen_gruppiert(nutzer, begriff: str, je_gruppe: int | None = 10, gruppe: str | None = None) -> list[Gruppe]` – mit `gruppe` nur diese eine Gruppe, ungekürzt.
  - `vorschlaege_gruppiert(nutzer, anfang: str, je_gruppe: int = 4) -> list[Gruppe]`
  - `Seitenerweiterung.suchgruppe: str = ""` (Titel der Gruppe; leer = Treffer bleiben in „Seiten“).
  - `GRUPPEN_TITEL = {"seiten": "Seiten", "anhaenge": "In angehängten Dateien", "nextcloud": "Nextcloud"}`
- `suchen(...)` und `vorschlaege(...)` bleiben mit gleicher Signatur erhalten (flache Listen, jetzt mit `gruppe` befüllt).

- [ ] **Step 1: Write the failing tests** in `tests/test_suche_gruppen.py`:

```python
def test_treffer_tragen_gruppe(kollegin, ...):            # seite -> "seiten", nur über Anhang -> "anhaenge", Nextcloud -> "nextcloud"
def test_gruppieren_reihenfolge_und_kuerzung():           # Eingabe gemischt; Ausgabe-Schlüssel ["seiten","arbeitsplaene","anhaenge","nextcloud"]; je_gruppe=2 -> len(treffer)==2, anzahl==3, mehr is True
def test_leere_gruppen_entfallen():
def test_arbeitsplan_vorhaben_in_eigener_gruppe(kollegin, arbeitsplan_an):   # Vorhaben "Lust auf Lesen!" mit Text "Kamishibai" -> Gruppe "arbeitsplaene", Titel "Arbeitspläne"
def test_arbeitsplaene_aus_keine_gruppe(...):              # Zusatzfunktion aus -> keine Gruppe "arbeitsplaene", keine Treffer
def test_gruppe_verdraengt_keine_andere(kollegin, ...):    # 40 Seiten + 1 Nextcloud-Datei mit "Zirkus" -> Gruppe "nextcloud" vorhanden, Seiten anzahl == 40, len(treffer)==10
def test_nur_eine_gruppe_ungekuerzt(...):                  # suchen_gruppiert(..., gruppe="seiten") -> eine Gruppe, 40 Treffer, mehr False
def test_wortanfang_findet_auch_volle_suche(kollegin):     # Seite mit "Kamishibais" -> suchen(kollegin, "Kamishibai") findet sie, art == "seite" (nicht "anhang")
def test_exakter_treffer_vor_wortanfang(kollegin):         # "Lesen" im Titel von A, nur "Lesetagebuch" in B -> A vor B
def test_vorschlaege_gruppiert(kollegin, ...):             # max 4 je Gruppe; Gruppen "seiten"/"nextcloud"
```

- [ ] **Step 2: Run** `$T tests/test_suche_gruppen.py -q` → FAIL (ImportError `gruppieren`).

- [ ] **Step 3: Implement in `suche/dienste.py`.**
  - Volle Suche: Abfrage = `SearchQuery(begriff, search_type="websearch", config="german") | SearchQuery(praefix_abfrage(begriff), search_type="raw", config="german")` (Präfix-Teil nur, wenn `praefix_abfrage` nicht leer). Sortierung: `SearchRank(vektor, exakt)` absteigend, dann `SearchRank(vektor, praefix)` absteigend, dann `titel`, `pk`. Gilt für Seiten, Anhänge und Nextcloud-Dateien.
  - `_auszuege` prüft „passt“ mit derselben kombinierten Anfrage (`websearch_to_tsquery(...) || to_tsquery('german', praefix)`), sonst landen Wortanfang-Treffer fälschlich in „anhaenge“; `ts_headline` nutzt die kombinierte Anfrage.
  - Gruppe einer Seite: die erste eingeschaltete Erweiterung mit nicht-leerem `suchgruppe`, deren `seiten()` die Seite enthält (eine Abfrage je Erweiterung über die Treffer-IDs), sonst `"seiten"`; Anhang-Treffer immer `"anhaenge"`; Nextcloud `"nextcloud"`; Zusatzquellen: `gruppe` der Quelle, leer → `"seiten"`.
  - Die Gruppen-Titel der Erweiterungen kommen aus `suchgruppe`; Reihenfolge der Erweiterungsgruppen = Reihenfolge von `seiten.erweiterung.alle()`.
  - `suchen_gruppiert`: Seiten mit Grenze 200 holen, Nextcloud mit Grenze 200, dann `gruppieren`. `nur="dateien"` in `suchen` bleibt.

- [ ] **Step 4: Run** `$T tests/test_suche_gruppen.py tests/test_suche.py tests/test_startseite.py tests/test_ap_vorhaben.py -q` → PASS.

- [ ] **Step 5: Commit** – `"Suche: Treffer gruppieren und Wortanfänge finden"`

---

### Task 2: Gruppierte Darstellung (Ergebnisseite und Vorschläge)

**Files:**
- Modify: `suche/views.py`, `vorlagen/suche/ergebnisse.html`, `vorlagen/suche/_vorschlaege.html`, `dateien/pausenhof.css`
- Test: `tests/test_suche_gruppen.py` (ergänzen), `tests/test_suche.py` anpassen, wo es auf die flache Liste prüft

**Interfaces:**
- Consumes: `suchen_gruppiert`, `vorschlaege_gruppiert`, `Gruppe` aus Task 1.
- Produces: Ergebnisseite versteht `?gruppe=<schluessel>` (nur diese Gruppe, ungekürzt, Überschrift „Suche nach „…“ – <Titel>“ und Link „Alle Gruppen zeigen“); `?nur=dateien` wirkt wie `?gruppe=nextcloud`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_ergebnisseite_zeigt_gruppen(client_kollegin, ...):   # "Seiten (12)" und "Nextcloud (1)" im HTML, Seiten-Überschrift vor Nextcloud; genau 10 Seiten-Links in der Gruppe; Link "weitere anzeigen" mit "gruppe=seiten"
def test_weitere_anzeigen_zeigt_ganze_gruppe(client_kollegin, ...):  # ?gruppe=seiten -> 12 Links, keine Nextcloud-Überschrift, Link "Alle Gruppen zeigen"
def test_unbekannte_gruppe_zeigt_alle(client_kollegin, ...):   # ?gruppe=quatsch -> wie ohne gruppe
def test_vorschlaege_haben_ueberschriften(client_kollegin, ...): # <li class="vorschlaege__gruppe"> mit "Seiten" und "Nextcloud"; höchstens 4 Links je Gruppe; "Alle Treffer zeigen" am Ende
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Ergebnisseite: je Gruppe `<section aria-labelledby>` mit `<h2>` „Titel (Anzahl)“ und der bestehenden Trefferliste; „weitere anzeigen“ ist ein normaler Link auf `?q=…&gruppe=…` (kein JS nötig). Vorschläge: Gruppenüberschrift als nicht verlinktes `<li class="vorschlaege__gruppe" role="presentation">`; Treffer-Markup wie bisher. Kopfzeile „<n> Treffer“ zählt alle Gruppen.
- [ ] **Step 4: Run** `$T tests/test_suche_gruppen.py tests/test_suche.py -q` → PASS.
- [ ] **Step 5: Commit** – `"Suche: Ergebnisse und Vorschläge nach Art gruppiert"`

---

### Task 3: Vorschau-Ansichten auf dem Server

**Files:**
- Create: `seiten/vorschau.py` (Hilfen: Typ bestimmen, Text kürzen), `vorlagen/seiten/_vorschau.html`
- Modify: `seiten/views.py`, `seiten/urls.py`, `nextcloud/views.py`, `nextcloud/urls.py`, `nextcloud/client.py` (falls ein Abruf in eine Temp-Datei fehlt – `herunterladen` existiert)
- Test: `tests/test_vorschau.py` (neu)

**Interfaces:**
- Produces (URL-Namen, alle `login_required`, GET):
  - `seiten:anhang_vorschau` – `anhaenge/<pk>/vorschau/` → HTML-Teil `_vorschau.html` für beide Anhang-Arten.
  - `seiten:anhang_inhalt` – `anhaenge/<pk>/inhalt/` → Nextcloud-Anhang: Datei über WebDAV holen und ausliefern (hochgeladene: 404, dafür gibt es `anhang_laden`).
  - `nextcloud:datei_vorschau` – `dateien/<pk>/vorschau/` (pk = `NextcloudDatei`) → HTML-Teil.
  - `nextcloud:datei_inhalt` – `dateien/<pk>/inhalt/` → Datei ausliefern.
  - `seiten.vorschau.art(name: str) -> str` → `"pdf"`, `"bild"` oder `"text"` (nach Endung über `_INLINE`).
  - `seiten.vorschau.text_kurz(text: str, grenze: int = 20000) -> tuple[str, bool]` (Text, gekürzt?).
- Kontext von `_vorschau.html`: `name`, `art`, `inhalt_url` (für pdf/bild), `text`, `gekuerzt`, `herunterladen_url` (hochgeladen) bzw. `nextcloud_url` (Weblink, leer wenn nicht erreichbar), `fehler` (Text oder leer).
- Darstellung: pdf → `<iframe title="Vorschau: <name>" src=inhalt_url>`; bild → `<img alt="<name>">`; text → `<pre class="vorschau__text">` (escaped) oder „Für diese Datei gibt es keine Vorschau.“; Knöpfe „Herunterladen“ / „In der Nextcloud öffnen“ / „In neuem Tab öffnen“ (nur pdf/bild).

- [ ] **Step 1: Write the failing tests** (Fixtures `fake_dav`, `nc_zugang`, `suchordner` aus `tests/conftest.py`):

```python
def test_vorschau_hochgeladenes_pdf(client_kollegin, ...):     # art pdf: iframe src == reverse("seiten:anhang_laden", ...), "Herunterladen"
def test_vorschau_word_zeigt_text(client_kollegin, ...):       # Anhang .docx mit suchtext "Elternbrief <b>" -> "&lt;b&gt;" im HTML, kein iframe
def test_vorschau_ohne_text(client_kollegin, ...):             # suchtext "" -> "Für diese Datei gibt es keine Vorschau."
def test_html_und_svg_nie_inline(client_kollegin, ...):        # .html/.svg -> art text; anhang_laden liefert attachment
def test_nextcloud_anhang_pdf(client_kollegin, nc_zugang, suchordner, fake_dav):  # Vorschau iframe auf anhang_inhalt; Inhalt: 200, application/pdf, "sandbox" in CSP, nosniff, Content-Disposition inline
def test_nextcloud_anhang_docx_ist_download(...):              # anhang_inhalt -> attachment, octet-stream
def test_nextcloud_anhang_text_aus_index(...):                 # NextcloudDatei mit gleichem Pfad und suchtext -> Text in der Vorschau
def test_nextcloud_pfad_ausserhalb_ordner_404(...):            # Anhang mit nextcloud_pfad "Personal/x.pdf" -> vorschau 404, inhalt 404, fake_dav.abrufe leer
def test_unsichtbare_seite_404(client_kollegin, betreuung, ...):  # nur_betreuung-Seite, Papierkorb-Seite -> beide URLs 404
def test_nextcloud_nicht_erreichbar(...):                      # fake_dav status 503 -> Vorschau 200 mit Hinweis, inhalt 502 mit kurzem Text
def test_nextcloud_zu_gross(settings, ...):                    # NEXTCLOUD_MAX_BYTES klein -> inhalt 413 bzw. Hinweis in der Vorschau
def test_datei_vorschau_und_inhalt(...):                       # NextcloudDatei-Treffer: beide URLs; Datei, deren Ordner gelöscht wurde -> 404
def test_vorschau_braucht_anmeldung(client, ...):              # 302 auf /anmelden
```

- [ ] **Step 2: Run** `$T tests/test_vorschau.py -q` → FAIL.
- [ ] **Step 3: Implement.** Nextcloud-Abruf: Ordner zum Pfad suchen (erster `Suchordner`, für den `pfad_im_ordner` keinen Fehler wirft), sonst 404; Datei mit `client.herunterladen` in eine `tempfile.NamedTemporaryFile` holen, als `FileResponse` ausliefern (Temp-Datei wird nach dem Senden gelöscht), Kopfzeilen wie `anhang_laden`. Status 403/404/410 der Nextcloud → 404; `NextcloudFehler` art `zu_gross` → 413, sonst 502.
- [ ] **Step 4: Run** `$T tests/test_vorschau.py tests/test_anhaenge.py tests/test_dateidialog.py -q` → PASS.
- [ ] **Step 5: Commit** – `"Anhänge: Vorschau-Ansichten und sicherer Abruf aus der Nextcloud"`

---

### Task 4: Vorschaufenster im Browser

**Files:**
- Modify: `vorlagen/basis.html` (ein `<dialog id="vorschau" class="vorschau">`), `dateien/oberflaeche.js`, `dateien/pausenhof.css`, `vorlagen/seiten/_anhaenge.html`, `vorlagen/suche/ergebnisse.html`, `vorlagen/suche/_vorschlaege.html`, `vorlagen/nextcloud/uebersicht.html`
- Test: `tests/test_oberflaeche.py` (ergänzen), `tests/test_vorschau.py` (ergänzen)

**Interfaces:**
- Consumes: URL-Namen aus Task 3; `Treffer.datei_id` aus Task 1.
- Produces: Jeder Link, der eine Vorschau öffnen soll, trägt `data-vorschau="<url der Teilansicht>"` und behält sein bisheriges `href` (Tab/Download/Nextcloud) für ohne-JS, Strg/⌘-Klick und Mittelklick.

- [ ] **Step 1: Write the failing tests:**

```python
def test_anhaenge_haben_vorschau_link(client_kollegin, ...):   # hochgeladen: data-vorschau == anhang_vorschau, href == anhang_laden; Nextcloud: href Nextcloud-Weblink
def test_suchtreffer_nextcloud_mit_vorschau(client_kollegin, ...):  # Ergebnisseite und Vorschläge: data-vorschau == datei_vorschau
def test_dateien_uebersicht_mit_vorschau(client_kollegin, ...):
def test_basis_hat_vorschaudialog(client_kollegin):            # '<dialog id="vorschau"' und aria-labelledby, Schließen-Knopf "Schließen"
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Klick auf `[data-vorschau]` ohne Modifikator-Taste: `preventDefault`, Teilansicht per `fetch` (oder `htmx.ajax`) in den Dialog laden, `showModal()`, Fokus auf den Schließen-Knopf; schließen mit ✕, Esc (nativ) und Klick auf den Hintergrund; danach Fokus zurück auf den Link. Fehler beim Laden → Hinweis im Dialog mit Link auf das bisherige `href`. Auf schmalen Bildschirmen (< 48rem) füllt der Dialog den Bildschirm; PDF-iframe füllt die verfügbare Höhe.
- [ ] **Step 4: Run** `$T -q` und `ruff check .` → grün.
- [ ] **Step 5: Commit** – `"Anhänge: Vorschaufenster über der Seite"`

---

### Task 5: Anleitung und Abnahme im Browser

**Files:**
- Modify: `BETREUUNG.md` (Abschnitt „Was das Kollegium kann“: Suchen und Datei anhängen), `README.md` (Funktionsliste, eine Zeile)
- Create: `docs/screenshots/vorschau-*.png`, `docs/screenshots/suche-gruppen-*.png` (je 390 und 1440 px)

- [ ] **Step 1:** Doku in Alltagssprache, Du-Form.
- [ ] **Step 2: Abnahme** in einer frischen, isolierten Umgebung (eigener Compose-Projektname `-p sw-vs-abnahme`, danach mit Volumes entfernen; nie andere Container anfassen). Nextcloud wird durch einen kleinen WebDAV-Ersatz simuliert, falls keine echte erreichbar ist. Prüfen bei 390 und 1440 px: PDF-Anhang öffnet im Fenster, Bild, Word-Datei zeigt Text, Esc/✕/Hintergrund schließen, Fokus kehrt zurück, Strg-Klick öffnet weiter einen Tab; Suche mit Gruppen und „weitere anzeigen“, Vorschläge mit Überschriften, „Kamishibai“ findet „Kamishibais“. Keine Seiten- oder Konsolenfehler, kein waagrechtes Scrollen.
- [ ] **Step 3:** `$T -q`, `ruff check .` → grün.
- [ ] **Step 4: Commit** – `"Vorschau und Suchgruppen: Anleitung und Bildschirmfotos"`
