"""Checkliste „Einrichtung“: vier Schritte, jeder einzeln überspringbar."""

from __future__ import annotations

from dataclasses import dataclass

from kern import konfig
from kern.models import Einstellungen


@dataclass(frozen=True)
class Schritt:
    schluessel: str
    titel: str
    erledigt: bool
    uebersprungen: bool
    url_name: str
    text: str = ""  # eine Zeile darunter: was erledigt ist bzw. worum es geht
    knopf: str = ""  # Aufschrift des Knopfs zum Einrichten

    @property
    def offen(self) -> bool:
        return not (self.erledigt or self.uebersprungen)


SCHLUESSEL = ("schule", "nextcloud", "anmeldung", "ordner")


def schritte(nutzer) -> list[Schritt]:
    from nextcloud.models import Suchordner

    e = Einstellungen.laden()
    weg = set(e.uebersprungen or [])
    nc = konfig.nextcloud()
    oidc = konfig.oidc()
    ordnerzahl = Suchordner.objects.count()
    fehlt = konfig.geheimnis_fehlt()

    schule_fertig = bool(e.schulname.strip())
    nc_fertig = bool(nc and e.nextcloud_geprueft_am)
    if nc_fertig:
        nc_text = f"Verbunden als „{nc.nutzer}“"
    elif "nextcloud_passwort_geheim" in fehlt:
        nc_text = "Trag das App-Passwort bitte neu ein."
    else:
        nc_text = "Das Konto, mit dem Schulwissen eure Ordner liest."
    anmeldung_fertig = bool(
        oidc and nutzer.oidc_identitaeten.filter(issuer=oidc.issuer).exists()
    )
    if anmeldung_fertig:
        anmeldung_text = "Anmeldung mit dem Schulkonto funktioniert"
    elif "oidc_client_secret_geheim" in fehlt:
        anmeldung_text = "Trag das Client-Geheimnis bitte neu ein."
    else:
        anmeldung_text = "Damit sich alle mit ihrem Nextcloud-Konto anmelden können."

    def schritt(schluessel, titel, erledigt, url_name, text, knopf):
        return Schritt(
            schluessel, titel, erledigt, schluessel in weg and not erledigt, url_name, text, knopf
        )

    return [
        schritt(
            "schule", "Schulname & Logo", schule_fertig, "verwaltung:schule",
            e.schulname if schule_fertig else "Wie heißt eure Schule? Ein Logo ist freiwillig.",
            "Schulname eintragen",
        ),
        schritt(
            "nextcloud", "Mit der Nextcloud verbinden", nc_fertig, "verwaltung:nextcloud",
            nc_text, "Verbindung einrichten",
        ),
        schritt(
            "anmeldung", "Anmeldung mit Nextcloud einrichten", anmeldung_fertig,
            "verwaltung:anmeldung", anmeldung_text, "Anmeldung einrichten",
        ),
        schritt(
            "ordner", "Ordner für die Suche auswählen", ordnerzahl > 0, "verwaltung:ordner",
            f"{ordnerzahl} Ordner durchsuchbar" if ordnerzahl
            else "Welche Nextcloud-Ordner sollen durchsuchbar sein?",
            "Ordner auswählen",
        ),
    ]


def ueberspringen(schluessel: str) -> None:
    if schluessel not in SCHLUESSEL:
        raise ValueError(f"Unbekannter Schritt {schluessel!r}")
    e = Einstellungen.laden()
    liste = list(e.uebersprungen or [])
    if schluessel not in liste:
        liste.append(schluessel)
        e.uebersprungen = liste
        e.save(update_fields=["uebersprungen"])
