"""Anmeldung mit Nextcloud (OIDC) mit ausdrücklicher Kontoverknüpfung.

Sicherheitsregeln: ``state``, ``nonce`` und PKCE (S256) für jeden Ablauf,
Issuer-Prüfung bei Discovery und im ID-Token, höchstens zehn Minuten
zwischen Start und Rückkehr. Eine gleiche E-Mail-Adresse verknüpft nie
ein bestehendes Konto; das geht nur angemeldet über „Mein Konto“.
"""

from __future__ import annotations

import base64
import json
import logging
import secrets

import httpx
import requests
from authlib.common.errors import AuthlibBaseError
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST
from joserfc.errors import JoseError

from kern import konfig, rechte
from kern.models import Einstellungen, Nutzer, OIDCIdentitaet

logger = logging.getLogger(__name__)

GUELTIG_SEKUNDEN = 600
# Immer mit Gruppen fragen: Nur so kann die Betreuung beim Verbinden prüfen,
# ob die Nextcloud Gruppen mitschickt, bevor sie eine Gruppe vorschreibt.
SCOPE = "openid email profile groups"
# Nur asymmetrisch signierte ID-Tokens (nie „none“, nie HS* mit dem Client-Geheimnis).
ALGORITHMEN = ("RS256", "ES256")
SITZUNG_VORGANG = "oidc_vorgang"
# Die Anmeldeseite klappt danach die Passwortanmeldung auf.
SITZUNG_PASSWORT_AUF = "anmeldung_passwort_auf"

# Netz, Discovery, Token- und Signaturfehler: alles führt zu einer freundlichen Meldung.
NETZFEHLER = (
    requests.RequestException,
    httpx.HTTPError,
    AuthlibBaseError,
    JoseError,
    ValueError,
    KeyError,
    TypeError,
)

T_NICHT_ERREICHBAR = (
    "Die Nextcloud ist gerade nicht erreichbar. Melde dich bitte mit deinem Passwort an "
    "oder versuch es später noch einmal."
)
T_VERBINDEN_NICHT_ERREICHBAR = (
    "Die Nextcloud ist gerade nicht erreichbar. Versuch es bitte später noch einmal."
)
T_FALSCH_EINGERICHTET = (
    "Die Anmeldung mit Nextcloud ist nicht richtig eingerichtet. Wende dich an die Betreuung."
)
T_ABGELAUFEN = "Die Anmeldung ist abgelaufen oder ungültig. Bitte versuch es noch einmal."
T_NICHT_BESTAETIGT = (
    "Die Nextcloud-Anmeldung konnte nicht bestätigt werden. Bitte versuch es noch einmal."
)
T_KEINE_EMAIL = (
    "Die Nextcloud hat keine E-Mail-Adresse mitgeschickt. Trag deine E-Mail-Adresse in der "
    "Nextcloud ein oder melde dich mit Passwort an."
)
T_EMAIL_VERGEBEN = (
    "Zu dieser E-Mail-Adresse gibt es schon ein Konto. Melde dich einmal mit Passwort an "
    "und verbinde es unter ‚Mein Konto‘ mit der Nextcloud."
)
T_AUSGESCHALTET = "Dieses Konto ist ausgeschaltet. Wende dich bitte an die Betreuung."
T_FALSCHE_GRUPPE = (
    "Dein Nextcloud-Konto gehört nicht zur Gruppe ‚{gruppe}‘. Wende dich an die Betreuung."
)
T_KEINE_GRUPPEN = (
    "Die Nextcloud meldet keine Gruppen. Die Betreuung muss die Gruppenbeschränkung prüfen."
)
T_NICHT_MEHR_ANGEMELDET = (
    "Zum Verbinden musst du mit demselben Konto angemeldet bleiben. Bitte versuch es noch einmal."
)
T_FREMDE_IDENTITAET = "Dieses Nextcloud-Konto ist schon mit einem anderen Konto verbunden."
T_SCHON_VERBUNDEN = "Dein Konto ist schon mit einem anderen Nextcloud-Konto verbunden."
T_VERBUNDEN = "Dein Konto ist jetzt mit der Nextcloud verbunden."
T_ALGORITHMUS = (
    "Die Nextcloud signiert die Anmeldung nicht mit RS256. "
    "Die Betreuung muss im OpenID-Connect-Client RS256 einstellen."
)


