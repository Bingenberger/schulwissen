"""Lehrplan lesen: Fächer und Kompetenzerwartungen aus ``lehrplan/*.json`` (nur lesen)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

KUERZEL: dict[str, str] = {
    "deutsch": "D",
    "englisch": "E",
    "kunst": "KU",
    "mathematik": "M",
    "musik": "MU",
    "philosophie": "PP",
    "religion-evangelisch": "ER",
    "religion-katholisch": "KR",
    "sachunterricht": "SU",
    "sport": "SP",
}


@dataclass(frozen=True)
class Fach:
    schluessel: str
    name: str
    bereiche: tuple[tuple[str, str], ...]  # (Kürzel, Name) in Lehrplan-Reihenfolge


@dataclass(frozen=True)
class Kompetenz:
    id: str
    bereich: str
    bereich_name: str
    schwerpunkt_nr: int
    schwerpunkt: str
    stufe: str  # S, K oder D
    text: str


def _ordner() -> Path:
    return Path(__file__).resolve().parent.parent / "lehrplan"


@cache
def faecher() -> list[Fach]:
    daten = json.loads((_ordner() / "faecher.json").read_text(encoding="utf-8"))
    return [
        Fach(d["schluessel"], d["name"], tuple((k, n) for k, n in d["bereiche"])) for d in daten
    ]


def fach(schluessel: str) -> Fach | None:
    return next((f for f in faecher() if f.schluessel == schluessel), None)


@cache
def kompetenzen(fach_schluessel: str) -> list[Kompetenz]:
    if fach(fach_schluessel) is None:
        return []
    pfad = _ordner() / f"kompetenzerwartungen_{fach_schluessel}.json"
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    return [
        Kompetenz(
            id=d["id"],
            bereich=d["bereich"],
            bereich_name=d["bereichName"],
            schwerpunkt_nr=int(d["schwerpunktNr"]),
            schwerpunkt=d["schwerpunkt"],
            stufe=d["stufe"],
            text=d["text"],
        )
        for d in daten
    ]


@cache
def kompetenz_index(fach_schluessel: str) -> dict[str, Kompetenz]:
    return {k.id: k for k in kompetenzen(fach_schluessel)}


def stufen_fuer(jahrgaenge: Iterable[int]) -> set[str] | None:
    """Welche Stufen passen zu den Jahrgängen; ``None`` heißt alle."""
    jg = set(jahrgaenge)
    if jg and jg <= {1, 2}:
        return {"S", "D"}
    if jg and jg <= {3, 4}:
        return {"K", "D"}
    return None
