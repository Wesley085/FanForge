#!/usr/bin/env python3
"""Real-hardware check of the `hot_action` option (Acer Nitro AN515-54 + Linuwu-Sense).

Run as root, with the linuwu_sense module loaded and the laptop plugged in:

    sudo python3 experiments/hot-action-test.py

It uses FanForge's own FanController against the real sysfs, with an artificially LOW
temperature limit so the "too hot" reaction triggers without needing a heavy load.

Phases (listen to the fans during each one):
  1. hot_action=auto: a manual request while "hot" must leave the fans in automatic.   [control]
  2. hot_action=max:  the same request must force the fans to 100 %.                  [mechanism]
     (phases 1-2 use a fixed test limit of 30 C, so they are "hot" whatever the CPU does)
  3. hot_action=max with the watchdog: request 40 % while cool, then run a short CPU
     load; the watchdog must raise the fans to 100 % after ~6 s above the limit.       [watchdog]

Safety: every phase ends by returning the fans to automatic; the load is capped
(--load-seconds, default 30) and stops as soon as the fans are forced to 100 % or the CPU
stays >= 94 C; the hard limit (95 C) always returns to automatic; any exit (Ctrl+C, error)
stops the load, cools for 10 s at 100 % and restores automatic mode.
"""

import argparse
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "daemon"))

from fanforge.safety import FanController, SafetyError  # noqa: E402
from fanforge.sysfs import Sysfs  # noqa: E402

STOP_C = 94  # stop the load if the CPU stays at/above this for 2 consecutive samples
# Phases 1-2 use a limit far below any real temperature, so "too hot" is guaranteed
# regardless of how the CPU bursts and cools between measurements.
TEST_LIMIT_C = 30


