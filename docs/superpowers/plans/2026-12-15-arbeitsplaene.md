# Zusatzfunktion „Arbeitspläne“ – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Jede Fachkonferenz schreibt, beschließt und pflegt ihren Arbeitsplan nach QUA-LiS-Gliederung in Schulwissen; Unterrichtsvorhaben (auch Rituale) tragen einen Steckbrief mit Jahrgängen und Lehrplan-Kompetenzen.

**Architecture:** Kapitel und Unterrichtsvorhaben sind normale `seiten.Seite`n. Eine neue App `arbeitsplan` hängt sich über einen kleinen, generischen Erweiterungspunkt im Kern (`seiten/erweiterung.py`) ein: Die Fassung (`Stand`) speichert einen JSON-Schnappschuss des Steckbriefs mit, Suche, Sichtbarkeit, Bereiche, Löschen und Beschlussübersicht fragen die registrierten Erweiterungen. Der Kern importiert `arbeitsplan` nie.

**Tech Stack:** wie Grundgerüst – Python 3.12, Django 5.2, PostgreSQL 16 (Volltext `german`, `ArrayField`), HTMX, Alpine.js, Tiptap (`data-editor="richtext"`), nh3, pytest-django.

**Spec:** `docs/superpowers/specs/2026-12-15-arbeitsplan-design.md` (freigegeben 15.12.2026), aufbauend auf `docs/superpowers/specs/2026-12-14-neuaufbau-design.md`.

## Global Constraints

- Arbeit auf einem eigenen Zweig `arbeitsplaene`, nie direkt auf `main`.
- Der Kern (`kern`, `seiten`, `suche`, `verwaltung`, `nextcloud`) importiert `arbeitsplan` nicht. Die Verbindung läuft nur über `kern/zusatz.py` und `seiten/erweiterung.py`, angemeldet in `ArbeitsplanConfig.ready()`.
- Schlüssel der Zusatzfunktion: `"arbeitsplaene"`. URL-Präfix `arbeitsplaene/`, URL-Namespace `arbeitsplan`. Vorlagen unter `vorlagen/arbeitsplan/`.
- Lehrplan nur lesen aus `lehrplan/faecher.json` und `lehrplan/kompetenzerwartungen_<fach>.json` (Felder `id`, `bereich`, `bereichName`, `schwerpunktNr`, `schwerpunkt`, `stufe` ∈ {`S`,`K`,`D`}, `text`). Keine Lehrplan-Tabellen in der Datenbank.
- Ausgeschaltet heißt unsichtbar: Arbeitsplan-Seiten erscheinen dann nirgends (Navigation, Kachel, Suche, Startseite, Bereiche, Beschlüsse, verwandte Seiten, Papierkorb der Verwaltung), direkte URLs liefern 404; die Daten bleiben.
- Pflicht im Steckbrief nur Titel und mindestens ein Jahrgang. Eine Kompetenz ist in einem Vorhaben entweder Schwerpunkt oder berührt, nie beides.
- Oberflächensprache Deutsch, Du-Form, alltagsnah. In Oberflächen kommen die Wörter „Eintrag“, „Fassung“, „Zugangsregel“, „Dokumenttyp“, „abgestimmt“ nicht vor. Fachbegriffe aus QUA-LiS (Unterrichtsvorhaben, Kompetenzerwartung, Schwerpunkt, berührt, SEP) sind erlaubt.
- Gestaltung „Pausenhof“: Grund `#fff8ef`, Text `#3b2f2a`, Akzent `#ff8a5b`, Pastell Pfirsich `#ffe1d3`, Mint `#d9f2e4`, Himmel `#dfe9ff`, Vanille `#fff0b8`; Karten-Radius 14 px; pillenförmige Knöpfe; mobil zuerst; WCAG AA. Neue Stile in `dateien/pausenhof.css` (Abschnitt „Arbeitspläne“), keine Inline-Styles.
- HTML aus dem Editor wird wie Seiteninhalt mit `seiten.bereinigen.html_bereinigen` gespeichert und mit dem Filter `bereinigt` ausgegeben, nie mit `|safe`.
- Testlauf (Postgres nötig), im Folgenden `$T`. Einmal je Sitzung eine Wegwerf-Datenbank starten:
  `docker run -d --rm --name sw-ap-testdb -e POSTGRES_USER=schulwissen -e POSTGRES_PASSWORD=test -e POSTGRES_DB=schulwissen -p 127.0.0.1:55432:5432 postgres:16-alpine`
  dann `$T` = `SW_DEBUG=true SW_SECRET_KEY=nur-fuer-tests SW_HINTERGRUND=false SW_DATABASE_URL=postgresql://schulwissen:test@127.0.0.1:55432/schulwissen .venv/bin/pytest`. Lint: `.venv/bin/ruff check .`. Am Ende `docker stop sw-ap-testdb`. Bestehende Container und Volumes (`schulwissen_db_1` u. a.) nie anfassen.
- Neue Fixtures gehören nach `tests/conftest.py`: `test_erweiterung` (Task 1), `arbeitsplan_an` (Task 3: Zusatzfunktion an, Arbeitsplan Deutsch angelegt; liefert den `Arbeitsplan`).
- Migrationen: `$T` reicht nicht zum Erzeugen; `.venv/bin/python manage.py makemigrations` mit denselben Umgebungsvariablen. Am Ende jeder Task `makemigrations --check` ohne Änderungen.
- Commits enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Zusatzfunktion wird ausgeschaltet, während Vorhaben existieren** → Kollegium findet sie weder über Suche, Startseite, Beschlüsse, verwandte Seiten noch per direktem Link (404); nach dem Einschalten ist alles wieder da (Tests in Task 2 und Task 3).
2. **Zwei Personen bearbeiten dasselbe Vorhaben, eine ändert nur den Steckbrief** → die Änderung erzeugt einen neuen Stand, und die zweite Person bekommt den Konflikthinweis statt still zu überschreiben (Test in Task 4).
3. **Älteren Stand eines Vorhabens wiederherstellen** → Jahrgänge, Kompetenzen und alle Steckbrieftexte sind wieder wie damals, die Übersicht 2.1 zeigt das sofort (Test in Task 4).
4. **Eine gespeicherte Kompetenz-ID fehlt nach einer Lehrplan-Aktualisierung** → das Vorhaben zeigt „Unbekannte Kompetenz <id>“, lässt sich bearbeiten und speichern, ohne die ID zu verlieren; kein Serverfehler (Test in Task 4).
5. **„Arbeitsplan anlegen“ wird doppelt oder gleichzeitig geklickt** → genau ein Arbeitsplan und jedes Kapitel genau einmal (Test in Task 3).

