# Schulwissen betreuen – die Anleitung

Diese Anleitung ist für dich, wenn du Schulwissen an deiner Schule betreust.
Du brauchst kein Terminal. Alles geht im Browser.

Plane für die Einrichtung etwa 15 Minuten ein. Für die Schritte mit der
Nextcloud brauchst du Zugang zur Nextcloud als Administratorin oder
Administrator. Wenn du den nicht hast, überspringst du diese Schritte einfach
und holst sie später nach.

## Bevor du anfängst

Jemand mit Zugang zum Server hat Schulwissen installiert und für dich ein
Konto angelegt. Du hast bekommen:

- die Adresse von Schulwissen, zum Beispiel `https://wissen.eure-schule.de`,
- deine E-Mail-Adresse und ein **Startpasswort**.

## Das erste Mal anmelden

1. Öffne die Adresse von Schulwissen im Browser.
2. Du siehst „Hallo! Schön, dass du da bist.“
3. Trag deine E-Mail-Adresse und das Startpasswort ein. Klicke auf **Anmelden**.
4. Ändere gleich das Startpasswort: Klicke oben rechts auf deinen Vornamen,
   dann auf **Mein Konto** und auf **Passwort ändern**.

## So kommst du in die Verwaltung

1. Klicke oben rechts auf deinen Vornamen.
2. Klicke auf **Verwaltung**.

Solange die Einrichtung nicht fertig ist, zeigt dir auch die Startseite einen
Hinweis mit dem Link **Zur Checkliste in der Verwaltung**.

In der Verwaltung siehst du oben diese Reiter: Übersicht, Schule, Nextcloud,
Anmeldung, Ordner, Personen, Bereiche, Gremien, Vorlagen, Zusatzfunktionen,
Papierkorb.

## Die Checkliste

Auf der **Übersicht** steht die Checkliste mit vier Schritten. Darüber steht
„Fast geschafft!“ und wie viele Schritte noch fehlen.

Jeder Schritt hat zwei Knöpfe:

- einen Knopf zum Einrichten (zum Beispiel **Schulname eintragen**),
- **Überspringen**.

Überspringen ist kein Fehler. Der Schritt bleibt in der Liste mit dem Satz
„übersprungen – du kannst das jederzeit nachholen“. Wenn alle Schritte erledigt
oder übersprungen sind, steht oben **Alles eingerichtet**. Mit
**Schritte ansehen** klappst du die Liste wieder auf. Bei erledigten Schritten
steht **Ändern**.

Schulwissen funktioniert auch ganz ohne Nextcloud. Dann meldet sich jede
Person mit E-Mail-Adresse und Passwort an, und die Suche findet nur Seiten und
angehängte Dateien.

### Schritt 1: Schulname & Logo

1. Klicke auf **Schulname eintragen**.
2. Trag bei „Name eurer Schule“ den Namen ein.
3. Wenn du magst, wähle bei „Logo (freiwillig)“ ein Bild aus. Es darf höchstens
   1 MB groß sein (PNG, JPG oder WebP). Es erscheint oben links.
4. Klicke auf **Speichern**.

### Schritt 2: Mit der Nextcloud verbinden

Damit findet die Suche auch Dateien aus eurer Nextcloud. Schulwissen bekommt
dafür ein **eigenes Nextcloud-Konto**. Mit diesem Konto liest es die Ordner,
die du freigibst. Es schreibt nichts in die Nextcloud.

**In der Nextcloud:**

1. Lege ein neues Konto an, zum Beispiel mit dem Namen „schulwissen“.
2. Teile mit diesem Konto die Ordner, die das Kollegium in der Suche finden
   soll. Lesen reicht.
3. Melde dich in der Nextcloud mit diesem neuen Konto an.
4. Klicke oben rechts auf das Profilbild und dann auf
   **Persönliche Einstellungen**.
5. Klicke links auf **Sicherheit**.
6. Ganz unten steht ein Feld „App-Name“. Trag „Schulwissen“ ein.
7. Klicke auf **Neues App-Passwort erstellen**.
8. Die Nextcloud zeigt jetzt einen Benutzernamen und ein langes Passwort. Das
   ist das **App-Passwort**. Lass das Fenster offen – das Passwort siehst du
   nur jetzt.

