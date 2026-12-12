"""Daemon configuration (optional TOML file, stdlib `tomllib`)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from .i18n import t
from .safety import (
    DEFAULT_HARD_LIMIT_C,
    DEFAULT_HOT_ACTION,
    DEFAULT_LIMIT_C,
    DEFAULT_SUSTAIN_TICKS,
)


@dataclass
class Config:
    limit_c: float = DEFAULT_LIMIT_C
    hard_limit_c: float = DEFAULT_HARD_LIMIT_C
    sustain_ticks: int = DEFAULT_SUSTAIN_TICKS
    hot_action: str = DEFAULT_HOT_ACTION
    port: int = 8765
    poll_interval: float = 2.0
    token_file: str = "/run/fanforge/token"
    sysfs_root: str = "/"
    web_dir: str = ""  # built web interface; empty = web/dist next to the repository, if present

    @classmethod
    def load(cls, path: str | None) -> "Config":
        cfg = cls()
        if not path:
            return cfg
        data = tomllib.loads(Path(path).read_text())
        known = {f.name for f in fields(cls)}
        for key, value in data.items():
            if key not in known:
                raise ValueError(t("unknown_option", key=key))
            setattr(cfg, key, value)
        return cfg