---

## Dateistruktur (Ergebnis)

```
seiten/erweiterung.py          Seitenerweiterung (Basisklasse), BeschlussZeile, registrieren/alle/_abmelden
seiten/dienste.py              anlegen(beim_anlegen=…), speichern(beim_speichern=…), Zusatzdaten im Stand
seiten/models.py               Stand.zusatzdaten (JSON)
arbeitsplan/apps.py            ArbeitsplanConfig.ready(): zusatz + erweiterung registrieren
arbeitsplan/lehrplan.py        Fach, Kompetenz, faecher(), fach(), kompetenzen(), stufen_fuer()
arbeitsplan/gliederung.py      KAPITEL (Schlüssel, Titel, Hinweis), KAPITEL_4_START
arbeitsplan/models.py          Arbeitsplan, Planseite, Steckbrief, Gesamtbeschluss
arbeitsplan/dienste.py         plan_anlegen, vorhaben_anlegen, vorhaben_speichern, verschieben
arbeitsplan/uebersicht.py      jahrgang_kurz, jahrgang_ueberschrift, uebersicht, fehlende_kompetenzen
arbeitsplan/beschluss.py       beschliessen, siegel
arbeitsplan/erweiterung.py     ArbeitsplanErweiterung(Seitenerweiterung)
arbeitsplan/formulare.py       SteckbriefFormular, KapitelFormular, Kompetenzauswahl
arbeitsplan/views.py, urls.py
vorlagen/arbeitsplan/*.html
tests/test_erweiterung.py, tests/test_ap_*.py
```

---

### Task 1: Erweiterungspunkt im Kern

**Files:**
- Create: `seiten/erweiterung.py`, `seiten/migrations/000X_stand_zusatzdaten.py`, `tests/test_erweiterung.py`
- Modify: `seiten/models.py`, `seiten/dienste.py`, `seiten/rechte.py`, `seiten/views.py`, `seiten/formulare.py`, `verwaltung/views.py`, `kern/zusatz.py`, `vorlagen/seiten/stand.html`, `vorlagen/seiten/beschluesse.html`, `vorlagen/verwaltung/zusatz.html`, `tests/conftest.py`

**Interfaces:**
- Produces (`seiten/erweiterung.py`):
  ```python
  @dataclass(frozen=True)
  class BeschlussZeile:
      titel: str; url: str; gremium: str; datum: date; erstellt: datetime; geaendert: bool

  class Seitenerweiterung:            # alle Methoden mit neutralen Vorgaben
      schluessel: str = ""
      def aktiv(self) -> bool: ...                       # True
      def seiten(self) -> Q: ...                         # Q über Seite; Vorgabe Q(pk__in=[])
      def bereiche(self) -> Q: ...                       # Q über Bereich; Vorgabe Q(pk__in=[])
      def schnappschuss(self, seite) -> dict | None: ... # None
      def zurueckholen(self, seite, daten: dict) -> None: ...
      def suchtext(self, seite) -> tuple[str, str]: ... # (Gewicht B, Gewicht C); ("", "")
      def stand_html(self, stand) -> str: ...            # sicheres HTML; ""
      def umleitung(self, seite, aktion: str) -> str | None: ...   # aktion "ansehen"|"bearbeiten"
      def bereich_umleitung(self, bereich) -> str | None: ...
      def loeschbar(self, seite) -> bool: ...            # True
      def verdeckte_beschluesse(self) -> Q: ...          # Q über Beschluss; Vorgabe Q(pk__in=[])
      def beschluss_zeilen(self, nutzer, gremium) -> list[BeschlussZeile]: ...  # []

  def registrieren(e: Seitenerweiterung) -> None   # ValueError bei doppeltem schluessel
  def alle() -> list[Seitenerweiterung]
  def _abmelden(schluessel: str) -> None           # nur Tests
  ```
- Produces (`seiten/dienste.py`): `anlegen(..., beim_anlegen: Callable[[Seite], None] | None = None)` ruft den Rückruf nach `Seite.objects.create` und vor dem ersten Stand; `speichern(..., beim_speichern: Callable[[Seite], None] | None = None)` ruft ihn nach Sperre und Konfliktprüfung, vor der Änderungserkennung. `zusatzdaten(seite) -> dict` = `{e.schluessel: d for e in alle() if (d := e.schnappschuss(seite)) is not None}`.
- Produces (`kern/zusatz.py`): `Zusatzfunktion.einrichten_url: str | None = None` (URL-Name).

- [ ] **Step 1: Fixture `test_erweiterung` in `tests/conftest.py`**: registriert eine Erweiterung `"test"`, deren `seiten()` die Seiten mit Schlagwort `"erw"` sind, `bereiche()` den Bereich namens `"Erw-Bereich"`, `aktiv()` aus einem veränderbaren Attribut `an` (Vorgabe `True`) liest, `schnappschuss` `{"farbe": <Modul-Dict nach seite.pk>}` liefert (oder `None`, wenn kein Eintrag), `zurueckholen` das Dict zurückschreibt, `suchtext` `("farbtext " + farbe, "kompetenztext")`, `stand_html` `"<p>Farbe: …</p>"`, `umleitung(seite, "ansehen")` → `f"/erw/{seite.pk}/"`, `loeschbar` → `False` für Titel `"Fest"`, `verdeckte_beschluesse` alle Beschlüsse auf `seiten()`, `beschluss_zeilen` eine Zeile `"Erw-Gesamt"`. Nach dem Test `_abmelden("test")`.

- [ ] **Step 2: Tests in `tests/test_erweiterung.py` schreiben**

