"""Cria uma árvore sysfs falsa para testes sem hardware."""

from __future__ import annotations

from pathlib import Path

from fanforge.sysfs import MODULE_DIR


def make_fake_sysfs(root: Path, pkg_c: int = 55, driver: bool = True) -> Path:
    core = root / "sys/class/hwmon/hwmon4"
    core.mkdir(parents=True)
    (core / "name").write_text("coretemp\n")
    (core / "temp1_input").write_text(f"{pkg_c * 1000}\n")
    if driver:
        base = root / MODULE_DIR
        nitro = base / "nitro_sense"
        nitro.mkdir(parents=True)
        (nitro / "fan_speed").write_text("0,0\n")
        (nitro / "version").write_text("25.701\n")
        hw = base / "hwmon/hwmon6"
        hw.mkdir(parents=True)
        for i, t in enumerate((58, 56, 66), start=1):
            (hw / f"temp{i}_input").write_text(f"{t * 1000}\n")
    return root


def set_pkg(root: Path, pkg_c: int) -> None:
    (root / "sys/class/hwmon/hwmon4/temp1_input").write_text(f"{pkg_c * 1000}\n")


def fan_file(root: Path) -> str:
    return (root / MODULE_DIR / "nitro_sense/fan_speed").read_text().strip()
