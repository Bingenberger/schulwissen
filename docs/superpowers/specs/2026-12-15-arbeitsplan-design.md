# Schulwissen – Zusatzfunktion „Arbeitspläne“

Stand: 15.12.2026 · Status: Entwurf zur Freigabe (Builder-Check eingearbeitet)

Baut auf dem Grundgerüst auf (`2026-12-14-neuaufbau-design.md`, §8). Was dort
für Seiten, Verlauf, Beschlüsse, Suche, Anhänge und Zusatzfunktionen steht,
gilt hier weiter und wird nicht wiederholt.

## 1. Warum

Jede Fachkonferenz der GGS Niederkassel soll ihre schuleigenen
Unterrichtsvorgaben (den „Arbeitsplan“) in Schulwissen gemeinsam schreiben,
beschließen und pflegen. Die Lehrkräfte sollen später schnell sehen, welche
Unterrichtsvorhaben in ihrem Jahrgang verbindlich sind, mit welchen
Kompetenzschwerpunkten und welchen Absprachen. Vorbild ist das QUA-LiS-
„Beispiel für schuleigene Unterrichtsvorgaben Primarstufe Deutsch“
(lehrplannavigator.nrw.de, `ps_d_schuv_2024_08_22.docx`). Laut dieser Vorlage
müssen die Unterrichtsvorhaben insgesamt **alle** Kompetenzerwartungen des
Lehrplans berücksichtigen.

Ausgangslage (Auskunft der Schule, 15.12.2026): Die Fachkonferenz Deutsch hat
mit der Arbeit noch nicht wirklich begonnen. Es gibt nichts zu übernehmen; die
Fachkonferenzen fangen direkt in der App an.

## 2. Ziele

- **Gliederung wie QUA-LiS, ohne Vorarbeit.** Wird ein Fach eingeschaltet,
  steht der Arbeitsplan mit allen Kapiteln sofort bereit.
- **Unterrichtsvorhaben wie die Kästen der Vorlage**, mit strukturierten
  Angaben, die die App auswerten kann.
- **Rituale** als eigene Form von Unterrichtsvorhaben: Vorhaben, die immer
  wieder aufgegriffen werden (Auskunft der Schule).
- **Kompetenzen „Schwerpunkt“ und „berührt“** getrennt erfassen (beides
  ausdrücklich gewünscht), ausgewählt aus dem hinterlegten Lehrplan.
- **Abdeckung sichtbar machen:** welche Kompetenzerwartungen in keinem Vorhaben
  Schwerpunkt sind.
- **Alles, was Seiten können**, gilt auch für den Arbeitsplan: Verlauf,
  Beschluss-Siegel, Suche, Anhänge, Papierkorb, verwandte Seiten.
- **Für jedes Fach**, nicht nur Deutsch.

## 3. Nicht-Ziele (vorerst)

- Keine Übernahme aus Word/Excel und kein Word-Export. Eine Druckansicht
  (Browser → PDF) genügt (§7.6).
- Kein Quartals-/Wochenplan, keine persönliche Unterrichtsplanung einzelner
  Lehrkräfte, keine Klassenbezüge.
- Keine Lehrplan-Pflege in der Oberfläche; die Kompetenzerwartungen kommen aus
  `lehrplan/*.json` im Code.
- Keine Schülerdaten, keine Noten.
- Keine eigenen Rechte für Fachkonferenzen: Wie bei allen Seiten darf das
  ganze Kollegium lesen und bearbeiten.

## 4. Anti-Ziele – daran wäre es gescheitert, auch wenn es läuft

- Der Arbeitsplan fühlt sich an wie die alte App: viele Pflichtfelder,
  eigene Statuswege, eigene Begriffe, die man erst lernen muss.
- Es gibt Verlauf, Beschlüsse oder Anhänge doppelt und ein bisschen anders als
  bei Seiten.
- Die Betreuung muss vor dem ersten Vorhaben mehr tun als „Arbeitspläne
  einschalten, Fach wählen“.
- Ausgeschaltet bleibt etwas vom Arbeitsplan in Navigation, Suche oder
  Startseite sichtbar.

## 5. Vorgehen

### Betrachtete Wege

