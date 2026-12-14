"""Werte, die jede Vorlage braucht."""

from __future__ import annotations

from kern import rechte


def oberflaeche(request) -> dict:
    return {"ist_betreuung": rechte.ist_betreuung(getattr(request, "user", None))}
