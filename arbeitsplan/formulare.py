"""Formulare der Arbeitspläne."""

from __future__ import annotations

from django import forms

from seiten.formulare import SeitenFormular

from . import lehrplan
from .models import Steckbrief


class KapitelFormular(SeitenFormular):
    """Inhalt und Schlagworte einer Kapitelseite; Titel und Bereich sind fest."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("titel", "bereich", "nur_betreuung", "datum"):
            self.fields.pop(name, None)


def _editor(label: str, zeilen: int = 6) -> forms.CharField:
    return forms.CharField(
        label=label,
        required=False,
        widget=forms.Textarea(attrs={"data-editor": "richtext", "rows": zeilen}),
    )


WAHL = {"s": "Schwerpunkt", "b": "berührt"}


class SteckbriefFormular(SeitenFormular):
    """Ein Unterrichtsvorhaben: Titel, Steckbrief und „Weitere Hinweise“ auf einer Seite.

    Die Kompetenzen kommen als Felder ``k_<id>`` mit ``""``, ``"s"`` oder ``"b"`` und
    landen in ``cleaned_data["schwerpunkt"]`` und ``["beruehrt"]``.
    """

    jahrgaenge = forms.TypedMultipleChoiceField(
        label="Jahrgänge",
        choices=[(j, str(j)) for j in range(1, 5)],
        coerce=int,
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Bitte wähle mindestens einen Jahrgang."},
    )
    zeitumfang = forms.IntegerField(
        label="Zeitumfang (ca. Stunden)",
        required=False,
        min_value=1,
        max_value=999,
        error_messages={
            "invalid": "Bitte gib die Stunden als Zahl an.",
            "min_value": "Bitte gib mindestens eine Stunde an.",
            "max_value": "Das sind sehr viele Stunden – höchstens 999.",
        },
    )
    quartal = forms.ChoiceField(
        label="Quartal",
        required=False,
        choices=[("", "offen")] + Steckbrief.QUARTALE,
    )
    ritual = forms.BooleanField(
        label="Ritual: wird immer wieder aufgegriffen",
        required=False,
    )
    rhythmus = forms.CharField(
        label="Rhythmus",
        required=False,
        max_length=120,
        help_text="Zum Beispiel „täglich 10 Min.“ oder „wöchentlich“.",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    waechst_mit = _editor("So wächst es mit")
    zugaenge = _editor("Didaktische bzw. methodische Zugänge")
    materialien = _editor("Materialien / Medien / außerschulische Angebote")
    leistung = _editor("Lernerfolgsüberprüfung / Leistungsbewertung / Feedback")
    kooperation_faecher = forms.MultipleChoiceField(
        label="Kooperation mit anderen Fächern",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    kooperation_text = forms.CharField(
        label="Kooperation – kurz beschrieben",
        required=False,
        max_length=300,
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )

    def __init__(self, plan, data=None, initial=None, vorhanden: Steckbrief | None = None):
        super().__init__(data, initial=initial)
        self.fields.pop("bereich", None)
        self.fields.pop("datum", None)
        self.fields["titel"].help_text = "Gern wie bei QUA-LiS: „Motto – Untertitel“."
        self.fields["titel"].error_messages["required"] = "Bitte gib dem Vorhaben einen Titel."
        self.fields["inhalt"].label = "Weitere Hinweise"
        self.fields["inhalt"].widget.attrs["rows"] = 8
        self.plan = plan
        self.vorhanden = vorhanden
        self.kompetenzen = lehrplan.kompetenzen(plan.fach)
        self.fields["kooperation_faecher"].choices = [
            (f.schluessel, f.name) for f in lehrplan.faecher() if f.schluessel != plan.fach
        ]

    # --- Kompetenzen ---------------------------------------------------------

    def _unbekannte(self) -> list[tuple[str, str]]:
        """Gespeicherte IDs, die der Lehrplan nicht (mehr) kennt, mit ihrer Wahl."""
        if self.vorhanden is None:
            return []
        index = lehrplan.kompetenz_index(self.plan.fach)
        schwerpunkt = list(self.vorhanden.schwerpunkt or [])
        alt = [(k, "s") for k in schwerpunkt]
        alt += [(k, "b") for k in self.vorhanden.beruehrt or [] if k not in schwerpunkt]
        return [(k, wahl) for k, wahl in alt if k not in index]

    def _wahl(self) -> dict[str, str]:
        """Die aktuelle Wahl je ID: aus den Daten, sonst aus dem vorhandenen Steckbrief."""
        if self.is_bound:
            wahl = {}
            for k in self.kompetenzen:
                wert = self.data.get(f"k_{k.id}", "")
                wahl[k.id] = wert if wert in WAHL else ""
            # Unbekannte IDs bleiben, solange das Formular nichts anderes sagt.
            for k, alt in self._unbekannte():
                wert = self.data.get(f"k_{k}", alt)
                wahl[k] = wert if wert in WAHL else ""
            return wahl
        wahl = {}
        if self.vorhanden is not None:
            wahl.update({k: "b" for k in self.vorhanden.beruehrt or []})
            wahl.update({k: "s" for k in self.vorhanden.schwerpunkt or []})
        return wahl

    def kompetenz_auswahl(self) -> dict:
        """Für die Vorlage: Kompetenzbereiche › Schwerpunkte › Kompetenzen mit Wahl."""
        wahl = self._wahl()
        fach = self.plan.fach_obj
        bereiche = []
        for nr, (kuerzel, name) in enumerate(fach.bereiche if fach else (), 1):
            schwerpunkte: dict[int, dict] = {}
            for k in self.kompetenzen:
                if k.bereich != kuerzel:
                    continue
                gruppe = schwerpunkte.setdefault(
                    k.schwerpunkt_nr, {"titel": k.schwerpunkt, "kompetenzen": []}
                )
                gruppe["kompetenzen"].append({"k": k, "wahl": wahl.get(k.id, "")})
            bereiche.append(
                {"ueberschrift": f"KB {nr}: {name}", "schwerpunkte": list(schwerpunkte.values())}
            )
        unbekannte = [{"id": k, "wahl": wahl.get(k, "")} for k, _ in self._unbekannte()]
        return {"bereiche": bereiche, "unbekannte": unbekannte}

    def clean(self):
        daten = super().clean()
        wahl = self._wahl()
        reihe = [k.id for k in self.kompetenzen] + [k for k, _ in self._unbekannte()]
        daten["schwerpunkt"] = [k for k in reihe if wahl.get(k) == "s"]
        daten["beruehrt"] = [k for k in reihe if wahl.get(k) == "b"]
        rang = {f.schluessel: i for i, f in enumerate(lehrplan.faecher())}
        daten["kooperation_faecher"] = sorted(
            daten.get("kooperation_faecher") or [], key=lambda s: rang.get(s, len(rang))
        )
        if daten.get("ritual"):
            daten["quartal"] = ""
        else:
            daten["rhythmus"] = ""
            daten["waechst_mit"] = ""
        return daten