**In Schulwissen:**

1. Klicke in der Checkliste auf **Verbindung einrichten** (oder oben auf den
   Reiter **Nextcloud**).
2. Trag ein:
   - „Adresse eurer Nextcloud“: die Adresse, die du auch im Browser benutzt,
     zum Beispiel `https://cloud.eure-schule.de`.
   - „Benutzername des Nextcloud-Kontos für Schulwissen“: zum Beispiel
     „schulwissen“.
   - „App-Passwort“: das lange Passwort aus der Nextcloud.
3. Klicke auf **Speichern**.
4. Klicke auf **Verbindung testen**.
5. Klappt es, steht da: „Die Verbindung klappt. Schulwissen kann jetzt eure
   Ordner lesen.“ In der Checkliste ist der Schritt dann erledigt.

Klappt es nicht, sagt dir Schulwissen, woran es liegt. Meist ist das
App-Passwort falsch abgeschrieben oder die Adresse falsch.

Die Anleitung steht auch in Schulwissen selbst: Klappe auf der Seite
**Nextcloud** „So bekommst du Benutzername und App-Passwort“ auf.

### Schritt 3: Anmeldung mit Nextcloud einrichten

Dann meldet sich das Kollegium mit dem gewohnten Nextcloud-Konto an. Niemand
braucht ein eigenes Passwort für Schulwissen. Wer sich so das erste Mal
anmeldet, bekommt automatisch ein Konto im Kollegium.

Dafür braucht die Nextcloud die App **„OpenID Connect Provider“**. OpenID
Connect ist das Verfahren, mit dem die Nextcloud anderen Programmen sagt: „Das
ist wirklich Frau Kaiser.“

**In Schulwissen:**

1. Klicke in der Checkliste auf **Anmeldung einrichten** (oder oben auf den
   Reiter **Anmeldung**).
2. Unter „So geht's in der Nextcloud“ steht ein Feld mit einer Adresse, die
   mit `/anmelden/nextcloud/callback` endet. Das ist die **Redirect-URI**:
   die Adresse, zu der die Nextcloud nach dem Anmelden zurückschickt. Klicke
   auf **Kopieren** (oder markiere die Adresse und kopiere sie).

**In der Nextcloud** (als Administratorin oder Administrator angemeldet):

1. Klicke oben rechts auf das Profilbild und dann auf **Apps**.
2. Suche die App **„OpenID Connect Provider“** und installiere sie, falls sie
   noch fehlt.
3. Klicke oben rechts auf das Profilbild und dann auf
   **Verwaltungseinstellungen**.
4. Klicke links unter „Verwaltung“ auf **Sicherheit**.
5. Scrolle zum Abschnitt **„OpenID Connect clients“**.
6. Lege einen neuen Client an:
   - Name: „Schulwissen“
   - **Redirection URI** (Redirect-URI): die Adresse, die du eben in
     Schulwissen kopiert hast.
   - Typ: **Confidential** (vertraulich).
   - **Signing Algorithm** (Signatur): **RS256**. Schulwissen nimmt nur
     RS256. Mit einer anderen Einstellung meldet Schulwissen später: „Die
     Nextcloud signiert die Anmeldung nicht mit RS256. Die Betreuung muss im
     OpenID-Connect-Client RS256 einstellen.“
7. Klicke auf **Hinzufügen** (Add).
8. In der Liste der Clients stehen jetzt eine **Client-ID** (Client
   Identifier) und ein **Geheimnis** (Secret). Das sind Name und Passwort, mit
   denen sich Schulwissen bei der Nextcloud ausweist.

**Wieder in Schulwissen:**

1. Trag ein:
   - „Adresse eurer Nextcloud“: zum Beispiel `https://cloud.eure-schule.de`.
   - „Client-ID“: die Client-ID aus der Nextcloud.
   - „Client-Geheimnis“: das Secret aus der Nextcloud.
2. Klappe **Erweitert** nicht auf. Das brauchst du nur, wenn die Anmeldung
   nicht direkt über eure Nextcloud läuft.
3. Klicke auf **Speichern**.
4. Klicke unter „Testen“ auf
   **Mein Konto mit Nextcloud verbinden und testen**.
