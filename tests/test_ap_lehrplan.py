import pytest

from arbeitsplan import lehrplan


def test_faecher_und_kompetenzen():
    assert [f.schluessel for f in lehrplan.faecher()][:2] == ["deutsch", "englisch"]
    assert len(lehrplan.faecher()) == 10
    assert len(lehrplan.kompetenzen("deutsch")) == 117
    k = lehrplan.kompetenz_index("deutsch")["SZ1.01D"]
    assert (k.bereich, k.stufe) == ("SZ", "D")
    assert lehrplan.fach("gibt-es-nicht") is None


@pytest.mark.parametrize(
    "jg,erwartet",
    [
        ({1}, {"S", "D"}),
        ({1, 2}, {"S", "D"}),
        ({3, 4}, {"K", "D"}),
        ({4}, {"K", "D"}),
        ({2, 3}, None),
        (set(), None),
    ],
)
def test_stufen_fuer(jg, erwartet):
    assert lehrplan.stufen_fuer(jg) == erwartet


def test_jede_fachdatei_vorhanden():
    for f in lehrplan.faecher():
        assert lehrplan.kompetenzen(f.schluessel)