class Abbruch(Exception):
    """Ein für Menschen verständlicher Grund, den Ablauf zu beenden."""


def redirect_uri() -> str:
    from django.conf import settings

    return settings.OEFFENTLICHE_URL + reverse("kern:oidc_callback")


def _zugang() -> konfig.OidcZugang:
    zugang = konfig.oidc()
    if zugang is None:
        raise Http404("Die Anmeldung mit Nextcloud ist nicht eingerichtet.")
    return zugang


def _anbieter_erzeugen(zugang: konfig.OidcZugang):
    """authlib-Client für die Nextcloud (in Tests ersetzt durch ``oidc_fake``)."""
    from authlib.integrations.django_client import OAuth

    return OAuth().register(
        "nextcloud",
        client_id=zugang.client_id,
        client_secret=zugang.client_secret,
        server_metadata_url=zugang.discovery_url,
        client_kwargs={"scope": SCOPE, "code_challenge_method": "S256", "timeout": 15},
    )


def _metadaten_pruefen(anbieter, zugang: konfig.OidcZugang) -> dict:
    if not zugang.issuer.startswith("https://") or not zugang.discovery_url.startswith(
        "https://"
    ):
        raise Abbruch(T_FALSCH_EINGERICHTET)
    metadaten = anbieter.load_server_metadata()
    if metadaten.get("issuer") != zugang.issuer:
        raise Abbruch(T_FALSCH_EINGERICHTET)
    for feld in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not str(metadaten.get(feld, "")).startswith("https://"):
            raise Abbruch(T_FALSCH_EINGERICHTET)
    # Fehlt die Angabe, gilt laut OIDC-Discovery RS256.
    angeboten = metadaten.get("id_token_signing_alg_values_supported") or ["RS256"]
    erlaubt = [alg for alg in angeboten if alg in ALGORITHMEN]
    if not erlaubt:
        logger.warning(
            "Nextcloud-Anmeldung: ID-Token-Algorithmen %r nicht erlaubt (nur %s).",
            angeboten, ", ".join(ALGORITHMEN),
        )
        raise Abbruch(T_ALGORITHMUS)
    # authlib nimmt die Algorithmen aus diesen (zwischengespeicherten) Metadaten.
    metadaten["id_token_signing_alg_values_supported"] = erlaubt
    return metadaten


def _jwt_kopf(id_token: str) -> dict:
    kopf = id_token.split(".")[0]
    return json.loads(base64.urlsafe_b64decode(kopf + "=" * (-len(kopf) % 4)))


def _fehler(request, text: str, verknuepfen: bool):
    messages.error(request, text)
    if verknuepfen:
        return redirect("kern:konto")
    request.session[SITZUNG_PASSWORT_AUF] = True
    return redirect("kern:anmelden")


