"""Vorschau-Ansichten für Anhänge und Nextcloud-Dateien; sicherer Abruf aus der Nextcloud."""

from __future__ import annotations

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse

from nextcloud.models import NextcloudDatei, Suchordner
from seiten import dienste, vorschau
from seiten.models import Anhang

PDF = b"%PDF-1.4\n%%EOF\n"


@pytest.fixture(autouse=True)
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "medien"


@pytest.fixture
def temp_ordner(tmp_path, monkeypatch):
    """Temp-Dateien landen in einem eigenen Ordner – so sieht man, ob etwas liegen bleibt."""
    import tempfile

    ordner = tmp_path / "temp"
    ordner.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(ordner))
    return ordner


@pytest.fixture
def seite(kollegin):
    return dienste.anlegen(kollegin, "Elternabend", "<p>Text</p>")


def hochgeladen(seite, name, inhalt=b"x", suchtext=""):
    anhang = Anhang(seite=seite, art="upload", name=name, groesse=len(inhalt), suchtext=suchtext)
    anhang.datei.save(name, ContentFile(inhalt), save=False)
    anhang.save()
    return anhang


def verknuepft(seite, pfad):
    return Anhang.objects.create(
        seite=seite, art="nextcloud", name=pfad.rsplit("/", 1)[-1], nextcloud_pfad=pfad
    )


def vorschau_von(client, anhang):
    return client.get(reverse("seiten:anhang_vorschau", args=[anhang.pk]))


def inhalt_von(client, anhang):
    return client.get(reverse("seiten:anhang_inhalt", args=[anhang.pk]))


def datei_vorschau(client, datei):
    return client.get(reverse("nextcloud:datei_vorschau", args=[datei.pk]))


def datei_inhalt(client, datei):
    return client.get(reverse("nextcloud:datei_inhalt", args=[datei.pk]))


def gelesen(antwort) -> bytes:
    inhalt = b"".join(antwort.streaming_content)
    antwort.close()
    return inhalt


# --- Hilfen -----------------------------------------------------------------


def test_art_nach_endung():
    assert vorschau.art("Plan.PDF") == "pdf"
    assert vorschau.art("Foto.jpeg") == "bild"
    assert vorschau.art("Brief.docx") == "text"
    assert vorschau.art("seite.html") == "text"
    assert vorschau.art("zeichen.svg") == "text"
    assert vorschau.art("ohne_endung") == "text"


def test_text_kurz():
    assert vorschau.text_kurz("abc") == ("abc", False)
    assert vorschau.text_kurz("a" * 30, grenze=10) == ("a" * 10, True)


# --- Hochgeladene Anhänge -----------------------------------------------------


def test_vorschau_hochgeladenes_pdf(client_kollegin, seite):
    anhang = hochgeladen(seite, "Plan.pdf", PDF)
    antwort = vorschau_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    html = antwort.content.decode()
    laden = reverse("seiten:anhang_laden", args=[anhang.pk])
    assert f'<iframe class="vorschau__rahmen" title="Vorschau: Plan.pdf" src="{laden}"' in html
    assert "Herunterladen" in html
    assert "In neuem Tab öffnen" in html
    assert 'id="vorschau-titel"' in html
    assert "<html" not in html  # Teilansicht, keine ganze Seite


def test_hochgeladenes_pdf_darf_im_rahmen_erscheinen(client_kollegin, seite):
    anhang = hochgeladen(seite, "Plan.pdf", PDF)
    antwort = client_kollegin.get(reverse("seiten:anhang_laden", args=[anhang.pk]))
    assert antwort["X-Frame-Options"] == "SAMEORIGIN"
    assert antwort["Content-Security-Policy"] == "sandbox"


def test_vorschau_bild(client_kollegin, seite):
    anhang = hochgeladen(seite, "Foto.png", b"\x89PNG")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert 'alt="Foto.png"' in html
    assert "<iframe" not in html