```python
def test_stand_speichert_zusatzdaten_und_nur_zusatz_aenderung_gibt_neuen_stand(kollegin, test_erweiterung): ...
    # farbe "rot" → anlegen → stand.zusatzdaten == {"test": {"farbe": "rot"}}
    # speichern ohne Text-Änderung, beim_speichern setzt farbe "blau" → neuer Stand, zusatzdaten blau
    # speichern ohne jede Änderung → kein neuer Stand
def test_beim_speichern_laeuft_nicht_bei_konflikt(kollegin, test_erweiterung): ...
    # basis_stand_id veraltet → dienste.Konflikt, Rückruf nicht aufgerufen, farbe unverändert
def test_wiederherstellen_holt_zusatzdaten_zurueck(kollegin, test_erweiterung): ...
def test_suchvektor_nimmt_zusatztext(kollegin, test_erweiterung): ...
    # suche.suchen(kollegin, "farbtext") findet die Seite; "kompetenztext" auch
def test_ausgeschaltet_unsichtbar(client_kollegin, kollegin, test_erweiterung): ...
    # test_erweiterung.an = False → sichtbare_seiten ohne die Seite; GET seiten:ansehen → 404;
    # Startseite, Suche, Beschlüsse ohne sie; Verwaltung-Papierkorb (betreuung) ohne sie, wenn gelöscht
def test_umleitung_und_loeschbar(client_kollegin, test_erweiterung): ...
    # ansehen/bearbeiten → 302 nach /erw/<pk>/; POST loeschen auf „Fest“ → 403
def test_eigene_bereiche_versteckt(client_kollegin, client_betreuung, test_erweiterung): ...
    # „Erw-Bereich“ nicht in SeitenFormular-Auswahl, nicht auf seiten:bereiche, nicht in verwaltung Bereiche-Liste;
    # seiten:bereich für ihn → 302 auf bereich_umleitung bzw. 404 wenn None
def test_beschluesse_uebersicht_mit_zeilen(client_kollegin, test_erweiterung): ...
    # Beschluss auf Erw-Seite erscheint nicht einzeln; Zeile „Erw-Gesamt“ erscheint; Gremium-Filter wirkt auf beide
def test_stand_ansicht_zeigt_stand_html(client_kollegin, test_erweiterung): ...
```

- [ ] **Step 3: Tests laufen lassen** – `$T tests/test_erweiterung.py -v` → FAIL (Modul fehlt).

- [ ] **Step 4: Umsetzen**
  - `Stand.zusatzdaten = models.JSONField(default=dict, blank=True)` + Migration.
  - `seiten/erweiterung.py` wie oben.
  - `dienste._neuer_stand` speichert `zusatzdaten(seite)`; `speichern` erkennt Änderung auch an `zusatzdaten(seite) != (seite.aktueller_stand.zusatzdaten if seite.aktueller_stand else {})`; `wiederherstellen` ruft für jede Erweiterung mit Schlüssel in `stand.zusatzdaten` `zurueckholen` vor dem neuen Stand; `suchvektor_aktualisieren` hängt die B- und C-Texte aller Erweiterungen an (Gewichte B und C).
  - `rechte.sichtbare_seiten` schließt `e.seiten()` jeder Erweiterung mit `not e.aktiv()` aus. `views._seite` wirft 404 für solche Seiten. `verwaltung.views.papierkorb` und `_im_papierkorb` ebenso.
  - `views.ansehen`/`bearbeiten`: erste nicht-leere `umleitung(seite, aktion)` → Redirect. `views.loeschen`: `loeschbar` False → `PermissionDenied`.
  - Bereiche: `SeitenFormular`, `views.bereiche`, Verwaltungsliste Bereiche (`_listen_kontext`, `umbenennen`/`verschieben`/`loeschen` → 404) schließen `e.bereiche()` aller Erweiterungen (unabhängig von `aktiv`) aus. `views.bereich`: gehört er zu einer Erweiterung → `bereich_umleitung` oder 404, bei inaktiver Erweiterung 404.
  - `views.beschluesse` baut `BeschlussZeile`n: Seitenbeschlüsse ohne `verdeckte_beschluesse()` aller Erweiterungen plus `beschluss_zeilen(nutzer, gremium)` aktiver Erweiterungen, sortiert nach `(datum, erstellt)` absteigend; Vorlage rendert nur `BeschlussZeile`.
  - `vorlagen/seiten/stand.html` zeigt über dem Inhalt die `stand_html` aller Erweiterungen (im View zusammengesetzt, `mark_safe` nur dort, die Erweiterung verantwortet die Sicherheit).
  - `Zusatzfunktion.einrichten_url`; `verwaltung/zusatz.html` zeigt bei eingeschalteter Funktion mit `einrichten_url` den Knopf „Einrichten“.

- [ ] **Step 5: Gesamte Suite** – `$T -q` → alles grün (die 420 bisherigen Tests plus neue); `ruff check .` sauber; `makemigrations --check` ohne Änderungen.

- [ ] **Step 6: Commit** – `git commit -m "Kern: Erweiterungspunkt für Seiten (Zusatzdaten im Stand, Sichtbarkeit, Bereiche, Beschlüsse)"`

---

### Task 2: App `arbeitsplan` – Lehrplan, Modelle, Registrierung

**Files:**
- Create: `arbeitsplan/{__init__,apps,lehrplan,gliederung,models,erweiterung,urls,views}.py`, `arbeitsplan/migrations/0001_initial.py`, `tests/test_ap_lehrplan.py`, `tests/test_ap_grundlagen.py`
- Modify: `schulwissen/einstellungen.py` (INSTALLED_APPS: `"arbeitsplan.apps.ArbeitsplanConfig"` nach `verwaltung`), `schulwissen/urls.py` (`path("", include("arbeitsplan.urls"))`)

**Interfaces:**
- Produces (`arbeitsplan/lehrplan.py`, Dateien einmal geladen, `functools.cache`):
  ```python
  @dataclass(frozen=True)
  class Fach: schluessel: str; name: str; bereiche: tuple[tuple[str, str], ...]   # (Kürzel, Name) in Lehrplan-Reihenfolge
  @dataclass(frozen=True)
  class Kompetenz: id: str; bereich: str; bereich_name: str; schwerpunkt_nr: int; schwerpunkt: str; stufe: str; text: str
  def faecher() -> list[Fach]
  def fach(schluessel: str) -> Fach | None
  def kompetenzen(fach_schluessel: str) -> list[Kompetenz]          # Dateireihenfolge
  def kompetenz_index(fach_schluessel: str) -> dict[str, Kompetenz]
  def stufen_fuer(jahrgaenge: Iterable[int]) -> set[str] | None
  KUERZEL: dict[str, str] = {"deutsch": "D", "englisch": "E", "kunst": "KU", "mathematik": "M", "musik": "MU", "philosophie": "PP", "religion-evangelisch": "ER", "religion-katholisch": "KR", "sachunterricht": "SU", "sport": "SP"}
      # ⊆{1,2} → {"S","D"}; ⊆{3,4} → {"K","D"}; gemischt oder leer → None (= alle)
  ```
