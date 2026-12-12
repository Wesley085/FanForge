import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fanforge.safety import FanController, SafetyError
from fanforge.server import build_server
from fanforge.sysfs import MODULE_DIR, DriverNotLoaded, Sysfs, Temps

from fakesys import fan_file, make_fake_sysfs, set_pkg


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = make_fake_sysfs(Path(self._tmp.name))
        self.ctl = FanController(Sysfs(self.root), limit_c=80, sample_delay=0)


class SysfsTests(Base):
    def test_reads_temperatures(self):
        t = Sysfs(self.root).read_temps()
        self.assertEqual(t.coretemp_pkg, 55.0)
        self.assertEqual(t.acer, (58.0, 56.0, 66.0))

    def test_driver_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_fake_sysfs(Path(d), driver=False)
            with self.assertRaises(DriverNotLoaded):
                Sysfs(root).fan_speed_path()

    def test_driver_version(self):
        self.assertEqual(Sysfs(self.root).driver_version(), "25.701")


class SafetyTests(Base):
    def test_start_sends_explicit_auto(self):
        (self.root / MODULE_DIR / "nitro_sense/fan_speed").write_text("100,100\n")
        self.ctl.start(install_handlers=False)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_valid_set(self):
        self.ctl.set_fans(40, 60)
        self.assertEqual(fan_file(self.root), "40,60")
        self.assertFalse(self.ctl.requested.is_auto)

    def test_rejects_invalid_values(self):
        for bad in [(101, 0), (-1, 10), ("a", 10), (None, 10), (True, 10), (10.5, 10)]:
            with self.assertRaises(ValueError, msg=str(bad)):
                self.ctl.set_fans(*bad)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_refuses_manual_above_limit_and_reverts_to_auto(self):
        set_pkg(self.root, 85)
        with self.assertRaises(SafetyError):
            self.ctl.set_fans(40, 40)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_auto_is_always_allowed_above_limit(self):
        self.ctl.set_fans(50, 50)
        set_pkg(self.root, 90)
        self.ctl.set_fans(0, 0)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_watchdog_intervenes_only_when_sustained(self):
        self.ctl.set_fans(40, 40)
        self.assertFalse(self.ctl.watchdog_tick())
        set_pkg(self.root, 82)
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertTrue(self.ctl.watchdog_tick())  # 3rd consecutive tick over the limit
        self.assertEqual(fan_file(self.root), "0,0")
        self.assertTrue(self.ctl.requested.is_auto)

    def test_watchdog_ignores_isolated_spikes(self):
        self.ctl.set_fans(40, 40)
        for temp in (60, 92, 61, 91, 60, 90, 62):  # turbo spikes, never sustained
            set_pkg(self.root, temp)
            self.assertFalse(self.ctl.watchdog_tick(), msg=f"temp={temp}")
        self.assertEqual(fan_file(self.root), "40,40")

    def test_watchdog_hard_limit_is_immediate(self):
        self.ctl.set_fans(40, 40)
        set_pkg(self.root, 96)
        self.assertTrue(self.ctl.watchdog_tick())
        self.assertEqual(fan_file(self.root), "0,0")

    def test_set_fans_ignores_single_spike_but_blocks_real_heat(self):
        class Spiky(Sysfs):
            seq = iter([92.0, 55.0, 56.0])

            def read_temps(self):
                return Temps(next(self.seq), ())

        ctl = FanController(Spiky(self.root), limit_c=80, sample_delay=0)
        ctl.set_fans(40, 40)  # median 56 -> allowed
        self.assertEqual(fan_file(self.root), "40,40")
        set_pkg(self.root, 85)
        with self.assertRaises(SafetyError):
            self.ctl.set_fans(40, 40)  # stable 85 -> blocked

    def test_watchdog_ignores_auto_mode(self):
        set_pkg(self.root, 95)
        self.assertFalse(self.ctl.watchdog_tick())


