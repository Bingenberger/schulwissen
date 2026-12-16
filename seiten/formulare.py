"""Formular zum Anlegen und Bearbeiten einer Seite."""

from __future__ import annotations

from django import forms

from .erweiterung import eigene_bereiche
from .models import Bereich, Gremium, Seite

SCHLAGWORT_LAENGE = 60


class BereichAuswahl(forms.ModelChoiceField):
    def label_from_instance(self, bereich: Bereich) -> str:
        if bereich.eltern_id:
            return f"{bereich.eltern.name} › {bereich.name}"
        return bereich.name


def waehlbare_bereiche():
    """Alle Bereiche außer den eigenen Bereichen der Seitenerweiterungen."""
    eigene = eigene_bereiche()
    bereiche = Bereich.objects.select_related("eltern")
    return bereiche if eigene is None else bereiche.exclude(eigene)


def _bereiche_sortiert():
    """Oberbereiche, jeweils direkt gefolgt von ihren Unterbereichen."""
    alle = list(waehlbare_bereiche())
    oben = [b for b in alle if not b.eltern_id]
    reihe: list[int] = []
    for b in oben:
        reihe.append(b.pk)
        reihe.extend(u.pk for u in alle if u.eltern_id == b.pk)
    return reihe


class SeitenFormular(forms.Form):
    titel = forms.CharField(
        label="Titel",
        max_length=200,
        error_messages={
            "required": "Bitte gib der Seite einen Titel.",
            "max_length": "Der Titel darf höchstens 200 Zeichen lang sein – bitte kürze ihn etwas.",
        },
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    inhalt = forms.CharField(
        label="Inhalt",
        required=False,
        widget=forms.Textarea(attrs={"data-editor": "richtext", "rows": 14}),
    )
    schlagworte = forms.CharField(
        label="Schlagworte",
        required=False,
        help_text="Mehrere Schlagworte mit Komma trennen.",
        widget=forms.TextInput(attrs={"data-schlagworte": "", "autocomplete": "off"}),
    )
    bereich = BereichAuswahl(
        label="Bereich",
        queryset=Bereich.objects.none(),
        required=False,
        empty_label="Kein Bereich",
    )
    datum = forms.DateField(
        label="Datum (optional)",
        required=False,
        help_text="Zum Beispiel der Tag der Sitzung.",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Bitte gib ein gültiges Datum an."},
    )
    nur_betreuung = forms.BooleanField(
        label="Nur für die Betreuung sichtbar",
        required=False,
        help_text="Zum Beispiel für Entwürfe zu heiklen Themen.",
    )
    basis_stand_id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    trotzdem = forms.BooleanField(required=False, widget=forms.HiddenInput)

    def __init__(
        self,
        *args,
        betreuung: bool = False,
        kapitel: bool = False,
        ohne_datum: bool = False,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if kapitel:  # Bereich und Betreuung gehören der Hauptseite, Kapitel haben kein Datum
            for name in ("bereich", "datum", "nur_betreuung"):
                del self.fields[name]
            return
        if ohne_datum:
            del self.fields["datum"]
        reihe = _bereiche_sortiert()
        feld = self.fields["bereich"]
        feld.queryset = waehlbare_bereiche()
        rang = {pk: i for i, pk in enumerate(reihe)}
        feld.choices = [("", feld.empty_label)] + [
            (feld.prepare_value(b), feld.label_from_instance(b))
            for b in sorted(feld.queryset, key=lambda b: rang.get(b.pk, len(rang)))
        ]
        if not betreuung:
            del self.fields["nur_betreuung"]

    def clean_schlagworte(self) -> list[str]:
        roh = self.cleaned_data.get("schlagworte") or ""
        werte = [" ".join(w.split()) for w in roh.split(",")]
        werte = [w for w in werte if w]
        zu_lang = [w for w in werte if len(w) > SCHLAGWORT_LAENGE]
        if zu_lang:
            raise forms.ValidationError(
                f"Ein Schlagwort darf höchstens {SCHLAGWORT_LAENGE} Zeichen lang sein: "
                f"„{zu_lang[0][:30]}…“"
            )
        return werte


class KapitelFormular(forms.Form):
    titel = forms.CharField(
        label="Titel",
        max_length=200,
        error_messages={
            "required": "Bitte gib dem Kapitel einen Titel.",
            "max_length": "Der Titel darf höchstens 200 Zeichen lang sein – bitte kürze ihn etwas.",
        },
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )


class BeschlussFormular(forms.Form):
    gremium = forms.ModelChoiceField(
        label="Wer hat beschlossen?",
        queryset=Gremium.objects.all(),
        empty_label="Bitte wählen",
        error_messages={"required": "Bitte wähle das Gremium aus."},
    )
    datum = forms.DateField(
        label="Wann?",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={
            "required": "Bitte gib das Datum des Beschlusses an.",
            "invalid": "Dieses Datum kann ich nicht lesen – bitte wähle es im Kalender aus.",
        },
    )
    protokoll_seite = forms.ModelChoiceField(
        label="Protokoll als Seite (optional)",
        queryset=Seite.objects.none(),
        required=False,
        empty_label="Keine",
    )
    protokoll_link = forms.URLField(
        label="Oder Link zum Protokoll (optional)",
        assume_scheme="https",
        required=False,
        error_messages={
            "invalid": "Das sieht nicht nach einem Link aus (er beginnt mit https://)."
        },
    )

    def __init__(self, *args, sichtbar=None, **kwargs):
        super().__init__(*args, **kwargs)
        if sichtbar is not None:
            self.fields["protokoll_seite"].queryset = sichtbar.order_by("titel")
