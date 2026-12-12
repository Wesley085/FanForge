"""Local HTTP API (127.0.0.1 only) used by the web interface.

Endpoints:
  GET  /api/status            -> temperatures, requested speed, limits, driver version
  POST /api/fan {"cpu","gpu"} -> set speeds (requires token)
  POST /api/auto              -> back to automatic (requires token)

It also serves the built web interface (static files) from the same origin.

Protections: loopback-only bind, Host header check (against DNS rebinding), a
token in `X-FanForge-Token` for every write (against CSRF from pages open in the
browser), an Origin check on writes, and strict headers on static files. The token
is never served: `fanforge serve` prints a URL with it in the fragment. See
docs/SECURITY.md.

Errors are JSON: {"error": "<stable_code>", "message": "<localized text>"}.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .i18n import t
from .safety import FanController, SafetyError
from .sysfs import DriverNotLoaded


_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".map": "application/json",
}
_CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


def find_web_dir(configured: str = "") -> Path | None:
    """The built web interface: the configured path, else web/dist in the repository."""
    cand = Path(configured) if configured else Path(__file__).resolve().parents[2] / "web" / "dist"
    return cand.resolve() if (cand / "index.html").is_file() else None


def _reusable_token(p: Path) -> str | None:
    """The token of a previous run of this boot, if the file is still trustworthy."""
    try:
        st = p.stat()
        if not p.is_file() or p.is_symlink() or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            return None
        token = p.read_text().strip()
    except OSError:
        return None
    return token if len(token) >= 24 and token.isascii() and token.replace("-", "").replace("_", "").isalnum() else None


def make_token(token_file: str | None) -> str:
    """Token for this run. It is reused while the token file (in /run, so per boot) is still valid, so a
    restart or crash of the service does not invalidate the pages that are already open."""
    if token_file:
        p = Path(token_file)
        existing = _reusable_token(p)
        if existing:
            return existing
    token = secrets.token_urlsafe(24)
    if token_file:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(token)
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
    ctl: FanController,
    token: str,
    host: str = "127.0.0.1",
    port: int = 8765,
    web_dir: Path | None = None,
) -> ThreadingHTTPServer:
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("the server may only listen on loopback")

    root = web_dir.resolve() if web_dir else None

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

        def _same_origin(self) -> bool:
            """Writes from a browser must come from this very server (when Origin is sent)."""
            origin = self.headers.get("Origin")
            if origin is None:
                return True  # non-browser client (the token still applies)
            return urlsplit(origin).hostname in ("127.0.0.1", "localhost", "::1") and (
                urlsplit(origin).port == self.server.server_address[1]
            )

        def _static(self) -> None:
            if root is None:
                return self._error(404, "not_found")
            rel = urlsplit(self.path).path.lstrip("/") or "index.html"
            f = (root / rel).resolve()
            if not f.is_relative_to(root) or not f.is_file():
                if "." in rel.rsplit("/", 1)[-1]:
                    return self._error(404, "not_found")
                f = root / "index.html"  # client-side routes fall back to the app
            data = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _MIME.get(f.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", _CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            sent = self.headers.get("X-FanForge-Token") or ""
            return hmac.compare_digest(sent, token)

        def do_GET(self) -> None:
            if not self._allowed_host():
                return self._error(403, "invalid_host")
            if self.path == "/api/status":
                try:
                    # `writable` tells the page whether the token it holds is accepted, so it can say so
                    # before the user tries to change something. It reveals nothing but a yes/no.
                    return self._send(200, {**status_payload(ctl), "writable": self._authorized()})
                except DriverNotLoaded as e:
                    return self._error(503, "driver_not_loaded", str(e))
            if self.path.startswith("/api/"):
                return self._error(404, "not_found")
            self._static()

        def do_POST(self) -> None:
            if not self._allowed_host():
                return self._error(403, "invalid_host")
            if not self._same_origin():
                return self._error(403, "invalid_origin")
            if not self._authorized():
                return self._error(403, "invalid_token")
            try:
                if self.path == "/api/auto":
                    ctl.restore_auto()
                    return self._send(200, {**status_payload(ctl), "writable": True})
                if self.path == "/api/fan":
                    n = min(int(self.headers.get("Content-Length") or 0), 1024)
                    body = json.loads(self.rfile.read(n) or b"{}")
                    ctl.set_fans(body.get("cpu"), body.get("gpu"))
                    return self._send(200, {**status_payload(ctl), "writable": True})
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
