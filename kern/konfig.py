"""Wirksame Konfiguration: Werte der Plattform (Umgebung) gehen vor die Verwaltung."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from kern.geheim import entschluesseln
from kern.models import Einstellungen

_DISCOVERY = "/.well-known/openid-configuration"


@dataclass(frozen=True)
class NextcloudZugang:
    url: str
    nutzer: str
    passwort: str


@dataclass(frozen=True)
class OidcZugang:
    issuer: str
    discovery_url: str
    client_id: str
    client_secret: str
    gruppe: str


# Einstellungsfeld -> Settings-Konstante (Umgebung)
_UMGEBUNG = {
    "nextcloud_url": "NEXTCLOUD_URL",
    "nextcloud_nutzer": "NEXTCLOUD_NUTZER",
    "nextcloud_passwort_geheim": "NEXTCLOUD_PASSWORT",
    "oidc_issuer": "OIDC_ISSUER",
    "oidc_discovery_url": "OIDC_DISCOVERY_URL",
    "oidc_client_id": "OIDC_CLIENT_ID",
    "oidc_client_secret_geheim": "OIDC_CLIENT_SECRET",
}
_GEHEIM = {"nextcloud_passwort_geheim", "oidc_client_secret_geheim"}


def _umgebung(feld: str) -> str:
    return (getattr(settings, _UMGEBUNG[feld], "") or "").strip()


def plattform_wert(feld: str) -> str:
    """Von der Plattform gesetzter Wert eines Einstellungsfeldes (leer, wenn keiner)."""
    return _umgebung(feld)


def von_plattform() -> set[str]:
    """Felder, die per Umgebung gesetzt sind (in der Verwaltung gesperrt)."""
    felder = {f for f in _UMGEBUNG if _umgebung(f)}
    # Die Discovery-URL hat einen abgeleiteten Standard aus dem Issuer; sie gilt
    # nur dann als von der Plattform, wenn auch der Issuer von dort kommt.
    if "oidc_issuer" not in felder:
        felder.discard("oidc_discovery_url")
    return felder


def _wert(e: Einstellungen, feld: str, plattform: set[str]) -> str:
    """Wirksamer Klartext eines Feldes (leer, wenn nicht gesetzt oder nicht lesbar)."""
    if feld in plattform:
        return _umgebung(feld)
    roh = getattr(e, feld) or ""
    if feld in _GEHEIM:
        return (entschluesseln(roh) or "").strip()
    return roh.strip()


def geheimnis_fehlt() -> set[str]:
    """Geheimnis-Felder mit gespeichertem, aber nicht entschlüsselbarem Token."""
    e = Einstellungen.laden()
    plattform = von_plattform()
    return {
        f for f in _GEHEIM
        if f not in plattform and getattr(e, f) and entschluesseln(getattr(e, f)) is None
    }


def nextcloud() -> NextcloudZugang | None:
    e = Einstellungen.laden()
    p = von_plattform()
    url = _wert(e, "nextcloud_url", p).rstrip("/")
    nutzer = _wert(e, "nextcloud_nutzer", p)
    passwort = _wert(e, "nextcloud_passwort_geheim", p)
    if not (url and nutzer and passwort):
        return None
    return NextcloudZugang(url, nutzer, passwort)


def oidc() -> OidcZugang | None:
    e = Einstellungen.laden()
    p = von_plattform()
    issuer = _wert(e, "oidc_issuer", p)
    if "oidc_issuer" in p:
        # Issuer von der Plattform: nie mit einer alten Adresse aus der Datenbank mischen.
        discovery = _umgebung("oidc_discovery_url")
    else:
        discovery = _wert(e, "oidc_discovery_url", p)
    if not discovery and issuer:
        discovery = issuer.rstrip("/") + _DISCOVERY
    client_id = _wert(e, "oidc_client_id", p)
    secret = _wert(e, "oidc_client_secret_geheim", p)
    if not (issuer and discovery and client_id and secret):
        return None
    return OidcZugang(issuer, discovery, client_id, secret, (e.oidc_gruppe or "").strip())