- Produces (`arbeitsplan/gliederung.py`): `KAPITEL: tuple[Kapitel, ...]` mit `Kapitel(schluessel: str, titel: str, hinweis: str)` für `1`, `2.2`, `2.3`, `2.4`, `2.5`, `3`, `4` – Titel wörtlich aus Spec §7.2; Hinweis 2–4 Sätze sinngemäß QUA-LiS in Du-Form. `KAPITEL_4_START: str` = HTML-Tabelle mit Kopfzeile „Was?“, „Wer?“, „Wann bzw. bis wann?“ und zwei leeren Zeilen.
- Produces (`arbeitsplan/models.py`):
  - `Arbeitsplan(fach: CharField(40, unique), bereich: FK seiten.Bereich PROTECT, erstellt)`; Eigenschaft `fach_obj -> Fach`.
  - `Planseite(seite: OneToOne Seite CASCADE related_name="planseite", plan: FK Arbeitsplan CASCADE related_name="planseiten", art: "kapitel"|"vorhaben", kapitel: CharField(5, blank), reihenfolge: PositiveIntegerField(default=0))`; Constraint eindeutig `(plan, kapitel)` für `art="kapitel"`.
  - `Steckbrief(seite: OneToOne Seite CASCADE related_name="steckbrief", jahrgaenge: ArrayField(PositiveSmallIntegerField), zeitumfang: PositiveSmallIntegerField(null), quartal: CharField(2, blank, choices Q1–Q4), ritual: bool, rhythmus: CharField(120, blank), waechst_mit: TextField(blank), schwerpunkt: ArrayField(CharField(20), default=list), beruehrt: ArrayField(CharField(20), default=list), zugaenge: TextField(blank), materialien: TextField(blank), leistung: TextField(blank), kooperation_faecher: ArrayField(CharField(40), default=list), kooperation_text: CharField(300, blank))`; `als_dict() -> dict` (JSON-fähig, alle Felder) und `aus_dict(d) -> None`.
  - `Gesamtbeschluss(plan: FK Arbeitsplan CASCADE, gremium: FK seiten.Gremium PROTECT, datum, protokoll_seite: FK Seite null SET_NULL, protokoll_link, eingetragen_von, erstellt, beschluesse: M2M seiten.Beschluss)`, Ordnung `-datum, -erstellt, -id`.
- Produces (`arbeitsplan/erweiterung.py`): `ArbeitsplanErweiterung(Seitenerweiterung)` mit `schluessel="arbeitsplan"`, `aktiv()` = `zusatz.ist_an("arbeitsplaene")`, `seiten()` = `Q(planseite__isnull=False)`, `bereiche()` = Oberbereich „Arbeitspläne“ und alle `Arbeitsplan.bereich`. Übrige Methoden folgen in Task 3–6.
- Produces (`apps.py`): registriert `Zusatzfunktion("arbeitsplaene", "Arbeitspläne", "Schuleigene Arbeitspläne nach QUA-LiS: Unterrichtsvorhaben, Rituale und Kompetenzen je Fach.", kachel=Kachel("Arbeitspläne", "arbeitsplan:liste", "mint", "s-buch"), navigation=[("Arbeitspläne", "arbeitsplan:liste")], einrichten_url="arbeitsplan:einrichten")` und die Erweiterung.

- [ ] **Step 1: Tests schreiben**

```python
# tests/test_ap_lehrplan.py
def test_faecher_und_kompetenzen():
    assert [f.schluessel for f in lehrplan.faecher()][:2] == ["deutsch", "englisch"]
    assert len(lehrplan.faecher()) == 10
    assert len(lehrplan.kompetenzen("deutsch")) == 117
    k = lehrplan.kompetenz_index("deutsch")["SZ1.01D"]
    assert (k.bereich, k.stufe) == ("SZ", "D")
    assert lehrplan.fach("gibt-es-nicht") is None
@pytest.mark.parametrize("jg,erwartet", [({1}, {"S","D"}), ({1,2}, {"S","D"}), ({3,4}, {"K","D"}), ({4}, {"K","D"}), ({2,3}, None), (set(), None)])
def test_stufen_fuer(jg, erwartet): assert lehrplan.stufen_fuer(jg) == erwartet
def test_jede_fachdatei_vorhanden():
    for f in lehrplan.faecher(): assert lehrplan.kompetenzen(f.schluessel)

# tests/test_ap_grundlagen.py
def test_zusatzfunktion_registriert_und_aus(): assert "arbeitsplaene" in [z.schluessel for z in zusatz.alle()]; assert not zusatz.ist_an("arbeitsplaene")
def test_steckbrief_dict_rundreise(db): ...   # als_dict → aus_dict → gleiche Werte
def test_kapitel_eindeutig_je_plan(db): ...   # zweite Planseite gleiches kapitel → IntegrityError
```

- [ ] **Step 2: `$T tests/test_ap_lehrplan.py tests/test_ap_grundlagen.py -v`** → FAIL.
- [ ] **Step 3: Umsetzen** wie Interfaces; `urls.py` mit `app_name = "arbeitsplan"` und vorerst den Namen `liste` und `einrichten` (Views dürfen in Task 3 entstehen; hier genügt ein 404-Platzhalter mit `@zusatz_noetig("arbeitsplaene")`, damit `reverse` funktioniert).
- [ ] **Step 4: `$T -q`**, `ruff`, `makemigrations --check` → grün.
- [ ] **Step 5: Commit** – `"Arbeitspläne: App, Lehrplan, Modelle"`

---

### Task 3: Arbeitsplan anlegen, Liste, Kapitelseiten

