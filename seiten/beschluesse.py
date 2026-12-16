"""Beschlüsse eintragen und das Siegel einer Seite bestimmen."""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db.models import Exists, OuterRef, Q
from django.urls import reverse

from . import erweiterung, kapitel
from .models import Beschluss, Seite
from .rechte import sichtbare_seiten


@dataclass
class KonzeptSiegel:
    """Was sich seit einem Konzeptbeschluss an den Kapiteln getan hat."""

    beschluss: Beschluss
    geaendert: list[Seite] = field(default_factory=list)
    neu: list[Seite] = field(default_factory=list)
    geloescht: list[Seite] = field(default_factory=list)
    endgueltig_geloescht: list[str] = field(default_factory=list)  # nur noch die Titel

    @property
    def anzahl(self) -> int:
        return (
            len(self.geaendert) + len(self.neu) + len(self.geloescht)
            + len(self.endgueltig_geloescht)
        )  # fmt: skip


@dataclass(frozen=True)
class BeschlussStand:
    beschluss: Beschluss
    seitdem_geaendert: bool
    siegel: KonzeptSiegel | None = None
    # Nur bei einem Kapitel: sein beschlossener Stand (``None``: neu seit dem Beschluss).
    kapitel_stand_id: int | None = None


def eintragen(
    seite, nutzer, *, gremium, datum, protokoll_seite=None, protokoll_link=""
) -> Beschluss:
    if seite.oberseite_id is not None:
        raise ValueError("Ein Beschluss betrifft das ganze Konzept, nicht ein Kapitel.")
    if seite.aktueller_stand_id is None:
        raise ValueError("Die Seite hat noch keinen Stand.")
    festgehalten = {
        str(k.pk): {"stand": k.aktueller_stand_id, "titel": k.titel}
        for k in kapitel.nachfahren(seite).filter(
            geloescht_am__isnull=True, aktueller_stand__isnull=False
        )
    }
    return Beschluss.objects.create(
        seite=seite,
        gremium=gremium,
        datum=datum,
        stand_id=seite.aktueller_stand_id,
        protokoll_seite=protokoll_seite,
        protokoll_link=protokoll_link,
        eingetragen_von=nutzer,
        kapitel=festgehalten,
    )


def konzept_siegel(beschluss: Beschluss) -> KonzeptSiegel:
    """Welche Kapitel sich seit diesem Beschluss geändert haben, neu oder gelöscht sind."""
    s = KonzeptSiegel(beschluss)
    festgehalten = beschluss.kapitel or {}
    haupt = beschluss.seite
    for e in kapitel.gliederung(haupt):
        alt = festgehalten.get(str(e.seite.pk))
        if alt is None:
            s.neu.append(e.seite)
        elif alt["stand"] != e.seite.aktueller_stand_id:
            s.geaendert.append(e.seite)
    alle = {k.pk: k for k in kapitel.nachfahren(haupt)}
    s.geloescht = [
        k
        for pk, k in sorted(alle.items())
        if k.geloescht_am is not None and str(pk) in festgehalten
    ]
    s.endgueltig_geloescht = [
        a["titel"] for pk, a in festgehalten.items() if int(pk) not in alle
    ]
    return s


def seitdem_geaendert(beschluss: Beschluss) -> bool:
    """Eigener Stand der Seite anders oder ein Kapitel geändert, neu oder gelöscht."""
    if beschluss.stand_id != beschluss.seite.aktueller_stand_id:
        return True
    return konzept_siegel(beschluss).anzahl > 0


def _mit_kapiteln(beschluss: Beschluss) -> bool:
    return bool(beschluss.kapitel) or kapitel.nachfahren(beschluss.seite).exists()


def stand_fuer(seite: Seite) -> BeschlussStand | None:
    if seite.oberseite_id is not None:
        return None  # Kapitel haben keinen eigenen Beschluss, siehe ``kapitel_stand``
    beschluss = seite.beschluesse.select_related("gremium", "protokoll_seite").first()
    if beschluss is None:
        return None
    geaendert = beschluss.stand_id != seite.aktueller_stand_id
    siegel = konzept_siegel(beschluss) if _mit_kapiteln(beschluss) else None
    return BeschlussStand(beschluss, geaendert or bool(siegel and siegel.anzahl), siegel)


def kapitel_stand(seite: Seite) -> BeschlussStand | None:
    """Beschluss des Konzepts aus Sicht eines Kapitels."""
    haupt = kapitel.hauptseite(seite)
    beschluss = haupt.beschluesse.select_related("gremium", "protokoll_seite").first()
    if beschluss is None:
        return None
    alt = (beschluss.kapitel or {}).get(str(seite.pk))
    stand_id = alt["stand"] if alt else None
    geaendert = alt is None or stand_id != seite.aktueller_stand_id
    return BeschlussStand(beschluss, geaendert, None, stand_id)


