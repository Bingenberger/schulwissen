from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import render

from kern.models import Einstellungen
from kern.rechte import ist_betreuung
from seiten import beschluesse
from seiten.bereichsliste import bereiche_mit_anzahl
from seiten.models import Beschluss
from seiten.rechte import sichtbare_seiten
from verwaltung import checkliste

ZULETZT = 8
NEUESTE_BESCHLUESSE = 3

# Die Verwaltung nimmt nur diese Bildarten an (nie SVG).
LOGO_ARTEN = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


@login_required
def startseite(request):
    seiten = list(
        sichtbare_seiten(request.user)
        .select_related("aktueller_stand__autor", "bereich", "oberseite__oberseite")
        .order_by("-geaendert", "-pk")[:ZULETZT]
    )
    # Neuester Beschluss je Seite (Meta-Reihenfolge wie bei beschluesse.stand_fuer).
    neuester: dict[int, Beschluss] = {}
    alle = Beschluss.objects.filter(seite__in=seiten).select_related("seite")
    for beschluss in beschluesse.mit_kapitelmarke(alle):
        neuester.setdefault(beschluss.seite_id, beschluss)
    kapitel_geladen: dict = {}
    geaendert = beschluesse.geaendert_je_seite(list(neuester.values()), kapitel_geladen)
    for seite in seiten:
        seite.konzept = (
            (seite.oberseite.oberseite or seite.oberseite).titel if seite.oberseite_id else ""
        )
        seite.hat_siegel = seite.pk in neuester
        seite.siegel_geaendert = geaendert.get(seite.pk, False)
    einrichtung_offen = ist_betreuung(request.user) and any(
        s.offen for s in checkliste.schritte(request.user)
    )
    return render(
        request,
        "start.html",
        {
            "seiten": seiten,
            "bereiche": bereiche_mit_anzahl(request.user),
            "neueste_beschluesse": beschluesse.zeilen_fuer(
                request.user, geladen=kapitel_geladen
            )[:NEUESTE_BESCHLUESSE],
            "einrichtung_offen": einrichtung_offen,
        },
    )


def logo(request):
    """Das Logo der Schule – auch auf der Anmeldeseite, daher ohne Anmeldung."""
    datei = Einstellungen.laden().logo
    art = LOGO_ARTEN.get(datei.name.rsplit(".", 1)[-1].lower()) if datei else None
    if not art:
        raise Http404
    try:
        antwort = FileResponse(datei.open("rb"), content_type=art)
    except FileNotFoundError as fehler:
        raise Http404 from fehler
    antwort["Cache-Control"] = "public, max-age=300"
    return antwort
