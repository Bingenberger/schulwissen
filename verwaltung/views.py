"""Verwaltung für die Betreuung: Einrichtung, Personen, Listen, Zusatzfunktionen, Papierkorb."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import BooleanField, Count, Exists, ExpressionWrapper, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from kern import konfig, oidc, rechte, zusatz
from kern.models import Einstellungen, Nutzer, OIDCIdentitaet, startpasswort
from nextcloud import client
from nextcloud.models import Suchordner
from seiten import dienste as seiten_dienste
from seiten.formulare import waehlbare_bereiche
from seiten.kapitel import KapitelGesperrt
from seiten.models import Bereich, Gremium, Seite, Vorlage
from seiten.rechte import ohne_ausgeblendete
from verwaltung import checkliste
from verwaltung.formulare import (
    AnmeldungFormular,
    BereichFormular,
    GremiumFormular,
    NameFormular,
    NextcloudFormular,
    OrdnerFormular,
    PersonFormular,
    SchuleFormular,
    VorlageFormular,
    oidc_discovery,
)

T_GESPEICHERT = "Gespeichert."
T_SOFORT = "Wird beim nächsten Durchlauf aktualisiert – meist innerhalb von 15 Minuten."


def nur_betreuung(view):
    """Angemeldet und Betreuung – sonst eine freundliche Seite mit Status 403."""

    @login_required
    @wraps(view)
    def huelle(request, *args, **kwargs):
        if not rechte.ist_betreuung(request.user):
            return render(request, "verwaltung/kein_zugang.html", status=403)
        return view(request, *args, **kwargs)

    return huelle


@nur_betreuung
@require_GET
def start(request):
    schritte = checkliste.schritte(request.user)
    offen = [s for s in schritte if s.offen]
    return render(request, "verwaltung/start.html", {"schritte": schritte, "offen": offen})


@nur_betreuung
@require_POST
def ueberspringen(request, schluessel):
    try:
        checkliste.ueberspringen(schluessel)
    except ValueError as fehler:
        raise Http404 from fehler
    return redirect("verwaltung:start")


@nur_betreuung
def schule(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = SchuleFormular(request.POST, request.FILES)
        if formular.is_valid():
            formular.speichern(e)
            messages.success(request, T_GESPEICHERT)
            return redirect("verwaltung:start")
    else:
        formular = SchuleFormular(initial={"schulname": e.schulname})
    return render(request, "verwaltung/schule.html", {"formular": formular})


@nur_betreuung
def nextcloud(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = NextcloudFormular(request.POST, einstellungen=e)
        if formular.is_valid():
            formular.speichern()
            messages.success(request, "Gespeichert. Teste jetzt die Verbindung.")
            return redirect("verwaltung:nextcloud")
    else:
        formular = NextcloudFormular(einstellungen=e)
    return render(
        request,
        "verwaltung/nextcloud.html",
        {
            "formular": formular,
            "einstellungen": e,
            "eingerichtet": konfig.nextcloud() is not None,
            "passwort_fehlt": "nextcloud_passwort_geheim" in konfig.geheimnis_fehlt(),
        },
    )


@nur_betreuung
@require_POST
def nextcloud_testen(request):
    if konfig.nextcloud() is None:
        messages.error(request, "Trag bitte zuerst Adresse, Benutzername und App-Passwort ein.")
        return redirect("verwaltung:nextcloud")
    fehler = client.verbindung_pruefen()
    if fehler:
        messages.error(request, fehler)
    else:
        e = Einstellungen.laden()
        e.nextcloud_geprueft_am = timezone.now()
        e.save(update_fields=["nextcloud_geprueft_am"])
        messages.success(
            request, "Die Verbindung klappt. Schulwissen kann jetzt eure Ordner lesen."
        )
    return redirect("verwaltung:nextcloud")


@nur_betreuung
def anmeldung(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = AnmeldungFormular(request.POST, einstellungen=e)
        if formular.is_valid():
            formular.speichern()
            messages.success(request, T_GESPEICHERT)
            return redirect("verwaltung:anmeldung")
    else:
        formular = AnmeldungFormular(einstellungen=e)
    zugang = konfig.oidc()
    return render(
        request,
        "verwaltung/anmeldung.html",
        {
            "formular": formular,
            "einstellungen": e,
            "redirect_uri": oidc.redirect_uri(),
            "eingerichtet": zugang is not None,
            "verbunden": bool(
                zugang and request.user.oidc_identitaeten.filter(issuer=zugang.issuer).exists()
            ),
            "geheimnis_fehlt": "oidc_client_secret_geheim" in konfig.geheimnis_fehlt(),
            "discovery_beispiel": oidc_discovery("https://cloud.eure-schule.de"),
        },
    )


def _ordner_gibt_es(pfad: str) -> bool:
    """Gibt es diesen Ordner wirklich (als Ordner, nicht als Datei)?"""
    eltern = pfad.rsplit("/", 1)[0] if "/" in pfad else ""
    return any(e.ist_ordner and e.pfad == pfad for e in client.auflisten(eltern))


@nur_betreuung
def ordner(request):
    if request.method == "POST":
        formular = OrdnerFormular(request.POST)
        if formular.is_valid():
            neu = formular.instance
            try:
                vorhanden = _ordner_gibt_es(neu.pfad)
            except client.NextcloudFehler as f:
                formular.add_error("pfad", client.fehler_in_worten(f))
            else:
                if not vorhanden:
                    formular.add_error("pfad", client.ORDNER_FEHLT)
                else:
                    neu.sofort = True
                    neu.save()
                    messages.success(
                        request, f"„{neu.name}“ ist jetzt durchsuchbar. {T_SOFORT}"
                    )
                    return redirect("verwaltung:ordner")
    else:
        wahl = client.pfad_saeubern(request.GET.get("wahl", ""))
        formular = OrdnerFormular(
            initial={"pfad": wahl, "name": wahl.rsplit("/", 1)[-1], "unterordner": True}
        )
    kontext = {
        "formular": formular,
        "liste": Suchordner.objects.all(),
        "eingerichtet": konfig.nextcloud() is not None,
    }
    # Ohne JavaScript: der Baum einer Ebene direkt in der Seite (?offen=Pfad).
    if "offen" in request.GET:
        kontext["baum"] = _baum(request.GET["offen"])
    return render(request, "verwaltung/ordner.html", kontext)


def _baum(pfad: str) -> dict:
    """Die Unterordner eines Ordners (eine Ebene), für den Baum."""
    pfad = client.pfad_saeubern(pfad)
    baum = {
        "pfad": pfad,
        "oben": pfad.rsplit("/", 1)[0] if "/" in pfad else "",
        "ordner": [],
        "fehler": "",
        "gewaehlt": set(Suchordner.objects.values_list("pfad", flat=True)),
    }
    try:
        baum["ordner"] = [e for e in client.auflisten(pfad) if e.ist_ordner]
    except client.NextcloudFehler as f:
        baum["fehler"] = client.fehler_in_worten(f)
    return baum


@nur_betreuung
@require_GET
def ordner_baum(request):
    """HTMX: eine Ebene des Baums nachladen."""
    pfad = request.GET.get("pfad", "")
    if not request.headers.get("HX-Request"):
        return redirect(f"{reverse('verwaltung:ordner')}?{urlencode({'offen': pfad})}")
    return render(request, "verwaltung/_ordnerbaum.html", {"baum": _baum(pfad)})


@nur_betreuung
@require_POST
def ordner_aktualisieren(request, pk):
    suchordner = get_object_or_404(Suchordner, pk=pk)
    suchordner.sofort = True
    suchordner.save(update_fields=["sofort"])
    messages.success(request, T_SOFORT)
    return redirect("verwaltung:ordner")


@nur_betreuung
@require_POST
def ordner_entfernen(request, pk):
    suchordner = get_object_or_404(Suchordner, pk=pk)
    name = suchordner.name
    suchordner.delete()  # Die gefundenen Dateien verschwinden mit (CASCADE).
    messages.success(request, f"„{name}“ ist nicht mehr durchsuchbar.")
    return redirect("verwaltung:ordner")


# --- Personen ----------------------------------------------------------------

T_LETZTE_BETREUUNG = "Es muss mindestens eine Person die Betreuung übernehmen."


@nur_betreuung
@require_GET
def personen(request):
    verbunden = OIDCIdentitaet.objects.filter(nutzer=OuterRef("pk"))
    liste = Nutzer.objects.annotate(
        nextcloud=Exists(verbunden),
        # wie rechte.ist_betreuung: Rolle oder Superuser
        betreuend=ExpressionWrapper(
            Q(ist_betreuung=True) | Q(is_superuser=True), output_field=BooleanField()
        ),
    ).order_by(
        "-is_active", "anzeigename", "email"
    )
    return render(
        request,
        "verwaltung/personen.html",
        {"liste": liste, "anzahl": sum(1 for p in liste if p.is_active)},
    )


@nur_betreuung
@never_cache
def person_neu(request):
    """Lokales Konto mit Startpasswort. Das Passwort steht nur auf dieser einen Antwort."""
    if request.method == "POST":
        formular = PersonFormular(request.POST)
        if formular.is_valid():
            d = formular.cleaned_data
            passwort = startpasswort()
            neu = Nutzer.objects.create_user(
                d["email"], passwort, anzeigename=d["anzeigename"].strip(), kuerzel=d["kuerzel"]
            )
            return render(request, "verwaltung/person_neu.html", {"neu": neu, "passwort": passwort})
    else:
        formular = PersonFormular()
    return render(request, "verwaltung/person_neu.html", {"formular": formular})


def _betreuung_sperren(pk: int) -> tuple[Nutzer, bool]:
    """Sperrt ``pk`` und alle aktiven Betreuungen in einem Zug, nach pk geordnet.

    Gibt die Person zurück und ob sie die einzige aktive Betreuung ist. Betreuung
    heißt hier dasselbe wie in ``rechte.ist_betreuung`` (Rolle oder Superuser). Die
    feste Reihenfolge verhindert Verklemmungen, wenn sich zwei gleichzeitig
    zurückstufen.
    """
    zeilen = list(
        Nutzer.objects.select_for_update()
        .filter(Q(pk=pk) | Q(is_active=True) & (Q(ist_betreuung=True) | Q(is_superuser=True)))
        .order_by("pk")
    )
    person = next((n for n in zeilen if n.pk == pk), None)
    if person is None:
        raise Http404
    aktive = [n.pk for n in zeilen if rechte.ist_betreuung(n)]
    return person, aktive == [pk]


@nur_betreuung
@require_POST
def person_rolle(request, pk):
    betreuung = request.POST.get("betreuung") == "1"
    with transaction.atomic():
        person, letzte = _betreuung_sperren(pk)
        if not betreuung and letzte:
            messages.error(request, T_LETZTE_BETREUUNG)
            return redirect("verwaltung:personen")
        person.ist_betreuung = betreuung
        felder = ["ist_betreuung"]
        if not betreuung:
            # Ein Konto aus ``admin_anlegen`` ist auch Superuser: das mit abnehmen.
            person.is_superuser = person.is_staff = False
            felder += ["is_superuser", "is_staff"]
        person.save(update_fields=felder)
    if betreuung:
        messages.success(request, f"{person} übernimmt jetzt die Betreuung.")
    else:
        messages.success(request, f"{person} gehört jetzt zum Kollegium.")
        if person.pk == request.user.pk:
            return redirect("kern:startseite")  # die Verwaltung ist jetzt zu
    return redirect("verwaltung:personen")


@nur_betreuung
@require_POST
def person_aktiv(request, pk):
    aktiv = request.POST.get("aktiv") == "1"
    with transaction.atomic():
        person, letzte = _betreuung_sperren(pk)
        if not aktiv:
            if person.pk == request.user.pk:
                messages.error(request, "Dich selbst kannst du hier nicht deaktivieren.")
                return redirect("verwaltung:personen")
            if letzte:
                messages.error(request, T_LETZTE_BETREUUNG)
                return redirect("verwaltung:personen")
        person.is_active = aktiv
        person.save(update_fields=["is_active"])
    if aktiv:
        messages.success(request, f"{person} kann sich wieder anmelden.")
    else:
        messages.success(request, f"{person} kann sich nicht mehr anmelden.")
    return redirect("verwaltung:personen")


@nur_betreuung
@never_cache
def person_name(request, pk):
    """Die Betreuung korrigiert den Anzeigenamen einer Person."""
    person = get_object_or_404(Nutzer, pk=pk)
    if request.method == "POST":
        formular = NameFormular(request.POST)
        if formular.is_valid():
            person.anzeigename = formular.cleaned_data["anzeigename"]
            person.save(update_fields=["anzeigename"])
            messages.success(request, f"Der Name ist gespeichert: {person.anzeigename}.")
            return redirect("verwaltung:personen")
    else:
        formular = NameFormular(initial={"anzeigename": person.anzeigename})
    return render(request, "verwaltung/person_name.html", {"person": person, "formular": formular})


@nur_betreuung
@never_cache
@require_POST
def person_passwort(request, pk):
    """Neues Startpasswort für jemand anderen – etwa nach vergessenem Passwort ohne Mail
    oder wenn die Nextcloud-Anmeldung nicht mehr passt. Steht nur auf dieser Antwort."""
    person = get_object_or_404(Nutzer, pk=pk)
    if person.pk == request.user.pk:
        messages.error(request, "Dein eigenes Passwort änderst du unter „Mein Konto“.")
        return redirect("verwaltung:personen")
    passwort = startpasswort()
    person.set_password(passwort)
    person.save(update_fields=["password"])
    return render(
        request, "verwaltung/person_passwort.html", {"person": person, "passwort": passwort}
    )


# --- Listen: Bereiche, Gremien, Vorlagen --------------------------------------


@dataclass(frozen=True)
class Liste:
    model: type
    formular: type[forms.ModelForm]
    url_name: str
    geschwister: Callable  # Objekt -> QuerySet der Objekte auf derselben Ebene
    loeschen_verboten: Callable  # Objekt -> Meldung oder ""


def _plural(n: int, eins: str, mehr: str) -> str:
    return f"{n} {eins if n == 1 else mehr}"


def _bereich_verboten(b: Bereich) -> str:
    seiten = b.seiten.aggregate(
        alle=Count("pk"), papierkorb=Count("pk", filter=Q(geloescht_am__isnull=False))
    )
    if seiten["alle"]:
        text = (
            f"„{b.name}“ enthält noch {_plural(seiten['alle'], 'Seite', 'Seiten')}. "
            "Verschiebe sie zuerst in einen anderen Bereich."
        )
        if seiten["papierkorb"]:
            text += (
                f" {seiten['papierkorb']} davon "
                f"{'liegt' if seiten['papierkorb'] == 1 else 'liegen'} im Papierkorb."
            )
        return text
    unter = b.unterbereiche.count()
    if unter:
        return (
            f"„{b.name}“ hat noch {_plural(unter, 'Unterbereich', 'Unterbereiche')}. "
            f"Lösche {'ihn' if unter == 1 else 'sie'} zuerst."
        )
    return ""


def _gremium_verboten(g: Gremium) -> str:
    n = g.beschluesse.count()
    if not n:
        return ""
    return (
        f"„{g.name}“ lässt sich nicht löschen. "
        f"Wird von {'einem Beschluss' if n == 1 else f'{n} Beschlüssen'} verwendet."
    )


LISTEN = {
    "bereiche": Liste(
        Bereich, BereichFormular, "verwaltung:bereiche",
        # Nur die sichtbaren Geschwister: Bereiche der Erweiterungen (etwa „Arbeitspläne“)
        # zeigt die Liste nicht, ein Tausch mit ihnen änderte scheinbar nichts.
        lambda b: waehlbare_bereiche().select_related(None).filter(eltern_id=b.eltern_id),
        _bereich_verboten,
    ),
    "gremien": Liste(
        Gremium, GremiumFormular, "verwaltung:gremien",
        lambda g: Gremium.objects.all(), _gremium_verboten,
    ),
    "vorlagen": Liste(
        Vorlage, VorlageFormular, "verwaltung:vorlagen",
        lambda v: Vorlage.objects.all(), lambda v: "",
    ),
}


def _listen_kontext(art: str, formular) -> dict:
    """Die Liste für die Seite; jede Zeile weiß, warum sie sich nicht löschen lässt."""
    info = LISTEN[art]
    if art == "bereiche":
        anzahl = dict(Bereich.objects.annotate(n=Count("seiten")).values_list("pk", "n"))
        sichtbar = waehlbare_bereiche()
        liste = list(sichtbar.filter(eltern=None))
        unter = list(sichtbar.exclude(eltern=None))
        for b in liste:
            b.unter = [u for u in unter if u.eltern_id == b.pk]
            for o in [b, *b.unter]:
                o.anzahl = anzahl.get(o.pk, 0)
                o.verboten = info.loeschen_verboten(o)
    elif art == "gremien":
        liste = list(Gremium.objects.annotate(anzahl=Count("beschluesse")))
        for g in liste:
            g.verboten = info.loeschen_verboten(g)
    else:
        liste = list(Vorlage.objects.all())
    return {"formular": formular, "liste": liste}


def _pflegbar(art: str):
    """Was die Verwaltung in dieser Liste anfassen darf (ohne Bereiche der Erweiterungen)."""
    if art == "bereiche":
        return waehlbare_bereiche().select_related(None)
    return LISTEN[art].model.objects.all()


@nur_betreuung
def liste(request, art):
    info = LISTEN[art]
    if request.method == "POST":
        formular = info.formular(request.POST)
        if formular.is_valid():
            neu = formular.save(commit=False)
            reihe = [o.reihenfolge for o in info.geschwister(neu)]
            neu.reihenfolge = max(reihe, default=-1) + 1
            neu.save()
            if art == "vorlagen":
                messages.success(request, f"„{neu.name}“ ist angelegt. Jetzt kannst du sie füllen.")
                return redirect("verwaltung:vorlage", pk=neu.pk)
            messages.success(request, f"„{neu.name}“ ist angelegt.")
            return redirect(info.url_name)
    else:
        formular = info.formular()
    return render(request, f"verwaltung/{art}.html", _listen_kontext(art, formular))


@nur_betreuung
@require_POST
def umbenennen(request, art, pk):
    info = LISTEN[art]
    objekt = get_object_or_404(_pflegbar(art), pk=pk)
    alt = objekt.name
    formular = forms.modelform_factory(info.model, form=info.formular, fields=["name"])(
        request.POST, instance=objekt
    )
    if formular.is_valid():
        formular.save()
        messages.success(request, f"„{alt}“ heißt jetzt „{objekt.name}“.")
    else:
        messages.error(request, " ".join(formular.errors.get("name", [])) or "Das ging nicht.")
    return redirect(info.url_name)


@nur_betreuung
@require_POST
def verschieben(request, art, pk):
    info = LISTEN[art]
    schritt = {"hoch": -1, "runter": 1}.get(request.POST.get("richtung"))
    with transaction.atomic():
        objekt = get_object_or_404(_pflegbar(art).select_for_update(), pk=pk)
        reihe = list(info.geschwister(objekt).select_for_update())
        i = next(i for i, o in enumerate(reihe) if o.pk == objekt.pk)
        if schritt and 0 <= i + schritt < len(reihe):
            reihe[i], reihe[i + schritt] = reihe[i + schritt], reihe[i]
        for nummer, o in enumerate(reihe):
            if o.reihenfolge != nummer:
                o.reihenfolge = nummer
                o.save(update_fields=["reihenfolge"])
    return redirect(info.url_name)


@nur_betreuung
@require_POST
def loeschen(request, art, pk):
    info = LISTEN[art]
    with transaction.atomic():
        objekt = get_object_or_404(_pflegbar(art).select_for_update(), pk=pk)
        verboten = info.loeschen_verboten(objekt)
        if verboten:
            messages.error(request, verboten)
        else:
            objekt.delete()
            messages.success(request, f"„{objekt.name}“ ist gelöscht.")
    return redirect(info.url_name)


@nur_betreuung
def vorlage(request, pk):
    objekt = get_object_or_404(Vorlage, pk=pk)
    if request.method == "POST":
        formular = VorlageFormular(request.POST, instance=objekt)
        if formular.is_valid():
            formular.save()
            messages.success(request, T_GESPEICHERT)
            return redirect("verwaltung:vorlagen")
    else:
        formular = VorlageFormular(instance=objekt)
    return render(request, "verwaltung/vorlage.html", {"formular": formular, "vorlage": objekt})


# --- Zusatzfunktionen ---------------------------------------------------------


@nur_betreuung
@require_GET
def zusatzfunktionen(request):
    an = set(Einstellungen.laden().zusatzfunktionen or [])
    liste = [(z, z.schluessel in an) for z in zusatz.alle()]
    return render(request, "verwaltung/zusatz.html", {"liste": liste})


@nur_betreuung
@require_POST
def zusatz_schalten(request, schluessel):
    funktion = next((z for z in zusatz.alle() if z.schluessel == schluessel), None)
    if funktion is None:
        raise Http404
    an = request.POST.get("an") == "1"
    zusatz.schalten(schluessel, an)
    zustand = "eingeschaltet" if an else "ausgeschaltet"
    messages.success(request, f"„{funktion.name}“ ist jetzt {zustand}.")
    return redirect("verwaltung:zusatz")


# --- Papierkorb ---------------------------------------------------------------


def _im_papierkorb(pk) -> Seite:
    seiten = ohne_ausgeblendete(Seite.objects.filter(geloescht_am__isnull=False))
    return get_object_or_404(seiten, pk=pk)


@nur_betreuung
@require_GET
def papierkorb(request):
    liste = ohne_ausgeblendete(Seite.objects.filter(geloescht_am__isnull=False)).select_related(
        "geloescht_von", "bereich"
    ).order_by("-geloescht_am", "-pk")
    return render(request, "verwaltung/papierkorb.html", {"liste": liste})


@nur_betreuung
@require_POST
def papierkorb_zurueck(request, pk):
    seite = _im_papierkorb(pk)
    try:
        seiten_dienste.aus_papierkorb(seite)
    except KapitelGesperrt as gesperrt:
        messages.error(request, str(gesperrt))
    else:
        messages.success(request, f"„{seite.titel}“ ist wieder da.")
    return redirect("verwaltung:papierkorb")


@nur_betreuung
@require_POST
def papierkorb_loeschen(request, pk):
    seite = _im_papierkorb(pk)
    titel = seite.titel
    seiten_dienste.endgueltig_loeschen(seite)  # Anhang-Dateien verschwinden nach dem Commit
    messages.success(request, f"„{titel}“ ist endgültig gelöscht.")
    return redirect("verwaltung:papierkorb")
