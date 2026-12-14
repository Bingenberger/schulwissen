"""Suche über Seiten (samt Anhängen), Zusatzquellen und Nextcloud-Ordner."""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db import connection
from django.db.models import F
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

from kern import zusatz
from nextcloud import client
from nextcloud.models import NextcloudDatei
from seiten.bereinigen import nur_text
from seiten.models import Anhang, Beschluss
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


Quelle = Callable[..., list[Treffer]]
QUELLEN: list[Quelle] = []


def quellen_registrieren(fn: Quelle) -> Quelle:
    """Zusatzfunktionen hängen hier eigene Treffer an (nach den Seiten, vor den Dateien)."""
    if fn not in QUELLEN:
        QUELLEN.append(fn)
    return fn


# --- Auszüge -----------------------------------------------------------------


def _sauber(text: str) -> str:
    return (text or "").replace(_AN, "").replace(_AUS, "")


def _markiert(headline: str) -> SafeString:
    return mark_safe(escape(headline).replace(_AN, "<mark>").replace(_AUS, "</mark>"))


def _auszuege(begriff: str, texte: list[str], pruefen: list[str] | None = None):
    """``ts_headline`` für viele Texte in einer Abfrage.

    Liefert je Text (Auszug als sicheres HTML, ob ``pruefen[i]`` die Anfrage erfüllt).
    """
    if not texte:
        return []
    pruefen = pruefen if pruefen is not None else texte
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ts_headline('german', left(x.t, %s), q, %s), to_tsvector('german', x.p) @@ q "
            "FROM unnest(%s::text[], %s::text[]) WITH ORDINALITY AS x(t, p, n), "
            "websearch_to_tsquery('german', %s) AS q ORDER BY x.n",
            [
                AUSZUG_MAX_ZEICHEN,
                _OPTIONEN,
                [_sauber(t) for t in texte],
                [_sauber(p) for p in pruefen],
                begriff,
            ],
        )
        return [(_markiert(h or ""), bool(passt)) for h, passt in cursor.fetchall()]


# --- Seiten, Dateien ---------------------------------------------------------


def _seiten(nutzer, abfrage: SearchQuery, begriff: str, grenze: int) -> list[Treffer]:
    seiten = list(
        sichtbare_seiten(nutzer)
        .filter(suchvektor=abfrage)
        .annotate(rang=SearchRank(F("suchvektor"), abfrage))
        .select_related("bereich")
        .order_by("-rang", "titel", "pk")[:grenze]
    )
    if not seiten:
        return []
    ids = [s.pk for s in seiten]
    texte = [nur_text(s.inhalt) for s in seiten]
    eigen = [" ".join([s.titel, *s.schlagworte, t]) for s, t in zip(seiten, texte, strict=True)]
    auszuege = _auszuege(begriff, texte, eigen)

    nur_anhang = [s.pk for s, (_, passt) in zip(seiten, auszuege, strict=True) if not passt]
    anhaenge: dict[int, Anhang] = {}
    for a in Anhang.objects.filter(
        seite_id__in=nur_anhang, art="upload", suchvektor=abfrage
    ).order_by("erstellt", "id"):
        anhaenge.setdefault(a.seite_id, a)
    liste = list(anhaenge.values())
    anhang_auszuege = dict(
        zip(
            [a.seite_id for a in liste],
            _auszuege(begriff, [a.suchtext for a in liste]),
            strict=True,
        )
    )
    mit_siegel = set(Beschluss.objects.filter(seite_id__in=ids).values_list("seite_id", flat=True))

    treffer = []
    for seite, (auszug, _) in zip(seiten, auszuege, strict=True):
        art = "seite"
        if seite.pk in anhaenge:
            art = "anhang"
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
            )
        )
    return treffer


