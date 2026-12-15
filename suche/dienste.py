"""Suche über Seiten (samt Anhängen), Zusatzquellen und Nextcloud-Ordner."""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db import connection
from django.db.models import F
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

from kern import zusatz
from nextcloud import client
from nextcloud.models import NextcloudDatei
from seiten import erweiterung as seitenerweiterung
from seiten.bereinigen import nur_text
from seiten.models import Anhang, Beschluss, Seite
from seiten.rechte import sichtbare_seiten

logger = logging.getLogger(__name__)

MAX_ZEICHEN = 200
# ts_headline ist teuer: Auszüge nur aus dem Anfang sehr langer Texte.
AUSZUG_MAX_ZEICHEN = 50_000

# Markierungen aus dem privaten Unicode-Bereich: kommen im Text nicht vor (werden
# vorher entfernt) und werden erst nach dem Maskieren zu <mark>-Tags.
_AN, _AUS = "", ""
_OPTIONEN = (
    f'StartSel="{_AN}", StopSel="{_AUS}", MaxWords=30, MinWords=12, '
    'MaxFragments=2, FragmentDelimiter=" … "'
)
_KEIN_WORTZEICHEN = re.compile(r"[^0-9A-Za-zÀ-ÖØ-öø-ÿ-]+")


@dataclass(frozen=True)
class Treffer:
    art: str  # "seite" | "anhang" | "datei" (Zusatzquellen dürfen eigene Arten nutzen)
    titel: str
    auszug_html: str
    url: str
    bereich: str = ""
    siegel: bool = False
    # "seiten" | Schlüssel einer Seitenerweiterung | "anhaenge" | "nextcloud"; leer = "seiten"
    gruppe: str = ""
    datei_id: int | None = None  # pk der NextcloudDatei bei Nextcloud-Treffern


@dataclass(frozen=True)
class Gruppe:
    schluessel: str
    titel: str
    treffer: list[Treffer]
    anzahl: int
    mehr: bool


GRUPPEN_TITEL = {"seiten": "Seiten", "anhaenge": "In angehängten Dateien", "nextcloud": "Nextcloud"}

# Obergrenzen der gruppierten Suche (je Art) und der gruppierten Vorschläge (Seiten).
GRUPPIERT_GRENZE = 200
VORSCHLAG_SEITEN_GRENZE = 40

Quelle = Callable[..., list[Treffer]]
QUELLEN: list[Quelle] = []


def quellen_registrieren(fn: Quelle) -> Quelle:
    """Zusatzfunktionen hängen hier eigene Treffer an (nach den Seiten, vor den Dateien)."""
    if fn not in QUELLEN:
        QUELLEN.append(fn)
    return fn


def _erweiterungsgruppen() -> list:
    """Eingeschaltete Seitenerweiterungen mit eigener Suchgruppe, in Registrierungsfolge."""
    return [e for e in seitenerweiterung.alle() if e.suchgruppe and e.aktiv()]


def _gruppen_titel() -> dict[str, str]:
    """Alle Gruppen in fester Reihenfolge: Seiten, Erweiterungen, Anhänge, Nextcloud."""
    titel = {"seiten": GRUPPEN_TITEL["seiten"]}
    titel.update({e.schluessel: e.suchgruppe for e in _erweiterungsgruppen()})
    titel["anhaenge"] = GRUPPEN_TITEL["anhaenge"]
    titel["nextcloud"] = GRUPPEN_TITEL["nextcloud"]
    return titel


def gruppieren(treffer: list[Treffer], je_gruppe: int | None) -> list[Gruppe]:
    """Treffer nach Gruppen in fester Reihenfolge; leere Gruppen entfallen.

    Treffer ohne oder mit unbekannter Gruppe zählen zu „Seiten“. ``je_gruppe`` kürzt
    jede Gruppe für sich (``None``: ungekürzt); ``anzahl`` zählt immer alle.
    """
    titel = _gruppen_titel()
    eimer: dict[str, list[Treffer]] = {k: [] for k in titel}
    for t in treffer:
        eimer[t.gruppe if t.gruppe in eimer else "seiten"].append(t)
    gruppen = []
    for schluessel, liste in eimer.items():
        if not liste:
            continue
        gezeigt = liste if je_gruppe is None else liste[:je_gruppe]
        gruppen.append(
            Gruppe(
                schluessel=schluessel,
                titel=titel[schluessel],
                treffer=gezeigt,
                anzahl=len(liste),
                mehr=len(liste) > len(gezeigt),
            )
        )
    return gruppen


# --- Anfragen ----------------------------------------------------------------