class HotActionMaxTests(Base):
    def setUp(self):
        super().setUp()
        self.ctl = FanController(
            Sysfs(self.root), limit_c=80, sample_delay=0, hot_action="max"
        )

    def test_invalid_hot_action_is_rejected(self):
        with self.assertRaises(ValueError):
            FanController(Sysfs(self.root), hot_action="nope")

    def test_set_fans_when_hot_forces_max_instead_of_auto(self):
        set_pkg(self.root, 88)
        with self.assertRaises(SafetyError):
            self.ctl.set_fans(40, 40)
        self.assertEqual(fan_file(self.root), "100,100")
        self.assertEqual((self.ctl.requested.cpu, self.ctl.requested.gpu), (100, 100))

    def test_watchdog_forces_max_when_sustained(self):
        self.ctl.set_fans(40, 40)
        set_pkg(self.root, 85)
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertTrue(self.ctl.watchdog_tick())
        self.assertEqual(fan_file(self.root), "100,100")

    def test_watchdog_keeps_max_without_flapping(self):
        self.ctl.set_fans(100, 100)
        set_pkg(self.root, 90)  # hot, but below the hard limit
        for _ in range(9):
            self.assertFalse(self.ctl.watchdog_tick())
        self.assertEqual(fan_file(self.root), "100,100")

    def test_hard_limit_still_returns_to_auto(self):
        self.ctl.set_fans(100, 100)
        set_pkg(self.root, 96)
        self.assertTrue(self.ctl.watchdog_tick())
        self.assertEqual(fan_file(self.root), "0,0")

    def test_default_behavior_is_unchanged(self):
        self.assertEqual(FanController(Sysfs(self.root)).hot_action, "auto")


class ServerTests(Base):
    def setUp(self):
        super().setUp()
        self.token = "t0k3n"
        self.srv = build_server(self.ctl, self.token, port=0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def req(self, path, method="GET", body=None, token=None, host=None):
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
        )
        if token:
            r.add_header("X-FanForge-Token", token)
        if host:
            r.add_header("Host", host)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_status_has_no_rpm(self):
        code, data = self.req("/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(data["coretemp_pkg"], 55.0)
        self.assertNotIn("rpm", json.dumps(data).lower())

    def test_status_tells_whether_the_token_is_accepted(self):
        def status(token=None):
            r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/status")
            if token:
                r.add_header("X-FanForge-Token", token)
            with urllib.request.urlopen(r) as resp:
                return json.load(resp)["writable"]

        self.assertTrue(status(self.token))
        self.assertFalse(status("an-old-token"))
        self.assertFalse(status())

    def test_write_requires_token(self):
        code, data = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40})
        self.assertEqual(code, 403)
        self.assertEqual(data["error"], "invalid_token")
        self.assertEqual(fan_file(self.root), "0,0")

    def test_write_with_token(self):
        code, _ = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(fan_file(self.root), "40,40")
        code, _ = self.req("/api/auto", "POST", {}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_rejects_foreign_host(self):
        code, data = self.req("/api/status", host="evil.example.com")
        self.assertEqual(code, 403)
        self.assertEqual(data["error"], "invalid_host")

    def test_invalid_value_is_400_and_limit_is_409(self):
        code, data = self.req("/api/fan", "POST", {"cpu": 500, "gpu": 1}, token=self.token)
        self.assertEqual((code, data["error"]), (400, "invalid_input"))
        set_pkg(self.root, 88)
        code, data = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40}, token=self.token)
        self.assertEqual((code, data["error"]), (409, "too_hot"))

    def test_status_without_driver_is_503(self):
        with tempfile.TemporaryDirectory() as d:
            ctl = FanController(Sysfs(make_fake_sysfs(Path(d), driver=False)))
            srv = build_server(ctl, "x", port=0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/status")
                self.fail("expected 503")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 503)
                self.assertEqual(json.load(e)["error"], "driver_not_loaded")

    def test_loopback_only(self):
        with self.assertRaises(ValueError):
            build_server(self.ctl, "x", host="0.0.0.0", port=0)


if __name__ == "__main__":
    unittest.main()


class StaticServerTests(Base):
    def setUp(self):
        super().setUp()
        self.web = Path(self._tmp.name) / "dist"
        (self.web / "assets").mkdir(parents=True)
        (self.web / "index.html").write_text("<!doctype html><title>ui</title>")
        (self.web / "assets" / "app.js").write_text("console.log(1)")
        (Path(self._tmp.name) / "secret.txt").write_text("nope")
        self.srv = build_server(self.ctl, "tok", port=0, web_dir=self.web)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def get(self, path):
        import http.client

        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", path)
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()

    def test_serves_index_with_strict_headers(self):
        code, h, body = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn(b"<title>ui</title>", body)
        self.assertIn("default-src 'self'", h["Content-Security-Policy"])
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["Referrer-Policy"], "no-referrer")

    def test_serves_assets_with_mime(self):
        code, h, _ = self.get("/assets/app.js")
        self.assertEqual(code, 200)
        self.assertTrue(h["Content-Type"].startswith("text/javascript"))

    def test_unknown_route_falls_back_to_app_but_missing_file_is_404(self):
        self.assertEqual(self.get("/settings")[0], 200)
        self.assertEqual(self.get("/assets/missing.js")[0], 404)

    def test_path_traversal_is_blocked(self):
        import socket

        for raw in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
            s = socket.create_connection(("127.0.0.1", self.port))
            s.sendall(f"GET {raw} HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n".encode())
            data = b""
            while chunk := s.recv(4096):
                data += chunk
            s.close()
            self.assertNotIn(b"nope", data, raw)

    def test_api_unknown_path_is_json_404(self):
        code, _, body = self.get("/api/nothing")
        self.assertEqual(code, 404)
        self.assertEqual(json.loads(body)["error"], "not_found")

    def test_cross_origin_write_is_refused_even_with_token(self):
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/auto", data=b"{}", method="POST"
        )
        r.add_header("X-FanForge-Token", "tok")
        r.add_header("Origin", "http://evil.example")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(r)
        self.assertEqual(cm.exception.code, 403)
        self.assertEqual(json.load(cm.exception)["error"], "invalid_origin")

    def test_same_origin_write_is_accepted(self):
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/auto", data=b"{}", method="POST"
        )
        r.add_header("X-FanForge-Token", "tok")
        r.add_header("Origin", f"http://127.0.0.1:{self.port}")
        with urllib.request.urlopen(r) as resp:
            self.assertEqual(resp.status, 200)

    def test_no_web_dir_means_404_for_pages(self):
        srv = build_server(self.ctl, "tok", port=0)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        import http.client

        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1])
        c.request("GET", "/")
        self.assertEqual(c.getresponse().status, 404)