**Files:**
- Create: `arbeitsplan/dienste.py`, `vorlagen/arbeitsplan/{liste,einrichten,kapitel,kapitel_bearbeiten,_kopf}.html`, `tests/test_ap_anlegen.py`
- Modify: `arbeitsplan/views.py`, `urls.py`, `erweiterung.py`, `dateien/pausenhof.css`, `tests/conftest.py`

**Interfaces:**
- Produces: `plan_anlegen(fach_schluessel: str, nutzer) -> tuple[Arbeitsplan, list[str]]` – idempotent, in `transaction.atomic` mit `pg_advisory_xact_lock(<feste Zahl>)`; legt bei Bedarf den Oberbereich „Arbeitspläne“, den Bereich „Arbeitsplan <Fach.name>“ (Unterbereich), den `Arbeitsplan` und jedes fehlende Kapitel als Seite (`seiten.dienste.anlegen`, Titel `"<schluessel> <titel>"`, Inhalt leer bzw. `KAPITEL_4_START`, Bereich des Plans) samt `Planseite(art="kapitel")` an; gibt die neu angelegten Kapitelschlüssel zurück. Unbekanntes Fach → `ValueError`.
- Produces URLs: `arbeitsplan:liste` `arbeitsplaene/`; `arbeitsplan:einrichten` `arbeitsplaene/einrichten/` (GET Fächerliste, nur Betreuung); `arbeitsplan:anlegen` `arbeitsplaene/einrichten/<fach>/` (POST, nur Betreuung); `arbeitsplan:uebersicht` `arbeitsplaene/<fach>/` (in Task 5 ausgebaut, hier: Kopf mit Kapitel-Links); `arbeitsplan:kapitel` `arbeitsplaene/<fach>/kapitel/<schluessel>/`; `arbeitsplan:kapitel_bearbeiten` `…/bearbeiten/`. Alle mit `@login_required` und `@zusatz_noetig("arbeitsplaene")`.
- Produces (Erweiterung): `umleitung` für Kapitelseiten → `arbeitsplan:kapitel`/`kapitel_bearbeiten`; `bereich_umleitung` → Plan-Übersicht bzw. Liste für den Oberbereich; `loeschbar` → False für Kapitel.
- Produces Fixture `arbeitsplan_an(db, kollegin)`: Funktion an, `plan_anlegen("deutsch", kollegin)`, liefert den Plan.

- [ ] **Step 1: Tests schreiben** (`tests/test_ap_anlegen.py`)

```python
def test_anlegen_legt_alle_kapitel_an(kollegin, betreuung): ...
    # plan, neu = plan_anlegen("deutsch", betreuung) → neu == ["1","2.2","2.3","2.4","2.5","3","4"]
    # Bereich „Arbeitsplan Deutsch“ unter „Arbeitspläne“; Kapitel 4 enthält "Wann bzw. bis wann?"
def test_anlegen_ist_wiederholbar_und_repariert(betreuung): ...
    # zweiter Aufruf → neu == []; Kapitel „2.3“-Seite endgültig löschen → dritter Aufruf → neu == ["2.3"]
def test_anlegen_gleichzeitig_ergibt_einen_plan(transactional_db, betreuung): ...
    # zwei Threads rufen plan_anlegen("deutsch") → Arbeitsplan.objects.count() == 1, je Kapitel genau eine Planseite
def test_einrichten_nur_betreuung(client_kollegin, client_betreuung): ...
    # Funktion an; kollegin GET einrichten → 403; betreuung sieht 10 Fächer; POST anlegen deutsch → 302, Knopf heißt danach „Arbeitsplan prüfen“
def test_aus_404(client_betreuung, arbeitsplan_an): ...   # Funktion aus → liste/einrichten/kapitel → 404; Kapitelseite per seiten:ansehen → 404
def test_kapitel_ansehen_bearbeiten(client_kollegin, arbeitsplan_an): ...
    # seiten:ansehen der Kapitelseite → 302 auf arbeitsplan:kapitel; Hinweistext sichtbar;
    # bearbeiten speichert Inhalt (Titel unverändert, kein Titelfeld im Formular), Verlauf hat 2 Stände;
    # POST seiten:loeschen → 403; Seite erscheint nicht in seiten:bereiche
def test_liste_leer_und_gefuellt(client_kollegin): ...
    # an, kein Plan → Hinweis „Noch kein Arbeitsplan“; nach Anlegen Kachel „Deutsch“
```

- [ ] **Step 2: `$T tests/test_ap_anlegen.py -v`** → FAIL.
- [ ] **Step 3: Umsetzen.** Kapitelseite zeigt: Brotkrumen „Arbeitspläne › Arbeitsplan Deutsch“, Titel, Siegel (`seiten/_siegel.html`), einklappbaren Hinweis (`<details>`), Inhalt, Anhänge (`seiten/_anhaenge.html`), verwandte Seiten, Links „Bearbeiten“ und „Verlauf“ (generische `seiten:verlauf`). Bearbeiten: Inhalt (Editor) und Schlagworte, Konflikterkennung wie `seiten.views.bearbeiten` (Konfliktseite `seiten/konflikt.html` wiederverwenden). Einrichten-Seite: je Fach Name und Knopf „Arbeitsplan anlegen“ bzw. „Arbeitsplan prüfen“; Meldung nach Prüfen: „Alles vollständig.“ oder „Ergänzt: Kapitel 2.3“.
- [ ] **Step 4: `$T -q`**, `ruff`, `makemigrations --check`.
- [ ] **Step 5: Commit** – `"Arbeitspläne: anlegen, Liste, Kapitelseiten"`

---

### Task 4: Unterrichtsvorhaben mit Steckbrief und Kompetenzauswahl

**Files:**
- Create: `arbeitsplan/formulare.py`, `vorlagen/arbeitsplan/{vorhaben,vorhaben_formular,_steckbrief,_kompetenzauswahl,vorhaben_konflikt}.html`, `tests/test_ap_vorhaben.py`
- Modify: `arbeitsplan/dienste.py`, `erweiterung.py`, `views.py`, `urls.py`, `dateien/oberflaeche.js` (Alpine-Teil der Kompetenzauswahl), `dateien/pausenhof.css`