5. Du landest bei der Nextcloud. Melde dich dort mit **deinem eigenen**
   Nextcloud-Konto an (nicht mit dem Konto „schulwissen“) und erlaube den
   Zugriff.
6. Du landest auf „Mein Konto“ in Schulwissen. Geh zurück in die
   **Verwaltung**. Der Schritt ist jetzt erledigt.

Ab jetzt steht auf der Anmeldeseite der Knopf **Mit Nextcloud anmelden**.

**Nur bestimmte Gruppen zulassen (freiwillig):** Im Feld „Nur diese
Nextcloud-Gruppe darf sich anmelden (freiwillig)“ kannst du eine
Nextcloud-Gruppe eintragen, zum Beispiel „Lehrkräfte“. Das Feld ist erst frei,
wenn du dein Konto verbunden hast und die Nextcloud Gruppen mitschickt.
Schickt sie keine, schalte beim Client in der Nextcloud die Gruppen ein
(groups) und verbinde dein Konto danach noch einmal.

### Schritt 4: Ordner für die Suche auswählen

Das geht erst, wenn Schritt 2 erledigt ist.

**Wichtig:** Dateien in diesen Ordnern kann das ganze Kollegium finden. Wähle
nur Ordner, die alle sehen dürfen.

1. Klicke in der Checkliste auf **Ordner auswählen** (oder oben auf den Reiter
   **Ordner**).
2. Unter „Ordner in eurer Nextcloud“ siehst du die Ordner, die das Konto
   „schulwissen“ sieht. Klicke auf einen Ordnernamen, um seine Unterordner zu
   sehen.
3. Klicke beim gewünschten Ordner auf **Auswählen**. Der Ordner steht dann im
   Feld „Ordner in der Nextcloud“.
4. „Name in der Suche“ kannst du leer lassen. Dann heißt er wie der Ordner.
5. Lass **Unterordner einbeziehen** angehakt, wenn auch die Unterordner
   durchsucht werden sollen.
6. Klicke auf **Ordner hinzufügen**.

Schulwissen liest die Dateien danach im Hintergrund, meist innerhalb von 15
Minuten. Bei jedem Ordner siehst du, wie viele Dateien gefunden wurden und wann
er zuletzt geprüft wurde. Mit **Jetzt aktualisieren** kommt ein Ordner früher
dran. Mit **Entfernen** und **Ja, entfernen** ist er nicht mehr in der Suche. In
der Nextcloud bleibt dabei alles, wie es ist.

## Personen

Unter **Personen** siehst du alle mit einem Konto.

- **Kollegium** ist die normale Rolle: lesen, schreiben, Seiten anlegen.
- **Betreuung** darf zusätzlich alles in der Verwaltung.

Was du hier tun kannst:

- **Zur Betreuung machen** – zum Beispiel für eine Vertretung. Es muss immer
  mindestens eine Person in der Betreuung bleiben.
- **Zum Kollegium** – nimmt die Betreuung wieder weg.
- **Name ändern** – korrigiert den Namen einer Person, zum Beispiel wenn die
  Nextcloud nur den Benutzernamen geliefert hat. Jede Person kann ihren Namen
  auch selbst ändern: **Mein Konto → Name**.
- **Deaktivieren** und **Ja, deaktivieren** – die Person kann sich nicht mehr
  anmelden. Ihre Seiten bleiben. **Wieder aktivieren** nimmt das zurück.
- **Person hinzufügen** – nur für Menschen ohne Nextcloud-Konto. Trag Name und
  E-Mail-Adresse ein und klicke auf **Konto anlegen**. Danach siehst du ein
  **Startpasswort**. Das siehst du nur dieses eine Mal: Schreib es auf oder gib
  es gleich weiter.

Wer sich mit der Nextcloud anmeldet, erscheint von selbst in der Liste.

## Bereiche, Gremien und Vorlagen

- **Bereiche** ordnen die Seiten, zum Beispiel „Konzepte“ oder „Abläufe“. Ein
  Bereich kann Unterbereiche haben (eine Ebene tief). Neue Bereiche legst du
  unten bei „Bereich hinzufügen“ an. Bei „Liegt in“ wählst du, ob er ganz oben
  oder in einem anderen Bereich liegt.