def _weiter(request) -> str:
    ziel = request.GET.get("next", "")
    if ziel and url_has_allowed_host_and_scheme(
        ziel, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return ziel
    return ""


def _start(request, verknuepfen: bool):
    zugang = _zugang()
    try:
        anbieter = _anbieter_erzeugen(zugang)
        _metadaten_pruefen(anbieter, zugang)
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        request.session[SITZUNG_VORGANG] = {
            "state": state,
            "nonce": nonce,
            "zeit": timezone.now().timestamp(),
            "nutzer": request.user.pk if verknuepfen else None,
            "weiter": "" if verknuepfen else _weiter(request),
        }
        return anbieter.authorize_redirect(
            request,
            redirect_uri(),
            scope=SCOPE,
            state=state,
            nonce=nonce,
            **({"prompt": "login"} if verknuepfen else {}),
        )
    except Abbruch as grund:
        return _fehler(request, str(grund), verknuepfen)
    except NETZFEHLER:
        logger.exception("Nextcloud-Anmeldung: Fehler beim Start")
        text = T_VERBINDEN_NICHT_ERREICHBAR if verknuepfen else T_NICHT_ERREICHBAR
        return _fehler(request, text, verknuepfen)


@require_GET
def anmelden(request):
    if request.user.is_authenticated:
        # Kein neuer Ablauf: sonst wechselte am geteilten Rechner still das Konto.
        return redirect(_weiter(request) or "kern:startseite")
    return _start(request, verknuepfen=False)


@login_required
@require_POST
def verbinden(request):
    return _start(request, verknuepfen=True)


def _claims_holen(request, zugang: konfig.OidcZugang, vorgang: dict) -> dict:
    """Token tauschen und die bestätigten Claims (ID-Token, ergänzt um Userinfo) liefern."""
    anbieter = _anbieter_erzeugen(zugang)
    metadaten = _metadaten_pruefen(anbieter, zugang)
    try:
        token = anbieter.authorize_access_token(
            request, claims_options={"iss": {"essential": True, "value": zugang.issuer}}
        )
    except (AuthlibBaseError, JoseError) as fehler:
        logger.warning("Nextcloud-Anmeldung: Token nicht bestätigt: %r", fehler)
        raise Abbruch(T_NICHT_BESTAETIGT) from fehler
    claims = dict(token.get("userinfo") or {})
    # Zusätzlich zur Bibliotheksprüfung Issuer und die erwartete Nonce erzwingen.
    if (
        not token.get("id_token")
        or _jwt_kopf(token["id_token"]).get("alg") not in ALGORITHMEN
        or claims.get("iss") != zugang.issuer
        or not isinstance(claims.get("nonce"), str)
        or not secrets.compare_digest(claims["nonce"].encode(), vorgang["nonce"].encode())
        or not isinstance(claims.get("sub"), str)
        or not 0 < len(claims["sub"]) <= 255
    ):
        raise Abbruch(T_NICHT_BESTAETIGT)
    if metadaten.get("userinfo_endpoint"):
        zusatz = dict(anbieter.userinfo(token=token) or {})
        if zusatz.get("sub") != claims["sub"]:
            raise Abbruch(T_NICHT_BESTAETIGT)
        # Das ID-Token hat Vorrang; Userinfo ergänzt z. B. E-Mail oder Gruppen.
        claims = {**zusatz, **claims}
    return claims


def _gruppe_pruefen(zugang: konfig.OidcZugang, claims: dict) -> None:
    if not zugang.gruppe:
        return
    if "groups" not in claims:
        raise Abbruch(T_KEINE_GRUPPEN)
    gruppen = claims["groups"]
    if isinstance(gruppen, str):
        gruppen = [gruppen]
    if zugang.gruppe not in (gruppen or []):
        raise Abbruch(T_FALSCHE_GRUPPE.format(gruppe=zugang.gruppe))


def _pruefung_merken(claims: dict) -> None:
    e = Einstellungen.laden()
    e.oidc_geprueft_am = timezone.now()
    e.oidc_gruppen_verfuegbar = "groups" in claims
    e.save(update_fields=["oidc_geprueft_am", "oidc_gruppen_verfuegbar"])


def _verknuepfen(request, zugang, claims: dict, vorgang: dict) -> None:
    nutzer = request.user
    if not (nutzer.is_authenticated and nutzer.is_active and nutzer.pk == vorgang["nutzer"]):
        raise Abbruch(T_NICHT_MEHR_ANGEMELDET)
    if rechte.ist_betreuung(nutzer):
        _pruefung_merken(claims)
    _gruppe_pruefen(zugang, claims)
    vorhanden = _identitaet_finden(zugang, claims["sub"])
    if vorhanden and vorhanden.nutzer_id != nutzer.pk:
        raise Abbruch(T_FREMDE_IDENTITAET)
    try:
        with transaction.atomic():
            identitaet, _ = OIDCIdentitaet.objects.get_or_create(
                issuer=zugang.issuer, subject=claims["sub"], defaults={"nutzer": nutzer}
            )
    except IntegrityError as fehler:
        raise Abbruch(T_SCHON_VERBUNDEN) from fehler
    if identitaet.nutzer_id != nutzer.pk:
        # Gleichzeitig von einem anderen Konto verbunden.
        raise Abbruch(T_FREMDE_IDENTITAET)


def _text(claims: dict, feld: str) -> str:
    wert = claims.get(feld)
    return wert.strip() if isinstance(wert, str) else ""


def _anzeigename(claims: dict, email: str) -> str:
    """Name, sonst Vor- und Nachname, sonst Benutzername, sonst der Teil der E-Mail vor dem @."""
    vor_nach = " ".join(t for t in (_text(claims, "given_name"), _text(claims, "family_name")) if t)
    for wert in (_text(claims, "name"), vor_nach, _text(claims, "preferred_username")):
        if wert:
            return wert[:120].rstrip()
    return email.split("@")[0][:120]


def _email(claims: dict) -> str:
    email = claims.get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    if not email or len(email) > 254:
        raise Abbruch(T_KEINE_EMAIL)
    try:
        EmailValidator()(email)
    except ValidationError as fehler:
        raise Abbruch(T_KEINE_EMAIL) from fehler
    return email


def _identitaet_finden(zugang, subject: str) -> OIDCIdentitaet | None:
    return (
        OIDCIdentitaet.objects.select_related("nutzer")
        .filter(issuer=zugang.issuer, subject=subject)
        .first()
    )


def _konto_finden_oder_anlegen(zugang, claims: dict) -> Nutzer:
    identitaet = _identitaet_finden(zugang, claims["sub"])
    if identitaet:
        return identitaet.nutzer
    email = _email(claims)
    # Eine gleiche E-Mail-Adresse allein ist keine Kontoverknüpfung.
    if Nutzer.objects.filter(email__iexact=email).exists():
        raise Abbruch(T_EMAIL_VERGEBEN)
    try:
        with transaction.atomic():
            nutzer = Nutzer.objects.create_user(email, anzeigename=_anzeigename(claims, email))
            OIDCIdentitaet.objects.create(
                nutzer=nutzer, issuer=zugang.issuer, subject=claims["sub"]
            )
    except IntegrityError as fehler:
        # Gleichzeitige erste Anmeldung derselben Person: deren Konto nutzen.
        identitaet = _identitaet_finden(zugang, claims["sub"])
        if identitaet:
            return identitaet.nutzer
        if Nutzer.objects.filter(email__iexact=email).exists():
            raise Abbruch(T_EMAIL_VERGEBEN) from fehler
        logger.exception("Nextcloud-Anmeldung: Konto konnte nicht angelegt werden")
        raise Abbruch(T_NICHT_BESTAETIGT) from fehler
    return nutzer


@require_GET
def callback(request):
    zugang = _zugang()
    vorgang = request.session.pop(SITZUNG_VORGANG, None)
    verknuepfen = bool(vorgang and vorgang.get("nutzer") is not None)
    if (
        not vorgang
        or not secrets.compare_digest(
            request.GET.get("state", "").encode(), vorgang["state"].encode()
        )
        or not 0 <= timezone.now().timestamp() - vorgang["zeit"] <= GUELTIG_SEKUNDEN
    ):
        return _fehler(request, T_ABGELAUFEN, request.user.is_authenticated)
    try:
        claims = _claims_holen(request, zugang, vorgang)
        if verknuepfen:
            _verknuepfen(request, zugang, claims, vorgang)
            messages.success(request, T_VERBUNDEN)
            return redirect("kern:konto")
        _gruppe_pruefen(zugang, claims)
        nutzer = _konto_finden_oder_anlegen(zugang, claims)
        if not nutzer.is_active:
            raise Abbruch(T_AUSGESCHALTET)
    except Abbruch as grund:
        return _fehler(request, str(grund), verknuepfen)
    except NETZFEHLER:
        logger.exception("Nextcloud-Anmeldung: Fehler bei der Rückkehr")
        text = T_VERBINDEN_NICHT_ERREICHBAR if verknuepfen else T_NICHT_ERREICHBAR
        return _fehler(request, text, verknuepfen)
    login(request, nutzer, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(vorgang.get("weiter") or "kern:startseite")
