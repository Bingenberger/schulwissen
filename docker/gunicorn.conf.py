"""Gunicorn-Konfiguration: Webprozesse plus ein Hintergrundprozess für die Indexierung.

Der Hintergrundprozess (``manage.py hintergrund``) ist ein Unterprozess des Masters,
damit die Plattform keinen zusätzlichen Dienst braucht. ``SW_HINTERGRUND=false``
schaltet ihn ab (z. B. wenn die Plattform selbst indexiert).
"""

import os
import subprocess
import sys
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent

bind = "0.0.0.0:8000"
workers = int(os.environ.get("SW_WORKER", "2"))
timeout = 120
worker_tmp_dir = "/tmp"
errorlog = "-"
# Der Container ist schreibgeschützt; den Steuer-Socket in $HOME braucht niemand.
control_socket_disable = True

_hintergrund = None


def _eingeschaltet() -> bool:
    wert = os.environ.get("SW_HINTERGRUND", "true").strip().lower()
    return wert not in ("false", "0", "nein", "no", "off")


def when_ready(server):
    global _hintergrund
    if not _eingeschaltet():
        server.log.info("Hintergrundarbeit abgeschaltet (SW_HINTERGRUND=false).")
        return
    _hintergrund = subprocess.Popen(
        [sys.executable, "manage.py", "hintergrund"], cwd=BASIS
    )
    server.log.info("Hintergrundarbeit gestartet (PID %s).", _hintergrund.pid)


def on_exit(server):
    if _hintergrund is None or _hintergrund.poll() is not None:
        return
    _hintergrund.terminate()
    try:
        _hintergrund.wait(timeout=10)
    except subprocess.TimeoutExpired:
        _hintergrund.kill()
