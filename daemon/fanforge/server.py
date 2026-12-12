"""Local HTTP API (127.0.0.1 only) used by the web interface.

Endpoints:
  GET  /api/status            -> temperatures, requested speed, limits, driver version
  POST /api/fan {"cpu","gpu"} -> set speeds (requires token)
  POST /api/auto              -> back to automatic (requires token)

Protections: loopback-only bind, Host header check (against DNS rebinding) and a
token in `X-FanForge-Token` for every write (against CSRF from pages open in the
browser). See docs/SECURITY.md.

Errors are JSON: {"error": "<stable_code>", "message": "<localized text>"}.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .i18n import t
from .safety import FanController, SafetyError
from .sysfs import DriverNotLoaded


def make_token(token_file: str | None) -> str:
    token = secrets.token_urlsafe(24)
    if token_file:
        p = Path(token_file)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(token)
        p.chmod(0o600)
    return token


def status_payload(ctl: FanController) -> dict:
    ctl.sysfs.feature_dir()  # raises DriverNotLoaded when the module is absent
    temps = ctl.sysfs.read_temps()
    return {
        "coretemp_pkg": temps.coretemp_pkg,
        "acer_temps": list(temps.acer),
        "requested": {"cpu": ctl.requested.cpu, "gpu": ctl.requested.gpu},
        "auto": ctl.requested.is_auto,
        "limit_c": ctl.limit_c,
        "hard_limit_c": ctl.hard_limit_c,
        "driver_version": ctl.sysfs.driver_version(),
        # RPM is fake on the AN515-54 (see the experiment notes): deliberately absent.
    }


def build_server(
    ctl: FanController, token: str, host: str = "127.0.0.1", port: int = 8765
) -> ThreadingHTTPServer:
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("the server may only listen on loopback")

    class Handler(BaseHTTPRequestHandler):
        server_version = "fanforge"

        def log_message(self, *_args) -> None:  # quiet
            pass

        def _allowed_host(self) -> bool:
            h = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return h in ("127.0.0.1", "localhost", "::1")

        def _send(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _error(self, http_code: int, code: str, message: str | None = None) -> None:
            self._send(http_code, {"error": code, "message": message or t(code)})

        def _authorized(self) -> bool:
            sent = self.headers.get("X-FanForge-Token") or ""
            return hmac.compare_digest(sent, token)

        def do_GET(self) -> None:
            if not self._allowed_host():
                return self._error(403, "invalid_host")
            if self.path == "/api/status":
                try:
                    return self._send(200, status_payload(ctl))
                except DriverNotLoaded as e:
                    return self._error(503, "driver_not_loaded", str(e))
            self._error(404, "not_found")

        def do_POST(self) -> None:
            if not self._allowed_host():
                return self._error(403, "invalid_host")
            if not self._authorized():
                return self._error(403, "invalid_token")
            try:
                if self.path == "/api/auto":
                    ctl.restore_auto()
                    return self._send(200, status_payload(ctl))
                if self.path == "/api/fan":
                    n = min(int(self.headers.get("Content-Length") or 0), 1024)
                    body = json.loads(self.rfile.read(n) or b"{}")
                    ctl.set_fans(body.get("cpu"), body.get("gpu"))
                    return self._send(200, status_payload(ctl))
                return self._error(404, "not_found")
            except (ValueError, json.JSONDecodeError) as e:
                self._error(400, "invalid_input", str(e))
            except SafetyError as e:
                self._error(409, "too_hot", str(e))
            except DriverNotLoaded as e:
                self._error(503, "driver_not_loaded", str(e))

    return ThreadingHTTPServer((host, port), Handler)


def start_watchdog(
    ctl: FanController, interval: float, stop: threading.Event
) -> threading.Thread:
    def loop() -> None:
        while not stop.wait(interval):
            try:
                ctl.watchdog_tick()
            except Exception:
                pass

    th = threading.Thread(target=loop, name="fanforge-watchdog", daemon=True)
    th.start()
    return th
