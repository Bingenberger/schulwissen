"""Die Beispieldaten der Abnahme laufen nie gegen den Echtbetrieb."""

from types import SimpleNamespace

import pytest
from django.conf import settings

from werkzeuge.abnahme import schutz


def _db(name):
    return SimpleNamespace(settings_dict={"NAME": name})


def test_ohne_debug_bricht_ab():
    with pytest.raises(SystemExit, match="SW_DEBUG"):
        schutz.pruefen(SimpleNamespace(DEBUG=False), _db("sw_neu_abnahme"))


@pytest.mark.parametrize("name", ["schulwissen", "", None])
def test_fremde_datenbank_bricht_ab(name):
    with pytest.raises(SystemExit, match="abnahme"):
        schutz.pruefen(SimpleNamespace(DEBUG=True), _db(name))


def test_abnahme_datenbank_mit_debug_geht():
    schutz.pruefen(SimpleNamespace(DEBUG=True), _db("sw_neu_abnahme"))


def test_daten_py_prueft_vor_dem_schreiben():
    quelle = (settings.BASIS / "werkzeuge" / "abnahme" / "daten.py").read_text()
    aufruf = quelle.index("schutz.pruefen(settings, connection)")
    assert aufruf < quelle.index("with transaction.atomic():")
    assert aufruf < quelle.index("PASSWORT = ")
