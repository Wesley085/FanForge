"""Acesso ao sysfs do Linuwu-Sense e do coretemp.

Todos os caminhos partem de uma raiz configurável (`root`), o que permite
testar sem hardware apontando para uma árvore falsa em um diretório temporário.

Fatos validados no AN515-54 (ver docs/EXPERIMENTOS.md):
  * `fan_speed` aceita "CPU,GPU" (0-100). "0,0" = automático.
  * O valor LIDO de `fan_speed` é só uma variável interna do driver, não o
    estado real das ventoinhas. Nunca confie nele.
  * `fan1_input`/`fan2_input` (RPM) são falsos neste modelo. Não são lidos aqui.
"""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass
from pathlib import Path

MODULE_DIR = "sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"
FEATURE_DIRS = ("nitro_sense", "predator_sense")


class DriverNotLoaded(RuntimeError):
    """O módulo linuwu_sense não está carregado (ou não expõe fan_speed)."""


@dataclass(frozen=True)
class Temps:
    coretemp_pkg: float | None  # °C, referência do kernel
    acer: tuple[float, ...]  # °C, sensores expostos pela Acer (complementares)


class Sysfs:
    def __init__(self, root: str | os.PathLike = "/") -> None:
        self.root = Path(root)

    # --- localização ----------------------------------------------------
    def feature_dir(self) -> Path:
        base = self.root / MODULE_DIR
        for name in FEATURE_DIRS:
            candidate = base / name
            if (candidate / "fan_speed").exists():
                return candidate
        raise DriverNotLoaded(
            "linuwu_sense não está carregado (sem nitro_sense/fan_speed). "
            "Veja docs/DRIVER.md."
        )

    def fan_speed_path(self) -> Path:
        return self.feature_dir() / "fan_speed"

    def _acer_hwmon(self) -> Path | None:
        hits = sorted(glob.glob(str(self.root / MODULE_DIR / "hwmon" / "hwmon*")))
        return Path(hits[0]) if hits else None

    def _coretemp_hwmon(self) -> Path | None:
        for d in sorted(glob.glob(str(self.root / "sys/class/hwmon/hwmon*"))):
            try:
                if (Path(d) / "name").read_text().strip() == "coretemp":
                    return Path(d)
            except OSError:
                continue
        return None

    # --- leitura --------------------------------------------------------
    @staticmethod
    def _read_milli(path: Path) -> float | None:
        try:
            return int(path.read_text().strip()) / 1000.0
        except (OSError, ValueError):
            return None

    def read_temps(self) -> Temps:
        pkg = None
        core = self._coretemp_hwmon()
        if core is not None:
            pkg = self._read_milli(core / "temp1_input")
        acer: list[float] = []
        hw = self._acer_hwmon()
        if hw is not None:
            for i in (1, 2, 3):
                v = self._read_milli(hw / f"temp{i}_input")
                if v is not None:
                    acer.append(v)
        return Temps(coretemp_pkg=pkg, acer=tuple(acer))

    def driver_version(self) -> str | None:
        try:
            return (self.feature_dir() / "version").read_text().strip()
        except (OSError, DriverNotLoaded):
            return None

    # --- escrita --------------------------------------------------------
    def write_fan_speed(self, cpu: int, gpu: int) -> None:
        """Escreve "cpu,gpu". Validação de faixa é feita em safety.py."""
        self.fan_speed_path().write_text(f"{cpu},{gpu}\n")