class CliUrlTests(Base):
    def run_cli(self, *argv):
        import contextlib
        import io

        from fanforge.__main__ import main

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--sysfs-root", str(self.root), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_url_prints_address_with_token_fragment(self):
        tok = Path(self._tmp.name) / "token"
        tok.write_text("abc123\n")
        code, out, _ = self.run_cli("url", "--token-file", str(tok), "--port", "9999")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "http://127.0.0.1:9999/#token=abc123")

    def test_url_without_token_file_fails_cleanly(self):
        code, out, err = self.run_cli("url", "--wait", "0", "--token-file", str(Path(self._tmp.name) / "nope"))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("nope", err)

    def test_url_waits_for_a_service_that_is_still_starting(self):
        import time

        tok = Path(self._tmp.name) / "late-token"

        def appear():
            time.sleep(0.6)
            tok.write_text("late123\n")

        threading.Thread(target=appear, daemon=True).start()
        started = time.monotonic()
        code, out, _ = self.run_cli("url", "--wait", "5", "--token-file", str(tok), "--port", "9999")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "http://127.0.0.1:9999/#token=late123")
        self.assertLess(time.monotonic() - started, 4)


class TokenTests(Base):
    def setUp(self):
        super().setUp()
        self.file = Path(self._tmp.name) / "run" / "token"

    def test_creates_a_private_token_file(self):
        from fanforge.server import make_token

        tok = make_token(str(self.file))
        self.assertGreaterEqual(len(tok), 24)
        self.assertEqual(self.file.read_text(), tok)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_reuses_the_token_of_a_previous_run(self):
        from fanforge.server import make_token

        first = make_token(str(self.file))
        self.assertEqual(make_token(str(self.file)), first)

    def test_does_not_trust_a_file_others_can_read(self):
        from fanforge.server import make_token

        first = make_token(str(self.file))
        self.file.chmod(0o644)
        second = make_token(str(self.file))
        self.assertNotEqual(second, first)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_does_not_trust_a_malformed_file(self):
        from fanforge.server import make_token

        for junk in ("", "short", "has spaces and is long enough to pass the length check!", "caf\u00e9" * 10):
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(junk)
            self.file.chmod(0o600)
            tok = make_token(str(self.file))
            self.assertNotEqual(tok, junk.strip())
            self.assertEqual(self.file.read_text(), tok)

    def test_does_not_follow_a_symlink(self):
        from fanforge.server import make_token

        real = Path(self._tmp.name) / "real"
        real.write_text("A" * 30)
        real.chmod(0o600)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.symlink_to(real)
        tok = make_token(str(self.file))
        self.assertNotEqual(tok, "A" * 30)
        self.assertFalse(self.file.is_symlink())
        self.assertEqual(real.read_text(), "A" * 30)


class PortBusyTests(Base):
    def test_second_serve_leaves_the_fans_alone_and_fails_cleanly(self):
        import contextlib
        import io
        import socket

        from fanforge.__main__ import main

        busy = socket.socket()
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        self.addCleanup(busy.close)
        port = busy.getsockname()[1]
        self.ctl.set_fans(60, 60)  # what "the first instance" had set

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--sysfs-root", str(self.root), "serve", "--port", str(port),
                         "--token-file", str(Path(self._tmp.name) / "tok")])
        self.assertEqual(code, 1)
        self.assertIn(str(port), err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        self.assertEqual(fan_file(self.root), "60,60")  # untouched
