# Experiments on the Nitro AN515-54 (2026-12-12)

Environment: Zorin OS 18.2, kernel `7.0.0-44-generic`, Secure Boot disabled, Linuwu-Sense commit `a02ef39` loaded
with `nitro_v4=1` for the current session only. Scripts: [`experiments/fan-speed-test.sh`](../experiments/fan-speed-test.sh)
and [`experiments/stress-test.sh`](../experiments/stress-test.sh). Data: `experiments/speed-test-*.log` and
`experiments/stress-test-*.{log,csv}`.

> The `.log` files are the raw, unedited output of the first runs, so they are in Portuguese (the scripts were
> translated to English afterwards). The CSVs only had their column/flag names translated (`nota`/`ABORTADO` ->
> `note`/`ABORTED`).

## Results summary

| # | Experiment | Result |
|---|---|---|
| 1 | Build the module (`make all`) | OK: builds on 7.0.0-44 (the BTF warning is harmless) |
| 2 | `rmmod acer_wmi` + `insmod linuwu_sense.ko nitro_v4=1` | OK: creates `nitro_sense/`, `hwmon/`, `platform-profile` |
| 3 | Read sensors | OK: 3 driver temps + `coretemp`; RPM exists but is fake |
| 4 | `fan_speed=100,100` (6 samples) | OK: audible; CPU 56-59 C; back to auto with `0,0` |
| 5 | Steps 40/60/80 % (3 s sampling) | Aborted at 40 %: `temp1` 56 -> 86 C (a turbo spike, see below) |
| 6 | Persistence: `100,100` -> `rmmod` -> `insmod` | Fans **stayed loud**; the driver reported `0,0` |
| 7 | Steps 40/60/80 % (1 s sampling, abort on `coretemp`) | OK: audible at every step; stable temps (61-67 C pkg) |
| 8 | 20 s sample in auto, machine nearly idle (daemon verification) | `coretemp_pkg` 60-62 C with **isolated spikes to 87-92 C**, CPU at ~4 GHz (turbo), load ~0.8 |
| 9 | CPU stress, 12 processes (all threads), fan 100 % | Aborted: pkg 61 -> 89 C in 2 s and ~90 C sustained; ~4100 -> ~2700 MHz |
| 10 | CPU stress, 4 processes, fan 100 % | Aborted: pkg 62 -> 92 C in 2 s, stable at 92 C; ~2700 MHz |
| 11 | CPU stress, 2 processes, fan 100 % | Aborted: pkg 62 -> 93 C in 2 s, stable at 92 C; 3200 -> 2700 MHz |
| 12 | `hot_action` check, phase 2 (`max`, mechanism) | PASS: with the limit exceeded, the request was refused and `fan_speed` became `100,100` |
| 13 | `hot_action` check, phase 3 (`max`, watchdog) | PASS: pkg 58 -> 90 C in 2 s under 2 workers; the watchdog fired on the 3rd tick (~6 s) and forced `100,100` |
| 14 | `hot_action` check, phase 1 (`auto`, control) | First run: script error, not a daemon bug (the test limit of 74 C came from a spiky 79 C baseline and the CPU had cooled to ~58 C, so 40 % was correctly accepted). Re-run with a fixed 30 C test limit: PASS, request refused and `fan_speed` stayed `0,0` |
| 15 | `hot_action` check, full re-run | PASS in all three phases; the watchdog again fired on the 3rd tick (~6 s) with the CPU at 89-92 C under 2 workers |

## Conclusions

- **Intermediate control works.** The BIOS honors 40/60/80/100 %, not just auto/max.
- **The speed persists in the firmware.** The value read from `fan_speed` is an internal variable of the driver
  (experiment 6). Writing `0,0` always sends the automatic command (`0x410009`, see `acer_set_fan_speed` in
  `src/linuwu_sense.c`); `100,100` sends `0x820009`.
- **RPM is fake.** In auto it stayed fixed at `5454/5263` for 15 s while the temperature varied; at maximum it read
  `6122/6122` on both fans. The daemon therefore does not expose RPM.
- **CPU temperature comes in bursts (turbo).** Even idle (load < 1), `coretemp_pkg` sits at 60-62 C and shows
  single-sample spikes of 87-92 C (experiment 8) with the CPU at ~4 GHz. The 86 C spike of experiment 5 was almost
  certainly this, **not a bad reading from the driver's sensor** as first assumed: the kernel's `coretemp` shows the
  same spikes. Design consequence: **no limit may use an instantaneous sample.** The daemon uses the median of 3
  readings (when setting a speed) and a ~6 s sustained condition (watchdog), with a hard limit of 95 C (CPU crit is
  100 C). See `SECURITY.md`.
- **Temperature reference = `coretemp`** (kernel hwmon); the driver's sensors (`temp1..3`) are complementary. At idle,
  going from 40 % to 80 % changes the temperature by only 1-2 C; the thermal effect only shows under load.
- **Open question:** 87-92 C spikes on an idle machine are high. It may be normal boost behavior for this mobile CPU in
  this chassis, but it is worth comparing against Windows/NitroSense (and checking the thermal paste) before concluding.

## `hot_action` check (2026-12-12)

`experiments/hot-action-test.py` drives the daemon's own `FanController` on the real sysfs with an artificially low
limit, so the "too hot" reaction can be exercised without a heavy load. Results (rows 12-15):

