# HANDOFF: resuming the project in another session or account

Written on 2026-12-12 at the end of the session that created the project. Goal: anyone who opens this without the
chat history can continue.

## Origin

The owner has an **Acer Nitro AN515-54** dual-booting Zorin OS and Windows. On Windows they use NitroSense
(automatic / maximum / fixed speed). Linux had no control and no dashboard. They first asked for a survey of what
already existed, then for safe tests, and finally for an open-source project (to help other Nitro owners and to add
to their GitHub).

## Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Relationship with Linuwu-Sense | **A new project that uses the driver**, not a fork | The driver is third-party; we only consume its sysfs |
| Daemon | Python 3.11+, standard library only | Already installed, no build, easy to audit and package |
| Interface | Local web UI in Vue (+ Tailwind) | The owner's stack; no GTK/Qt |
| License | GPL-3.0-or-later | Compatible with the driver (GPLv3) |
| Name | `FanForge` (repo `Wesley085/FanForge`, package `fanforge`) | The owner's choice; "nitrolinux" was dropped because it contains Acer's "Nitro" trademark |
| Driver | Do NOT use `make install` | It adds a permanent blacklist of `acer_wmi` |
| Language | **English first, Portuguese supported** | Code, comments, commits and docs in English; messages in en/pt via `i18n.py`; README in en and pt-BR |

## Research (what existed)

Nothing confirmed for the AN515-54. Options evaluated: Linuwu-Sense / Div-Acer-Manager-Max (the only one that
worked), NBFC-Linux (an AN515-47 config is under discussion; needs a Windows boot first), in-kernel `acer-wmi`
patches (fan control in progress, model by model), predator-blue and AcerLinuxManager (inactive). Sources:
[Notebookcheck](https://www.notebookcheck.net/Unbloated-Alternatives-to-NitroSense-PredatorSense-Why-Acer-users-are-left-behind-Part-3.1223457.0.html),
[openSUSE AN515-47](https://forums.opensuse.org/t/fan-control-in-acer-nitro-5-an515-47-nbfc-linux/178749),
[Div-Linuwu-Sense](https://github.com/PXDiv/Div-Linuwu-Sense),
[LWN acer-wmi](https://lwn.net/Articles/1042293).

## Current state (v0.1)

- Daemon: `sysfs`, `safety`, `server`, `config`, `i18n`, CLI. 51 tests pass without hardware. The Vue panel exists in `web/` and is served by the daemon.
- Hardware validated: see `EXPERIMENTS.md`.
- Repository: `git@github.com:Wesley085/FanForge.git` (**private**), branch `main`. A local-only branch
  `backup/with-docs` holds the earlier history and can be deleted.
- Done and verified on the AN515-54: daemon, `hot_action`, the Vue panel, the systemd service (including `kill -9`
  handing the fans back to automatic), and the driver at boot (DKMS build, swap, and a reboot with both services
  enabled coming up by themselves).
- Only tested with a fake `modprobe`, not on the machine: the rollback to `acer_wmi` on a failed load, and a kernel
  update rebuilding the module through DKMS.
- Not done: calibrated curves, a `.deb` package, the upstream PR to Linuwu-Sense, Portuguese docs, a TTL for manual speeds.

## Reproducing the test environment

1. `git clone https://github.com/PXDiv/Div-Linuwu-Sense` and use commit **`a02ef398ea04c6a478a590e727683f831e6e08d8`**
   (2026-11-16, "add PHN16-72 back logo support"), the one tested here. Details in `DRIVER.md`.
2. Kernel headers installed (`/lib/modules/$(uname -r)/build`); `make all` (not `install`).
3. Load for the session only (see `DRIVER.md`) and run `experiments/fan-speed-test.sh` (it needs sudo).

## Pitfalls already found

- The value read from `fan_speed` is the driver's variable (always `0,0` after loading). The fan speed persists in the
  firmware after `rmmod`.
- The driver's RPM is fake (frozen). Do not display it.
- `dmesg` needs sudo on this system.
- `/sys/firmware/acpi/platform_profile` returns an I/O error; `platform_profile_choices` works.
- **Do not repeat the multi-thread CPU stress test without discussing it:** 12, 4 and 2 processes all gave ~92-93 C
  within 2 s even at fan 100 % (three aborts). It does not separate fan speeds. See the `ROADMAP.md` open decisions.
  Hypothesis: weak cooling on a 2019 laptop (paste/dust); compare with Windows before concluding.
- **Temperature comes in bursts:** the CPU shows single-sample spikes to 87-92 C even nearly idle (turbo, ~4 GHz),
  visible in the kernel's `coretemp` and not only in the driver's sensor. The 86 C that aborted experiment 5 was this.
  Limits therefore use a median / a sustained condition (`safety.py`, fixed after the bug was found during verification).
- The 80 C watchdog will conflict with heavy loads (the CPU sits at ~90 C even at fan 100 %): open decision in the roadmap.

## Suggested next steps

1. Validate `hot_action=max` on real hardware and decide whether it should become the default (`ROADMAP.md`, phase 2).
2. Calibrate at light/idle load only, or compare the same load on Windows/NitroSense.
3. Panel extras: GPU/CPU load, presets after calibration (the basic panel is done).
4. Exercise the driver rollback and a kernel update through DKMS on the real machine (the boot itself is verified).
5. Investigate `platform_profile` and `battery_limiter`.
6. PR to Linuwu-Sense adding the AN515-54 (`PR-UPSTREAM.md`).
7. Ask for reports from other models (`CONTRIBUTING.md`).

## Picking this up later

The context needed is in `CLAUDE.md`, this file and `docs/`. Read those three before acting; the original
conversation is not needed.
