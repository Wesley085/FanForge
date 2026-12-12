"""Safety rules. See docs/SECURITY.md.

Hard rules:
  0. CPU temperature comes in bursts (turbo): single-sample spikes to ~90 C while
     the machine is nearly idle are normal. So the limit uses the MEDIAN of 3
     readings (set_fans) and SUSTAINED temperature (watchdog), plus a higher
     hard limit for emergencies.
  1. A manual fan speed is stored in the FIRMWARE and survives module unload.
     So the controller sends an explicit "0,0" on start and on exit
     (atexit + SIGINT/SIGTERM).
  2. If the stable coretemp reading is >= limit_c, manual speeds are refused and
     the fans react according to `hot_action`: "auto" returns them to automatic
     (default), "max" forces 100% and keeps it there while the CPU stays hot.
     Above hard_limit_c it always returns to automatic at once.
  3. Every write goes through `FanController.set_fans`, which validates 0-100.
  4. The value read back from `fan_speed` is not reliable, so the requested
     state is tracked here.
"""

from __future__ import annotations

import atexit
import signal
import statistics
import threading
import time
from dataclasses import dataclass

from .i18n import t
from .sysfs import Sysfs

DEFAULT_LIMIT_C = 80.0
DEFAULT_HARD_LIMIT_C = 95.0  # the AN515-54 CPU reports crit = 100 C
DEFAULT_SUSTAIN_TICKS = 3  # watchdog ticks (~6 s) above the limit
HOT_ACTIONS = ("auto", "max")
DEFAULT_HOT_ACTION = "auto"


class SafetyError(RuntimeError):
    pass


def _validate(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(t("not_an_int", name=name, value=value))
    if not 0 <= value <= 100:
        raise ValueError(t("out_of_range", name=name, value=value))
    return value


@dataclass
class Requested:
    cpu: int = 0
    gpu: int = 0

    @property
    def is_auto(self) -> bool:
        return self.cpu == 0 and self.gpu == 0


class FanController:
    def __init__(
        self,
        sysfs: Sysfs,
        limit_c: float = DEFAULT_LIMIT_C,
        hard_limit_c: float = DEFAULT_HARD_LIMIT_C,
        sustain_ticks: int = DEFAULT_SUSTAIN_TICKS,
        sample_delay: float = 0.15,
        hot_action: str = DEFAULT_HOT_ACTION,
    ) -> None:
        if hot_action not in HOT_ACTIONS:
            raise ValueError(t("invalid_hot_action", value=hot_action))
        self.sysfs = sysfs
        self.hot_action = hot_action
        self.limit_c = limit_c
        self.hard_limit_c = hard_limit_c
        self.sustain_ticks = sustain_ticks
        self.sample_delay = sample_delay
        self._streak = 0
        self.requested = Requested()
        self._lock = threading.Lock()
        self._installed = False

    # --- lifecycle ------------------------------------------------------
    def start(self, install_handlers: bool = True) -> None:
        """Clear any inherited manual speed and register cleanup on exit."""
        self.restore_auto()
        if install_handlers and not self._installed:
            atexit.register(self._safe_restore)
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, self._on_signal)
            self._installed = True

    def _on_signal(self, signum, _frame) -> None:
        self._safe_restore()
        raise SystemExit(128 + signum)

    def _safe_restore(self) -> None:
        try:
            self.restore_auto()
        except Exception:  # must never raise during shutdown
            pass

    # --- operations -----------------------------------------------------
    def restore_auto(self) -> None:
        with self._lock:
            self.sysfs.write_fan_speed(0, 0)
            self.requested = Requested(0, 0)

    def set_fans(self, cpu, gpu) -> None:
        cpu = _validate("cpu", cpu)
        gpu = _validate("gpu", gpu)
        if cpu == 0 and gpu == 0:
            self.restore_auto()
            return
        pkg = self._stable_pkg()
        if pkg is not None and pkg >= self.limit_c:
            if self.hot_action == "max":
                self._force_max()
                raise SafetyError(t("too_hot_max", temp=pkg, limit=self.limit_c))
            self.restore_auto()
            raise SafetyError(t("too_hot", temp=pkg, limit=self.limit_c))
        with self._lock:
            self.sysfs.write_fan_speed(cpu, gpu)
            self.requested = Requested(cpu, gpu)

    def _force_max(self) -> None:
        with self._lock:
            self.sysfs.write_fan_speed(100, 100)
            self.requested = Requested(100, 100)

    def _stable_pkg(self) -> float | None:
        """Median of 3 readings: ignores single-sample turbo spikes."""
        vals = []
        for i in range(3):
            if i:
                time.sleep(self.sample_delay)
            v = self.sysfs.read_temps().coretemp_pkg
            if v is not None:
                vals.append(v)
        return statistics.median(vals) if vals else None

    def watchdog_tick(self) -> bool:
        """Call periodically (~2 s). Returns True if it reverted to automatic.

        Intervenes if (a) pkg >= hard_limit_c in one sample (always back to
        automatic), or (b) pkg >= limit_c for `sustain_ticks` consecutive ticks:
        then it returns to automatic, or with hot_action="max" forces 100% and
        leaves it there. Isolated spikes are ignored.
        """
        if self.requested.is_auto:
            self._streak = 0
            return False
        pkg = self.sysfs.read_temps().coretemp_pkg
        if pkg is None:
            return False
        if pkg >= self.hard_limit_c:
            self._streak = 0
            self.restore_auto()
            return True
        self._streak = self._streak + 1 if pkg >= self.limit_c else 0
        if self._streak >= self.sustain_ticks:
            self._streak = 0
            if self.hot_action == "max":
                if self.requested.cpu == 100 and self.requested.gpu == 100:
                    return False  # already at maximum: keep it, do not flap
                self._force_max()
                return True
            self.restore_auto()
            return True
        return False