**Interfaces:**
- Consumes: `seiten.dienste.anlegen(beim_anlegen=)`, `speichern(beim_speichern=)`, `Konflikt`; `lehrplan.*`.
- Produces:
  - `SteckbriefFormular(plan: Arbeitsplan, data=None, initial=None, vorhanden: Steckbrief | None = None)` mit Feldern `titel`, `jahrgaenge` (MultipleChoice 1–4, Pflicht, Fehler „Bitte wähle mindestens einen Jahrgang.“), `zeitumfang`, `quartal`, `ritual`, `rhythmus`, `waechst_mit`, `zugaenge`, `materialien`, `leistung` (Editor), `kooperation_faecher` (alle Fächer außer dem eigenen), `kooperation_text`, `schlagworte`, `inhalt` (Label „Weitere Hinweise“), `basis_stand_id`, `trotzdem`; Kompetenzen kommen als POST-Felder `k_<id>` ∈ {`""`, `"s"`, `"b"`} und landen in `cleaned_data["schwerpunkt"]`/`["beruehrt"]` (Lehrplan-Reihenfolge). IDs aus `vorhanden`, die nicht im Lehrplan stehen, bleiben unverändert erhalten. Bei `ritual=False` werden `rhythmus` und `waechst_mit` geleert, bei `ritual=True` `quartal`.
  - `vorhaben_anlegen(plan, nutzer, daten: dict) -> Seite` und `vorhaben_speichern(seite, nutzer, daten: dict, *, basis_stand_id, trotzdem) -> Stand` (wirft `seiten.dienste.Konflikt`). Neue Vorhaben bekommen `reihenfolge = max+1` im Plan.
  - URLs: `arbeitsplan:vorhaben_neu` `arbeitsplaene/<fach>/vorhaben/neu/`, `arbeitsplan:vorhaben` `arbeitsplaene/vorhaben/<pk>/`, `arbeitsplan:vorhaben_bearbeiten` `…/bearbeiten/`.
  - Erweiterung: `schnappschuss` = `steckbrief.als_dict()` für Vorhaben, sonst `None`; `zurueckholen` = `aus_dict`; `suchtext` = (B: Steckbrieftexte über `nur_text` + Rhythmus + Kooperationstext, C: Texte der gewählten Kompetenzen); `stand_html` rendert `_steckbrief.html` aus dem Schnappschuss; `umleitung` für Vorhaben → `arbeitsplan:vorhaben`/`vorhaben_bearbeiten`.
  - `kompetenz_gruppen(fach, schwerpunkt, beruehrt) -> list[KB]` für die Anzeige: je Kompetenzbereich (Überschrift „KB <n>: <bereichName>“, n = Position in `Fach.bereiche`) die gewählten Kompetenzen mit Kennzeichen Schwerpunkt/berührt; unbekannte IDs am Ende als „Unbekannte Kompetenz <id>“.

- [ ] **Step 1: Tests schreiben** (`tests/test_ap_vorhaben.py`)

```python
def test_vorhaben_anlegen_minimal(client_kollegin, arbeitsplan_an): ...
    # POST nur titel „Gut ankommen!“ + jahrgaenge [1,2] → 302 auf arbeitsplan:vorhaben; Steckbrief jahrgaenge == [1,2]
def test_ohne_jahrgang_fehler(client_kollegin, arbeitsplan_an): ...   # Fehlermeldung „Bitte wähle mindestens einen Jahrgang.“
def test_kompetenzen_schwerpunkt_und_beruehrt(client_kollegin, arbeitsplan_an): ...
    # k_SZ1.01D=s, k_SZ1.03S=b → schwerpunkt ["SZ1.01D"], beruehrt ["SZ1.03S"];
    # Ansicht zeigt „KB 1: Sprechen und Zuhören“, „Die Schülerinnen und Schüler …“, beide Texte, „berührt“
def test_ritual_felder(client_kollegin, arbeitsplan_an): ...
    # ritual an, rhythmus „wöchentlich“, quartal „Q1“ → quartal "" gespeichert; Ansicht zeigt „wöchentlich“
def test_nur_steckbrief_geaendert_neuer_stand_und_konflikt(client_kollegin, kollegin, arbeitsplan_an): ...
    # Review Focus 2: A und B laden Formular (gleicher basis_stand_id); A ändert nur zeitumfang → neuer Stand;
    # B speichert → Konfliktseite (200, „inzwischen geändert“), Steckbrief hat A's Wert
def test_wiederherstellen_holt_steckbrief(client_kollegin, arbeitsplan_an): ...
    # Review Focus 3: jahrgaenge [1] → [3,4] und Kompetenz geändert → alter Stand wiederherstellen → [1] und alte Kompetenz;
    # Verlaufsansicht des alten Stands zeigt dessen Jahrgang
def test_unbekannte_kompetenz_bleibt(client_kollegin, arbeitsplan_an): ...
    # Review Focus 4: steckbrief.schwerpunkt = ["XX9.99Z", "SZ1.01D"] direkt gesetzt → Ansicht 200 mit „Unbekannte Kompetenz XX9.99Z“;
    # Bearbeiten-POST ohne k_XX9.99Z → schwerpunkt enthält weiter "XX9.99Z"
def test_suche_findet_vorhaben_ueber_kompetenz_und_zugaenge(kollegin, arbeitsplan_an): ...
    # Zugänge „Kamishibai“ → suche.suchen(kollegin, "Kamishibai") findet es; Kompetenztext-Wort ebenso
def test_kooperation_ohne_eigenes_fach(client_kollegin, arbeitsplan_an): ...   # Auswahl enthält „Kunst“, nicht „Deutsch“
def test_vorhaben_in_papierkorb_und_zurueck(client_kollegin, client_betreuung, arbeitsplan_an): ...
```

