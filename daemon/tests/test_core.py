import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fanforge.safety import FanController, SafetyError
from fanforge.server import build_server
from fanforge.sysfs import DriverNotLoaded, Sysfs

from fakesys import fan_file, make_fake_sysfs, set_pkg


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = make_fake_sysfs(Path(self._tmp.name))
        self.ctl = FanController(Sysfs(self.root), limit_c=80, sample_delay=0)


class SysfsTests(Base):
    def test_le_temperaturas(self):
        t = Sysfs(self.root).read_temps()
        self.assertEqual(t.coretemp_pkg, 55.0)
        self.assertEqual(t.acer, (58.0, 56.0, 66.0))

    def test_driver_ausente(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_fake_sysfs(Path(d), driver=False)
            with self.assertRaises(DriverNotLoaded):
                Sysfs(root).fan_speed_path()

    def test_versao(self):
        self.assertEqual(Sysfs(self.root).driver_version(), "25.701")


class SafetyTests(Base):
    def test_start_envia_auto_explicito(self):
        (self.root / "sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/nitro_sense/fan_speed").write_text("100,100\n")
        self.ctl.start(install_handlers=False)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_set_valido(self):
        self.ctl.set_fans(40, 60)
        self.assertEqual(fan_file(self.root), "40,60")
        self.assertFalse(self.ctl.requested.is_auto)

    def test_faixa_invalida(self):
        for bad in [(101, 0), (-1, 10), ("a", 10), (None, 10), (True, 10), (10.5, 10)]:
            with self.assertRaises(ValueError, msg=str(bad)):
                self.ctl.set_fans(*bad)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_recusa_manual_acima_do_limite_e_volta_ao_auto(self):
        set_pkg(self.root, 85)
        with self.assertRaises(SafetyError):
            self.ctl.set_fans(40, 40)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_auto_sempre_permitido_acima_do_limite(self):
        self.ctl.set_fans(50, 50)
        set_pkg(self.root, 90)
        self.ctl.set_fans(0, 0)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_watchdog_intervem_so_se_sustentado(self):
        self.ctl.set_fans(40, 40)
        self.assertFalse(self.ctl.watchdog_tick())
        set_pkg(self.root, 82)
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertFalse(self.ctl.watchdog_tick())
        self.assertTrue(self.ctl.watchdog_tick())  # 3o tick seguido acima do limite
        self.assertEqual(fan_file(self.root), "0,0")
        self.assertTrue(self.ctl.requested.is_auto)

    def test_watchdog_ignora_pico_isolado(self):
        self.ctl.set_fans(40, 40)
        for t in (60, 92, 61, 91, 60, 90, 62):  # picos de turbo, nunca sustentados
            set_pkg(self.root, t)
            self.assertFalse(self.ctl.watchdog_tick(), msg=f"t={t}")
        self.assertEqual(fan_file(self.root), "40,40")

    def test_watchdog_limite_duro_imediato(self):
        self.ctl.set_fans(40, 40)
        set_pkg(self.root, 96)
        self.assertTrue(self.ctl.watchdog_tick())
        self.assertEqual(fan_file(self.root), "0,0")

    def test_set_fans_ignora_pico_unico_mas_barra_calor_real(self):
        class Spiky(Sysfs):
            seq = iter([92.0, 55.0, 56.0])
            def read_temps(self):
                from fanforge.sysfs import Temps
                return Temps(next(self.seq), ())
        ctl = FanController(Spiky(self.root), limit_c=80, sample_delay=0)
        ctl.set_fans(40, 40)  # mediana 56 -> permitido
        self.assertEqual(fan_file(self.root), "40,40")
        set_pkg(self.root, 85)
        with self.assertRaises(SafetyError):
            self.ctl.set_fans(40, 40)  # 85 estável -> barrado

    def test_watchdog_ignora_quando_auto(self):
        set_pkg(self.root, 95)
        self.assertFalse(self.ctl.watchdog_tick())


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

    def test_status_sem_rpm(self):
        code, data = self.req("/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(data["coretemp_pkg"], 55.0)
        self.assertNotIn("rpm", json.dumps(data).lower())

    def test_escrita_exige_token(self):
        code, _ = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40})
        self.assertEqual(code, 403)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_escrita_com_token(self):
        code, data = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(fan_file(self.root), "40,40")
        code, _ = self.req("/api/auto", "POST", {}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(fan_file(self.root), "0,0")

    def test_host_invalido(self):
        code, _ = self.req("/api/status", host="evil.example.com")
        self.assertEqual(code, 403)

    def test_valor_invalido_400_e_limite_409(self):
        code, _ = self.req("/api/fan", "POST", {"cpu": 500, "gpu": 1}, token=self.token)
        self.assertEqual(code, 400)
        set_pkg(self.root, 88)
        code, _ = self.req("/api/fan", "POST", {"cpu": 40, "gpu": 40}, token=self.token)
        self.assertEqual(code, 409)

    def test_status_sem_driver_da_503(self):
        with tempfile.TemporaryDirectory() as d:
            ctl = FanController(Sysfs(make_fake_sysfs(Path(d), driver=False)))
            srv = build_server(ctl, "x", port=0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/status")
                self.fail("esperava 503")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 503)

    def test_bind_so_loopback(self):
        with self.assertRaises(ValueError):
            build_server(self.ctl, "x", host="0.0.0.0", port=0)


if __name__ == "__main__":
    unittest.main()