@dataclass(frozen=True)
class _Anfrage:
    """Eine Suchanfrage: Filter, Ränge für die Sortierung und Daten für die Auszüge."""

    abfrage: SearchQuery  # wonach gefiltert wird
    raenge: tuple[SearchQuery, ...]  # sortiert wird nach diesen Rängen nacheinander
    begriff: str | None  # für ts_headline; None = ohne Auszug
    praefix: str = ""  # Wortanfänge (to_tsquery-Syntax), zusätzlich zu ``begriff``


def _praefix_voll(begriff: str) -> str:
    """Wortanfänge für die volle Suche; mit ``-`` ausgeschlossene Wörter bleiben ausgeschlossen."""
    woerter = begriff.split()
    positiv = praefix_abfrage(
        " ".join(w for w in woerter if not w.startswith("-") and w.casefold() != "or")
    )
    if not positiv:
        return ""
    ausgeschlossen = praefix_abfrage(" ".join(w for w in woerter if w.startswith("-")))
    negativ = [f"!{t.removesuffix(':*')}" for t in ausgeschlossen.split(" & ") if t]
    return " & ".join([positiv, *negativ[:8]])


def _volle_anfrage(begriff: str) -> _Anfrage:
    exakt = SearchQuery(begriff, search_type="websearch", config="german")
    praefix = _praefix_voll(begriff)
    if not praefix:
        return _Anfrage(exakt, (exakt,), begriff)
    anfang = SearchQuery(praefix, search_type="raw", config="german")
    return _Anfrage(exakt | anfang, (exakt, anfang), begriff, praefix)


def _rangfolge(qs, anfrage: _Anfrage, *danach: str):
    rang = {f"rang{i}": SearchRank(F("suchvektor"), q) for i, q in enumerate(anfrage.raenge)}
    return qs.filter(suchvektor=anfrage.abfrage).annotate(**rang).order_by(
        *(f"-{name}" for name in rang), *danach
    )


# --- Auszüge -----------------------------------------------------------------


def _sauber(text: str) -> str:
    return (text or "").replace(_AN, "").replace(_AUS, "")


def _markiert(headline: str) -> SafeString:
    return mark_safe(escape(headline).replace(_AN, "<mark>").replace(_AUS, "</mark>"))


def _auszuege(begriff: str, texte: list[str], pruefen: list[str] | None = None, praefix: str = ""):
    """``ts_headline`` für viele Texte in einer Abfrage.

    Liefert je Text (Auszug als sicheres HTML, ob ``pruefen[i]`` die Anfrage erfüllt).
    Mit ``praefix`` zählen auch Wortanfänge (``websearch … || to_tsquery …``).
    """
    if not texte:
        return []
    pruefen = pruefen if pruefen is not None else texte
    anfrage = "websearch_to_tsquery('german', %s)"
    werte = [begriff]
    if praefix:
        anfrage = f"{anfrage} || to_tsquery('german', %s)"
        werte.append(praefix)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ts_headline('german', left(x.t, %s), q, %s), to_tsvector('german', x.p) @@ q "
            "FROM unnest(%s::text[], %s::text[]) WITH ORDINALITY AS x(t, p, n), "
            f"(SELECT {anfrage} AS q) AS a ORDER BY x.n",
            [
                AUSZUG_MAX_ZEICHEN,
                _OPTIONEN,
                [_sauber(t) for t in texte],
                [_sauber(p) for p in pruefen],
                *werte,
            ],
        )
        return [(_markiert(h or ""), bool(passt)) for h, passt in cursor.fetchall()]


# --- Seiten, Dateien ---------------------------------------------------------


def _seitengruppen(ids: list[int]) -> dict[int, str]:
    """Gruppe je Seite: die erste eingeschaltete Erweiterung mit Suchgruppe, sonst „seiten“."""
    gruppe = dict.fromkeys(ids, "seiten")
    offen = set(ids)
    for e in _erweiterungsgruppen():
        if not offen:
            break
        eigene = Seite.objects.filter(pk__in=offen).filter(e.seiten())
        for pk in eigene.values_list("pk", flat=True):
            gruppe[pk] = e.schluessel
            offen.discard(pk)
    return gruppe


