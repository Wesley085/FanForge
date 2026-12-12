# CLAUDE.md: FanForge

Context for agents (Claude Code, etc.) continuing this project, including from another account. Also read
`docs/HANDOFF.md`.

## What it is

A Python daemon (standard library) plus a future Vue UI to control the fans of Acer Nitro laptops on Linux, using the
**Linuwu-Sense** module (third-party, GPLv3) through sysfs. A new project, **not a fork**. Validated target: Nitro
AN515-54, Zorin OS 18, kernel 7.0.

## Hard rules (do not break)

1. **Never run Linuwu-Sense's `make install`** (permanent blacklist of `acer_wmi`, service and group). For boot-time
   loading use `packaging/install-driver.sh` (DKMS + rollback), run by the user with sudo. Otherwise load it for the
   session only: `sudo rmmod acer_wmi && sudo insmod linuwu_sense.ko nitro_v4=1`. Undo:
   `sudo rmmod linuwu_sense; sudo modprobe acer_wmi`.
2. **A manual speed persists in the firmware.** Always send an explicit `0,0` back (start, exit, error). The value read
   from `fan_speed` is NOT the real state.
3. **Limit:** refuse manual speeds and return to automatic if the **stable** `coretemp_pkg` (median of 3) is `>= 80 C`;
   the watchdog needs ~6 s sustained or `>= 95 C`. What happens when hot is the `hot_action` option (`auto` default, or `max` = force 100 %); the hard limit always returns to automatic. **Never use an instantaneous sample**: turbo spikes to 90 C on an
   idle machine are normal. Automatic (`0,0`) is always allowed.
4. **Do not use RPM** (`fan1_input`/`fan2_input` are fake on this model). Use temperature plus the requested value.
5. Ask for confirmation before stress tests or low speeds (< 40 %). For hardware write tests, start at 100 % (the safe
   side) and use a `trap` to return to automatic.
6. The API is loopback only; writes need the token plus the Host check. Do not relax that.

## Commands

```bash
cd daemon
PYTHONPATH=.:tests python3 -m unittest discover -s tests -v   # 51 tests, no hardware needed
python3 -m fanforge status                                    # real read (no root)
python3 -m fanforge --sysfs-root /fake/path status            # against a fake sysfs
bash -n ../experiments/fan-speed-test.sh                      # syntax of the test scripts
bash ../packaging/driver/test-fanforge-driver.sh            # driver swap/rollback, fake modprobe
FANFORGE_LANG=pt python3 -m fanforge status                   # Portuguese messages
```

## Code map (`daemon/fanforge/`)

- `sysfs.py`: paths and read/write; configurable root (tests).
- `safety.py`: `FanController`: 0-100 validation, limits, `restore_auto`, watchdog, exit handlers.
- `server.py`: local HTTP (`/api/status`, `/api/fan`, `/api/auto`), token, Host check, stable error codes.
- `packaging/driver/`: the boot-time driver swap (`fanforge-driver` script with rollback to `acer_wmi`, its unit, `dkms.conf`), installed by `packaging/install-driver.sh`. Test the script with `bash packaging/driver/test-fanforge-driver.sh` (fake modprobe, no root). Never blacklist `acer_wmi`; the only blacklist is of `linuwu_sense`'s autoload, and the rollback must keep working.
- `packaging/`: the systemd unit and `install.sh`/`uninstall.sh` (see `docs/INSTALL.md`). Test the installer with `DESTDIR=<tmp> ... --no-systemctl`; never run it for the user (it needs sudo). The unit must keep `ExecStopPost` (fans back to automatic) and `--no-print-token`.
- `config.py`: optional TOML. `i18n.py`: en/pt catalog. `__main__.py`: CLI.
- `web/`: Vue 3 + Vite + Tailwind panel, served by the daemon from `web/dist`. Build: `cd web && npm install --ignore-scripts && npm run build`. The token travels only in the URL fragment printed by `fanforge serve` / `fanforge url`; never add an endpoint that returns it. It is reused for the whole boot (`make_token`), `/api/status` reports `writable`, and the UI shows read-only / session-expired states.
- `tests/`: `unittest` plus `fakesys.py` (a fake sysfs tree). Catalog parity is tested.

## Conventions

- **English first, Portuguese supported.** Code, comments, docs and commit messages are in English. User-facing
  messages go through `i18n.t()` (add every key to both `en` and `pt`; a test enforces parity). The README exists in
  English and pt-BR.
- No external dependencies in the daemon (deliberate: easy to package and audit).
- Do not commit logs or data with personal paths (`/home/...`) or e-mail addresses.

## State and next steps

See `docs/HANDOFF.md` and `docs/ROADMAP.md`.