- [ ] **Step 2: `$T tests/test_ap_vorhaben.py -v`** → FAIL.
- [ ] **Step 3: Umsetzen.**
  - Ansicht wie der QUA-LiS-Kasten (Spec §7.3): Kopf „Titel · ca. N Std. bzw. Rhythmus · Jahrgang (jahrgang_kurz aus Task 5, hier vorerst einfache Anzeige zulässig)“, Kennzeichen „↻ Ritual“ und „fächerübergreifend (KU, MU)“ (Kürzel aus `lehrplan.KUERZEL`), Kompetenzen gruppiert, drei Textfelder zweispaltig ab 768 px, „So wächst es mit“ bei Ritualen, Kooperationen, „Weitere Hinweise“, Anhänge, verwandte Seiten, Siegel, Bearbeiten/Verlauf/In den Papierkorb.
  - Kompetenzauswahl (`_kompetenzauswahl.html`): je Kompetenzbereich und Schwerpunkt eine Gruppe, je Kompetenz drei Radioknöpfe (—, Schwerpunkt, berührt) mit Kompetenz-ID als `data-stufe`. Alpine filtert ohne Serveranfrage nach Suchtext und nach `stufen_fuer` der angehakten Jahrgänge (Schalter „alle zeigen“); gewählte Kompetenzen bleiben immer sichtbar. Ohne JavaScript sind alle sichtbar.
  - Bearbeiten in `transaction.atomic`; der `beim_speichern`-Rückruf schreibt den Steckbrief.
- [ ] **Step 4: `$T -q`**, `ruff`, `makemigrations --check`.
- [ ] **Step 5: Commit** – `"Arbeitspläne: Unterrichtsvorhaben mit Steckbrief und Kompetenzauswahl"`

---

### Task 5: Übersicht 2.1

**Files:**
- Create: `arbeitsplan/uebersicht.py`, `vorlagen/arbeitsplan/uebersicht.html`, `tests/test_ap_uebersicht.py`
- Modify: `arbeitsplan/dienste.py` (`verschieben`), `views.py`, `urls.py`, Vorhaben-Vorlagen (Jahrgangsanzeige), `dateien/pausenhof.css`

**Interfaces:**
- Produces (`arbeitsplan/uebersicht.py`):
  ```python
  def jahrgang_kurz(jg: Iterable[int]) -> str
      # {1,2}→"SEP (1/2)"; {3,4}→"3/4"; {3}→"Jg. 3"; zusammenhängend ≥3 → "1–4", "2–4"; sonst "1/3"
  def jahrgang_ueberschrift(jg: Iterable[int]) -> str
      # {1,2}→"Schuleingangsphase (1/2)"; sonst "Jahrgang " + jahrgang_kurz ohne "Jg. " → "Jahrgang 3/4", "Jahrgang 4", "Jahrgang 1–4"
  def gruppen_schluessel(jg) -> tuple[int, int]   # (min, len) – Sortierung
  @dataclass class Zeile: seite: Seite; steckbrief: Steckbrief; faecherverbindend: list[str]
  @dataclass class Uebersicht: rituale: list[Zeile]; gruppen: list[tuple[str, list[Zeile]]]; fehlend: list[Fehlend]; aus_anderen: list[Seite]
  @dataclass class Fehlend: kompetenz: Kompetenz; nur_beruehrt: bool
  def uebersicht(plan, nutzer, jahrgang: int | None = None) -> Uebersicht
  def fehlende_kompetenzen(plan) -> list[Fehlend]      # nach Lehrplan-Reihenfolge
  ```
- Produces (`dienste.py`): `verschieben(seite, richtung: Literal["hoch", "runter"]) -> None` – tauscht `reihenfolge` mit dem Nachbarn derselben Gruppe (gleiche Jahrgangsmenge und gleiches `ritual`), unter Zeilensperre; am Rand nichts tun; erzeugt keinen Stand. URL `arbeitsplan:verschieben` `arbeitsplaene/vorhaben/<pk>/verschieben/` (POST `richtung`).

- [ ] **Step 1: Tests schreiben** (`tests/test_ap_uebersicht.py`)

```python
@pytest.mark.parametrize("jg,kurz,ueber", [({1,2},"SEP (1/2)","Schuleingangsphase (1/2)"), ({3,4},"3/4","Jahrgang 3/4"), ({4},"Jg. 4","Jahrgang 4"), ({1,2,3,4},"1–4","Jahrgang 1–4"), ({1,3},"1/3","Jahrgang 1/3")])
def test_jahrgang_texte(jg, kurz, ueber): ...
def test_gruppen_und_rituale(kollegin, arbeitsplan_an): ...
    # Vorhaben A [3,4], B [1,2], C [4], Ritual R [1,2] → rituale == [R]; Gruppen-Überschriften in Reihenfolge
    # ["Schuleingangsphase (1/2)", "Jahrgang 3/4", "Jahrgang 4"]
def test_filter_jahrgang(kollegin, arbeitsplan_an): ...   # jahrgang=4 → A und C, nicht B
def test_verschieben(client_kollegin, arbeitsplan_an): ...
    # zwei Vorhaben [1,2]: „runter“ auf das erste tauscht; Stand-Anzahl unverändert; am Rand keine Änderung
def test_abdeckung(kollegin, arbeitsplan_an): ...
    # ohne Vorhaben → 117 fehlend; Vorhaben mit Schwerpunkt SZ1.01D → 116; Kompetenz nur berührt → nur_beruehrt True;
    # Ritual zählt mit; Vorhaben im Papierkorb zählt nicht und erscheint nirgends
def test_aus_anderen_faechern(kollegin, betreuung, arbeitsplan_an): ...
    # Plan Kunst anlegen; Deutsch-Vorhaben mit kooperation_faecher ["kunst"] → in uebersicht(kunst).aus_anderen, nicht in Kunst-Abdeckung
def test_uebersicht_seite(client_kollegin, arbeitsplan_an): ...
    # 200; enthält Kapitel-Links, „+ Vorhaben“, Hinweis „117 Kompetenzerwartungen sind noch in keinem Vorhaben Schwerpunkt“
```

- [ ] **Step 2: `$T tests/test_ap_uebersicht.py -v`** → FAIL.
- [ ] **Step 3: Umsetzen** nach der Skizze in Spec §7.4 (Kopf mit Siegel-Platz für Task 6, Kapitelleiste, Jahrgangsfilter als Pillen-Links `?jahrgang=n`, Ritual-Leiste, Gruppen mit nummerierten Zeilen und ↑/↓-Knöpfen als kleine POST-Formulare, Abdeckungshinweis als `<details>` mit Liste nach Kompetenzbereich, „Fächerübergreifend aus anderen Fächern“ am Ende). Leere Übersicht: freundliche Einladung „Leg das erste Unterrichtsvorhaben an.“
- [ ] **Step 4: `$T -q`**, `ruff`.
- [ ] **Step 5: Commit** – `"Arbeitspläne: Übersicht 2.1 mit Reihenfolge, Filter und Abdeckung"`

