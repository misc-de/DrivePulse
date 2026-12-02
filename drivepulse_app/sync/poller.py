"""Background poller: prüft alle 30s ob bekannte Sync-Geräte erreichbar sind."""
from __future__ import annotations

import socket
import ssl
import threading
import urllib.error
import urllib.request
from collections.abc import Callable

from gi.repository import GLib

from drivepulse_app.diagnostics import get_logger
from drivepulse_app.sync.crypto import verify_spki_fingerprint
from drivepulse_app.sync.data import load_paired_devices
from drivepulse_app.sync.server import SyncServer

log = get_logger(__name__)

POLL_INTERVAL_S = 30
PING_TIMEOUT_S = 5


class SyncPoller:
    """Pingt bekannte Geräte alle POLL_INTERVAL_S Sekunden via HTTPS /ping."""

    def __init__(self, on_status: Callable[[bool], None]) -> None:
        self._on_status = on_status
        # Event-based wake replaces a tight 0.5 s sleep loop — the kernel can
        # actually suspend the thread for the full 30 s window instead of
        # waking it 60 times per cycle, which matters on phone batteries.
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="sync-poller"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _run(self) -> None:
        # Erster Poll direkt beim Start, danach alle POLL_INTERVAL_S Sekunden.
        # stop() setzt das Event, wait() kehrt dann sofort True zurück → Schleife endet.
        self._poll()
        while not self._stop_event.wait(POLL_INTERVAL_S):
            self._poll()

    def _poll(self) -> None:
        devices = load_paired_devices()
        reachable = False
        for device in devices:
            host = device.get("host", "")
            port = device.get("port", SyncServer.PORT)
            spki_fp = str(device.get("spki_fingerprint") or "")
            if host and self._ping(str(host), int(port), spki_fp):
                reachable = True
                break
        on_status = self._on_status
        GLib.idle_add(lambda: on_status(reachable) or False)

    def _ping(self, host: str, port: int, spki_fp: str = "") -> bool:
        if spki_fp:
            return self._handshake_matches(host, port, spki_fp)
        # Legacy entry without a stored fingerprint: plain HTTPS probe.
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_3
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(
                f"https://{host}:{port}/ping",
                method="GET",
            )
            with urllib.request.urlopen(req, context=ctx, timeout=PING_TIMEOUT_S) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as exc:
            # /ping requires the bearer token; the poller doesn't have one.
            # A 403 still proves the server is reachable and responding.
            return exc.code == 403
        except Exception:
            # URLError, socket.timeout, ConnectionError, SSL handshake fail —
            # all mean "peer unreachable". Log at debug so the poll loop doesn't flood.
            log.debug("Sync poller could not reach %s:%s", host, port, exc_info=True)
            return False

    def _handshake_matches(self, host: str, port: int, spki_fp: str) -> bool:
        """Reachable only if the peer completes a TLS handshake with the key
        we paired with. Anything else on that address (a different device
        after a DHCP shuffle, an impostor) counts as unreachable."""
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_3
            # Self-signed peer: trust is the SPKI pin checked below, not a CA.
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with socket.create_connection((host, port), timeout=PING_TIMEOUT_S) as sock, \
                    ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert_der = tls.getpeercert(binary_form=True)
        except (OSError, ssl.SSLError):
            log.debug("Sync poller could not reach %s:%s", host, port, exc_info=True)
            return False
        if cert_der is None or not verify_spki_fingerprint(cert_der, spki_fp):
            log.warning("Sync peer %s:%s presented an unexpected certificate", host, port)
            return False
        return True