- **Gremien** sind die, die etwas beschließen, zum Beispiel
  „Lehrerkonferenz“ oder „Schulkonferenz“. Sie erscheinen beim Eintragen eines
  Beschlusses unter „Wer hat beschlossen?“.
- **Vorlagen** geben einer neuen Seite ein paar Zwischenüberschriften vor, zum
  Beispiel „Ablauf“ oder „Protokoll“. Mit **Bearbeiten** änderst du eine
  Vorlage. Der Haken **Datum mit heute vorbelegen** (bei „Protokoll“ schon
  gesetzt) trägt in neue Seiten aus dieser Vorlage gleich das heutige Datum
  ein.

Bei allen drei gibt es Pfeile zum Sortieren, **Umbenennen** und **Löschen**.
Einen Bereich, in dem noch Seiten liegen, kann man nicht löschen;
Schulwissen sagt dir dann, warum.

## Zusatzfunktionen

Unter **Zusatzfunktionen** schaltest du Extras mit **Einschalten** und
**Ausschalten** an und aus. Eingeschaltete Funktionen sieht das ganze
Kollegium. Gibt es noch keine, steht dort „Zurzeit gibt es keine
Zusatzfunktionen.“

### Arbeitspläne einschalten

Mit den **Arbeitsplänen** schreibt jede Fachkonferenz ihren schuleigenen
Arbeitsplan in Schulwissen – gegliedert wie bei QUA-LiS, mit
Unterrichtsvorhaben, Ritualen und den Kompetenzerwartungen aus dem Lehrplan.

1. Klicke in der Verwaltung auf **Zusatzfunktionen**.
2. Klicke bei „Arbeitspläne“ auf **Einschalten**. Oben im Kopf steht jetzt für
   alle der Link **Arbeitspläne**, und auf der Startseite gibt es eine Kachel.
3. Klicke bei „Arbeitspläne“ auf **Einrichten**. Du siehst alle Fächer der
   Grundschule.
4. Klicke beim Fach, das ihr braucht, auf **Arbeitsplan anlegen**, zum
   Beispiel bei Deutsch. Schulwissen legt den Arbeitsplan mit allen Kapiteln
   an: 1 Rahmenbedingungen, 2.1 Unterrichtsvorhaben bis 2.5 Lehr- und
   Lernmittel, 3 fächerverbindende Projekte und 4 Qualitätssicherung und
   Evaluation. Mehr musst du nicht einrichten.

Danach steht beim Fach „angelegt“, und der Knopf heißt **Arbeitsplan
prüfen**. Fehlt einem Arbeitsplan einmal ein Kapitel, ergänzt ein Klick
darauf nur das, was fehlt. Ist alles da, steht „Alles vollständig.“, und es
ändert sich nichts. Einen angelegten Arbeitsplan kann man nicht löschen.

Das Schreiben übernimmt die Fachkonferenz:

- **Kapitel** wie „Rahmenbedingungen“ sind normale Seiten mit **Bearbeiten**,
  Verlauf und Beschluss.
- Unter **2.1 Unterrichtsvorhaben** legt man mit **Vorhaben** ein neues
  Unterrichtsvorhaben an. Pflicht sind nur der Titel und mindestens ein
  Jahrgang. Bei „Kompetenzerwartungen“ wählt man je Kompetenz „Schwerpunkt“
  oder „berührt“. Ein Haken bei „Ritual: wird immer wieder aufgegriffen“
  macht daraus ein Ritual mit Rhythmus, zum Beispiel „wöchentlich“.
- Die Übersicht zeigt die Vorhaben nach Jahrgängen, mit Pfeilen für die
  Reihenfolge und einem Hinweis, welche Kompetenzerwartungen noch in keinem
  Vorhaben Schwerpunkt sind.
- **Arbeitsplan beschließen** trägt einen Beschluss für den ganzen Plan ein.
  Ändert sich danach etwas, steht auf der Übersicht „seitdem geändert“.
- Die **Druckansicht** zeigt den ganzen Plan auf einer Seite, zum Drucken oder
  zum Speichern als PDF.

