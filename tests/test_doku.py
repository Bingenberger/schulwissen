"""Die Doku passt zum Code: Variablen, Links und keine Verweise auf Gelöschtes."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

BASIS = Path(__file__).resolve().parent.parent

# Dokumente und Kommandos, die es seit dem Neuaufbau nicht mehr gibt.
GELOESCHT = (
    "SPEC.md", "ROADMAP.md", "PHASE4.md", "DEMO.md", "DESIGN.md", "JSON-IMPORT.md",
    "PLATFORM.md", "DEPLOYMENT.md", "nextcloud-oidc-unter-plattform.md",
    "anhaenge_indexieren", "seed_demo", "kompetenzen_importieren", "arbeitsplan_importieren",
)


def _sw_variablen() -> set[str]:
    """Alle SW_*-Variablen, die App, Gunicorn und Compose lesen."""
    gefunden = set()
    einstellungen = (BASIS / "schulwissen/einstellungen.py").read_text()
    gefunden |= set(re.findall(r'umgebung\.\w+\(\s*"(SW_\w+)"', einstellungen))
    gunicorn = (BASIS / "docker/gunicorn.conf.py").read_text()
    gefunden |= set(re.findall(r'environ\.get\(\s*"(SW_\w+)"', gunicorn))
    compose = (BASIS / "docker-compose.yml").read_text()
    gefunden |= set(re.findall(r"\$\{(SW_\w+)", compose))
    return gefunden


def test_variablen_gefunden():
    # Schutz gegen einen kaputten regulären Ausdruck: sonst wäre der nächste Test leer.
    v = _sw_variablen()
    assert {"SW_SECRET_KEY", "SW_ANHANG_MAX_MB", "SW_HINTERGRUND", "SW_PORT"} <= v


@pytest.mark.parametrize("name", sorted(_sw_variablen()))
def test_jede_variable_steht_in_env_example(name):
    beispiel = (BASIS / ".env.example").read_text()
    assert re.search(rf"^#?\s*{name}=", beispiel, re.M), f"{name} fehlt in .env.example"


def test_env_example_nennt_nur_gueltige_variablen():
    beispiel = (BASIS / ".env.example").read_text()
    genannt = set(re.findall(r"^#?\s*(SW_\w+)=", beispiel, re.M))
    # _FILE-Varianten liest umgebung.text() zu jeder Variable mit.
    genannt = {n.removesuffix("_FILE") for n in genannt}
    assert genannt <= _sw_variablen()


@pytest.mark.parametrize("datei", ["README.md", "BETREUUNG.md"])
def test_relative_links_zeigen_auf_vorhandene_dateien(datei):
    text = (BASIS / datei).read_text()
    links = re.findall(r"\]\(([^)\s]+)\)", text)
    relativ = [
        link.split("#")[0] for link in links
        if not re.match(r"[a-z]+:", link) and not link.startswith("#")
    ]
    assert relativ or datei == "BETREUUNG.md"
    fehlend = [link for link in relativ if not (BASIS / link).exists()]
    assert not fehlend, f"{datei} verweist auf fehlende Dateien: {fehlend}"


def test_readme_behaelt_plattform_marker():
    text = (BASIS / "README.md").read_text()
    anfang = text.index("<!-- schulplattform:installation -->")
    ende = text.index("<!-- /schulplattform:installation -->")
    assert anfang < ende
    abschnitt = text[anfang:ende]
    assert "platform_migrate" in abschnitt and "admin_anlegen" in abschnitt


def test_readme_erklaert_umstieg():
    text = (BASIS / "README.md").read_text()
    assert "Umstieg" in text
    assert "pgdaten" in text


def test_umstieg_prueft_sicherung_vor_dem_loeschen():
    text = (BASIS / "README.md").read_text()
    umstieg = text[text.index("## Umstieg von der alten Version"):text.index("## Betrieb")]
    sichern = umstieg.index("pg_dump")
    pruefen = umstieg.index("head -n 3 schulwissen-alt.sql")
    aufhoeren = umstieg.index("hier aufhören")
    loeschen_ab = umstieg.index("Ab hier wird gelöscht")
    loeschen = umstieg.index("docker volume rm")
    assert sichern < pruefen < aufhoeren < loeschen_ab < loeschen
    assert "PostgreSQL database dump" in umstieg
    # Der Volume-Name wird erst gesucht, nicht fest vorgegeben.
    assert umstieg.index("docker volume ls") < loeschen
    assert "docker volume rm schulwissen_pgdaten" not in umstieg
    # Platzhalter, der in der Shell nichts anrichtet (kein <…> = Umleitung).
    assert "docker volume rm DEIN_VOLUME_NAME" in umstieg
    assert "ersetze DEIN_VOLUME_NAME durch den Namen aus der Zeile darüber" in umstieg
    assert "<NAME" not in umstieg


def test_readme_nennt_kein_altes_indexierkommando():
    assert "anhaenge_indexieren" not in (BASIS / "README.md").read_text()


def _versionierte_textdateien() -> list[Path]:
    namen = subprocess.run(
        ["git", "ls-files"], cwd=BASIS, capture_output=True, text=True, check=True
    ).stdout.split()
    namen += ["BETREUUNG.md", "tests/test_doku.py"]
    erlaubt = (".md", ".py", ".yml", ".toml", ".sh", ".html", ".example", ".conf", "Dockerfile")
    ausnahmen = ("docs/superpowers/", "tests/test_doku.py")
    return [
        BASIS / n for n in sorted(set(namen))
        if n.endswith(erlaubt) and not n.startswith(ausnahmen) and (BASIS / n).exists()
    ]


def test_nirgends_verweise_auf_geloeschtes():
    treffer = []
    for pfad in _versionierte_textdateien():
        text = pfad.read_text(errors="ignore")
        for name in GELOESCHT:
            if name in text:
                treffer.append(f"{pfad.relative_to(BASIS)}: {name}")
    assert not treffer, treffer
