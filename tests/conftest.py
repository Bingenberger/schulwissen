"""Gemeinsame Fixtures."""

from __future__ import annotations

import pytest
from django.test import Client

from kern.models import Nutzer


@pytest.fixture
def kollegin(db) -> Nutzer:
    return Nutzer.objects.create_user(
        "anna@example.org", "pw-1234567890", anzeigename="Anna Kaiser", kuerzel="KAI"
    )


@pytest.fixture
def betreuung(db) -> Nutzer:
    return Nutzer.objects.create_user(
        "bernd@example.org", "pw-1234567890", anzeigename="Bernd Betreuer", ist_betreuung=True
    )


def _eingeloggt(nutzer: Nutzer) -> Client:
    client = Client()
    client.force_login(nutzer)
    return client


@pytest.fixture
def client_kollegin(kollegin) -> Client:
    return _eingeloggt(kollegin)


@pytest.fixture
def client_betreuung(betreuung) -> Client:
    return _eingeloggt(betreuung)
