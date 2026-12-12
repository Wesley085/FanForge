# Driver: Linuwu-Sense without `make install`

FanForge depends on the [Linuwu-Sense](https://github.com/PXDiv/Div-Linuwu-Sense) kernel module (GPLv3, third-party).
Tested commit: **`a02ef398ea04c6a478a590e727683f831e6e08d8`**.

> **Do not use `make install`.** It adds a permanent `blacklist acer_wmi` (`/etc/modprobe.d/`), copies the `.ko` into
> `/lib/modules`, creates and enables a systemd service, creates the `linuwu_sense` group and rules in
> `/etc/tmpfiles.d/`. `make uninstall` reverts it, but we do not need any of that to test. The author's own warning:
> *"Use at your own risk"* (reverse-engineered from PredatorSense; low-level WMI methods not tested on every model).

## Requirements

Kernel headers (`/lib/modules/$(uname -r)/build`), `gcc`, `make`. Secure Boot **disabled** (or a signed module).
For the boot setup below also `dkms`. On Debian/Ubuntu/Zorin:
`sudo apt install dkms build-essential linux-headers-$(uname -r)`.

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

## Load at boot (DKMS, with rollback)

`packaging/install-driver.sh` sets the driver up so it survives kernel updates and loads at boot **without ever
blacklisting `acer_wmi`**:

- **DKMS** keeps a copy of the source (at the tested commit) in `/usr/src/linuwu-sense-a02ef39` and rebuilds the
  module for every new kernel.
- **`fanforge-driver.service`** runs `fanforge-driver load` at boot: it checks that the module exists for the running
  kernel, unloads `acer_wmi`, loads `linuwu_sense` and waits for `fan_speed` to appear. **If any step fails it puts
  `acer_wmi` back**, so the machine is never left without a WMI driver. Stopping the service hands the fans back to
  automatic and restores `acer_wmi` (not during shutdown).
- **`/etc/modprobe.d/fanforge-linuwu.conf`** has `options linuwu_sense nitro_v4=1` and a `blacklist linuwu_sense`.
  The blacklist is needed because the module claims the same WMI aliases as `acer_wmi`; it only stops udev from
  autoloading both at boot, while the service still loads it explicitly.

```bash
sudo packaging/install-driver.sh --source ~/src/Div-Linuwu-Sense   # DKMS build + files, nothing swapped yet
sudo systemctl start fanforge-driver                              # swap now (rolls back on failure)
sudo systemctl enable fanforge-driver                             # and at every boot
sudo fanforge-driver status
```

If you already loaded the module by hand, `systemctl start fanforge-driver` finds it loaded and does nothing. To see the
swap happen first undo it (`sudo rmmod linuwu_sense && sudo modprobe acer_wmi`). A hand-loaded module and the DKMS one
are different files; the DKMS one is what loads from the next boot on.

`--options "..."` changes the module options (the default `nitro_v4=1` is what the AN515-54 needs; other models may
need something else, see `CONTRIBUTING.md`). `sudo packaging/uninstall-driver.sh` removes everything and puts
`acer_wmi` back.

**Limits of the rollback.** It covers a module that is missing, fails to load or exposes no `fan_speed`. It cannot help
if loading the module crashes the kernel. Recovery: at the GRUB menu press `e` and add
`systemd.mask=fanforge-driver.service` to the `linux` line, or boot an older kernel. With Secure Boot **enabled**, an
unsigned DKMS module will not load (the setup was tested with it disabled).

## Pending in the kernel

Upstream `acer-wmi` patches add fan control through hwmon ([LWN](https://lwn.net/Articles/1042293)). If the AN515-54
gets whitelisted in mainline, the community driver is no longer needed and the daemon should support that path.
