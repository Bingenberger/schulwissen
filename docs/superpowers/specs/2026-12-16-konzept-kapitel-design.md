# Konzepte mit Kapiteln – Entwurf

Stand: 16.12.2026. Gewünscht von der GGS Niederkassel.

## Absicht

Lange Konzepte (Förderkonzept, Medienkonzept …) sollen sich in **Kapitel und
Unterkapitel** gliedern lassen. Beim Lesen führt eine **Navigation in der rechten
Spalte** durch das Konzept. Ein Beschluss betrifft **immer das ganze Konzept**, nie
ein einzelnes Kapitel (Aussage der Schule).

Ziel: lange Konzepte werden übersichtlich, man springt gezielt zu einem Abschnitt,
mehrere Kolleginnen können gleichzeitig an verschiedenen Kapiteln arbeiten.

## Ziele

- Eine normale Seite (die **Hauptseite** des Konzepts) kann Kapitel bekommen,
  ein Kapitel kann Unterkapitel bekommen. **Höchstens zwei Ebenen** unter der
  Hauptseite.
- Jedes Kapitel ist eine **eigene Seite**: eigener Text, eigener Verlauf, eigene
  Anhänge, eigene Schlagworte, eigenes Bearbeiten mit der bestehenden
  Konflikterkennung.
- **Navigation „Inhalt“** oben in der rechten Spalte – auf der Hauptseite und auf
  jedem Kapitel: Hauptseite, darunter alle Kapitel nummeriert (1, 1.1, 1.2, 2 …),
  die gerade gezeigte Seite hervorgehoben (`aria-current="page"`). Am Handy steht
  sie aufklappbar (`<details>`) über dem Text.
- **Blättern**: am Ende jeder Seite des Konzepts „← <vorherige>“ und
  „<nächste> →“ in Lesereihenfolge (Hauptseite, 1, 1.1, 1.2, 2, …).
- **Anlegen und Ordnen**: „Kapitel hinzufügen“ auf der Hauptseite,
  „Unterkapitel hinzufügen“ auf einem Kapitel (nicht auf einem Unterkapitel).
  Reihenfolge mit ↑/↓ innerhalb derselben Ebene, wie beim Arbeitsplan.
  Die Nummern entstehen aus der Reihenfolge; sie stehen nicht im Titel.
- **Beschluss für das ganze Konzept**: „Beschluss eintragen“ nur auf der
  Hauptseite. Ein Eintrag hält den aktuellen Stand der Hauptseite und aller
  Kapitel fest. Die Hauptseite zeigt danach, welche Kapitel **seit dem Beschluss
  geändert, neu oder gelöscht** sind – nach dem Vorbild des Plansiegels der
  Arbeitspläne (`arbeitsplan/beschluss.py`, `_plansiegel.html`). Kapitel zeigen
  keinen eigenen „Beschluss eintragen“, aber den Hinweis „Beschlossen mit dem
  Konzept am …“ bzw. „seit dem Beschluss geändert“.
- **Ganzes Konzept drucken**: eine Druckansicht mit Hauptseite und allen Kapiteln
  am Stück, nummerierte Überschriften, in Lesereihenfolge.
- **Suche** findet Kapitel einzeln und zeigt „<Konzept> › “ davor; ebenso die Liste
  „Zuletzt geändert“ auf der Startseite.
- **Bereichsliste** zeigt nur die Hauptseite, nicht jedes Kapitel.
- **Beschlüsse-Übersicht** zeigt einen Eintrag je Konzeptbeschluss, nicht einen je
  Kapitel.

## Regeln

- Kapitel übernehmen **Bereich** und **„Nur für die Betreuung“** von der
  Hauptseite; ändert sich das an der Hauptseite, ändern sich die Kapitel mit.
  Im Kapitel-Formular gibt es diese Felder nicht.
- **Löschen** der Hauptseite legt das ganze Konzept in den Papierkorb, Löschen
  eines Kapitels nimmt seine Unterkapitel mit. Aus dem Papierkorb holen stellt
  dieselbe Gruppe wieder her.
- Wer die Hauptseite bearbeiten darf (`seiten.rechte.darf_bearbeiten`), darf
  Kapitel anlegen, ordnen und bearbeiten.
- Seiten der Arbeitspläne bekommen keine Kapitel (die haben ihre eigene feste
  Gliederung); ebenso Protokollseiten mit Datum nicht.
- Bestehende Konzepte bleiben unverändert. Ein bestehender Seitenbeschluss einer
  Hauptseite gilt weiter; kommen danach Kapitel dazu, erscheinen sie im Siegel als
  „neu seit dem Beschluss“.
- Oberflächentexte in du-Form, kleingeschriebenes „du“; Gestaltung nach der
  Neugestaltung (Entwurf A: Lesespalte + Randspalte, Nunito, `.knopfreihe`, keine
  Inline-Styles/-Skripte). Alles funktioniert ohne JavaScript.

## Nicht-Ziele

- Beschlüsse für einzelne Kapitel.
- Mehr als zwei Kapitelebenen.
- Kapitel zwischen Konzepten verschieben; ein Kapitel zur eigenständigen Seite
  machen.
- Eine vorhandene lange Seite automatisch in Kapitel zerlegen.
- Änderungen an den Arbeitsplänen.

## Anti-Ziele (wäre ein Fehlschlag, auch wenn es technisch läuft)

- Die Bereichsliste „Konzepte“ läuft mit Kapiteln voll.
- Ein Beschluss deckt still nicht alle Kapitel ab, oder eine Änderung an einem
  Kapitel nach dem Beschluss fällt auf der Hauptseite nicht auf.
- Kapitel einer Betreuungs-Seite werden für das Kollegium sichtbar (Suche,
  Startseite, Navigation, Druck).
- Die Navigation verrät Titel von Kapiteln im Papierkorb.

## Wege (besprochen)

- **A – Kapitel als eigene Seiten, ein Beschluss fürs Ganze** (gewählt): volle
  Bedienung (Blättern, Anhänge und Verlauf je Kapitel, gleichzeitiges Arbeiten),
  Beschluss über das bewährte Plansiegel-Muster.
- **B – eine lange Seite, Navigation aus den Überschriften**: am billigsten, aber
  kein Blättern, keine Anhänge je Kapitel, Bearbeitungskonflikte bei langen Texten.
- Die Schule hat A gewählt.

## Dem Bau überlassen

- Datenmodell (z. B. Verweis auf die Oberseite + Reihenfolge an `Seite`, oder
  eigenes Modell wie `Planseite`) und ob das Beschluss-Siegel aus dem Arbeitsplan
  verallgemeinert oder nachgebaut wird – Hauptsache, die Arbeitspläne verhalten
  sich danach genau wie vorher (ihre Tests bleiben grün).
- Genaue Gestaltung der Navigation im Rahmen der Neugestaltung.

## Festlegungen nach der Bauprüfung (eigene Entscheidungen, von der Schule zu prüfen)

- **Was im Siegel als „geändert“ zählt:** ein neuer Stand eines Kapitels (Text,
  Titel oder Schlagworte). Reines Umordnen mit ↑/↓ zählt nicht.
- **Papierkorb:** Ein Kapitel, dessen Hauptseite oder Oberkapitel im Papierkorb
  liegt, lässt sich nur zusammen mit diesem zurückholen.
- **Vorlagen** („Neue Seite“ aus Vorlage) gelten nur für Hauptseiten; ein neues
  Kapitel beginnt leer.
- **Verweise** (verwandte Seiten, Links im Text) funktionieren bei Kapiteln wie bei
  jeder Seite.