def mit_kapitelmarke(beschluesse):
    """Merkt je Beschluss in derselben Abfrage vor, ob seine Seite Kapitel hat."""
    kinder = Seite.objects.filter(oberseite=OuterRef("seite"))
    return beschluesse.annotate(hat_kapitel=Exists(kinder))


# (pk, oberseite_id, aktueller_stand_id, gelöscht)
_Kapitelzeile = tuple[int, int | None, int | None, bool]


def _konzept_geaendert(beschluss: Beschluss, nachfahren: list[_Kapitelzeile]) -> bool:
    """Wie ``konzept_siegel(...).anzahl > 0``, aber aus vorgeladenen Kapiteln.

    ``nachfahren``: ``(pk, oberseite_id, aktueller_stand_id, gelöscht)`` aller Kapitel.
    """
    festgehalten = beschluss.kapitel or {}
    geloescht = {pk for pk, _, _, weg in nachfahren if weg}
    for pk, eltern, stand, weg in nachfahren:
        if weg:
            if str(pk) in festgehalten:
                return True
            continue
        if eltern != beschluss.seite_id and eltern in geloescht:
            continue  # Unterkapitel eines gelöschten Kapitels steht nicht in der Gliederung
        alt = festgehalten.get(str(pk))
        if alt is None or alt["stand"] != stand:
            return True
    vorhanden = {str(pk) for pk, _, _, _ in nachfahren}
    return any(pk not in vorhanden for pk in festgehalten)


def geaendert_je_seite(
    beschluesse: list[Beschluss], geladen: dict[int, list[_Kapitelzeile]] | None = None
) -> dict[int, bool]:
    """``seitdem_geaendert`` je Seite; alle Konzepte zusammen brauchen eine Abfrage.

    Erwartet Beschlüsse aus ``mit_kapitelmarke`` und mit geladener ``seite``.
    ``geladen`` merkt die Kapitel je Hauptseite, damit mehrere Aufrufe derselben
    Anfrage ein Konzept nicht noch einmal laden.
    """
    geladen = {} if geladen is None else geladen
    konzepte = [b for b in beschluesse if b.kapitel or b.hat_kapitel]
    fehlen = {b.seite_id for b in konzepte} - geladen.keys()
    if fehlen:
        for haupt in fehlen:
            geladen[haupt] = []
        zeilen = Seite.objects.filter(
            Q(oberseite__in=fehlen) | Q(oberseite__oberseite__in=fehlen)
        ).values_list(
            "pk", "oberseite_id", "oberseite__oberseite_id", "aktueller_stand_id", "geloescht_am"
        )
        for pk, eltern, grosseltern, stand, weg in zeilen:
            haupt = grosseltern if grosseltern is not None else eltern
            geladen[haupt].append((pk, eltern, stand, weg is not None))
    return {
        b.seite_id: b.stand_id != b.seite.aktueller_stand_id
        or bool((b.kapitel or b.hat_kapitel) and _konzept_geaendert(b, geladen[b.seite_id]))
        for b in beschluesse
    }


def zeilen_fuer(nutzer, gremium=None, geladen=None) -> list[erweiterung.BeschlussZeile]:
    """Jüngster Beschluss je sichtbarer Seite, die neuesten zuerst.

    ``gremium`` filtert (oder ``None`` für alle). Seitenerweiterungen verdecken
    eigene Beschlüsse und steuern eigene Zeilen bei.
    """
    alle = list(
        mit_kapitelmarke(Beschluss.objects.filter(seite__in=sichtbare_seiten(nutzer)))
        .select_related("seite", "gremium")
        .order_by("seite_id", "-datum", "-erstellt", "-id")
        .distinct("seite_id")
    )
    verdeckt = erweiterung.oder(e.verdeckte_beschluesse() for e in erweiterung.alle())
    if verdeckt is not None and alle:
        weg = set(
            Beschluss.objects.filter(verdeckt, pk__in=[b.pk for b in alle]).values_list(
                "pk", flat=True
            )
        )
        alle = [b for b in alle if b.pk not in weg]
    if gremium:
        alle = [b for b in alle if b.gremium_id == gremium.pk]
    geaendert = geaendert_je_seite(alle, geladen)
    zeilen = [
        erweiterung.BeschlussZeile(
            titel=b.seite.titel,
            url=reverse("seiten:ansehen", args=[b.seite_id]),
            gremium=b.gremium.name,
            datum=b.datum,
            erstellt=b.erstellt,
            geaendert=geaendert[b.seite_id],
        )
        for b in alle
    ]
    for e in erweiterung.alle():
        if e.aktiv():
            zeilen += e.beschluss_zeilen(nutzer, gremium)
    zeilen.sort(key=lambda z: (z.datum, z.erstellt), reverse=True)
    return zeilen
