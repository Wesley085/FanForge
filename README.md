<p align="center">
  <img src="branding/logo.png" alt="FanForge" width="420">
</p>

# FanForge

Fan control and monitoring for **Acer Nitro** laptops on Linux — an open-source alternative to NitroSense.

English | [Português (pt-BR)](README.pt-BR.md)

<p align="center">
  <img src="docs/img/panel.png" alt="The FanForge web panel: CPU temperature gauge, fan mode and custom speed controls, temperature history" width="820">
</p>
<p align="center"><sub>The web panel (sample data).</sub></p>

> **Status: experimental (v0.1).** Validated on a single model, the **Nitro AN515-54**
> (Zorin OS 18, kernel 7.0). Use at your own risk.

## Why

Linux has no NitroSense. On many Nitro laptops the fans are left to the BIOS's automatic
mode, and there is no way to see thermals or change fan behavior without rebooting into Windows.

## How it works

FanForge is **not a kernel driver and not a fork**. It is a separate program that talks to the
community [Linuwu-Sense](https://github.com/PXDiv/Div-Linuwu-Sense) kernel module (GPL-3.0,
third-party) through sysfs:

```
 web UI (Vue) --HTTP 127.0.0.1--> Python daemon --sysfs--> Linuwu-Sense --WMI--> BIOS/EC
```

- `daemon/` — reads sensors, enforces safety rules and controls the fans. Python 3.11+, standard library only.
- `web/` — local web interface (Vue 3 + Vite + Tailwind), served by the daemon; see `web/README.md`.
- The kernel module is installed separately. FanForge does not use its `make install`.

## Status

