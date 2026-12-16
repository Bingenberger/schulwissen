# Konzepte mit Kapiteln – Bauplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eine normale Seite (Hauptseite) bekommt Kapitel und Unterkapitel als eigene Seiten, mit Navigation „Inhalt“ in der Randspalte, Blättern, einem Beschluss für das ganze Konzept samt Siegel und einer Druckansicht des ganzen Konzepts.

**Architecture:** `Seite` bekommt `oberseite` (Selbstverweis) und `kapitelstelle`. Alle Kapitel-Logik liegt in einem neuen Modul `seiten/kapitel.py`; `seiten/dienste.py` ruft es für Vererbung, Papierkorb und endgültiges Löschen. Der Konzeptbeschluss bleibt ein gewöhnlicher `Beschluss` an der Hauptseite und hält die Kapitelstände in einem JSON-Feld fest; das Siegel folgt dem Muster von `arbeitsplan/beschluss.py`, die Arbeitspläne selbst bleiben unberührt.

**Tech Stack:** Django 5.2, PostgreSQL 16, pytest-django, HTMX/Alpine nur wo schon vorhanden, `dateien/pausenhof.css`, Vorlagen in `vorlagen/`.

**Spec:** `docs/superpowers/specs/2026-12-16-konzept-kapitel-design.md`

## Global Constraints

- Höchstens **zwei Kapitelebenen** unter der Hauptseite (Kapitel, Unterkapitel).
- Ein Beschluss betrifft **immer das ganze Konzept**; „Beschluss eintragen“ nur an der Hauptseite.
- Kapitel übernehmen **Bereich** und **„Nur für die Betreuung“** der Hauptseite; Kapitel haben kein Datum.
- Keine Kapitel an Seiten einer Seitenerweiterung (Arbeitspläne) und an Seiten mit Datum (Protokolle).
- Umordnen mit ↑/↓ erzeugt **keinen** neuen Stand und zählt im Siegel nicht als Änderung.
- Arbeitspläne verhalten sich unverändert; alle bestehenden Tests bleiben grün, keine Testaussage wird abgeschwächt.
- Oberflächentexte in du-Form, kleines „du“. Exakte Texte: „Inhalt“, „Kapitel hinzufügen“, „Unterkapitel hinzufügen“, „Ganzes Konzept drucken“, „Beschlossen mit dem Konzept“, „seit dem Beschluss geändert“, „neu seit dem Beschluss“, „seit dem Beschluss gelöscht“.
- Gestaltung nach der Neugestaltung: `{% block form %}rand{% endblock %}`, `.rand-abschnitt`, `.knopfreihe`, `.nur-schmal`/`.nur-breit`, keine `font-weight` über 650, keine Inline-Styles oder -Skripte, alles bedienbar ohne JavaScript.
- Tests und Bildschirmfotos nur mit Beispieldaten (`*@example.org`, erfundene Namen).
- Testbefehl: `SW_DEBUG=true SW_SECRET_KEY=nur-fuer-tests SW_HINTERGRUND=false SW_DATABASE_URL=postgresql://schulwissen:test@127.0.0.1:55432/schulwissen .venv/bin/pytest`. Prüfung: `.venv/bin/ruff check .` – niemals `ruff format`.
- Commit-Trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Konzept „Nur für die Betreuung“: kein Kapiteltitel erreicht das Kollegium – weder Navigation, Suche, Startseite, Blättern noch Druck (Test in Task 4 und Task 5).
2. Wird die Hauptseite nachträglich auf „Nur für die Betreuung“ oder in einen anderen Bereich gestellt, folgen alle Kapitel sofort (Test in Task 1).
3. Kapitel im Papierkorb erscheinen nirgends in Navigation, Blättern, Druck; im Siegel als „gelöscht“ (Tests in Task 2, 3, 5).
4. Direkte POSTs an „Kapitel hinzufügen“ für ein Unterkapitel, eine Arbeitsplan-Seite, eine Protokollseite oder eine gelöschte Seite werden abgewiesen (Test in Task 2).
5. ↑ beim ersten und ↓ beim letzten Kapitel ändern nichts und werfen keinen Fehler; Umordnen ändert `aktueller_stand` nicht (Test in Task 1).

---

### Task 1: Datenmodell und Kapitel-Dienste

