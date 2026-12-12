# Driver: Linuwu-Sense without `make install`

FanForge depends on the [Linuwu-Sense](https://github.com/PXDiv/Div-Linuwu-Sense) kernel module (GPLv3, third-party).
Tested commit: **`a02ef398ea04c6a478a590e727683f831e6e08d8`**.

> **Do not use `make install`.** It adds a permanent `blacklist acer_wmi` (`/etc/modprobe.d/`), copies the `.ko` into
> `/lib/modules`, creates and enables a systemd service, creates the `linuwu_sense` group and rules in
> `/etc/tmpfiles.d/`. `make uninstall` reverts it, but we do not need any of that to test. The author's own warning:
> *"Use at your own risk"* (reverse-engineered from PredatorSense; low-level WMI methods not tested on every model).

## Requirements

Kernel headers (`/lib/modules/$(uname -r)/build`), `gcc`, `make`. Secure Boot **disabled** (or a signed module).

## Build (without installing)

```bash
git clone https://github.com/PXDiv/Div-Linuwu-Sense ~/src/Div-Linuwu-Sense
cd ~/src/Div-Linuwu-Sense && git checkout a02ef398ea04c6a478a590e727683f831e6e08d8
make all            # produces src/linuwu_sense.ko
```

Read the `Makefile` and `src/linuwu_sense.c` before loading: it is third-party kernel code.

## Load for the current session only (gone after a reboot)

```bash
sudo rmmod acer_wmi
sudo insmod src/linuwu_sense.ko nitro_v4=1
ls /sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/   # should list nitro_sense
```

Useful parameters: `nitro_v4=1` (required on the AN515-54), `enable_all=1` (turns everything on; riskier),
`predator_v4=1`.

## Undo

```bash
sudo rmmod linuwu_sense
sudo modprobe acer_wmi
```

If the fans stay loud after testing, the firmware kept the speed: load the module again and run
`sudo python3 -m fanforge auto` (or `echo 0,0 | sudo tee .../nitro_sense/fan_speed`).

## Load at boot (pending)

Open decision (see `ROADMAP.md`): DKMS plus a minimal `modprobe.d`, or a systemd unit that runs
`rmmod acer_wmi && insmod`. Avoid a global blacklist if possible. The FanForge service (`INSTALL.md`) does **not**
load the driver: it is skipped while the module is absent. `packaging/modprobe.d.example` is an uninstalled example.

## Pending in the kernel

Upstream `acer-wmi` patches add fan control through hwmon ([LWN](https://lwn.net/Articles/1042293)). If the AN515-54
gets whitelisted in mainline, the community driver is no longer needed and the daemon should support that path.