| Weg | Kurz | Abwägung |
| --- | --- | --- |
| **1. Vorhaben sind Seiten mit Steckbrief** | Kapitel und Vorhaben sind normale Seiten; ein Vorhaben trägt zusätzlich einen strukturierten Steckbrief, der in jeder Fassung mitgespeichert wird | Verlauf, Siegel, Suche, Anhänge, Papierkorb sofort da und vertraut; neu sind nur Steckbrief, Kompetenzauswahl und Übersicht. Kosten: kleine Erweiterung des Kerns (Fassung speichert Steckbrief mit, Erweiterungspunkte für Suche und Sichtbarkeit). |
| 2. Eigener Arbeitsplan-Bereich | Eigene Tabellen mit eigenem Verlauf, Beschluss, Anhängen | Kern unberührt, aber alles doppelt – genau die Sperrigkeit der alten App. |
| 3. Nur Vorlagen | Vorhaben = Seite aus Vorlage, Kompetenzen als Text, Jahrgänge als Schlagworte | Fast kein Code, aber keine gefilterte Kompetenzauswahl, keine Jahrgangsübersicht, keine Abdeckung; Schwerpunkt/berührt nur Text. |

**Gewählt: Weg 1** (Entscheidung der Schule am 15.12.2026).

## 6. Begriffe

- **Arbeitsplan:** einer je Fach. Besteht aus Kapitelseiten und
  Unterrichtsvorhaben.
- **Unterrichtsvorhaben (kurz Vorhaben):** eine Seite mit Steckbrief.
- **Ritual:** ein Vorhaben mit dem Haken „wird immer wieder aufgegriffen“.
- **Kompetenzerwartung:** ein Eintrag aus `lehrplan/kompetenzerwartungen_<fach>.json`
  mit stabiler `id` (z. B. `SZ1.01D`), `bereich`/`bereichName`
  (Kompetenzbereich), `schwerpunkt` und `stufe`: `S` = Ende
  Schuleingangsphase, `K` = Ende Klasse 4, `D` = durchgängig.
- **Fächer:** aus `lehrplan/faecher.json` (zehn Grundschulfächer).

## 7. Was gebaut wird

### 7.1 Einschalten (Betreuung)

- In der Verwaltung bei den Zusatzfunktionen „Arbeitspläne“ einschalten
  (vorhandener Schalter, `kern/zusatz.py`).
- Darunter erscheint die Fächerliste aus `faecher.json` mit „Arbeitsplan
  anlegen“ je Fach. Ein Klick legt den Arbeitsplan dieses Fachs an (§7.2). Mehr
  Einrichtung gibt es nicht.
- Ein angelegter Arbeitsplan lässt sich nicht löschen. *(Eigene Entscheidung:
  Löschen eines ganzen Arbeitsplans ist selten und gefährlich.)*
- **Zugehörigkeit hängt nicht am Bereich**, sondern an eigenen Einträgen:
  ein Arbeitsplan je Fach, und je Arbeitsplan-Seite ein Vermerk, ob sie Kapitel
  (mit festem Kapitelschlüssel) oder Vorhaben ist. Der Bereich dient nur den
  Brotkrumen. Die Arbeitsplan-Bereiche erscheinen nicht in der
  Bereichsverwaltung und lassen sich dort weder umbenennen noch verschieben
  noch löschen. *(Builder-Check, eigene Entscheidung.)*
- **Kapitelseiten** haben keinen Knopf „In den Papierkorb“; nur Vorhaben
  können gelöscht werden (Papierkorb, endgültig durch die Betreuung).
- „Arbeitsplan anlegen“ ist wiederholbar: Fehlt einem bestehenden Arbeitsplan
  ein Kapitel (etwa nach einer Panne), legt ein erneuter Klick nur die
  fehlenden Kapitel an, sonst ändert er nichts. Der Knopf heißt dann
  „Arbeitsplan prüfen“. *(Builder-Check, eigene Entscheidung.)*
- Wird die Zusatzfunktion ausgeschaltet, bleiben alle Daten erhalten, sind aber
  für niemanden sichtbar (Navigation, Kachel, Suche, Startseite „Zuletzt
  geändert“, Bereichslisten, Beschlussübersicht, verwandte Seiten, direkte
  URLs → 404). Einschalten macht alles wieder sichtbar.

### 7.2 Gliederung

Beim Anlegen entstehen ein eigener Bereich „Arbeitsplan <Fach>“ (unter einem
gemeinsamen Oberbereich „Arbeitspläne“) und diese Kapitelseiten in fester
Reihenfolge:

