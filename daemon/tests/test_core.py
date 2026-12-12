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