class Test:
    def __init__(self, args):
        self.args = args
        self.sysfs = Sysfs(args.sysfs_root)
        self.load = []
        self.results = []

    # --- helpers --------------------------------------------------------
    def pause(self, seconds):
        time.sleep(seconds * self.args.pause)

    def pkg(self):
        return self.sysfs.read_temps().coretemp_pkg

    def median_pkg(self, n=5):
        vals = []
        for _ in range(n):
            vals.append(self.pkg())
            self.pause(0.3)
        return statistics.median(vals)

    def written(self):
        return self.sysfs.fan_speed_path().read_text().strip()

    def say(self, text=""):
        print(text, flush=True)

    def record(self, name, ok, detail):
        self.results.append((name, ok, detail))
        self.say(f"  -> {'PASS' if ok else 'FAIL'}: {detail}")

    def start_load(self):
        for _ in range(self.args.workers):
            self.load.append(
                subprocess.Popen(
                    ["nice", "-n", "10", sys.executable, "-c", "while True: pass"]
                )
            )

    def stop_load(self):
        for p in self.load:
            p.terminate()
        for p in self.load:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        self.load = []

    def controller(self, hot_action, limit):
        return FanController(
            self.sysfs, limit_c=limit, hot_action=hot_action, sample_delay=0.15
        )

    # --- phases ---------------------------------------------------------
    def phase1(self, base):
        self.say("\n== Phase 1: hot_action=auto (control) ==")
        limit = TEST_LIMIT_C
        ctl = self.controller("auto", limit)
        ctl.restore_auto()
        self.say(f"  coretemp_pkg ~{base:.0f} C, test limit {limit} C (always 'hot')")
        try:
            ctl.set_fans(40, 40)
            self.record("auto", False, "set_fans(40,40) was accepted while hot")
        except SafetyError as e:
            self.say(f"  refused: {e}")
            self.pause(3)
            self.record("auto", self.written() == "0,0", f"fan_speed={self.written()} (expected 0,0)")
            self.say("  LISTEN: the fans should NOT have changed.")
        ctl.restore_auto()

    def phase2(self, base):
        self.say("\n== Phase 2: hot_action=max (mechanism) ==")
        limit = TEST_LIMIT_C
        ctl = self.controller("max", limit)
        ctl.restore_auto()
        self.say(f"  coretemp_pkg ~{base:.0f} C, test limit {limit} C (always 'hot')")
        try:
            ctl.set_fans(40, 40)
            self.record("max", False, "set_fans(40,40) was accepted while hot")
        except SafetyError as e:
            self.say(f"  refused: {e}")
            self.pause(8)
            self.record("max", self.written() == "100,100", f"fan_speed={self.written()} (expected 100,100)")
            self.say("  LISTEN: the fans should speed up to maximum now.")
        ctl.restore_auto()
        self.pause(6)

    def phase3(self, base):
        self.say("\n== Phase 3: hot_action=max with the watchdog (needs a short CPU load) ==")
        limit = min(base + 5, 82)
        if base >= limit - 3:
            self.record("watchdog", True, f"skipped: CPU already too warm ({base:.0f} C)")
            return
        ctl = self.controller("max", limit)
        ctl.restore_auto()
        ctl.set_fans(40, 40)
        self.say(f"  limit {limit:.0f} C; requested 40,40 -> fan_speed={self.written()}")
        self.say(f"  starting {self.args.workers} CPU worker(s) for up to {self.args.load_seconds}s ...")
        self.start_load()
        forced_at = None
        hot_samples = 0
        t0 = time.time()
        try:
            while (time.time() - t0) < self.args.load_seconds * (1 if self.args.pause else 0):
                self.pause(2)
                p = self.pkg()
                fired = ctl.watchdog_tick()
                el = time.time() - t0
                self.say(f"  t={el:4.0f}s pkg={p:.0f}C requested={ctl.requested.cpu},{ctl.requested.gpu} fan_speed={self.written()}")
                if fired and forced_at is None:
                    forced_at = el
                    self.say("  watchdog fired -> stopping the load")
                    break
                hot_samples = hot_samples + 1 if p >= STOP_C else 0
                if hot_samples >= 2:
                    self.say(f"  CPU >= {STOP_C} C: stopping the load for safety")
                    break
        finally:
            self.stop_load()
        if forced_at is not None:
            self.record("watchdog", self.written() == "100,100",
                        f"fans forced to 100 % after {forced_at:.0f}s (expected ~6-12 s)")
            self.say("  LISTEN: the fans should have ramped up to maximum.")
        else:
            self.record("watchdog", False, "the watchdog did not fire within the load window")
        self.pause(12)  # cool with the fans at maximum
        ctl.restore_auto()

    # --- run ------------------------------------------------------------
    def run(self):
        self.say("hot_action test: keep your hands off the keyboard and listen to the fans.")
        base = self.median_pkg()
        self.say(f"baseline coretemp_pkg ~{base:.0f} C")
        ctl = self.controller("auto", 80)
        try:
            ctl.restore_auto()
            self.pause(2)
            self.phase1(base)
            self.phase2(self.median_pkg())
            self.phase3(self.median_pkg())
        finally:
            self.stop_load()
            try:
                self.sysfs.write_fan_speed(100, 100)
                self.say("\ncooling for 10 s with the fans at 100 % ...")
                self.pause(10)
            finally:
                self.sysfs.write_fan_speed(0, 0)
                self.say(f"returned to automatic -> fan_speed={self.written()}")
        self.say("\n== Summary ==")
        for name, ok, detail in self.results:
            self.say(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        return 0 if all(ok for _, ok, _ in self.results) else 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sysfs-root", default="/", help="sysfs root (for dry runs against a fake tree)")
    p.add_argument("--workers", type=int, default=2, help="CPU load processes in phase 3")
    p.add_argument("--load-seconds", type=int, default=30, help="max duration of the phase 3 load")
    p.add_argument("--pause", type=float, default=1.0, help="time scale for waits (use 0.1 for dry runs)")
    args = p.parse_args()
    try:
        return Test(args).run()
    except KeyboardInterrupt:
        print("\ninterrupted", flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