| Nr. | Kapitel | Art |
| --- | --- | --- |
| 1 | Rahmenbedingungen der fachlichen Arbeit | Seite |
| 2 | Entscheidungen zum Unterricht | Überschrift, keine eigene Seite |
| 2.1 | Unterrichtsvorhaben | Übersicht (§7.4), keine Seite |
| 2.2 | Grundsätze der fachdidaktischen und fachmethodischen Arbeit | Seite |
| 2.3 | Grundsätze zur Differenzierung und individuellen Förderung | Seite |
| 2.4 | Grundsätze der Leistungsbewertung und Leistungsrückmeldung | Seite |
| 2.5 | Lehr- und Lernmittel | Seite |
| 3 | Entscheidungen zu fach- oder unterrichtsverbindenden Projekten | Seite |
| 4 | Qualitätssicherung und Evaluation | Seite |

- Kapitelseiten starten leer. Über dem Inhalt steht ein grauer, einklappbarer
  Hinweis mit dem QUA-LiS-Erklärtext des Kapitels (sinngemäß aus der Vorlage,
  im Code hinterlegt, nicht Teil des Inhalts). Kapitel 4 startet zusätzlich mit
  einer leeren Tabelle „Was? / Wer? / Wann bzw. bis wann?“ als Inhalt.
- Titel und Reihenfolge der Kapitel sind fest; der Inhalt ist frei.
- Kapitelseiten und Vorhaben können nur im Arbeitsplan angelegt werden. Beim
  normalen „Neue Seite“ werden Arbeitsplan-Bereiche nicht angeboten, und eine
  normale Seite lässt sich nicht hineinverschieben. Verschieben einer
  Arbeitsplan-Seite in einen anderen Bereich ist nicht möglich.

### 7.3 Unterrichtsvorhaben

Ein Vorhaben ist eine Seite (Titel, Schlagworte, Anhänge, Verlauf, Siegel wie
gewohnt) mit diesem Steckbrief. Pflicht sind nur **Titel** und **mindestens
ein Jahrgang**.

| Angabe | Form | Hinweis |
| --- | --- | --- |
| Titel | Text | wie bei QUA-LiS gern „Motto – Untertitel“ |
| Jahrgänge | Haken 1, 2, 3, 4 (mehrere möglich) | Anzeige: 1+2 → „SEP (1/2)“, 3+4 → „3/4“, sonst „Jg. 3“ usw. |
| Zeitumfang | Zahl (Stunden, ca.), optional | |
| Quartal | Auswahl Q1–Q4, optional | Q1 Aug–Okt, Q2 Nov–Jan, Q3 Feb–Apr, Q4 Mai–Jul |
| Ritual | Haken „wird immer wieder aufgegriffen“ | blendet die beiden folgenden Felder ein und Quartal aus |
| Rhythmus | kurzer Text, nur bei Ritual | z. B. „täglich 10 Min.“, „wöchentlich“ |
| So wächst es mit | Text (Editor), nur bei Ritual | wie sich das Ritual über die Jahrgänge entwickelt |
| Kompetenzen Schwerpunkt | Auswahl aus dem Lehrplan (§7.5) | |
| Kompetenzen berührt | Auswahl aus dem Lehrplan (§7.5) | eine Kompetenz ist entweder Schwerpunkt oder berührt, nicht beides |
| Didaktische bzw. methodische Zugänge | Text (Editor) | |
| Materialien / Medien / außerschulische Angebote | Text (Editor) | |
| Lernerfolgsüberprüfung / Leistungsbewertung / Feedback | Text (Editor) | |
| Kooperationen | Fächer zum Anklicken (aus `faecher.json`, ohne das eigene) + kurzer Text | mind. ein Fach → Kennzeichen „fächerübergreifend“ |

- Der normale Seiteninhalt bleibt als „Weitere Hinweise“ unter dem Steckbrief
  erhalten (optional).
- **Ansicht** wie der QUA-LiS-Kasten: Kopfzeile Titel · Zeitumfang/Rhythmus ·
  Jahrgang; darunter die Kompetenzen nach Kompetenzbereich gruppiert
  („KB Sprechen und Zuhören – Die Schülerinnen und Schüler … sprechen …“),
  Schwerpunkt fett, berührt in normaler Schrift mit Zusatz „berührt“; darunter
  die drei Textfelder zweispaltig (auf dem Handy untereinander), dann
  Kooperationen.