- **Mechanism (`max`)** works: a manual request while hot is refused and the fans go to 100 %.
- **Watchdog (`max`)** works: under a 2-process load the CPU went 58 -> 90 C in 2 s, the watchdog fired after three
  ticks (~6 s, as designed) and forced 100 %. The script then stopped the load and returned the fans to automatic.
- **Control (`auto`)** failed in the first run because of the script, not the daemon (see row 14). The script now
  uses a fixed 30 C limit for phases 1-2, and the re-run (row 15) passed all three phases.
- **Not measured:** what the fans sounded like in each phase (the RPM is fake, so listening is the only real
  confirmation), and what the BIOS automatic mode does at ~90 C. Both are needed before considering `max` as the
  default; `auto` stays the default for now.

## Experiment 7 data (summary)

Auto baseline: driver temps 61/58/67 C, coretemp_pkg 73 C (right after use), load1 0.81. During 40/60/80 %: driver
temps 57-64 / 56-58 / 66-68 C, coretemp_pkg 61-67 C, load1 0.64-0.81. Full log:
`experiments/speed-test-20261212-134936.log`.

## How to repeat

See `DRIVER.md` to load the module, then run:

```bash
sudo bash experiments/fan-speed-test.sh           # steps 40/60/80
sudo bash experiments/fan-speed-test.sh persist   # persistence
```

The script returns to automatic on any exit (`trap`) and aborts if `coretemp_pkg >= 80 C` on **2 consecutive
samples** (or `>= 95 C` on one). **Take notes by ear** on whether the noise changes: it is the only real confirmation,
since the RPM is fake. Use the report template in `CONTRIBUTING.md`.

## CPU stress tests

`experiments/stress-test.sh` runs CPU load (one process per worker) for 60 s at each step (100, 80, 60, 40 % and
automatic), cooling with fans at 100 % between steps so the comparison is fair. It writes a CSV
(`stress-test-*.csv`) and prints a summary (`summarize.py`: median `coretemp_pkg` over the last 20 s, maximum, and
MHz; MHz dropping at high temperature indicates throttling). A step aborts at `coretemp_pkg >= 90 C` for 3 consecutive
samples (or `>= 97 C` on one) and, after any abort, the **whole test ends**. CPU only; a GPU test is left for later.
The default load is now 2 processes (`WORKERS=N` to change it).

### Run 1 (2026-12-12 14:13): full load, aborted at the first step

12 processes (all threads), fans at **100 %**: `coretemp_pkg` 61 -> 89 C in 2 s and **88-90 C sustained**, driver
temp1 89-92 C, frequency ~2650-2700 MHz (versus ~4100 MHz at idle, about 35 % lower: thermal limiting). The script
aborted (90 C sustained limit) and returned to automatic. **Conclusion: at full load this chassis is already at its
thermal limit with the fan at maximum**; comparing 80/60/40 % at that load is neither useful nor safe. Implication for
the app: under heavy load (games, builds) the CPU sits at ~90 C **even at 100 %**, so a sustained 80 C limit that
"returns to automatic" will trigger in those cases (see `ROADMAP.md`, open decision). Data:
`experiments/stress-test-20261212-141305.csv`.

### Run 2 (2026-12-12 14:14): 4 processes, also aborted

Starting from 62 C with **only 4 processes** and fans at **100 %**: `coretemp_pkg` = **92 C within 2 s**, then stable at
92 C; driver temp1 = 92 C (**confirming that `temp1` is the CPU**, the same as `coretemp`); temp2 ~ 57-58 C and
temp3 ~ 66 C did not react. Frequency 2800 -> 2527 MHz. Aborted after 6 s. Data:
`experiments/stress-test-20261212-141454.csv`.

### Run 3 (2026-12-12 14:16): 2 processes, aborted the same way

With **2 processes** (out of 12 threads) and the fan at 100 %: 62 -> **93 C within 2 s**, stable at 92 C; frequency
3225 -> ~2650 MHz. Data: `experiments/stress-test-20261212-141628.csv`. The CPU's RAPL limits are **PL1 = 45 W /
PL2 = 56 W** (i7-9750H class).

**Pattern across the three runs:** with 12, 4 or 2 processes the result is practically the same (92-93 C within ~2 s,
then a plateau around 92 C with falling frequency). The temperature does not depend on the amount of load or on the fan
speed, which suggests a thermal limiter (EC/BIOS or PROCHOT) holding the CPU near 92 C, combined with a very fast
initial rise of the die. That is a typical signature of **poor thermal contact between die and heatsink** (dried
thermal paste), although this remains a hypothesis (the laptop is from 2019). To confirm: (a) run the same load on
Windows and compare; (b) clean the fans and replace the thermal paste.

**Decision:** stop trying to calibrate curves with CPU stress, since it does not separate the fan speeds. The
alternatives are in `ROADMAP.md`. Consequence for the project: under load the thermal ceiling is reached whatever the
fan does, so the value of manual control lies more in **quiet operation at light load** and in ramping up earlier than
in "cooling more".

## Pending

Calibration at light/idle load; speeds below 40 %; `platform_profile` (reading it gives an I/O error);
`battery_limiter`; effect of suspend/hibernate with a manual fan speed; comparison with Windows/NitroSense.