**Files:**
- Modify: `seiten/models.py` (Felder an `Seite`)
- Create: `seiten/migrations/0008_kapitel.py`
- Create: `seiten/kapitel.py`
- Modify: `seiten/dienste.py` (`speichern`, `in_papierkorb`, `aus_papierkorb`, `endgueltig_loeschen`)
- Test: `tests/test_kapitel.py`

**Interfaces:**
- Produces:
  - `Seite.oberseite = ForeignKey("self", null=True, blank=True, on_delete=PROTECT, related_name="kapitel")`, `Seite.kapitelstelle = PositiveIntegerField(default=0)`.
  - `seiten.kapitel.Eintrag` (frozen dataclass): `seite: Seite`, `nummer: str` („1“, „1.2“), `ebene: int` (1 oder 2).
  - `hauptseite(seite: Seite) -> Seite` – die Seite selbst, ihre Oberseite oder deren Oberseite.
  - `ebene(seite: Seite) -> int` – 0 Hauptseite, 1 Kapitel, 2 Unterkapitel.
  - `kann_kapitel_bekommen(seite: Seite) -> bool` – nicht gelöscht, `ebene < 2`, Hauptseite ohne `datum`, Hauptseite gehört zu keiner Seitenerweiterung (`erweiterung.oder(e.seiten() for e in erweiterung.alle())`).
  - `anlegen(oberseite: Seite, autor, titel: str) -> Seite` – über `dienste.anlegen` mit leerem Inhalt, Bereich/`nur_betreuung` der Hauptseite, `kapitelstelle` = größte Stelle unter Geschwistern + 1; `ValueError`, wenn `kann_kapitel_bekommen(oberseite)` falsch ist.
  - `gliederung(haupt: Seite) -> list[Eintrag]` – nicht gelöschte Kapitel in Lesereihenfolge (1, 1.1, 1.2, 2 …), sortiert nach `kapitelstelle`, dann `pk`; zwei Abfragen höchstens.
  - `lesefolge(haupt: Seite) -> list[Seite]` – Hauptseite, dann `gliederung` als Seiten.
  - `nachbarn(seite: Seite) -> tuple[Seite | None, Seite | None]` – vorherige/nächste in `lesefolge`.
  - `verschieben(seite: Seite, richtung: str) -> None` – `"hoch"`/`"runter"`, tauscht `kapitelstelle` mit dem nächsten nicht gelöschten Geschwister; am Rand nichts; kein neuer Stand.
  - `nachfahren(seite: Seite) -> QuerySet[Seite]` – alle Kapitel und Unterkapitel unter `seite`, gelöscht oder nicht.
  - `class KapitelGesperrt(Exception)` – Nachricht ist der Hinweistext für die Oberfläche.

- [ ] **Step 1: Failing tests in `tests/test_kapitel.py`** (Beispielnutzer aus `conftest.py`, Fixture `bereich`):
  - `test_anlegen_erbt_bereich_und_betreuung` – Hauptseite mit `bereich`, `nur_betreuung=True`; `anlegen(...)` → `k.bereich == bereich`, `k.nur_betreuung is True`, `k.datum is None`, `k.aktueller_stand_id` gesetzt.
  - `test_gliederung_nummern` – Hauptseite H, Kapitel A, B, Unterkapitel A1, A2 unter A → `[(e.nummer, e.seite.titel) for e in gliederung(H)] == [("1","A"),("1.1","A1"),("1.2","A2"),("2","B")]`.
  - `test_dritte_ebene_abgelehnt` – `anlegen(A1, …)` → `ValueError`.
  - `test_keine_kapitel_an_protokoll` – Seite mit `datum` → `kann_kapitel_bekommen` falsch.
  - `test_keine_kapitel_an_erweiterungsseite(test_erweiterung)` – Seite, die die Test-Erweiterung beansprucht → falsch.
  - `test_nachbarn` – in obiger Gliederung `nachbarn(A1) == (A, A2)`, `nachbarn(H) == (None, A)`, `nachbarn(B) == (A2, None)`.
  - `test_verschieben_tauscht_ohne_stand` – `verschieben(B, "hoch")` → Gliederung A/B vertauscht, Nummern neu, `B.aktueller_stand_id` unverändert.
  - `test_verschieben_am_rand_nichts` – `verschieben(A, "hoch")` und `verschieben(B, "runter")` am Rand → Gliederung unverändert, keine Ausnahme.
  - `test_hauptseite_aendert_kapitel_mit` – `dienste.speichern(H, …, bereich=anderer, nur_betreuung=True, …)` → alle `nachfahren(H)` haben neuen Bereich und `nur_betreuung=True`.
  - `test_papierkorb_nimmt_kapitel_mit` – `in_papierkorb(H)` → H, A, A1, A2, B gelöscht; `aus_papierkorb(H)` → alle wieder da.
  - `test_frueher_geloeschtes_bleibt_geloescht` – zuerst `in_papierkorb(B)`, später `in_papierkorb(H)`, dann `aus_papierkorb(H)` → B bleibt gelöscht.
  - `test_kapitel_ohne_oberseite_nicht_zurueck` – `in_papierkorb(H)`; `aus_papierkorb(A)` → `KapitelGesperrt`, Nachricht enthält „H“.
  - `test_geloeschtes_kapitel_nicht_in_gliederung` – `in_papierkorb(A)` → `gliederung(H)` enthält nur B mit Nummer „1“.
  - `test_endgueltig_loeschen_mit_kapiteln` – `endgueltig_loeschen(H)` → keine der fünf Seiten existiert mehr.