- **Bearbeiten** in einem Formular auf einer Seite, nicht in Schritten. Die
  Pflichtfelder sind markiert, alle anderen dürfen leer bleiben.
- **Verlauf:** Jede Fassung speichert den ganzen Steckbrief mit. Wiederherstellen
  stellt Steckbrief und Inhalt zusammen wieder her. Eine Änderung nur am
  Steckbrief erzeugt eine neue Fassung. Gleichzeitiges Bearbeiten wird wie bei
  Seiten erkannt.
- **Suche:** Titel, Steckbrieftexte und die Texte der gewählten Kompetenzen
  sind durchsuchbar (Gewichte: Titel A, Steckbrief/Inhalt B, Kompetenztexte C).

### 7.4 Übersicht 2.1 „Unterrichtsvorhaben“

Startseite des Arbeitsplans eines Fachs:

```
Arbeitsplan Deutsch                         [✓ Beschlossen · LK 3.3.2027]
1 Rahmenbedingungen · 2.2 … · 2.3 … · 2.4 … · 2.5 … · 3 … · 4 …
[Jahrgang: alle | 1 | 2 | 3 | 4]                   [+ Vorhaben] [Drucken]

Rituale (laufen das ganze Jahr)
  ↻ Lust auf Lesen!  · SEP · wöchentlich         ↻ Wort der Woche · 1–4 …

Schuleingangsphase (1/2)
  1. Gut ankommen! · ca. 15 Std. · Q1                         [↑][↓]
  2. Die Idee auf dem Papier · ca. 75 Std.  · fächerübergr. (KU)
Jahrgang 3/4
  …
Jahrgang 4
  …
⚠ 7 Kompetenzerwartungen sind noch in keinem Vorhaben Schwerpunkt  [anzeigen]
```

- **Gruppen** nach der Jahrgangskombination, sortiert nach dem kleinsten
  Jahrgang, bei Gleichstand die kürzere Kombination zuerst (1/2 vor 1–4).
  Rituale stehen getrennt oben.
- **Reihenfolge** innerhalb einer Gruppe mit ↑/↓ änderbar (jede Person im
  Kollegium). Sie ist keine Inhaltsänderung und erzeugt keine Fassung.
- **Filter Jahrgang** zeigt alle Vorhaben, die diesen Jahrgang enthalten.
- **Abdeckung:** Eine Kompetenzerwartung gilt als abgedeckt, wenn sie in
  mindestens einem nicht gelöschten Vorhaben (Ritual eingeschlossen)
  Schwerpunkt ist. „Anzeigen“ listet die fehlenden nach Kompetenzbereich, mit
  dem Hinweis, ob sie nur „berührt“ vorkommen. Kein Zwang, nur Hinweis.
- Gelöschte Vorhaben (Papierkorb) erscheinen nirgends.
- **Aus anderen Fächern:** Nennt ein Vorhaben eines anderen Fachs dieses Fach
  unter Kooperationen, erscheint es hier am Ende in einer kurzen Liste
  „Fächerübergreifend aus anderen Fächern“ als Link (nur, wenn beide
  Arbeitspläne existieren). Es zählt nicht zur Abdeckung dieses Fachs und
  erscheint nicht in dessen Druckansicht. *(Builder-Check, eigene
  Entscheidung.)*

### 7.5 Kompetenzauswahl

- Angeboten werden die Kompetenzerwartungen des eigenen Fachs, gruppiert nach
  Kompetenzbereich und Schwerpunkt, mit Suchfeld zum Filtern.
- Vorfilter nach Jahrgängen des Vorhabens: nur 1/2 → Stufen `S` und `D`;
  nur 3/4 → `K` und `D`; gemischt → alle. Ein Schalter „alle zeigen“ hebt den
  Filter auf.
- Je Kompetenz drei Zustände: nicht gewählt · Schwerpunkt · berührt.
- Gespeichert werden die `id`s. Verschwindet eine `id` bei einer späteren
  Lehrplan-Aktualisierung, zeigt das Vorhaben „Unbekannte Kompetenz <id>“ an,
  statt zu scheitern.

### 7.6 Beschluss und Druck