def test_vorschau_word_zeigt_text(client_kollegin, seite):
    anhang = hochgeladen(seite, "Brief.docx", b"PK", suchtext="Elternbrief <b>fett</b>")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert '<pre class="vorschau__text">' in html
    assert "Elternbrief &lt;b&gt;fett&lt;/b&gt;" in html
    assert "<b>fett" not in html
    assert "<iframe" not in html
    assert "In neuem Tab öffnen" not in html
    assert "Herunterladen" in html


def test_vorschau_langer_text_gekuerzt(client_kollegin, seite):
    anhang = hochgeladen(seite, "Lang.txt", b"x", suchtext="Wort " * 10000)
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "gekürzt" in html


def test_vorschau_ohne_text(client_kollegin, seite):
    anhang = hochgeladen(seite, "Tabelle.xlsx", b"PK", suchtext="")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "Für diese Datei gibt es keine Vorschau." in html


@pytest.mark.parametrize("name", ["seite.html", "zeichen.svg"])
def test_html_und_svg_nie_inline(client_kollegin, seite, name):
    anhang = hochgeladen(seite, name, b"<script>alert(1)</script>", suchtext="<script>x</script>")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "<iframe" not in html and "<img" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html
    laden = client_kollegin.get(reverse("seiten:anhang_laden", args=[anhang.pk]))
    assert laden["Content-Disposition"].startswith("attachment")
    assert laden["Content-Type"] == "application/octet-stream"


def test_hochgeladen_hat_keinen_inhalt_abruf(client_kollegin, seite):
    anhang = hochgeladen(seite, "Plan.pdf", PDF)
    assert inhalt_von(client_kollegin, anhang).status_code == 404


# --- Nextcloud-Anhänge --------------------------------------------------------


def test_nextcloud_anhang_pdf(client_kollegin, seite, nc_zugang, suchordner, fake_dav, temp_ordner):
    fake_dav.datei("Kollegium/Plan.pdf", PDF, "e1")
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")

    html = vorschau_von(client_kollegin, anhang).content.decode()
    inhalt_url = reverse("seiten:anhang_inhalt", args=[anhang.pk])
    assert f'src="{inhalt_url}"' in html
    assert "In der Nextcloud öffnen" in html
    assert "https://cloud.example.org/apps/files/?dir=/Kollegium&amp;scrollto=Plan.pdf" in html
    assert "Herunterladen" not in html

    antwort = inhalt_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    assert antwort["Content-Type"] == "application/pdf"
    assert antwort["Content-Security-Policy"] == "sandbox"
    assert antwort["X-Content-Type-Options"] == "nosniff"
    assert antwort["X-Frame-Options"] == "SAMEORIGIN"
    assert antwort["Content-Disposition"].startswith("inline")
    assert 'filename="Plan.pdf"' in antwort["Content-Disposition"]
    assert gelesen(antwort) == PDF
    assert list(temp_ordner.iterdir()) == []  # Temp-Datei ist weg


def test_nextcloud_anhang_docx_ist_download(
    client_kollegin, seite, nc_zugang, suchordner, fake_dav, temp_ordner
):
    fake_dav.datei("Kollegium/Brief.docx", b"PK-inhalt", "e1")
    anhang = verknuepft(seite, "Kollegium/Brief.docx")
    antwort = inhalt_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    assert antwort["Content-Type"] == "application/octet-stream"
    assert antwort["Content-Disposition"].startswith("attachment")
    assert antwort["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" not in antwort
    assert gelesen(antwort) == b"PK-inhalt"
    assert list(temp_ordner.iterdir()) == []


def test_nextcloud_anhang_text_aus_index(client_kollegin, seite, nc_zugang, suchordner, fake_dav):
    fake_dav.datei("Kollegium/Brief.docx", b"PK", "e1")
    NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Brief.docx", name="Brief.docx",
        suchtext="Liebe Eltern <i>",
    )  # fmt: skip
    anhang = verknuepft(seite, "Kollegium/Brief.docx")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "Liebe Eltern &lt;i&gt;" in html
    assert "In der Nextcloud öffnen" in html
    assert fake_dav.anfragen == []  # Text kommt aus dem Index