- [ ] **Step 2: Run** `$T tests/test_kapitel.py -q` → alle FAIL (Import-/Feldfehler).

- [ ] **Step 3: Implement** Modellfelder + Migration (`makemigrations seiten --name kapitel`), `seiten/kapitel.py` nach den Signaturen oben. In `dienste.py`:
  - `speichern`: Ist `seite` ein Kapitel, werden `bereich`/`nur_betreuung` von der Hauptseite genommen (übergebene Werte ignoriert). Ist sie Hauptseite, nach dem Speichern `nachfahren(seite).update(bereich=…, nur_betreuung=…)`.
  - `in_papierkorb`: derselbe Zeitstempel für die Seite und alle **nicht gelöschten** Nachfahren.
  - `aus_papierkorb`: `KapitelGesperrt(f"Hole zuerst „{titel}“ aus dem Papierkorb.")`, wenn eine Oberseite gelöscht ist; sonst Seite und die Nachfahren mit **genau ihrem** `geloescht_am` zurück.
  - `endgueltig_loeschen`: zuerst die Nachfahren (tiefste zuerst), dann die Seite.

- [ ] **Step 4: Run** `$T tests/test_kapitel.py tests/test_seiten_dienste.py tests/test_beschluesse.py tests/test_ap_anlegen.py -q` → PASS.

- [ ] **Step 5: Commit** „Kapitel: Datenmodell und Dienste“.

### Task 2: Kapitel anlegen, ordnen, Navigation und Blättern

**Files:**
- Modify: `seiten/urls.py`, `seiten/views.py` (`ansehen`, `bearbeiten`, `loeschen`, `aus_papierkorb`, `_brotkrumen`-Aufrufer), `verwaltung/views.py` (`papierkorb_zurueck`)
- Modify: `seiten/formulare.py` (Kapitel-Bearbeiten ohne Bereich/Betreuung/Datum)
- Create: `vorlagen/seiten/_inhalt.html`, `vorlagen/seiten/_blaettern.html`, `vorlagen/seiten/kapitel_neu.html`
- Modify: `vorlagen/seiten/ansehen.html`, `vorlagen/seiten/bearbeiten.html` (bzw. `_formular.html`), `vorlagen/seiten/_brotkrumen.html`, `dateien/pausenhof.css`
- Test: `tests/test_kapitel_views.py`

**Interfaces:**
- Consumes: alles aus Task 1.
- Produces:
  - URL `seiten:kapitel_neu` → `seiten/<int:pk>/kapitel/neu/` (GET Formular mit Feld „Titel“, POST legt an und leitet auf `seiten:bearbeiten` des neuen Kapitels).
  - URL `seiten:kapitel_verschieben` → `seiten/<int:pk>/verschieben/` (nur POST, Feld `richtung` = `hoch`|`runter`, zurück zur Hauptseite).
  - Kontext in `ansehen`: `hauptseite`, `gliederung` (Liste von `Eintrag`), `vorher`, `nachher`, `kann_kapitel` (bool). `gliederung` ist leer, wenn die Hauptseite keine Kapitel hat und `seite` die Hauptseite ist.

