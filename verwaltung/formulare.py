"""Formulare der Verwaltung: Schule, Nextcloud-Verbindung, Anmeldung, Suchordner."""

from __future__ import annotations

import re
import secrets

from django import forms

from kern import konfig
from kern.geheim import verschluesseln
from kern.models import Einstellungen
from nextcloud.models import Suchordner

GESPERRT = "von der Schulplattform gesetzt"
LOGO_MAX = 1024 * 1024
T_ADRESSE = "Bitte die ganze Adresse eintragen, zum Beispiel https://cloud.eure-schule.de"
ADRESSFELD = {"placeholder": "https://cloud.eure-schule.de", "inputmode": "url"}
OIDC_PFAD = "/index.php/apps/oidc/openid-configuration"


def bildart(kopf: bytes) -> str | None:
    """Dateiendung für PNG, JPEG oder WebP anhand der ersten Bytes – sonst ``None``.

    Bewusst ohne SVG: das kann Skripte enthalten.
    """
    if kopf.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if kopf.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if kopf[:4] == b"RIFF" and kopf[8:12] == b"WEBP":
        return "webp"
    return None


def _adresse(wert: str) -> str:
    wert = (wert or "").strip().rstrip("/")
    if wert and not re.fullmatch(r"https?://[^\s/]+(/\S*)?", wert):
        raise forms.ValidationError(T_ADRESSE)
    return wert


def oidc_discovery(adresse: str) -> str:
    """Discovery-Adresse der Nextcloud-App „OpenID Connect Provider“."""
    return adresse.rstrip("/") + OIDC_PFAD if adresse else ""


class _Gesperrt(forms.Form):
    """Felder, die die Plattform setzt, sind gesperrt; ihr Wert kommt nie aus dem POST."""

    # Formularfeld -> Einstellungsfeld
    FELDER: dict[str, str] = {}
    GEHEIM: tuple[str, ...] = ()

    def __init__(self, *args, einstellungen: Einstellungen, **kwargs):
        super().__init__(*args, **kwargs)
        self.einstellungen = einstellungen
        self.plattform = konfig.von_plattform()
        for name, feld in self.FELDER.items():
            if feld in self.plattform:
                self.fields[name].disabled = True
                self.fields[name].required = False
                self.fields[name].help_text = GESPERRT
                if name not in self.GEHEIM:
                    self.initial[name] = konfig.plattform_wert(feld)

    def frei(self, name: str) -> bool:
        return not self.fields[name].disabled


