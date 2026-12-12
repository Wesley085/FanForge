"""Regras de segurança. Ver docs/SEGURANCA.md.

Regras duras:
  0. A temperatura do CPU é EM RAJADAS (turbo): picos de 1 amostra a 90 °C com
     a máquina quase parada são normais (docs/EXPERIMENTOS.md). Por isso o limite
     usa a MEDIANA de 3 leituras (set_fans) e temperatura SUSTENTADA (watchdog),
     com um limite duro mais alto para emergência.
  1. A velocidade manual fica gravada no FIRMWARE (sobrevive a rmmod e reboot
     do módulo). Por isso o controlador envia "0,0" explícito ao iniciar e ao
     sair (atexit + SIGINT/SIGTERM).
  2. Se a temperatura estável do coretemp >= limit_c, recusa velocidades manuais e
     volta ao automático; se passar de hard_limit_c, intervém na hora.
  3. Todas as escritas passam por `FanController.set_fans`, que valida 0-100.
  4. O valor lido de `fan_speed` não é confiável; o estado "pedido" é guardado aqui.
"""

from __future__ import annotations

import atexit
import signal
import statistics
import threading
import time
from dataclasses import dataclass

from .sysfs import Sysfs

DEFAULT_LIMIT_C = 80.0
DEFAULT_HARD_LIMIT_C = 95.0  # crit do AN515-54 = 100 °C
DEFAULT_SUSTAIN_TICKS = 3  # ticks do watchdog (~6 s) acima do limite


class SafetyError(RuntimeError):
    pass


def _validate(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} deve ser inteiro de 0 a 100, recebido {value!r}")
    if not 0 <= value <= 100:
        raise ValueError(f"{name} fora da faixa 0-100: {value}")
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
    ) -> None:
        self.sysfs = sysfs
        self.limit_c = limit_c
        self.hard_limit_c = hard_limit_c
        self.sustain_ticks = sustain_ticks
        self.sample_delay = sample_delay
        self._streak = 0
        self.requested = Requested()
        self._lock = threading.Lock()
        self._installed = False

    # --- ciclo de vida --------------------------------------------------
    def start(self, install_handlers: bool = True) -> None:
        """Limpa qualquer velocidade manual herdada e registra a limpeza na saída."""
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
        except Exception:  # na saída não pode lançar
            pass

    # --- operações ------------------------------------------------------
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
            self.restore_auto()
            raise SafetyError(
                f"coretemp_pkg≈{pkg:.0f}°C (mediana) >= limite {self.limit_c:.0f}°C: "
                "mantido no automático"
            )
        with self._lock:
            self.sysfs.write_fan_speed(cpu, gpu)
            self.requested = Requested(cpu, gpu)

    def _stable_pkg(self) -> float | None:
        """Mediana de 3 leituras: ignora picos de turbo de uma única amostra."""
        vals = []
        for i in range(3):
            if i:
                time.sleep(self.sample_delay)
            v = self.sysfs.read_temps().coretemp_pkg
            if v is not None:
                vals.append(v)
        return statistics.median(vals) if vals else None

    def watchdog_tick(self) -> bool:
        """Chame periodicamente (~2 s). Retorna True se voltou ao automático.

        Intervém se (a) pkg >= hard_limit_c numa amostra, ou (b) pkg >= limit_c
        por `sustain_ticks` ticks seguidos. Picos isolados são ignorados.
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
            self.restore_auto()
            return True
        return False
