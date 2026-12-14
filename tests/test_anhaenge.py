"""Anhänge: Upload, Textauslese, Rechte, Auslieferung."""

from __future__ import annotations

import io

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from seiten import anhaenge, dienste
from seiten.models import Anhang


def pdf_bytes(text: str = "", passwort: str = "") -> bytes:
    schreiber = PdfWriter()
    seite = schreiber.add_blank_page(200, 200)
    if text:
        schrift = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        inhalt = DecodedStreamObject()
        inhalt.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode())
        seite[NameObject("/Contents")] = schreiber._add_object(inhalt)
        seite[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): schreiber._add_object(schrift)}
                )
            }
        )
    if passwort:
        schreiber.encrypt(passwort)
    ziel = io.BytesIO()
    schreiber.write(ziel)
    return ziel.getvalue()


def datei(name: str, inhalt: bytes, typ: str = "application/octet-stream"):
    return SimpleUploadedFile(name, inhalt, content_type=typ)


@pytest.fixture(autouse=True)
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def seite(kollegin):
    return dienste.anlegen(kollegin, "Elternbrief", "<p>Text</p>")


def test_pdf_text_landet_im_suchtext(kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("brief.pdf", pdf_bytes("Wandertag Sommer")))
    a.refresh_from_db()
    assert "Wandertag Sommer" in a.suchtext
    assert a.art == "upload" and a.name == "brief.pdf" and a.groesse > 0
    assert a.hochgeladen_von == kollegin
    assert Anhang.objects.filter(pk=a.pk, suchvektor__isnull=False).exists()
    assert Anhang.objects.filter(suchvektor="wandertag").exists()


def test_verschluesseltes_pdf_ohne_fehler(kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("geheim.pdf", pdf_bytes("x", "pw")))
    assert a.pk and a.suchtext == ""


def test_unlesbare_endung_ohne_fehler(kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("bild.png", b"\x89PNG"))
    assert a.pk and a.suchtext == ""


def test_zu_grosse_datei_wird_abgelehnt(kollegin, seite, settings):
    settings.ANHANG_MAX_BYTES = 1024 * 1024
    with pytest.raises(ValidationError) as fehler:
        anhaenge.hochladen(seite, kollegin, datei("gross.pdf", b"x" * (1024 * 1024 + 1)))
    assert "Nextcloud" in fehler.value.messages[0]
    assert "1 MB" in fehler.value.messages[0]
    assert not Anhang.objects.exists()


def test_hochladen_braucht_bearbeitungsrecht(kollegin, betreuung, seite):
    nur = dienste.anlegen(betreuung, "Intern", "", nur_betreuung=True)
    with pytest.raises(PermissionDenied):
        anhaenge.hochladen(nur, kollegin, datei("a.txt", b"hallo"))
    dienste.in_papierkorb(seite, kollegin)
    with pytest.raises(PermissionDenied):
        anhaenge.hochladen(seite, kollegin, datei("a.txt", b"hallo"))


def test_entfernen_loescht_datei(kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("a.txt", b"hallo"))
    pfad = a.datei.path
    anhaenge.entfernen(a, kollegin)
    assert not Anhang.objects.exists()
    import os

    assert not os.path.exists(pfad)


def test_anhang_nur_wenn_seite_sichtbar(client_kollegin, betreuung, seite):
    nur = dienste.anlegen(betreuung, "Intern", "", nur_betreuung=True)
    a = anhaenge.hochladen(nur, betreuung, datei("a.txt", b"hallo"))
    assert client_kollegin.get(reverse("seiten:anhang_laden", args=[a.pk])).status_code == 404
    b = anhaenge.hochladen(seite, seite_autor := seite.aktueller_stand.autor, datei("b.txt", b"x"))
    assert seite_autor
    assert client_kollegin.get(reverse("seiten:anhang_laden", args=[b.pk])).status_code == 200
    dienste.in_papierkorb(seite, seite_autor)
    assert client_kollegin.get(reverse("seiten:anhang_laden", args=[b.pk])).status_code == 404


