"""Schutz für die Abnahme-Werkzeuge: nie gegen den Echtbetrieb.

``daten.py`` überschreibt Schulname und Nextcloud-Zugang und legt ein Betreuungskonto mit
bekanntem Passwort an. Es läuft darum nur mit ``SW_DEBUG=true`` und nur gegen eine
Datenbank, deren Name „abnahme“ enthält.
"""

from __future__ import annotations


def pruefen(settings, connection) -> None:
    """Wirft ``SystemExit``, wenn die Umgebung nicht nach einer Abnahme-Datenbank aussieht."""
    if not settings.DEBUG:
        raise SystemExit("Nur mit SW_DEBUG=true – nie gegen den Echtbetrieb.")
    name = str(connection.settings_dict.get("NAME") or "")
    if "abnahme" not in name:
        raise SystemExit(
            f"Die Datenbank „{name}“ ist keine Abnahme-Datenbank (Name muss „abnahme“ enthalten)."
        )