- [ ] **Step 1: Failing tests in `tests/test_kapitel_views.py`:**
  - `test_kapitel_neu_legt_an_und_oeffnet_bearbeiten` – POST `titel="Leseförderung"` → 302 auf `seiten:bearbeiten` des neuen Kapitels; Oberseite stimmt.
  - `test_kapitel_neu_abgewiesen` – parametrisiert über Unterkapitel, Protokollseite (mit Datum), gelöschte Seite → 404 oder 403, kein neues Kapitel. Für die Erweiterungsseite mit Fixture `test_erweiterung` ebenso.
  - `test_kapitel_neu_nur_mit_bearbeitungsrecht` – Kollegin bei Konzept „Nur für die Betreuung“ → 404.
  - `test_navigation_auf_hauptseite_und_kapitel` – GET Hauptseite und GET Unterkapitel: Antwort enthält Abschnitt mit Überschrift „Inhalt“, alle Titel mit Nummern „1“, „1.1“, „2“; der Link der gezeigten Seite trägt `aria-current="page"` (genau einmal je Breite-Kopie).
  - `test_keine_navigation_ohne_kapitel` – normale Seite ohne Kapitel → kein „Inhalt“-Abschnitt, aber Link „Kapitel hinzufügen“ für Bearbeitende.
  - `test_unterkapitel_hat_keinen_hinzufuegen_link` – GET Unterkapitel → kein „Unterkapitel hinzufügen“; GET Kapitel → „Unterkapitel hinzufügen“ vorhanden.
  - `test_blaettern` – GET Kapitel A1 → Links auf A (vorher) und A2 (nächste) mit deren Titeln.
  - `test_geloeschtes_kapitel_nicht_in_navigation` – A in den Papierkorb → Titel „A“ fehlt auf Hauptseite.
  - `test_verschieben_post` – POST `richtung=runter` an A → 302, Reihenfolge B, A; GET auf die URL → 405.
  - `test_kapitel_bearbeiten_ohne_bereich_feld` – GET `seiten:bearbeiten` eines Kapitels → kein Feld `bereich`, `nur_betreuung`, `datum`; POST mit neuem Titel speichert, Bereich bleibt der der Hauptseite.
  - `test_brotkrumen_kapitel` – GET A1 → Brotkrumen enthalten Bereich, Hauptseite H und Kapitel A als Links.
  - `test_loeschen_kapitel_fuehrt_zur_oberseite` – POST Löschen an A → 302 auf `seiten:ansehen` von H.
  - `test_papierkorb_zurueck_gesperrt` – H gelöscht, Betreuung POST `verwaltung:papierkorb_zurueck` für A → Meldung „Hole zuerst „H“ aus dem Papierkorb.“, A bleibt gelöscht.
  - `test_ohne_js_bedienbar` – ↑/↓ sind `<button>` in einem `<form method="post">` mit CSRF; „Kapitel hinzufügen“ ist ein Link.

- [ ] **Step 2: Run** `$T tests/test_kapitel_views.py -q` → FAIL.

- [ ] **Step 3: Implement.**
  - `_inhalt.html`: `<nav class="rand-abschnitt konzept-inhalt" aria-labelledby="inhalt-titel">` mit Überschrift „Inhalt“, erster Eintrag die Hauptseite (ohne Nummer), darunter verschachtelte Liste mit Nummer + Titel; bei Bearbeitungsrecht je Eintrag ↑/↓-Formulare (wie `vorlagen/arbeitsplan/_pfeile.html`); unten „Kapitel hinzufügen“ (auf Hauptseite und Kapitel: „Unterkapitel hinzufügen“ zum gezeigten Kapitel). In der Randspalte ganz oben (`nur-breit`); am Handy dieselbe Liste in `<details class="konzept-inhalt nur-schmal"><summary>Inhalt</summary>…` unter dem Titel. IDs je Kopie eindeutig.
  - `_blaettern.html`: `<nav class="blaettern" aria-label="Im Konzept blättern">` am Ende der Lesespalte, „← Titel“ / „Titel →“.
  - Ohne Kapitel: auf Hauptseiten mit `kann_kapitel` nur der Link „Kapitel hinzufügen“ als ruhiger Link in einem `.rand-abschnitt` unter den Aktionen.
  - `bearbeiten`: für Kapitel ein Formular ohne Bereich/Betreuung/Datum (Unterklasse oder Feld-Entfernung in `seiten/formulare.py`); `speichern` erhält Werte der Hauptseite.
  - `_brotkrumen.html`: bei Kapiteln nach den Bereichen Hauptseite (und Oberkapitel).
  - `loeschen`: Kapitel → Weiterleitung zur Oberseite. `aus_papierkorb` (beide Views) fangen `KapitelGesperrt` und zeigen die Nachricht mit `messages.error`.
  - CSS in `pausenhof.css`: `.konzept-inhalt` (Nummer in `--text-leise`, aktuelle Seite mit Gewicht 650 und linker Markierung), `.blaettern` (zwei Enden, flex, `gap`), Druck: `.blaettern` und `details.konzept-inhalt` ausblenden.

