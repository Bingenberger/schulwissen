import json
import re

import pytest
from django.db import IntegrityError, transaction

from arbeitsplan.erweiterung import ArbeitsplanErweiterung
from arbeitsplan.gliederung import KAPITEL, KAPITEL_4_START
from arbeitsplan.models import Arbeitsplan, Planseite, Steckbrief
from kern import zusatz
from seiten import erweiterung
from seiten.models import Bereich, Seite


def test_zusatzfunktion_registriert_und_aus(db):
    assert "arbeitsplaene" in [z.schluessel for z in zusatz.alle()]
    assert not zusatz.ist_an("arbeitsplaene")
    assert "arbeitsplan" in [e.schluessel for e in erweiterung.alle()]


def test_ready_doppelt_ist_sicher():
    from django.apps import apps

    apps.get_app_config("arbeitsplan").ready()
    assert [z.schluessel for z in zusatz.alle()].count("arbeitsplaene") == 1


def _plan(db):
    b = Bereich.objects.create(name="Arbeitsplan Deutsch")
    return Arbeitsplan.objects.create(fach="deutsch", bereich=b)


def test_steckbrief_dict_rundreise(db):
    s = Seite.objects.create(titel="V")
    sb = Steckbrief.objects.create(
        seite=s,
        jahrgaenge=[1, 2],
        zeitumfang=12,
        quartal="Q2",
        ritual=True,
        rhythmus="täglich",
        waechst_mit="<p>x</p>",
        schwerpunkt=["SZ1.01D"],
        beruehrt=["SZ1.02D"],
        zugaenge="z",
        materialien="m",
        leistung="l",
        kooperation_faecher=["musik"],
        kooperation_text="t",
    )
    d = sb.als_dict()
    assert json.loads(json.dumps(d)) == d
    neu = Steckbrief(seite=s)
    neu.aus_dict(d)
    assert neu.als_dict() == d
    leer = Steckbrief(seite=s)
    leer.aus_dict({"jahrgaenge": [3]})
    assert leer.jahrgaenge == [3] and leer.schwerpunkt == [] and leer.zeitumfang is None


def test_kapitel_eindeutig_je_plan(db):
    plan = _plan(db)
    a = Seite.objects.create(titel="K1")
    b = Seite.objects.create(titel="K1 nochmal")
    Planseite.objects.create(seite=a, plan=plan, art="kapitel", kapitel="1")
    with pytest.raises(IntegrityError), transaction.atomic():
        Planseite.objects.create(seite=b, plan=plan, art="kapitel", kapitel="1")


def test_erweiterung_bereiche_ohne_oberbereich(db):
    e = ArbeitsplanErweiterung()
    assert not Bereich.objects.filter(e.bereiche()).exists()
    plan = _plan(db)
    assert list(Bereich.objects.filter(e.bereiche())) == [plan.bereich]
    # Ein Bereich „Arbeitspläne“ zählt nur als Oberbereich, wenn er Eltern eines Plans ist.
    ober = Bereich.objects.create(name="Arbeitspläne")
    assert list(Bereich.objects.filter(e.bereiche())) == [plan.bereich]
    plan.bereich.eltern = ober
    plan.bereich.save()
    assert set(Bereich.objects.filter(e.bereiche())) == {plan.bereich, ober}


def test_gliederung():
    assert [k.schluessel for k in KAPITEL] == ["1", "2.2", "2.3", "2.4", "2.5", "3", "4"]
    assert "Wann bzw. bis wann?" in KAPITEL_4_START


def test_kapitelhinweise_duzen_klein():
    # Wie in der übrigen Oberfläche: „du“, „ihr“, „eure“ mitten im Satz klein.
    gross = {"Du", "Dich", "Dir", "Dein", "Deine", "Ihr", "Euch", "Euer", "Eure", "Eurer"}
    funde = []
    for k in KAPITEL:
        for satz in re.split(r"(?<=[.!?])\s+", k.hinweis):
            woerter = re.findall(r"\w+", satz)
            funde += [(k.schluessel, w) for w in woerter[1:] if w in gross]
    assert funde == []