**Ausschalten:** Klickst du bei „Arbeitspläne“ auf **Ausschalten**, sieht
niemand mehr die Arbeitspläne – nicht im Kopf, nicht in der Suche, nicht auf
der Startseite und nicht bei den Beschlüssen. Es geht aber nichts verloren.
Schaltest du sie wieder ein, ist alles wieder da, wie es war.

## Papierkorb

Wird eine Seite gelöscht, landet sie im **Papierkorb**.

- **Wiederherstellen** holt sie zurück, mit Verlauf und Dateien.
- **Endgültig löschen** und **Ja, endgültig löschen** löscht sie ganz. Das
  kann man nicht rückgängig machen.

Wer einen Link auf eine gelöschte Seite öffnet, sieht „Diese Seite liegt im
Papierkorb“. Du als Betreuung kannst sie dort auch direkt mit
**Wiederherstellen** zurückholen.

Bei Konzepten mit Kapiteln (siehe unten) gilt: Löschst du die Hauptseite,
landet das ganze Konzept mit allen Kapiteln im Papierkorb; löschst du ein
Kapitel, gehen seine Unterkapitel mit. **Wiederherstellen** holt dieselbe
Gruppe zurück. Ein Kapitel, dessen Hauptseite oder Oberkapitel noch im
Papierkorb liegt, kannst du nicht allein zurückholen – Schulwissen sagt dir
dann, was du zuerst wiederherstellen musst.

## Konzepte mit Kapiteln

Ein langes Konzept muss nicht auf eine einzige Seite. Die Seite wird zur
**Hauptseite**, und jedes Kapitel ist eine eigene Seite darunter.

- **Anlegen:** Auf der Hauptseite in der Randspalte (am Handy unter dem Titel)
  auf **Kapitel hinzufügen** klicken, den Titel eingeben, dann den Text
  schreiben. In einem Kapitel heißt der Link **Unterkapitel hinzufügen**.
  Tiefer als Kapitel und Unterkapitel geht es nicht.
- **Inhalt:** Auf jeder Seite des Konzepts steht in der Randspalte der Kasten
  **Inhalt** mit allen Kapiteln, nummeriert (1, 1.1, 2 …); am Handy klappst du
  ihn unter dem Titel auf. Unten auf jeder Seite blätterst du mit
  ← und → zur vorherigen und nächsten Seite des Konzepts.
- **Ordnen:** Mit den Pfeilen ↑ und ↓ im Kasten „Inhalt“ verschiebst du ein
  Kapitel unter seinen Geschwistern. Das ändert am Text nichts und zählt nicht
  als Änderung.
- Kapitel übernehmen **Bereich** und **Nur für die Betreuung** von der
  Hauptseite. Stellst du die Hauptseite um, ziehen alle Kapitel sofort mit.
- Seiten der Arbeitspläne und Seiten mit Datum (Protokolle) bekommen keine
  Kapitel.
- **Beschluss:** Ein Beschluss gilt immer für das ganze Konzept. Du trägst ihn
  an der Hauptseite ein; in jedem Kapitel steht dann „Beschlossen mit dem
  Konzept“. Ändert sich danach ein Kapitel, steht es unter dem Siegel der
  Hauptseite bei „seit dem Beschluss geändert“, „neu seit dem Beschluss“ oder
  „seit dem Beschluss gelöscht“.
- **Drucken:** **Ganzes Konzept drucken** im Kasten „Inhalt“ zeigt die
  Hauptseite mit allen Kapiteln am Stück, mit nummerierten Überschriften. Jedes
  Kapitel beginnt auf einem neuen Blatt. Kapitel im Papierkorb fehlen dort.

## Was das Kollegium tun kann

Das brauchst du nicht einzurichten, aber gut zu wissen, wenn jemand fragt:

1. **Neue Seite:** Auf der Startseite auf **Neue Seite** klicken, eine Vorlage
   wählen (zum Beispiel „Ablauf“), Titel und Text schreiben, Bereich wählen,
   **Seite anlegen**. Das Feld „Datum“ ist freiwillig, etwa für den Tag einer
   Sitzung. Seiten mit Datum stehen in ihrem Bereich oben, die neueste zuerst.