def test_auslieferung_sicher(client_kollegin, kollegin, seite):
    html = anhaenge.hochladen(
        seite, kollegin, datei("boese.html", b"<script>alert(1)</script>", "text/html")
    )
    antwort = client_kollegin.get(reverse("seiten:anhang_laden", args=[html.pk]))
    assert antwort["Content-Disposition"].startswith("attachment")
    assert "boese.html" in antwort["Content-Disposition"]
    assert antwort["X-Content-Type-Options"] == "nosniff"
    svg = anhaenge.hochladen(seite, kollegin, datei("b.svg", b"<svg/>", "image/svg+xml"))
    assert client_kollegin.get(reverse("seiten:anhang_laden", args=[svg.pk]))[
        "Content-Disposition"
    ].startswith("attachment")
    pdf = anhaenge.hochladen(seite, kollegin, datei("a.pdf", pdf_bytes("hi")))
    antwort = client_kollegin.get(reverse("seiten:anhang_laden", args=[pdf.pk]))
    assert antwort["Content-Disposition"].startswith("inline")
    assert antwort["Content-Type"] == "application/pdf"
    assert b"".join(antwort.streaming_content).startswith(b"%PDF")


def test_anhang_laden_braucht_anmeldung(client, kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("a.txt", b"x"))
    assert client.get(reverse("seiten:anhang_laden", args=[a.pk])).status_code == 302


def test_hochladen_view_htmx_und_fallback(client_kollegin, seite):
    url = reverse("seiten:anhang_hochladen", args=[seite.pk])
    antwort = client_kollegin.post(
        url,
        {"dateien": [datei("a.txt", b"hallo"), datei("b.txt", b"welt")]},
        HTTP_HX_REQUEST="true",
    )
    assert antwort.status_code == 200
    assert "a.txt" in antwort.content.decode() and "b.txt" in antwort.content.decode()
    assert seite.anhaenge.count() == 2
    antwort = client_kollegin.post(url, {"dateien": [datei("c.txt", b"x")]})
    assert antwort.status_code == 302
    assert seite.anhaenge.count() == 3


def test_hochladen_view_zu_gross_meldet(client_kollegin, seite, settings):
    settings.ANHANG_MAX_BYTES = 10
    url = reverse("seiten:anhang_hochladen", args=[seite.pk])
    antwort = client_kollegin.post(
        url, {"dateien": [datei("a.txt", b"x" * 50)]}, HTTP_HX_REQUEST="true"
    )
    assert antwort.status_code == 200 and "Nextcloud" in antwort.content.decode()
    assert seite.anhaenge.count() == 0


def test_hochladen_view_nur_betreuung_404(client_kollegin, betreuung):
    nur = dienste.anlegen(betreuung, "Intern", "", nur_betreuung=True)
    url = reverse("seiten:anhang_hochladen", args=[nur.pk])
    assert client_kollegin.post(url, {"dateien": [datei("a.txt", b"x")]}).status_code == 404


def test_entfernen_view(client_kollegin, kollegin, seite):
    a = anhaenge.hochladen(seite, kollegin, datei("a.txt", b"x"))
    url = reverse("seiten:anhang_entfernen", args=[a.pk])
    assert client_kollegin.get(url).status_code == 405
    antwort = client_kollegin.post(url, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200
    assert not Anhang.objects.exists()


def test_anhaenge_auf_seitenansicht(client_kollegin, kollegin, seite):
    anhaenge.hochladen(seite, kollegin, datei("Plan.pdf", pdf_bytes("hi")))
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert "Plan.pdf" in html
    assert 'name="dateien"' in html


def test_anhang_beim_ersten_speichern(client_kollegin):
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {
            "titel": "Neu mit Datei",
            "inhalt": "<p>x</p>",
            "schlagworte": "",
            "dateien": [datei("a.pdf", pdf_bytes("Schwimmen")), datei("b.txt", b"hallo")],
        },
    )
    assert antwort.status_code == 302
    from seiten.models import Seite

    s = Seite.objects.get(titel="Neu mit Datei")
    assert s.anhaenge.count() == 2
    assert "Schwimmen" in s.anhaenge.get(name="a.pdf").suchtext


def test_neu_mit_zu_grosser_datei_legt_seite_trotzdem_an(client_kollegin, settings):
    settings.ANHANG_MAX_BYTES = 10
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {"titel": "Gross", "inhalt": "", "schlagworte": "", "dateien": [datei("a.txt", b"x" * 50)]},
        follow=True,
    )
    from seiten.models import Seite

    s = Seite.objects.get(titel="Gross")
    assert s.anhaenge.count() == 0
    assert "Nextcloud" in antwort.content.decode()


def test_bearbeitungsformular_hat_upload(client_kollegin, seite):
    html = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk])).content.decode()
    assert reverse("seiten:anhang_hochladen", args=[seite.pk]) in html
    neu = client_kollegin.get(reverse("seiten:neu") + "?vorlage=0").content.decode()
    assert 'enctype="multipart/form-data"' in neu and 'name="dateien"' in neu