def _seiten(nutzer, anfrage: _Anfrage, grenze: int) -> list[Treffer]:
    begriff = anfrage.begriff or ""
    seiten = list(
        _rangfolge(sichtbare_seiten(nutzer), anfrage, "titel", "pk").select_related("bereich")[
            :grenze
        ]
    )
    if not seiten:
        return []
    ids = [s.pk for s in seiten]
    texte = [nur_text(s.inhalt) for s in seiten]
    eigen = [" ".join([s.titel, *s.schlagworte, t]) for s, t in zip(seiten, texte, strict=True)]
    auszuege = _auszuege(begriff, texte, eigen, anfrage.praefix)

    nur_anhang = [s.pk for s, (_, passt) in zip(seiten, auszuege, strict=True) if not passt]
    anhaenge: dict[int, Anhang] = {}
    for a in Anhang.objects.filter(
        seite_id__in=nur_anhang, art="upload", suchvektor=anfrage.abfrage
    ).order_by("erstellt", "id"):
        anhaenge.setdefault(a.seite_id, a)
    liste = list(anhaenge.values())
    anhang_auszuege = dict(
        zip(
            [a.seite_id for a in liste],
            _auszuege(begriff, [a.suchtext for a in liste], praefix=anfrage.praefix),
            strict=True,
        )
    )
    mit_siegel = set(Beschluss.objects.filter(seite_id__in=ids).values_list("seite_id", flat=True))
    gruppen = _seitengruppen([pk for pk in ids if pk not in anhaenge])

    treffer = []
    for seite, (auszug, _) in zip(seiten, auszuege, strict=True):
        art = "seite"
        gruppe = gruppen.get(seite.pk, "seiten")
        if seite.pk in anhaenge:
            art, gruppe = "anhang", "anhaenge"
            name = escape(anhaenge[seite.pk].name)
            auszug = mark_safe(f"Im Anhang „{name}“: {anhang_auszuege[seite.pk][0]}")
        treffer.append(
            Treffer(
                art=art,
                titel=seite.titel,
                auszug_html=auszug,
                url=reverse("seiten:ansehen", args=[seite.pk]),
                bereich=seite.bereich.name if seite.bereich else "",
                siegel=seite.pk in mit_siegel,
                gruppe=gruppe,
            )
        )
    return treffer


def _dateien(anfrage: _Anfrage, grenze: int) -> list[Treffer]:
    if grenze <= 0:
        return []
    dateien = list(
        _rangfolge(NextcloudDatei.objects.all(), anfrage, "name", "pk").select_related("ordner")[
            :grenze
        ]
    )
    if not dateien:
        return []
    try:
        links = client.weblinks(d.pfad for d in dateien)
    except client.NextcloudFehler:
        return []  # ohne Nextcloud-Zugang lassen sich die Dateien nicht öffnen
    if anfrage.begriff is None:
        auszuege = [mark_safe("")] * len(dateien)
    else:
        texte = [d.suchtext for d in dateien]
        auszuege = [a for a, _ in _auszuege(anfrage.begriff, texte, praefix=anfrage.praefix)]
    return [
        Treffer(
            art="datei",
            titel=d.name,
            auszug_html=auszug,
            url=link,
            bereich=d.ordner.name,
            gruppe="nextcloud",
            datei_id=d.pk,
        )
        for d, link, auszug in zip(dateien, links, auszuege, strict=True)
    ]


def _aus_quellen(nutzer, begriff: str, grenze: int) -> list[Treffer]:
    # Einzige Stelle, an der Zusatzquellen gefragt werden: fest angemeldete (QUELLEN)
    # und die Quellen eingeschalteter Zusatzfunktionen (kern.zusatz.aktive()).
    quellen = [*QUELLEN, *(z.suchquelle for z in zusatz.aktive() if z.suchquelle)]
    treffer: list[Treffer] = []
    for quelle in quellen:
        if len(treffer) >= grenze:
            break
        try:
            treffer.extend(quelle(nutzer, begriff, grenze - len(treffer)))
        except Exception:
            logger.exception("Suchquelle %r ist fehlgeschlagen", quelle)
    return [t if t.gruppe else replace(t, gruppe="seiten") for t in treffer[:grenze]]


# --- Öffentliche Schnittstelle -----------------------------------------------


def _aktiv(nutzer) -> bool:
    return bool(nutzer and nutzer.is_authenticated and nutzer.is_active)


def _bereinigt(begriff: str) -> str:
    return " ".join((begriff or "").split())[:MAX_ZEICHEN]


