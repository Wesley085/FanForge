# Roadmap

Legend: [x] done, [ ] pending, (?) open decision

## Phase 0 - Research and proof of concept (done)
- [x] Survey existing solutions (see `HANDOFF.md`)
- [x] Prove fan control on the AN515-54 through Linuwu-Sense (`EXPERIMENTS.md`)

## Phase 1 - Daemon and CLI (done, v0.1)
- [x] `sysfs`, `safety`, `server`, `config`, CLI and i18n; unit tests that run without hardware
- [x] English code and docs; Portuguese messages via `FANFORGE_LANG`
- [ ] Run `status` and `serve` against the real hardware (read-only first)
- [ ] TTL: expire a manual speed if the UI/client disappears
- [ ] `ExecStopPost=` in systemd sending `0,0`

## Phase 2 - Calibration (needs the hardware)
- [x] CPU stress with 12, 4 and 2 processes: always ~92 C within 2 s at fan 100 % (does not separate speeds; see `EXPERIMENTS.md`)
- (?) **How to calibrate curves then**: (a) minimal load (`WORKERS=1`), perhaps the only one that does not saturate;
  (b) calibrate only at light/idle load (quiet focus) with long samples; (c) run the same load on
  Windows/NitroSense; (d) hardware maintenance (thermal paste, cleaning) and repeat
- [x] **Thermal limit vs. heavy load:** at full load and fan 100 % the CPU sits at ~90 C, so the original watchdog
  (>= 80 C for ~6 s -> automatic) would fire in games and builds. Implemented as the `hot_action` option:
  `auto` (default, unchanged) or `max` (force 100 % and keep it, no flapping); the hard limit always returns to
  automatic.
- (?) Make `max` the default? Needs a check on real hardware first (what the BIOS automatic mode actually does at
  ~90 C), plus an optional hysteresis curve (restore the user's speed once the CPU cools)
- [ ] Understand the 87-92 C spikes at idle (compare with Windows/NitroSense; thermal paste)
- [ ] GPU (nvidia) stress and combined load
- [ ] Speeds below 40 % and behavior across suspend/hibernate
- [ ] Preset curves: Quiet, Balanced, Max (plus automatic)
- [ ] Investigate `platform_profile` (I/O error when reading) and `battery_limiter`

## Phase 3 - Web interface (Vue + Tailwind)
- [x] Scaffold in `web/` (Vite), English UI with Portuguese translation
- [x] Panel: temperatures (coretemp + driver), limits, current mode, short history
- [x] Controls: Automatic, Maximum, manual sliders; read-only without a token
- [x] Token handling: URL fragment printed by `fanforge serve`, never served; Origin check on writes
- [ ] Dashboard extras: CPU/GPU load (`nvidia-smi`, `/proc`), GPU temperature
- [ ] Presets (Quiet, Balanced): needs calibration first
- [ ] Confirmation when a manual speed is requested close to the limit

## Phase 4 - Installation
- [x] systemd service: `packaging/fanforge.service` plus `install.sh`/`uninstall.sh` (see `INSTALL.md`); hardened, hands the fans back to automatic on stop, token kept out of the journal (`fanforge url`)
- [x] Verify the service on the real machine (start, stop, kill -9, reboot with the driver at boot)
- [x] Loading the driver at boot: DKMS plus `fanforge-driver.service` (swap with rollback to `acer_wmi`, no global blacklist); see `DRIVER.md`
- [x] Verify the driver setup on the real machine: DKMS build and signing, swap, reboot with both services enabled
- [ ] Still unverified on the real machine: a forced failure exercising the rollback, and a kernel update rebuilding via DKMS
- [ ] `.deb` package / install script / AUR
- [ ] Run without root (group plus tmpfiles/udev)

## Phase 5 - Community
- [ ] PR to Linuwu-Sense adding the AN515-54 (`PR-UPSTREAM.md`)
- [ ] Collect reports from other Nitro models (`CONTRIBUTING.md`); compatibility table in the README
- [ ] Alternative backend for the in-kernel `acer-wmi` once the model is whitelisted
- [ ] Make the repository public (owner's decision; switch commit e-mails to the GitHub `noreply` address first)
- [ ] Portuguese (pt-BR) translations of the docs