---

### Task 6: Gesamtbeschluss und Druckansicht

**Files:**
- Create: `arbeitsplan/beschluss.py`, `vorlagen/arbeitsplan/{beschliessen,drucken}.html`, `tests/test_ap_beschluss.py`
- Modify: `arbeitsplan/erweiterung.py`, `views.py`, `urls.py`, `vorlagen/arbeitsplan/uebersicht.html`, `dateien/pausenhof.css` (`@media print`)

**Interfaces:**
- Consumes: `seiten.beschluesse.eintragen`, `seiten.formulare.BeschlussFormular`, `seiten.erweiterung.BeschlussZeile`.
- Produces:
  - `beschliessen(plan, nutzer, *, gremium, datum, protokoll_seite=None, protokoll_link="") -> Gesamtbeschluss` – in einer Transaktion je nicht gelöschter Planseite ein Seitenbeschluss, alle an den Gesamtbeschluss gehängt.
  - `@dataclass PlanSiegel: beschluss: Gesamtbeschluss; geaendert: list[Seite]; neu: list[Seite]; geloescht: list[Seite]` mit Eigenschaft `anzahl`.
  - `siegel(plan) -> PlanSiegel | None` – letzter Gesamtbeschluss; `geaendert` = beschlossene Seiten, deren aktueller Stand ≠ beschlossener Stand (nicht gelöscht); `neu` = Planseiten (nicht gelöscht) ohne Beschluss in diesem Gesamtbeschluss; `geloescht` = beschlossene Seiten, die jetzt im Papierkorb liegen.
  - Erweiterung: `verdeckte_beschluesse()` = Beschlüsse, die an einem Gesamtbeschluss hängen; `beschluss_zeilen(nutzer, gremium)` = je Plan der neueste Gesamtbeschluss (gefiltert nach Gremium, falls gesetzt) als `BeschlussZeile(titel="Arbeitsplan <Fach>", url=uebersicht, geaendert=siegel.anzahl > 0)`.
  - URLs: `arbeitsplan:beschliessen` `arbeitsplaene/<fach>/beschliessen/` (GET/POST), `arbeitsplan:drucken` `arbeitsplaene/<fach>/drucken/`.

- [ ] **Step 1: Tests schreiben** (`tests/test_ap_beschluss.py`)

```python
def test_beschliessen_siegelt_alle_seiten(client_kollegin, arbeitsplan_an, gremium): ...
    # 2 Vorhaben + 7 Kapitel → 9 Seitenbeschlüsse; jede Seite zeigt Siegel; Übersicht zeigt „Beschlossen · <Gremium> <Datum>“
def test_seitdem_geaendert(kollegin, arbeitsplan_an, gremium): ...
    # danach: Vorhaben 1 geändert, Vorhaben 3 neu, Vorhaben 2 in Papierkorb → geaendert/neu/geloescht je genau diese, anzahl 3
def test_einzelbeschluss_aendert_plansiegel_nicht(kollegin, arbeitsplan_an, gremium): ...
def test_beschluesse_liste_eine_zeile(client_kollegin, arbeitsplan_an, gremium): ...
    # seiten:beschluesse enthält „Arbeitsplan Deutsch“ genau einmal, keine Kapiteltitel; Funktion aus → Zeile weg
def test_endgueltig_geloeschtes_vorhaben_bricht_nichts(client_betreuung, arbeitsplan_an, gremium): ...
    # beschließen, Vorhaben in Papierkorb, endgültig löschen → Übersicht und Beschlussliste 200
def test_druckansicht(client_kollegin, arbeitsplan_an): ...
    # 200; Reihenfolge der Überschriften 1, 2.1, 2.2, 2.3, 2.4, 2.5, 3, 4; Vorhaben als Kästen mit Kompetenzen
```
(`gremium`-Fixture: `Gremium.objects.get_or_create(name="Lehrerkonferenz")[0]` – falls nicht vorhanden, in `conftest.py` ergänzen.)

- [ ] **Step 2: `$T tests/test_ap_beschluss.py -v`** → FAIL.
- [ ] **Step 3: Umsetzen.** Formular wie `BeschlussFormular`; Übersicht-Kopf: Siegel + „seitdem geändert: N“ als `<details>` mit drei Listen. Druckansicht ohne Navigation, Kästen brechen nicht über Seitenränder (`break-inside: avoid`), Knopf „Drucken“ ruft `window.print()` (nur mit JS sichtbar).
- [ ] **Step 4: `$T -q`**, `ruff`, `makemigrations --check`.
- [ ] **Step 5: Commit** – `"Arbeitspläne: Gesamtbeschluss und Druckansicht"`

---

### Task 7: Anleitung, Abnahme im Browser

**Files:**
- Modify: `BETREUUNG.md` (Abschnitt „Arbeitspläne einschalten“), `README.md` (Funktionsliste), `tests/test_doku.py` falls es Abschnitte prüft
- Create: `docs/screenshots/arbeitsplan-*.png` (Übersicht, Vorhaben, Bearbeiten; je 390 und 1440 px)

- [ ] **Step 1:** `BETREUUNG.md`: in Alltagssprache, Du-Form – einschalten, Fach anlegen, „Arbeitsplan prüfen“, was Ausschalten bewirkt (nichts geht verloren). README: eine Zeile in der Funktionsliste.
- [ ] **Step 2: Abnahme** in einer frischen, isolierten Umgebung (eigener Compose-Projektname, z. B. `-p sw-ap-abnahme`, danach mit Volumes entfernen): Betreuung schaltet ein, legt Deutsch an; Kollegin legt „Gut ankommen!“ (SEP, ca. 15 Std., Kompetenzen wie QUA-LiS-Beispiel) und das Ritual „Lust auf Lesen!“ (wöchentlich) an, sucht „Kamishibai“, beschließt den Plan, öffnet die Druckansicht – bei 390 und 1440 px. Bildschirmfotos ablegen. Kein Seitenfehler, keine Konsolenfehler.
- [ ] **Step 3: `$T -q`**, `ruff` → grün.
- [ ] **Step 4: Commit** – `"Arbeitspläne: Anleitung und Bildschirmfotos"`
