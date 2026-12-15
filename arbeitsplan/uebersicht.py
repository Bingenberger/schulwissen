"""Übersicht 2.1 „Unterrichtsvorhaben“: Gruppen nach Jahrgängen, Rituale, Abdeckung."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from seiten.models import Seite
from seiten.rechte import sichtbare_seiten

from . import lehrplan
from .models import Arbeitsplan, Planseite, Steckbrief


def jahrgang_kurz(jg: Iterable[int]) -> str:
    """Jahrgänge in QUA-LiS-Schreibweise: „SEP (1/2)“, „3/4“, „Jg. 3“, „1–4“, „1/3“."""
    j = sorted({int(x) for x in jg})
    if not j:
        return ""
    if j == [1, 2]:
        return "SEP (1/2)"
    if len(j) == 1:
        return f"Jg. {j[0]}"
    if len(j) >= 3 and j[-1] - j[0] == len(j) - 1:
        return f"{j[0]}–{j[-1]}"
    return "/".join(str(x) for x in j)


def jahrgang_ueberschrift(jg: Iterable[int]) -> str:
    """Überschrift einer Gruppe: „Schuleingangsphase (1/2)“, „Jahrgang 3/4“, „Jahrgang 4“."""
    kurz = jahrgang_kurz(jg)
    if kurz == "SEP (1/2)":
        return "Schuleingangsphase (1/2)"
    return "Jahrgang " + kurz.removeprefix("Jg. ")


def gruppen_schluessel(jg) -> tuple[int, int]:
    """Sortierung der Gruppen: kleinster Jahrgang, bei Gleichstand die kürzere Kombination."""
    j = {int(x) for x in jg}
    return (min(j) if j else 0, len(j))


@dataclass
class Zeile:
    seite: Seite
    steckbrief: Steckbrief
    faecherverbindend: list[str]  # Kürzel der Kooperationsfächer
    # Nur für Rituale: Stellung in der eigenen Gruppe (gleiche Jahrgänge) für ↑/↓.
    in_gruppe: int = 1
    erste: bool = True
    letzte: bool = True

    @property
    def jahrgang(self) -> str:
        return jahrgang_kurz(self.steckbrief.jahrgaenge)


@dataclass
class Fehlend:
    kompetenz: lehrplan.Kompetenz
    nur_beruehrt: bool


@dataclass
class Uebersicht:
    rituale: list[Zeile]
    gruppen: list[tuple[str, list[Zeile]]]
    fehlend: list[Fehlend]
    aus_anderen: list[Seite]


def _steckbrief(seite: Seite) -> Steckbrief:
    try:
        return seite.steckbrief
    except Steckbrief.DoesNotExist:
        return Steckbrief(seite=seite)


def _zeilen(plan: Arbeitsplan, nutzer) -> list[Zeile]:
    """Sichtbare Vorhaben des Plans in gespeicherter Reihenfolge."""
    planseiten = (
        Planseite.objects.filter(
            plan=plan, art="vorhaben", seite__in=sichtbare_seiten(nutzer)
        )
        .select_related("seite__steckbrief")
        .order_by("reihenfolge", "seite_id")
    )
    zeilen = []
    for p in planseiten:
        sb = _steckbrief(p.seite)
        kuerzel = [lehrplan.KUERZEL.get(f, f) for f in sb.kooperation_faecher or []]
        zeilen.append(Zeile(p.seite, sb, kuerzel))
    return zeilen


def uebersicht(plan: Arbeitsplan, nutzer, jahrgang: int | None = None) -> Uebersicht:
    zeilen = _zeilen(plan, nutzer)
    if jahrgang is not None:
        zeilen = [z for z in zeilen if jahrgang in (z.steckbrief.jahrgaenge or [])]
    def jg(z: Zeile) -> tuple[int, ...]:
        return tuple(sorted(z.steckbrief.jahrgaenge or []))

    rituale = sorted(
        (z for z in zeilen if z.steckbrief.ritual),
        key=lambda z: (gruppen_schluessel(jg(z)), jg(z)),
    )  # stabil: innerhalb gleicher Jahrgänge bleibt die Reihenfolge
    for z in rituale:
        gruppe = [r for r in rituale if jg(r) == jg(z)]
        z.in_gruppe, z.erste, z.letzte = len(gruppe), gruppe[0] is z, gruppe[-1] is z
    gruppen: dict[tuple[int, ...], list[Zeile]] = {}
    for z in zeilen:
        if not z.steckbrief.ritual:
            gruppen.setdefault(tuple(sorted(z.steckbrief.jahrgaenge or [])), []).append(z)
    geordnet = sorted(gruppen.items(), key=lambda g: (gruppen_schluessel(g[0]), g[0]))
    aus_anderen = list(
        sichtbare_seiten(nutzer)
        .filter(
            planseite__art="vorhaben",
            steckbrief__kooperation_faecher__contains=[plan.fach],
        )
        .exclude(planseite__plan=plan)
        .select_related("planseite__plan")
        .order_by("titel", "pk")
    )
    return Uebersicht(
        rituale=rituale,
        gruppen=[(jahrgang_ueberschrift(jg), liste) for jg, liste in geordnet],
        fehlend=fehlende_kompetenzen(plan),
        aus_anderen=aus_anderen,
    )


def fehlende_kompetenzen(plan: Arbeitsplan) -> list[Fehlend]:
    """Kompetenzerwartungen, die in keinem nicht gelöschten Vorhaben Schwerpunkt sind."""
    schwerpunkt: set[str] = set()
    beruehrt: set[str] = set()
    for s, b in Steckbrief.objects.filter(
        seite__planseite__plan=plan,
        seite__planseite__art="vorhaben",
        seite__geloescht_am__isnull=True,
    ).values_list("schwerpunkt", "beruehrt"):
        schwerpunkt.update(s or ())
        beruehrt.update(b or ())
    return [
        Fehlend(k, k.id in beruehrt)
        for k in lehrplan.kompetenzen(plan.fach)
        if k.id not in schwerpunkt
    ]
