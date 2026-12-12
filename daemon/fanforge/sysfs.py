"""Access to the Linuwu-Sense and coretemp sysfs interfaces.

Every path starts from a configurable `root`, so tests can point at a fake tree
in a temporary directory and run without hardware.

Facts validated on the AN515-54:
  * `fan_speed` accepts "CPU,GPU" (0-100). "0,0" means automatic.
  * The value READ back from `fan_speed` is only an internal variable of the
    driver, not the real fan state. Never trust it.
  * `fan1_input`/`fan2_input` (RPM) are fake on this model, so they are not read.
"""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass
from pathlib import Path

from .i18n import t

MODULE_DIR = "sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"
FEATURE_DIRS = ("nitro_sense", "predator_sense")


class DriverNotLoaded(RuntimeError):
    """The linuwu_sense module is not loaded (or does not expose fan_speed)."""


@dataclass(frozen=True)
class Temps:
    coretemp_pkg: float | None  # degrees C, the kernel's reference sensor
    acer: tuple[float, ...]  # degrees C, extra sensors exposed by the driver


class Sysfs:
    def __init__(self, root: str | os.PathLike = "/") -> None:
        self.root = Path(root)

    # --- discovery ------------------------------------------------------
    def feature_dir(self) -> Path:
        base = self.root / MODULE_DIR
        for name in FEATURE_DIRS:
            candidate = base / name
            if (candidate / "fan_speed").exists():
                return candidate
        raise DriverNotLoaded(t("driver_not_loaded"))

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

    # --- reading --------------------------------------------------------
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

    # --- writing --------------------------------------------------------
    def write_fan_speed(self, cpu: int, gpu: int) -> None:
        """Write "cpu,gpu". Range validation lives in safety.py."""
        self.fan_speed_path().write_text(f"{cpu},{gpu}\n")
