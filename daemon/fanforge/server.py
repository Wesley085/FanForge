"""API HTTP local (somente 127.0.0.1) usada pela interface web.

Endpoints:
  GET  /api/status            -> temperaturas, valor pedido, limite, versão do driver
  POST /api/fan {"cpu","gpu"} -> define velocidades (exige token)
  POST /api/auto              -> volta ao automático (exige token)

Proteções: bind só em loopback, checagem do cabeçalho Host (contra DNS
rebinding) e token em `X-FanForge-Token` para qualquer escrita (contra CSRF
de páginas abertas no navegador). Ver docs/SEGURANCA.md.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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
    ctl.sysfs.feature_dir()  # lança DriverNotLoaded se o módulo não está carregado
    temps = ctl.sysfs.read_temps()
    return {
        "coretemp_pkg": temps.coretemp_pkg,
        "acer_temps": list(temps.acer),
        "requested": {"cpu": ctl.requested.cpu, "gpu": ctl.requested.gpu},
        "auto": ctl.requested.is_auto,
        "limit_c": ctl.limit_c,
        "hard_limit_c": ctl.hard_limit_c,
        "driver_version": ctl.sysfs.driver_version(),
        # RPM é falso neste modelo (docs/EXPERIMENTOS.md): propositalmente ausente.
    }


def build_server(
    ctl: FanController, token: str, host: str = "127.0.0.1", port: int = 8765
) -> ThreadingHTTPServer:
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("o servidor só pode escutar em loopback")

    class Handler(BaseHTTPRequestHandler):
        server_version = "fanforge"

        def log_message(self, *_args) -> None:  # silencioso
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

        def _authorized(self) -> bool:
            sent = self.headers.get("X-FanForge-Token") or ""
            return hmac.compare_digest(sent, token)

        def do_GET(self) -> None:
            if not self._allowed_host():
                return self._send(403, {"error": "host inválido"})
            if self.path == "/api/status":
                try:
                    return self._send(200, status_payload(ctl))
                except DriverNotLoaded as e:
                    return self._send(503, {"error": str(e)})
            self._send(404, {"error": "não encontrado"})

        def do_POST(self) -> None:
            if not self._allowed_host():
                return self._send(403, {"error": "host inválido"})
            if not self._authorized():
                return self._send(403, {"error": "token inválido"})
            try:
                if self.path == "/api/auto":
                    ctl.restore_auto()
                    return self._send(200, status_payload(ctl))
                if self.path == "/api/fan":
                    n = min(int(self.headers.get("Content-Length") or 0), 1024)
                    body = json.loads(self.rfile.read(n) or b"{}")
                    ctl.set_fans(body.get("cpu"), body.get("gpu"))
                    return self._send(200, status_payload(ctl))
                return self._send(404, {"error": "não encontrado"})
            except (ValueError, json.JSONDecodeError) as e:
                self._send(400, {"error": str(e)})
            except SafetyError as e:
                self._send(409, {"error": str(e)})
            except DriverNotLoaded as e:
                self._send(503, {"error": str(e)})

    return ThreadingHTTPServer((host, port), Handler)


def start_watchdog(ctl: FanController, interval: float, stop: threading.Event) -> threading.Thread:
    def loop() -> None:
        while not stop.wait(interval):
            try:
                ctl.watchdog_tick()
            except Exception:
                pass

    t = threading.Thread(target=loop, name="fanforge-watchdog", daemon=True)
    t.start()
    return t