- [ ] **Step 4: Run** `$T tests/test_kapitel_views.py tests/test_seiten_views.py tests/test_oberflaeche.py tests/test_gestaltung.py tests/test_verwaltung_pflege.py -q` → PASS; `ruff check .` sauber.

- [ ] **Step 5: Commit** „Kapitel: anlegen, ordnen, Navigation und Blättern“.

### Task 3: Ein Beschluss für das ganze Konzept

**Files:**
- Modify: `seiten/models.py` (`Beschluss.kapitel`), Create: `seiten/migrations/0009_beschluss_kapitel.py`
- Modify: `seiten/beschluesse.py`, `seiten/views.py` (`ansehen`, `beschluss_eintragen`), `kern/views.py` (`startseite`)
- Modify: `vorlagen/seiten/_siegel.html`, `vorlagen/seiten/_aktionen.html`
- Test: `tests/test_kapitel_beschluss.py`

**Interfaces:**
- Consumes: `kapitel.hauptseite`, `kapitel.gliederung`, `kapitel.ebene`.
- Produces:
  - `Beschluss.kapitel = JSONField(default=dict, blank=True)` – `{str(pk): {"stand": stand_id, "titel": titel}}` der beim Eintragen nicht gelöschten Kapitel mit Stand.
  - `eintragen(seite, …)` füllt `kapitel`, wenn `seite` Hauptseite ist; `ValueError`, wenn `seite` ein Kapitel ist.
  - `KonzeptSiegel` (dataclass): `beschluss: Beschluss`, `geaendert: list[Seite]`, `neu: list[Seite]`, `geloescht: list[Seite]`, `endgueltig_geloescht: list[str]`, Property `anzahl: int`. Listen in Gliederungsreihenfolge (gelöschte nach `pk`).
  - `konzept_siegel(beschluss: Beschluss) -> KonzeptSiegel`.
  - `seitdem_geaendert(beschluss: Beschluss) -> bool` – eigener Stand anders **oder** `konzept_siegel(...).anzahl > 0`.
  - `stand_fuer(seite)` bleibt; `BeschlussStand.seitdem_geaendert` nutzt `seitdem_geaendert`. Neu: `BeschlussStand.siegel: KonzeptSiegel | None` (gesetzt, wenn die Hauptseite Kapitel hat oder der Beschluss Kapitel kennt).
  - `kapitel_stand(seite: Seite) -> BeschlussStand | None` – für ein Kapitel: der jüngste Beschluss der Hauptseite; `seitdem_geaendert` ist wahr, wenn dieses Kapitel neu oder geändert ist.

