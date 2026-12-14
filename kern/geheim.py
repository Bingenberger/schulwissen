"""Geheimnisse (Passwörter für Nextcloud usw.) verschlüsselt in der Datenbank ablegen."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    roh = settings.SECRET_KEY
    if isinstance(roh, str):
        roh = roh.encode()
    schluessel = base64.urlsafe_b64encode(hashlib.sha256(b"schulwissen-geheim:" + roh).digest())
    return Fernet(schluessel)


def verschluesseln(klartext: str) -> str:
    return _fernet().encrypt(klartext.encode()).decode()


def entschluesseln(token: str) -> str | None:
    """Klartext oder ``None``, wenn das Token leer oder nicht (mehr) lesbar ist."""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None