def _dateien(abfrage: SearchQuery, begriff: str | None, grenze: int) -> list[Treffer]:
    if grenze <= 0:
        return []
    dateien = list(
        NextcloudDatei.objects.filter(suchvektor=abfrage)
        .annotate(rang=SearchRank(F("suchvektor"), abfrage))
        .select_related("ordner")
        .order_by("-rang", "name", "pk")[:grenze]
    )
    if not dateien:
        return []
    try:
        links = client.weblinks(d.pfad for d in dateien)
    except client.NextcloudFehler:
        return []  # ohne Nextcloud-Zugang lassen sich die Dateien nicht öffnen
    if begriff is None:
        auszuege = [mark_safe("")] * len(dateien)
    else:
        auszuege = [a for a, _ in _auszuege(begriff, [d.suchtext for d in dateien])]
    return [
        Treffer(art="datei", titel=d.name, auszug_html=auszug, url=link, bereich=d.ordner.name)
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
    return treffer[:grenze]


# --- Öffentliche Schnittstelle -----------------------------------------------


def _aktiv(nutzer) -> bool:
    return bool(nutzer and nutzer.is_authenticated and nutzer.is_active)


def suchen(nutzer, begriff: str, grenze: int = 30, nur: str | None = None) -> list[Treffer]:
    """Volltextsuche: Seiten zuerst, dann Zusatzquellen, dann Nextcloud-Dateien.

    ``nur="dateien"`` liefert ausschließlich Nextcloud-Dateien; andere Werte gelten nicht.
    """
    begriff = " ".join((begriff or "").split())[:MAX_ZEICHEN]
    if not begriff or not _aktiv(nutzer):
        return []
    abfrage = SearchQuery(begriff, search_type="websearch", config="german")
    if nur == "dateien":
        return _dateien(abfrage, begriff, grenze)
    treffer = _seiten(nutzer, abfrage, begriff, grenze)
    treffer += _aus_quellen(nutzer, begriff, grenze - len(treffer))
    treffer += _dateien(abfrage, begriff, grenze - len(treffer))
    return treffer[:grenze]


def praefix_abfrage(anfang: str) -> str:
    """``wort1:* & wort2:*`` aus der Eingabe; nur Buchstaben, Ziffern und Bindestriche."""
    woerter = []
    for wort in _KEIN_WORTZEICHEN.sub(" ", (anfang or "")[:MAX_ZEICHEN]).split():
        wort = re.sub(r"-+", "-", wort).strip("-")
        if wort:
            woerter.append(f"{wort}:*")
    return " & ".join(woerter[:8])


def vorschlaege(nutzer, anfang: str, grenze: int = 8) -> list[Treffer]:
    """Schnelle Vorschläge beim Tippen: Seiten, dann Dateien (ohne Auszug)."""
    roh = praefix_abfrage(anfang)
    if not roh or not _aktiv(nutzer):
        return []
    abfrage = SearchQuery(roh, search_type="raw", config="german")
    seiten = (
        sichtbare_seiten(nutzer)
        .filter(suchvektor=abfrage)
        .annotate(rang=SearchRank(F("suchvektor"), abfrage))
        .select_related("bereich")
        .order_by("-rang", "titel", "pk")[:grenze]
    )
    treffer = [
        Treffer(
            art="seite",
            titel=s.titel,
            auszug_html="",
            url=reverse("seiten:ansehen", args=[s.pk]),
            bereich=s.bereich.name if s.bereich else "",
        )
        for s in seiten
    ]
    treffer += _dateien(abfrage, None, grenze - len(treffer))
    return treffer


def beispielbegriffe(nutzer, anzahl: int = 6) -> list[str]:
    """Die häufigsten Schlagworte der sichtbaren Seiten."""
    zaehler: Counter[str] = Counter()
    for werte in sichtbare_seiten(nutzer).values_list("schlagworte", flat=True):
        zaehler.update(werte)
    paare = sorted(zaehler.items(), key=lambda p: (-p[1], p[0].casefold()))
    return [w for w, _ in paare[:anzahl]]