def test_nextcloud_anhang_ohne_index(client_kollegin, seite, nc_zugang, suchordner, fake_dav):
    anhang = verknuepft(seite, "Kollegium/Brief.docx")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "Für diese Datei gibt es keine Vorschau." in html


def test_nextcloud_pfad_ausserhalb_ordner_404(
    client_kollegin, seite, nc_zugang, suchordner, fake_dav
):
    fake_dav.datei("Personal/x.pdf", PDF, "e1")
    anhang = verknuepft(seite, "Personal/x.pdf")
    assert vorschau_von(client_kollegin, anhang).status_code == 404
    assert inhalt_von(client_kollegin, anhang).status_code == 404
    assert fake_dav.abrufe == []
    assert fake_dav.anfragen == []


def test_nextcloud_ordner_nicht_mehr_freigegeben_404(
    client_kollegin, seite, nc_zugang, suchordner, fake_dav
):
    fake_dav.datei("Kollegium/Plan.pdf", PDF, "e1")
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")
    suchordner.delete()
    assert vorschau_von(client_kollegin, anhang).status_code == 404
    assert inhalt_von(client_kollegin, anhang).status_code == 404
    assert fake_dav.anfragen == []


def test_unsichtbare_seite_404(
    client_kollegin, kollegin, betreuung, nc_zugang, suchordner, fake_dav
):
    fake_dav.datei("Kollegium/Plan.pdf", PDF, "e1")
    geheim = dienste.anlegen(betreuung, "Geheim", "<p>x</p>", nur_betreuung=True)
    weg = dienste.anlegen(kollegin, "Weg", "<p>x</p>")
    dienste.in_papierkorb(weg, kollegin)
    for s in (geheim, weg):
        for anhang in (hochgeladen(s, "Plan.pdf", PDF), verknuepft(s, "Kollegium/Plan.pdf")):
            assert vorschau_von(client_kollegin, anhang).status_code == 404
            assert inhalt_von(client_kollegin, anhang).status_code == 404
    assert fake_dav.anfragen == []


def test_ausgeschaltete_erweiterung_404(client_kollegin, kollegin, test_erweiterung):
    s = dienste.anlegen(kollegin, "Plan", "<p>x</p>", schlagworte=["erw"])
    anhang = hochgeladen(s, "Plan.pdf", PDF)
    assert vorschau_von(client_kollegin, anhang).status_code == 200
    test_erweiterung.an = False
    assert vorschau_von(client_kollegin, anhang).status_code == 404


def test_nextcloud_nicht_erreichbar(
    client_kollegin, seite, nc_zugang, suchordner, fake_dav, temp_ordner
):
    fake_dav.datei("Kollegium/Plan.pdf", PDF, "e1")
    fake_dav.status["Kollegium/Plan.pdf"] = 503
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")
    antwort = vorschau_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    html = antwort.content.decode()
    assert "nicht erreichbar" in html
    assert "In der Nextcloud öffnen" in html
    assert "<iframe" not in html

    antwort = inhalt_von(client_kollegin, anhang)
    assert antwort.status_code == 502
    assert "nicht erreichbar" in antwort.content.decode()
    assert list(temp_ordner.iterdir()) == []


def test_nextcloud_netzfehler(client_kollegin, seite, nc_zugang, suchordner, fake_dav):
    fake_dav.datei("Kollegium/Plan.pdf", PDF, "e1")
    fake_dav.nicht_erreichbar = True
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")
    assert "nicht erreichbar" in vorschau_von(client_kollegin, anhang).content.decode()
    assert inhalt_von(client_kollegin, anhang).status_code == 502


def test_nextcloud_datei_weg(client_kollegin, seite, nc_zugang, suchordner, fake_dav, temp_ordner):
    anhang = verknuepft(seite, "Kollegium/Weg.pdf")
    antwort = vorschau_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    assert "gibt es in der Nextcloud nicht (mehr)" in antwort.content.decode()
    assert inhalt_von(client_kollegin, anhang).status_code == 404
    assert list(temp_ordner.iterdir()) == []