def suchen(nutzer, begriff: str, grenze: int = 30, nur: str | None = None) -> list[Treffer]:
    """Volltextsuche (auch Wortanfänge): Seiten zuerst, dann Zusatzquellen, dann Nextcloud.

    ``nur="dateien"`` liefert ausschließlich Nextcloud-Dateien; andere Werte gelten nicht.
    """
    begriff = _bereinigt(begriff)
    if not begriff or not _aktiv(nutzer):
        return []
    anfrage = _volle_anfrage(begriff)
    if nur == "dateien":
        return _dateien(anfrage, grenze)
    treffer = _seiten(nutzer, anfrage, grenze)
    treffer += _aus_quellen(nutzer, begriff, grenze - len(treffer))
    treffer += _dateien(anfrage, grenze - len(treffer))
    return treffer[:grenze]


def suchen_gruppiert(
    nutzer, begriff: str, je_gruppe: int | None = 10, gruppe: str | None = None
) -> list[Gruppe]:
    """Volltextsuche nach Gruppen; jede Gruppe wird für sich gekürzt.

    Mit ``gruppe`` (einem bekannten Schlüssel) nur diese Gruppe, ungekürzt; ein
    unbekannter Schlüssel wirkt wie keiner.
    """
    begriff = _bereinigt(begriff)
    if not begriff or not _aktiv(nutzer):
        return []
    if gruppe not in _gruppen_titel():
        gruppe = None
    anfrage = _volle_anfrage(begriff)
    treffer: list[Treffer] = []
    if gruppe != "nextcloud":
        treffer += _seiten(nutzer, anfrage, GRUPPIERT_GRENZE)
        treffer += _aus_quellen(nutzer, begriff, GRUPPIERT_GRENZE)
    if gruppe in (None, "nextcloud"):
        treffer += _dateien(anfrage, GRUPPIERT_GRENZE)
    if gruppe is None:
        return gruppieren(treffer, je_gruppe)
    return [g for g in gruppieren(treffer, None) if g.schluessel == gruppe]


def praefix_abfrage(anfang: str) -> str:
    """``wort1:* & wort2:*`` aus der Eingabe; nur Buchstaben, Ziffern und Bindestriche."""
    woerter = []
    for wort in _KEIN_WORTZEICHEN.sub(" ", (anfang or "")[:MAX_ZEICHEN]).split():
        wort = re.sub(r"-+", "-", wort).strip("-")
        if wort:
            woerter.append(f"{wort}:*")
    return " & ".join(woerter[:8])


def _vorschlag_anfrage(anfang: str) -> _Anfrage | None:
    roh = praefix_abfrage(anfang)
    if not roh:
        return None
    abfrage = SearchQuery(roh, search_type="raw", config="german")
    return _Anfrage(abfrage, (abfrage,), None)


def _vorschlag_seiten(nutzer, anfrage: _Anfrage, grenze: int) -> list[Treffer]:
    seiten = list(
        _rangfolge(sichtbare_seiten(nutzer), anfrage, "titel", "pk").select_related("bereich")[
            :grenze
        ]
    )
    gruppen = _seitengruppen([s.pk for s in seiten])
    return [
        Treffer(
            art="seite",
            titel=s.titel,
            auszug_html="",
            url=reverse("seiten:ansehen", args=[s.pk]),
            bereich=s.bereich.name if s.bereich else "",
            gruppe=gruppen[s.pk],
        )
        for s in seiten
    ]


def vorschlaege(nutzer, anfang: str, grenze: int = 8) -> list[Treffer]:
    """Schnelle Vorschläge beim Tippen: Seiten, dann Dateien (ohne Auszug)."""
    anfrage = _vorschlag_anfrage(anfang)
    if anfrage is None or not _aktiv(nutzer):
        return []
    treffer = _vorschlag_seiten(nutzer, anfrage, grenze)
    treffer += _dateien(anfrage, grenze - len(treffer))
    return treffer


def vorschlaege_gruppiert(nutzer, anfang: str, je_gruppe: int = 4) -> list[Gruppe]:
    """Vorschläge nach Gruppen, höchstens ``je_gruppe`` je Gruppe."""
    anfrage = _vorschlag_anfrage(anfang)
    if anfrage is None or not _aktiv(nutzer):
        return []
    treffer = _vorschlag_seiten(nutzer, anfrage, VORSCHLAG_SEITEN_GRENZE)
    treffer += _dateien(anfrage, je_gruppe)
    return gruppieren(treffer, je_gruppe)


def beispielbegriffe(nutzer, anzahl: int = 6) -> list[str]:
    """Die häufigsten Schlagworte der sichtbaren Seiten."""
    zaehler: Counter[str] = Counter()
    for werte in sichtbare_seiten(nutzer).values_list("schlagworte", flat=True):
        zaehler.update(werte)
    paare = sorted(zaehler.items(), key=lambda p: (-p[1], p[0].casefold()))
    return [w for w, _ in paare[:anzahl]]
