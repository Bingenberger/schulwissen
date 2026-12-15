"""Formulare der Arbeitspläne."""

from __future__ import annotations

from seiten.formulare import SeitenFormular


class KapitelFormular(SeitenFormular):
    """Inhalt und Schlagworte einer Kapitelseite; Titel und Bereich sind fest."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("titel", "bereich", "nur_betreuung"):
            self.fields.pop(name, None)