2. **Datei anhängen:** Beim Anlegen unter „Dateien anhängen (optional)“ oder
   später beim Bearbeiten unter „Datei anhängen“ und **Hochladen**. Mit
   **Aus der Nextcloud** lässt sich auch eine Nextcloud-Datei
   verknüpfen – schon beim Anlegen (**Auswählen**, verknüpft wird mit **Seite
   anlegen**) oder später auf der Seite (**Anhängen**).
3. **Suchen:** Oben ins Suchfeld tippen. Schon beim Tippen erscheinen
   Vorschläge, nach Art sortiert: **Seiten**, „In angehängten Dateien“ und
   **Nextcloud** (dazu kommen Gruppen wie „Arbeitspläne“, wenn es sie gibt).
   **Alle Treffer zeigen** öffnet die ganze Suche. Dort stehen bis zu zehn
   Treffer je Gruppe, mit **weitere anzeigen** siehst du den Rest. Auch der
   Anfang eines Wortes genügt: „Kamishibai“ findet „Kamishibais“.
   Ein Klick auf einen Nextcloud-Treffer öffnet die Vorschau (siehe nächster
   Punkt).
4. **Dateien ansehen:** Ein Klick auf eine angehängte Datei (oder einen
   Nextcloud-Treffer in der Suche) öffnet sie in einem Fenster über der Seite.
   PDFs und Bilder siehst du direkt, bei Word-Dateien und ähnlichen zeigt das
   Fenster den Text. Schließen kannst du mit **Schließen**, mit der
   Esc-Taste oder mit einem Klick neben das Fenster; du bist danach wieder
   dort, wo du warst. Mit gedrückter Strg-Taste (am Mac Cmd) öffnet sich die
   Datei wie gewohnt in einem neuen Tab. Im Fenster stehen auch **Herunterladen**
   und bei Nextcloud-Dateien **In der Nextcloud öffnen**. Ist die Nextcloud
   gerade nicht erreichbar oder die Datei zu groß, steht das im Fenster; der
   Link in die Nextcloud bleibt.
5. **Beschluss eintragen:** Auf der Seite auf **Beschluss eintragen** klicken,
   „Wer hat beschlossen?“ und „Wann?“ ausfüllen, **Beschluss eintragen**. Die
   Seite bekommt dann ein Siegel „Beschlossen“. Ändert jemand die Seite
   danach, steht daneben „seit dem Beschluss geändert“ mit einem Link auf den
   beschlossenen Stand.
6. **Verlauf:** Auf der Seite auf **Verlauf** klicken, einen früheren Stand
   öffnen, **Diesen Stand wiederherstellen**. Dabei geht nichts verloren.
7. **Löschen:** Auf **Bearbeiten**, ganz unten **Seite löschen …** aufklappen,
   **In den Papierkorb legen**.

## Wenn etwas nicht klappt

- **„Trag das App-Passwort bitte neu ein.“ oder „Trag das Client-Geheimnis bitte
  neu ein.“** Das passiert zum Beispiel nach einem Umzug der App. Erstelle in
  der Nextcloud ein neues App-Passwort bzw. kopiere das Secret noch einmal und
  trag es auf der Seite **Nextcloud** bzw. **Anmeldung** ein.
- **Ein Feld ist grau und darunter steht „von der Schulplattform gesetzt“.**
  Dann hat die Schulplattform diesen Wert schon eingetragen. Du musst nichts
  tun.
- **Die Nextcloud ist nicht erreichbar.** Schulwissen läuft trotzdem weiter.
  Die Anmeldung mit Passwort funktioniert immer. Nur die Nextcloud-Dateien
  fehlen, bis die Nextcloud wieder da ist.
- **Jemand hat das Passwort vergessen.** Auf der Anmeldeseite gibt es
  **Passwort vergessen?**. Wer sich mit der Nextcloud anmeldet, ändert sein
  Passwort in der Nextcloud. Kommt keine Mail an (oder passt die
  Nextcloud-Anmeldung nicht mehr), gib der Person unter **Verwaltung →
  Personen → Neues Startpasswort** ein neues Passwort und sag es ihr.
- **Niemand kommt mehr in die Verwaltung.** Dann braucht ihr die Person, die
  den Server betreut. Sie kann mit `admin_anlegen` ein Konto wieder zur
  Betreuung machen (siehe README.md, Abschnitt „Betrieb“).
