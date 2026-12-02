"""Where DrivePulse runs: native checkout or Flatpak sandbox.

Inside the Flatpak the host tools some features rely on are out of reach —
``systemctl --user`` (background recorder), ``rfcomm``/``hciconfig``/``pkexec``
(rfcomm fallback, BT inquiry repair), FuriOS' ``droidcamsrc`` GStreamer
plugin (dashcam) — and the app is updated through the Flatpak remote, not
the built-in git/zip updater. Those features are hidden there.

Kept free of other drivepulse_app imports: ``common`` and ``diagnostics``
both need ``state_dir()`` at import time.
"""
from __future__ import annotations

import os
from pathlib import Path

IN_FLATPAK: bool = Path("/.flatpak-info").exists()


def state_dir(in_flatpak: bool = IN_FLATPAK) -> Path:
    """Directory for settings, database and logs.

    ``OBD_LOG_DIR`` wins. In the Flatpak, XDG_STATE_HOME points into the
    app's own ~/.var/app/<id> directory — the sandbox can't write
    ~/.local/state, and keeping the data apart from a native install avoids
    two versions fighting over one database. Natively the path stays
    ~/.local/state/drivepulse, as before.
    """
    override = os.environ.get("OBD_LOG_DIR")
    if override:
        return Path(override)
    xdg_state = os.environ.get("XDG_STATE_HOME")
    if in_flatpak and xdg_state:
        return Path(xdg_state) / "drivepulse"
    return Path.home() / ".local" / "state" / "drivepulse"
