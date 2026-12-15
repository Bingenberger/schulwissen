"""Gliederung eines Arbeitsplans nach QUA-LiS (Kapitel 1 bis 4)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Kapitel:
    schluessel: str
    titel: str
    hinweis: str


KAPITEL: tuple[Kapitel, ...] = (
    Kapitel(
        "1",
        "Rahmenbedingungen der fachlichen Arbeit",
        "Hier hältst Du fest, unter welchen Bedingungen an Eurer Schule im Fach unterrichtet "
        "wird. Das können das Leitbild der Schule, das Umfeld und Konzepte wie "
        "individuelle Förderung, Medien oder Sprachbildung sein. Auch die Zusammenarbeit mit "
        "außerschulischen Partnern gehört hierher.",
    ),
    Kapitel(
        "2.2",
        "Grundsätze der fachdidaktischen und fachmethodischen Arbeit",
        "Die Lehrerkonferenz trifft Absprachen dazu, wie im Fach didaktisch und methodisch "
        "gearbeitet wird. Beschreibe die Grundsätze, die Ihr unter Berücksichtigung des "
        "Schulprogramms für das Fach vereinbart habt.",
    ),
    Kapitel(
        "2.3",
        "Grundsätze zur Differenzierung und individuellen Förderung",
        "Hier stehen fachspezifische Grundsätze zu Differenzierung und individueller "
        "Förderung. Sie bauen auf den überfachlichen Grundsätzen auf, die Eure Schule schon "
        "festgelegt hat. Wichtig ist, dass die Vereinbarungen das fachliche Lernen im "
        "Fach wirklich unterstützen.",
    ),
    Kapitel(
        "2.4",
        "Grundsätze der Leistungsbewertung und Leistungsrückmeldung",
        "Die Lehrerkonferenz vereinbart Bewertungskriterien und deren Gewichtung, damit "
        "Bewertungen für alle durchschaubar sind. Grundlage sind § 48 SchulG, § 5 AO-GS und "
        "das Kapitel zu Leistung im Lehrplan. Halte hier die fachlichen Grundsätze fest; "
        "überfachliche stehen im Leistungskonzept der Schule.",
    ),
    Kapitel(
        "2.5",
        "Lehr- und Lernmittel",
        "Liste die verbindlich eingeführten Lehr- und Lernmittel auf, wenn sinnvoll nach "
        "Jahrgängen und mit Hinweis auf einen Elterneigenanteil. Du kannst die Übersicht um "
        "freiwillige Angebote ergänzen, etwa Zeitschriften, Arbeitsblätter-Sammlungen oder "
        "Angebote im Internet.",
    ),
    Kapitel(
        "3",
        "Entscheidungen zu fach- oder unterrichtsverbindenden Projekten",
        "Hier steht eine Übersicht zu fächerverbindenden Projekten. Halte auch Absprachen "
        "fest, etwa zur Arbeitsteilung beim Aufbau übergreifender Kompetenzen, zu "
        "Methodentagen oder zur Projektwoche. Auch die Nutzung außerschulischer Lernorte "
        "kannst Du hier beschreiben.",
    ),
    Kapitel(
        "4",
        "Qualitätssicherung und Evaluation",
        "Der Arbeitsplan ist kein starres Papier, sondern ein dynamisches Dokument, das Ihr "
        "regelmäßig überprüft und bei Bedarf anpasst. Beschreibe, wie Ihr die "
        "Unterrichtsqualität sichert, zum Beispiel durch Beobachtungen, Gespräche mit "
        "Kindern, Vergleichsarbeiten oder kollegiale Hospitationen. Die Tabelle hilft Dir, "
        "Maßnahmen mit Zuständigkeit und Termin festzuhalten.",
    ),
)

KAPITEL_4_START = (
    "<table><thead><tr><th>Was?</th><th>Wer?</th><th>Wann bzw. bis wann?</th></tr></thead>"
    "<tbody><tr><td></td><td></td><td></td></tr><tr><td></td><td></td><td></td></tr></tbody>"
    "</table>"
)