def test_nextcloud_zu_gross(
    settings, client_kollegin, seite, nc_zugang, suchordner, fake_dav, temp_ordner
):
    settings.NEXTCLOUD_MAX_BYTES = 10
    fake_dav.datei("Kollegium/Plan.pdf", b"x" * 100, "e1")
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")
    html = vorschau_von(client_kollegin, anhang).content.decode()
    assert "zu groß" in html
    assert "In der Nextcloud öffnen" in html
    assert "<iframe" not in html
    assert inhalt_von(client_kollegin, anhang).status_code == 413
    assert list(temp_ordner.iterdir()) == []


def test_nextcloud_ohne_zugang(client_kollegin, seite, suchordner, fake_dav):
    anhang = verknuepft(seite, "Kollegium/Plan.pdf")
    antwort = vorschau_von(client_kollegin, anhang)
    assert antwort.status_code == 200
    assert "noch nicht eingerichtet" in antwort.content.decode()
    assert inhalt_von(client_kollegin, anhang).status_code == 502


# --- Nextcloud-Dateien aus der Suche -----------------------------------------


def test_datei_vorschau_und_inhalt(client_kollegin, nc_zugang, suchordner, fake_dav, temp_ordner):
    fake_dav.datei("Kollegium/Foto.png", b"\x89PNG", "e1")
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Foto.png", name="Foto.png"
    )
    vorschau_url = reverse("nextcloud:datei_vorschau", args=[datei.pk])
    inhalt_url = reverse("nextcloud:datei_inhalt", args=[datei.pk])

    html = client_kollegin.get(vorschau_url).content.decode()
    assert f'src="{inhalt_url}"' in html
    assert 'alt="Foto.png"' in html
    assert "In der Nextcloud öffnen" in html

    antwort = client_kollegin.get(inhalt_url)
    assert antwort.status_code == 200
    assert antwort["Content-Type"] == "image/png"
    assert antwort["Content-Security-Policy"] == "sandbox"
    assert gelesen(antwort) == b"\x89PNG"
    assert list(temp_ordner.iterdir()) == []


def test_datei_text_aus_index(client_kollegin, nc_zugang, suchordner, fake_dav):
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Brief.odt", name="Brief.odt", suchtext="Hallo <u>"
    )
    html = client_kollegin.get(reverse("nextcloud:datei_vorschau", args=[datei.pk])).content
    assert "Hallo &lt;u&gt;" in html.decode()
    assert fake_dav.anfragen == []


def test_datei_ausserhalb_ordner_404(client_kollegin, nc_zugang, suchordner, fake_dav):
    fake_dav.datei("Personal/Gehalt.pdf", PDF, "e1")
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Personal/Gehalt.pdf", name="Gehalt.pdf"
    )
    assert datei_vorschau(client_kollegin, datei).status_code == 404
    assert datei_inhalt(client_kollegin, datei).status_code == 404
    assert fake_dav.anfragen == []


def test_datei_ordner_geloescht_404(client_kollegin, nc_zugang, suchordner, fake_dav):
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Plan.pdf", name="Plan.pdf"
    )
    suchordner.delete()
    assert datei_vorschau(client_kollegin, datei).status_code == 404
    assert datei_inhalt(client_kollegin, datei).status_code == 404


def test_datei_ordner_verengt_404(client_kollegin, nc_zugang, suchordner, fake_dav):
    fake_dav.datei("Kollegium/Konzepte/Plan.pdf", PDF, "e1")
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Konzepte/Plan.pdf", name="Plan.pdf"
    )
    Suchordner.objects.filter(pk=suchordner.pk).update(unterordner=False)
    assert datei_inhalt(client_kollegin, datei).status_code == 404
    assert fake_dav.anfragen == []


# --- Anmeldung ---------------------------------------------------------------