class SchuleFormular(forms.Form):
    schulname = forms.CharField(
        label="Name eurer Schule", max_length=200,
        error_messages={"required": "Bitte den Namen eurer Schule eintragen."},
    )
    logo = forms.FileField(
        label="Logo (freiwillig)", required=False,
        help_text="Ein Bild als PNG, JPG oder WebP, höchstens 1 MB. Es erscheint oben links.",
        widget=forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    logo_weg = forms.BooleanField(label="Logo entfernen", required=False)

    def clean_logo(self):
        datei = self.cleaned_data.get("logo")
        if not datei:
            return None
        if datei.size > LOGO_MAX:
            raise forms.ValidationError("Das Bild ist zu groß. Bitte höchstens 1 MB.")
        datei.seek(0)
        art = bildart(datei.read(16))
        datei.seek(0)
        if art is None:
            raise forms.ValidationError("Bitte ein Bild als PNG, JPG oder WebP hochladen.")
        # Jedes Mal ein neuer Name: so zeigt der Browser nicht das alte Bild aus dem Speicher.
        datei.name = f"logo-{secrets.token_hex(4)}.{art}"
        return datei

    def speichern(self, e: Einstellungen) -> None:
        d = self.cleaned_data
        e.schulname = d["schulname"].strip()
        if d["logo"] or d["logo_weg"]:
            if e.logo:
                e.logo.delete(save=False)
            if d["logo"]:
                e.logo.save(d["logo"].name, d["logo"], save=False)
        e.save()


class NextcloudFormular(_Gesperrt):
    FELDER = {
        "nextcloud_url": "nextcloud_url",
        "nextcloud_nutzer": "nextcloud_nutzer",
        "nextcloud_passwort": "nextcloud_passwort_geheim",
    }
    GEHEIM = ("nextcloud_passwort",)

    nextcloud_url = forms.CharField(
        label="Adresse eurer Nextcloud", required=False, max_length=300,
        widget=forms.TextInput(attrs=ADRESSFELD),
    )
    nextcloud_nutzer = forms.CharField(
        label="Benutzername des Nextcloud-Kontos für Schulwissen", required=False, max_length=200,
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    nextcloud_passwort = forms.CharField(
        label="App-Passwort", required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        e = self.einstellungen
        for name in ("nextcloud_url", "nextcloud_nutzer"):
            if self.frei(name):
                self.initial[name] = getattr(e, name)
        if self.frei("nextcloud_passwort") and e.nextcloud_passwort_geheim:
            self.fields["nextcloud_passwort"].help_text = (
                "Ist gespeichert. Leer lassen, wenn es so bleiben soll."
            )

    def clean_nextcloud_url(self):
        return _adresse(self.cleaned_data.get("nextcloud_url"))

    def speichern(self) -> None:
        e = self.einstellungen
        d = self.cleaned_data
        geaendert = False
        for name in ("nextcloud_url", "nextcloud_nutzer"):
            if self.frei(name) and d[name] != getattr(e, name):
                setattr(e, name, d[name])
                geaendert = True
        if self.frei("nextcloud_passwort") and d["nextcloud_passwort"]:
            e.nextcloud_passwort_geheim = verschluesseln(d["nextcloud_passwort"])
            geaendert = True
        if geaendert:
            e.nextcloud_geprueft_am = None
        e.save()


class AnmeldungFormular(_Gesperrt):
    FELDER = {
        "adresse": "oidc_issuer",
        "issuer": "oidc_issuer",
        "discovery_url": "oidc_discovery_url",
        "client_id": "oidc_client_id",
        "client_secret": "oidc_client_secret_geheim",
    }
    GEHEIM = ("client_secret",)

    adresse = forms.CharField(
        label="Adresse eurer Nextcloud", required=False, max_length=300,
        widget=forms.TextInput(attrs=ADRESSFELD),
    )
    issuer = forms.CharField(
        label="Anbieter-Adresse (Issuer)", required=False, max_length=300,
        help_text="Leer lassen: die Adresse eurer Nextcloud.",
    )
    discovery_url = forms.CharField(
        label="Adresse der Anmeldedaten (Discovery)", required=False, max_length=300,
        help_text="Leer lassen: wird aus der Adresse eurer Nextcloud gebildet.",
    )
    client_id = forms.CharField(label="Client-ID", required=False, max_length=200)
    client_secret = forms.CharField(
        label="Client-Geheimnis", required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    gruppe = forms.CharField(
        label="Nur diese Nextcloud-Gruppe darf sich anmelden (freiwillig)", required=False,
        max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "zum Beispiel Lehrkräfte"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        e = self.einstellungen
        if self.frei("adresse"):
            self.initial["adresse"] = e.oidc_issuer or e.nextcloud_url
            if e.oidc_discovery_url != oidc_discovery(e.oidc_issuer):
                self.initial["discovery_url"] = e.oidc_discovery_url
        else:
            self.initial.pop("issuer", None)  # steht schon oben als Adresse
            # Mit dem Issuer der Plattform gilt nur deren Discovery-Adresse.
            self.fields["discovery_url"].disabled = True
            self.fields["discovery_url"].help_text = GESPERRT
        if self.frei("client_id"):
            self.initial["client_id"] = e.oidc_client_id
        if self.frei("client_secret") and e.oidc_client_secret_geheim:
            self.fields["client_secret"].help_text = (
                "Ist gespeichert. Leer lassen, wenn es so bleiben soll."
            )
        self.initial["gruppe"] = e.oidc_gruppe
        # Eine schon gesetzte Gruppe muss sich immer wieder entfernen lassen.
        self.gruppen_frei = e.oidc_gruppen_verfuegbar is True or bool(e.oidc_gruppe)
        if not self.gruppen_frei:
            self.fields["gruppe"].disabled = True

    def clean_adresse(self):
        return _adresse(self.cleaned_data.get("adresse"))

    def clean_issuer(self):
        return _adresse(self.cleaned_data.get("issuer"))

    def clean_discovery_url(self):
        return _adresse(self.cleaned_data.get("discovery_url"))

    def speichern(self) -> None:
        e = self.einstellungen
        d = self.cleaned_data

        def stand():
            return (
                e.oidc_issuer, e.oidc_discovery_url, e.oidc_client_id, e.oidc_client_secret_geheim
            )

        vorher = stand()
        if self.frei("adresse"):
            e.oidc_issuer = d["issuer"] or d["adresse"]
            if self.frei("discovery_url"):
                e.oidc_discovery_url = d["discovery_url"] or oidc_discovery(d["adresse"])
        if self.frei("client_id"):
            e.oidc_client_id = d["client_id"]
        if self.frei("client_secret") and d["client_secret"]:
            e.oidc_client_secret_geheim = verschluesseln(d["client_secret"])
        if self.frei("gruppe"):
            e.oidc_gruppe = d["gruppe"]
        if stand() != vorher:
            e.oidc_geprueft_am = None
        e.save()


class OrdnerFormular(forms.ModelForm):
    class Meta:
        model = Suchordner
        fields = ["pfad", "name", "unterordner"]
        labels = {
            "pfad": "Ordner in der Nextcloud",
            "name": "Name in der Suche",
            "unterordner": "Unterordner einbeziehen",
        }
        help_texts = {
            "pfad": "Oben im Baum auswählen oder eintippen, zum Beispiel Kollegium/Konzepte.",
            "name": "Leer lassen: der Name des Ordners.",
        }
        error_messages = {
            "pfad": {"unique": "Diesen Ordner hast du schon ausgewählt."},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False

    def clean(self):
        daten = super().clean()
        pfad = (daten.get("pfad") or "").strip().strip("/")
        if not daten.get("name") and pfad:
            daten["name"] = pfad.rsplit("/", 1)[-1]
        return daten