- **Arbeitsplan beschließen:** Auf der Übersicht trägt man einmal Gremium,
  Datum und optional Protokoll ein. Die App legt einen **Gesamtbeschluss** als
  eigenen Eintrag an und dazu für jede Kapitelseite und jedes Vorhaben einen
  normalen Seitenbeschluss auf die aktuelle Fassung, die mit dem
  Gesamtbeschluss verknüpft sind. So trägt jede Seite ihr Siegel wie gewohnt.
  *(Eigene Entscheidung: Laut QUA-LiS beschließt die Lehrerkonferenz die
  Unterrichtsvorgaben als Ganzes.)*
- Die Übersicht zeigt das Siegel des letzten Gesamtbeschlusses und
  „seitdem geändert“ mit Liste. Dazu zählen: Seiten mit neuerer Fassung,
  danach neu angelegte Vorhaben und danach in den Papierkorb gelegte Vorhaben.
  *(Builder-Check, eigene Entscheidung.)*
- Einzelne Seiten lassen sich weiterhin einzeln beschließen (wie alle Seiten).
  Das ändert nur das Siegel dieser Seite, nicht das Siegel der Übersicht.
- In der allgemeinen Übersicht „Beschlüsse“ erscheint ein Gesamtbeschluss als
  **eine** Zeile („Arbeitsplan Deutsch“, Link zur Übersicht 2.1); die
  zugehörigen Seitenbeschlüsse werden dort nicht einzeln gelistet.
  *(Builder-Check, eigene Entscheidung.)*
- **Druckansicht:** der ganze Arbeitsplan in QUA-LiS-Reihenfolge auf einer
  Seite (Kapitel 1, 2.1 mit allen Vorhaben als Kästen, 2.2–4), mit
  Druck-Stylesheet; Speichern als PDF über den Browser.

### 7.7 Einbindung als Zusatzfunktion

- Registrierung über `kern/zusatz.py`: Kachel „Arbeitspläne“ auf der
  Startseite, Navigationseintrag. Eine eigene Suchquelle ist nicht nötig, weil
  Vorhaben Seiten sind und über den erweiterten Suchvektor gefunden werden.
- „Ausgeschaltet heißt unsichtbar“ (§7.1) braucht im Kern einen kleinen
  Erweiterungspunkt, damit `sichtbare_seiten` Arbeitsplan-Seiten herausnimmt,
  solange die Funktion aus ist, ohne dass der Kern die Arbeitsplan-App
  importiert.
- Ebenso braucht der Kern Erweiterungspunkte, damit beim Speichern,
  Wiederherstellen und im Suchvektor der Steckbrief berücksichtigt wird.

## 8. Rechte

Wie bei Seiten (Grundgerüst §7.1): Das Kollegium liest, bearbeitet, legt
Vorhaben an, ordnet um und beschließt. Nur die Betreuung schaltet die
Zusatzfunktion und legt Arbeitspläne für Fächer an. „Nur Betreuung“ wird für
Arbeitsplan-Seiten nicht angeboten.

## 9. Erfolg

- Die Betreuung schaltet Arbeitspläne ein und legt „Deutsch“ an, ohne
  Anleitung, in unter zwei Minuten.
- Eine Lehrkraft legt ohne Hilfe ein Vorhaben mit Jahrgang, Kompetenzen und
  Zugängen an und findet es danach über die Suche.
- Die Fachkonferenz sieht auf einen Blick, welche Kompetenzen noch fehlen.
- Das Beispiel „Gut ankommen!“ aus der QUA-LiS-Vorlage lässt sich vollständig
  abbilden, ebenso ein Ritual wie „Lust auf Lesen!“ („verteilt über die
  gesamte SEP“).

## 10. Dem Builder überlassen

- Datenmodell im Einzelnen (z. B. Steckbrief als eigene Tabelle je Seite plus
  JSON-Schnappschuss in der Fassung), Form der Erweiterungspunkte im Kern,
  App-Name.
- Laden und Zwischenspeichern der Lehrplan-JSON-Dateien.
- Wortlaut der Kapitel-Hinweise (sinngemäß QUA-LiS, kurz, Du-Form wie die
  übrige App).
- Gestaltung im Pausenhof-Look; Darstellung auf Tablet und Handy.
- Ob der Oberbereich „Arbeitspläne“ beim ersten Anlegen entsteht oder beim
  Einschalten.