| Feature | State |
|---|---|
| Load the driver on the AN515-54 | Works (with `nitro_v4=1`) |
| Driver at boot (DKMS, rolls back to `acer_wmi` on failure) | Works (verified on the AN515-54: both services come up by themselves after a reboot); a kernel update rebuilding the module is still to be confirmed |
| Automatic / intermediate / maximum fan speed | Works (40, 60, 80, 100 % verified by ear) |
| Return to automatic | Works (an explicit `0,0` must be sent; also done when the service stops or is killed) |
| Temperature readings | Works (`coretemp` as reference, plus the driver's sensors) |
| Web panel (gauge, modes, custom speed, history) | Works |
| systemd service | Works (verified on the AN515-54) |
| Fan RPM | Not usable: the driver's value is fake on this model |
| Fan curves and presets (Quiet, Balanced) | Planned: needs calibration first |

## Requirements

- An Acer Nitro laptop supported by Linuwu-Sense (see [Supported hardware](#supported-hardware))
- Linux with kernel headers installed, and Secure Boot disabled (or a signed module)
- Python 3.11 or newer
- Root, for writing fan speeds (reading is unprivileged)
- For the quick start below: `dkms` and a current Node.js (Node only to build the panel once; tested with 24)

## Installation

### Quick start: service and driver at boot

On Debian/Ubuntu/Zorin, first: `sudo apt install dkms build-essential linux-headers-$(uname -r)`.
Run the rest from the repository root.

```bash
# 1. the driver source, at the commit FanForge was tested with (DKMS builds it; never run its `make install`)
git clone https://github.com/PXDiv/Div-Linuwu-Sense ~/src/Div-Linuwu-Sense
git -C ~/src/Div-Linuwu-Sense checkout a02ef398ea04c6a478a590e727683f831e6e08d8

# 2. the web panel (once)
(cd web && npm install --ignore-scripts && npm run build)

# 3. the driver through DKMS, then the service
sudo packaging/install-driver.sh --source ~/src/Div-Linuwu-Sense
sudo packaging/install.sh

# 4. start it (this also swaps acer_wmi for the driver, and rolls back if that fails) and get the panel address
sudo systemctl start fanforge
sudo fanforge url
```

Open the address that `fanforge url` prints. To start both at every boot:
`sudo systemctl enable fanforge-driver fanforge`. To remove everything: `sudo packaging/uninstall.sh` and
`sudo packaging/uninstall-driver.sh`. More detail and a troubleshooting list:
[docs/INSTALL.md](docs/INSTALL.md) and [docs/DRIVER.md](docs/DRIVER.md).

### Try it without installing anything

FanForge needs the Linuwu-Sense module loaded. Build it without installing and load it for the
current session only:

```bash
git clone https://github.com/PXDiv/Div-Linuwu-Sense ~/src/Div-Linuwu-Sense
cd ~/src/Div-Linuwu-Sense
git checkout a02ef398ea04c6a478a590e727683f831e6e08d8   # the commit FanForge was tested with
make all                                                # build only, do NOT run `make install`

sudo rmmod acer_wmi
sudo insmod src/linuwu_sense.ko nitro_v4=1
```

To undo it at any time:

```bash
sudo rmmod linuwu_sense && sudo modprobe acer_wmi
```

Read the driver's source before loading it: it is third-party kernel code that calls low-level
WMI methods. `make install` adds a permanent `blacklist acer_wmi`, a systemd unit and a group,
which is why it is avoided here.

## Usage

```bash
cd daemon
python3 -m fanforge status                       # temperatures and state (read-only, no root)
sudo python3 -m fanforge set 60 60 --for 30      # 60 % for 30 s, then back to automatic
sudo python3 -m fanforge auto                    # force automatic mode
sudo python3 -m fanforge serve                   # local API and web panel on 127.0.0.1:8765
```

### The web panel

`serve` prints the panel address itself. When FanForge runs as the service, run `sudo fanforge url` instead. The
address ends with `#token=...`: the token is what allows changes, it stays in the URL fragment (never sent to the
server) and in your browser, and lasts until the next reboot. Without it the panel is read-only, and it tells you
when it needs a new address.

> A manual speed is stored in the **firmware** and survives unloading the module. Prefer
> `--for N`, and always finish with `auto`. The daemon (`serve`) restores automatic mode by
> itself on start and on exit.

Messages are in English by default and in Portuguese when `FANFORGE_LANG=pt` (or the system
locale is `pt_*`).

### API

| Method | Path | Notes |
|---|---|---|
| `GET` | `/api/status` | temperatures, requested speed, limits, driver version |
| `POST` | `/api/fan` | `{"cpu": 0-100, "gpu": 0-100}`; requires the token |
| `POST` | `/api/auto` | back to automatic; requires the token |

Writes require the `X-FanForge-Token` header (the token is written to `/run/fanforge/token`
with mode `0600`). `GET /api/status` also reports `writable`: whether the token sent with the request is accepted.
Errors are JSON: `{"error": "<code>", "message": "<text>"}`.

## Safety

- The CPU temperature comes in short bursts (turbo): single-sample spikes to ~90 °C are normal
  even when idle. Limits therefore use a **median of 3 readings**, and the watchdog needs the
  temperature to stay above the limit for ~6 s.
- Above **80 °C** (stable) manual speeds are refused and the fans return to automatic;
  above **95 °C** it intervenes immediately. Both are configurable, and `--hot-action max` forces 100 % instead
  of returning to automatic (useful for heavy loads).
- Automatic (`0,0`) is always allowed and is sent explicitly on start and on exit.
- The API listens on loopback only, validates the `Host` header and requires a token for writes.
- Never trust the RPM or the value read back from `fan_speed` on this model.

## Supported hardware

| Model | Status |
|---|---|
| Acer Nitro AN515-54 | Tested: fan control and temperatures work |
| Other Nitro / Predator models | Unknown. Reports are welcome |

If you try FanForge on another model, please open an issue with the model name
(`cat /sys/class/dmi/id/product_name`), BIOS version, kernel, whether `nitro_sense/` appeared,
and what you heard when setting `100,100`, `60,60` and `0,0`.

## Development

```bash
cd daemon
PYTHONPATH=.:tests python3 -m unittest discover -s tests -v   # runs without hardware
```

Tests use a fake sysfs tree in a temporary directory (`tests/fakesys.py`).

```
daemon/fanforge/   sysfs access, safety rules, HTTP API, CLI, config, i18n
daemon/tests/      unit tests with a fake sysfs
experiments/       fan-speed and stress test scripts, and the recorded runs
packaging/         systemd unit, installer and driver-at-boot setup (see docs/INSTALL.md, docs/DRIVER.md)
web/               Vue interface (built into web/dist)
branding/          logo and icon sources; `python3 branding/make_icons.py` regenerates them
```

The scripts in `experiments/` change fan speeds and (for the stress test) load the CPU. Read the
header of each script before running it. The `.log` files from the first runs are the raw,
unedited output and are in Portuguese.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): components, API, safety flow
- [Security](docs/SECURITY.md): thermal and API safety rules
- [Driver setup](docs/DRIVER.md): building and loading Linuwu-Sense without `make install`, and at boot with DKMS
- [Installing as a service](docs/INSTALL.md): systemd unit, installer, updating, troubleshooting
- [Reference hardware](docs/HARDWARE-AN515-54.md): the AN515-54 and its sysfs interface
- [Experiments](docs/EXPERIMENTS.md): what was measured and what it means
- [Roadmap](docs/ROADMAP.md) and [upstream PR draft](docs/PR-UPSTREAM.md)
- [Contributing](CONTRIBUTING.md) and [handoff notes](docs/HANDOFF.md)
- [Third-party software and licenses](THIRD-PARTY.md)

## Disclaimer

FanForge is an independent, unofficial project with no affiliation with Acer. "Acer", "Nitro",
"NitroSense" and "Predator" are trademarks of their respective owners and are used only to
indicate compatibility. The project contains no code, images or other material from Acer.
Use it at your own risk.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