def test_vorschau_braucht_anmeldung(client, kollegin, suchordner):
    s = dienste.anlegen(kollegin, "Seite", "<p>x</p>")
    anhang = verknuepft(s, "Kollegium/Plan.pdf")
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Plan.pdf", name="Plan.pdf"
    )
    for url in (
        reverse("seiten:anhang_vorschau", args=[anhang.pk]),
        reverse("seiten:anhang_inhalt", args=[anhang.pk]),
        reverse("nextcloud:datei_vorschau", args=[datei.pk]),
        reverse("nextcloud:datei_inhalt", args=[datei.pk]),
    ):
        antwort = client.get(url)
        assert antwort.status_code == 302
        assert "/anmelden" in antwort.url


# --- Vorschaufenster im Browser (Links mit data-vorschau) ----------------------


def _such_datei(ordner, pfad, text):
    from django.contrib.postgres.search import SearchVector
    from django.db.models import Value

    d = NextcloudDatei.objects.create(
        ordner=ordner, pfad=pfad, name=pfad.rsplit("/", 1)[-1], suchtext=text
    )
    NextcloudDatei.objects.filter(pk=d.pk).update(
        suchvektor=SearchVector(Value(d.name), weight="A", config="german")
        + SearchVector(Value(text), weight="C", config="german")
    )
    return d


def test_anhaenge_haben_vorschau_link(client_kollegin, seite, nc_zugang, suchordner):
    upload = hochgeladen(seite, "Plan.pdf", PDF)
    nc = verknuepft(seite, "Kollegium/Konzepte/Medien.docx")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert (
        f'<a href="{reverse("seiten:anhang_laden", args=[upload.pk])}" '
        f'data-vorschau="{reverse("seiten:anhang_vorschau", args=[upload.pk])}">Plan.pdf</a>'
    ) in html
    assert (
        '<a href="https://cloud.example.org/apps/files/'
        '?dir=/Kollegium/Konzepte&amp;scrollto=Medien.docx" target="_blank" rel="noopener" '
        f'data-vorschau="{reverse("seiten:anhang_vorschau", args=[nc.pk])}">Medien.docx</a>'
    ) in html


def test_suchtreffer_nextcloud_mit_vorschau(client_kollegin, kollegin, nc_zugang, suchordner):
    datei = _such_datei(suchordner, "Kollegium/Zirkus.txt", "Zirkusprojekt Ablauf")
    dienste.anlegen(kollegin, "Zirkusseite", "<p>Zirkusprojekt</p>")
    erwartet = f'data-vorschau="{reverse("nextcloud:datei_vorschau", args=[datei.pk])}"'

    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Zirkusprojekt"}).content.decode()
    assert html.count("data-vorschau=") == 1
    assert erwartet in html
    assert "https://cloud.example.org/apps/files/?dir=/Kollegium&amp;scrollto=Zirkus.txt" in html

    html = client_kollegin.get(reverse("suche:vorschlaege"), {"q": "Zirkus"}).content.decode()
    assert html.count("data-vorschau=") == 1
    assert erwartet in html


def test_dateien_uebersicht_mit_vorschau(client_kollegin, nc_zugang, suchordner):
    datei = NextcloudDatei.objects.create(
        ordner=suchordner, pfad="Kollegium/Plan.pdf", name="Plan.pdf"
    )
    html = client_kollegin.get(reverse("nextcloud:uebersicht")).content.decode()
    assert (
        'href="https://cloud.example.org/apps/files/?dir=/Kollegium&amp;scrollto=Plan.pdf"'
    ) in html
    assert f'data-vorschau="{reverse("nextcloud:datei_vorschau", args=[datei.pk])}"' in html


def test_vorschlaege_gruppe_ohne_presentation(client_kollegin, kollegin, nc_zugang, suchordner):
    _such_datei(suchordner, "Kollegium/Zirkus.txt", "Zirkusprojekt Ablauf")
    html = client_kollegin.get(reverse("suche:vorschlaege"), {"q": "Zirkus"}).content.decode()
    assert '<li class="vorschlaege__gruppe">' in html
    assert 'role="presentation"' not in html