- [ ] **Step 1: Failing tests in `tests/test_kapitel_beschluss.py`** (Fixture `gremium`):
  - `test_beschluss_haelt_kapitel_fest` – H mit A, B; `eintragen(H, …)` → `set(b.kapitel) == {str(A.pk), str(B.pk)}`, Stände stimmen.
  - `test_kein_beschluss_an_kapitel` – `eintragen(A, …)` → `ValueError`; GET `seiten:beschluss_eintragen` für A → 302 auf das Formular der Hauptseite.
  - `test_siegel_geaendert_neu_geloescht` – nach Beschluss: A speichern mit neuem Text, Kapitel C anlegen, B in den Papierkorb → `siegel.geaendert == [A]`, `neu == [C]`, `geloescht == [B]`, `anzahl == 3`.
  - `test_siegel_endgueltig_geloescht` – B endgültig löschen → `endgueltig_geloescht == ["B"]`.
  - `test_umordnen_ist_keine_aenderung` – nach Beschluss `verschieben(B, "hoch")` → `anzahl == 0`, `seitdem_geaendert` falsch.
  - `test_alter_beschluss_ohne_kapitel` – Beschluss an H, **danach** Kapitel A angelegt → `neu == [A]`.
  - `test_ansehen_hauptseite_zeigt_siegel` – Antwort enthält „seit dem Beschluss geändert“ und Titel „A“ (bzw. „neu seit dem Beschluss“, „seit dem Beschluss gelöscht“).
  - `test_ansehen_kapitel` – GET A → „Beschlossen mit dem Konzept“, Gremium und Datum; kein Link „Beschluss eintragen“; nach Änderung an A zusätzlich „seit dem Beschluss geändert“.
  - `test_beschluesse_uebersicht_eine_zeile` – `zeilen_fuer(nutzer)` hat genau eine Zeile für das Konzept; `geaendert` wahr, sobald nur ein Kapitel geändert ist.
  - `test_startseite_siegel_geaendert_durch_kapitel` – Hauptseite in „Zuletzt geändert“ zeigt nach Kapitel-Änderung das Merkmal „geändert“ (gleiche Klasse/Text wie bisher bei eigener Änderung).
  - `test_seitenbeschluss_ohne_kapitel_unveraendert` – normale Seite ohne Kapitel: `stand_fuer` wie bisher, `siegel is None`.

- [ ] **Step 2: Run** `$T tests/test_kapitel_beschluss.py -q` → FAIL.

- [ ] **Step 3: Implement** nach den Signaturen; `zeilen_fuer` und `startseite` berechnen `geaendert` über `seitdem_geaendert` (nur für Beschlüsse mit Kapiteln eine Zusatzabfrage; für Seiten ohne Kapitel bleibt der bisherige Vergleich). `_siegel.html` zeigt bei `siegel.anzahl` eine kurze Liste der betroffenen Kapitel mit Links (gelöschte nur als Text). `_aktionen.html` zeigt „Beschluss eintragen“ nicht bei Kapiteln.

- [ ] **Step 4: Run** `$T tests/test_kapitel_beschluss.py tests/test_beschluesse.py tests/test_startseite.py tests/test_ap_beschluss.py -q` → PASS.

- [ ] **Step 5: Commit** „Kapitel: Beschluss für das ganze Konzept mit Siegel“.

### Task 4: Listen, Startseite und Suche

**Files:**
- Modify: `seiten/bereichsliste.py`, `seiten/views.py` (`bereich`), `kern/views.py` (`startseite`), `vorlagen/start.html`
- Modify: `suche/dienste.py` (`Treffer.konzept`, `_seiten_treffer`, `_seiten_abfrage`), `vorlagen/suche/ergebnisse.html`, `vorlagen/suche/_vorschlaege.html`
- Test: `tests/test_kapitel_listen.py`

**Interfaces:**
- Consumes: `kapitel.hauptseite`.
- Produces: `Treffer.konzept: str = ""` – Titel der Hauptseite bei Kapiteln; Anzeige „<konzept> › “ vor dem Titel.

- [ ] **Step 1: Failing tests in `tests/test_kapitel_listen.py`:**
  - `test_bereich_zeigt_nur_hauptseite` – GET `seiten:bereich` → Titel H vorhanden, Titel A nicht.
  - `test_bereichsanzahl_zaehlt_nur_hauptseiten` – `bereiche_mit_anzahl` meldet 1 für H mit drei Kapiteln.
  - `test_suche_findet_kapitel_mit_konzept` – Kapitel-Text „Lesepaten“, `suchen(nutzer, "Lesepaten")` → Treffer mit `titel == "A"`, `konzept == "H"`; Ergebnisseite enthält „H ›“.
  - `test_vorschlaege_zeigen_konzept` – `vorschlaege_gruppiert` → Kapiteltreffer mit `konzept`; Vorlage zeigt „H ›“.
  - `test_startseite_kapitel_mit_konzept` – Kapitel zuletzt geändert → Startseite zeigt „H“ als Zusatz neben „A“.
  - `test_betreuungskonzept_bleibt_verborgen` – H `nur_betreuung=True`; Kollegin: Suche nach Kapiteltext leer, Startseite ohne „A“, GET A → 404.
  - `test_startseite_abfragen` – Abfragezahl der Startseite mit 8 Seiten, davon 3 Kapitel, bleibt ≤ der bisherigen Grenze aus `tests/test_startseite.py`.

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (`exclude(oberseite__isnull=False)` in Bereich und Anzahl; `select_related("oberseite__oberseite")` für Startseite und Suche). **Step 4: Run** `$T tests/test_kapitel_listen.py tests/test_suche.py tests/test_suche_gruppen.py tests/test_startseite.py tests/test_bereichsliste.py -q` → PASS. **Step 5: Commit** „Kapitel: Bereichslisten, Startseite und Suche“.

