from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse

from kern.models import Einstellungen

# Die Verwaltung nimmt nur diese Bildarten an (nie SVG).
LOGO_ARTEN = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


@login_required
def startseite(request):
    return HttpResponse("Schulwissen")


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