### Task 5: Ganzes Konzept drucken, Doku, Abnahme

**Files:**
- Modify: `seiten/urls.py`, `seiten/views.py` (neu: `konzept_drucken`)
- Create: `vorlagen/seiten/konzept_drucken.html` (nach Vorbild `vorlagen/arbeitsplan/drucken.html`)
- Modify: `vorlagen/seiten/_inhalt.html` (Link „Ganzes Konzept drucken“), `dateien/pausenhof.css` (Druckregeln)
- Modify: `BETREUUNG.md`, `README.md` (Bildschirmfotos), `werkzeuge/abnahme/daten.py`, `werkzeuge/abnahme/pruefen.mjs`
- Create: `docs/screenshots/neu-konzept-1920.png`, `docs/screenshots/neu-konzept-390.png`
- Test: `tests/test_kapitel_druck.py`, `tests/test_doku.py` (falls es Doku-Texte prüft)

**Interfaces:**
- Produces: URL `seiten:konzept_drucken` → `seiten/<int:pk>/drucken/`; für ein Kapitel 302 auf die Druckansicht der Hauptseite; Seite ohne Kapitel → 404.

- [ ] **Step 1: Failing tests in `tests/test_kapitel_druck.py`:**
  - `test_druck_reihenfolge` – Antwort enthält „H“, „1 A“, „1.1 A1“, „2 B“ in dieser Reihenfolge, mit dem Text jedes Kapitels.
  - `test_druck_ohne_geloeschte` – B im Papierkorb → „B“ fehlt.
  - `test_druck_kapitel_leitet_um` – GET mit pk von A → 302 auf Druckansicht von H.
  - `test_druck_betreuung_verborgen` – Konzept nur für Betreuung, Kollegin → 404.
  - `test_druck_link` – Hauptseite mit Kapiteln zeigt Link „Ganzes Konzept drucken“; ohne Kapitel nicht.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** View/Vorlage; Überschriften nummeriert (Hauptseite h1, Kapitel h2, Unterkapitel h3), Seitenumbruch vor jedem Kapitel der ersten Ebene, Siegel der Hauptseite oben. **Step 4: Run** `$T tests/test_kapitel_druck.py -q` → PASS.
- [ ] **Step 5: Doku:** `BETREUUNG.md` – kurzer Abschnitt „Konzepte mit Kapiteln“ (anlegen, ordnen, Beschluss für das Ganze, Drucken, Papierkorb-Regel), du-Form.
- [ ] **Step 6: Abnahme:** `werkzeuge/abnahme/daten.py` um ein Beispielkonzept „Förderkonzept“ mit Kapiteln „Diagnose“, „Förderung im Unterricht“ (Unterkapitel „Lesepaten“, „Rechenförderung“), „Zusammenarbeit mit Eltern“ und einem Beschluss ergänzen; `pruefen.mjs` um Hauptseite, ein Unterkapitel und die Druckansicht ergänzen. Lauf nach `werkzeuge/abnahme/LIESMICH.md` (eigene Datenbank mit „abnahme“ im Namen, eigener Server, danach Datenbank löschen und Server per PID beenden) → „Alles in Ordnung.“ Bildschirmfotos `neu-konzept-1920.png` und `neu-konzept-390.png` vom Unterkapitel „Lesepaten“; in `README.md` neben die anderen `neu-*`-Bilder.
- [ ] **Step 7: Volle Suite** `$T -q` → alles grün; `ruff check .` sauber.
- [ ] **Step 8: Commit** „Kapitel: Konzept drucken, Doku und Abnahme“.
