# Installing FanForge as a service

This installs the daemon and the web interface under `/opt/fanforge` and registers a systemd service. It does
**not** touch the kernel driver and does **not** enable anything at boot unless you ask for it.

## Prerequisites

1. The Linuwu-Sense module loaded for this session, see [`DRIVER.md`](DRIVER.md). The driver is still loaded by hand,
   so the service is **skipped quietly while the module is absent** (`ConditionPathExists`), not failed.
2. Python 3.11 or newer.
3. The web interface built once: `cd web && npm install --ignore-scripts && npm run build`.

## Install

```bash
sudo packaging/install.sh
```

What it does: copies the daemon to `/opt/fanforge/lib`, the built interface to `/opt/fanforge/web`, installs
`/etc/systemd/system/fanforge.service` and a small `/usr/local/bin/fanforge` wrapper, and runs
`systemctl daemon-reload`. Run it again after updating the source to refresh the installed copy.

## Use

```bash
sudo systemctl start fanforge      # start now (the driver must be loaded)
sudo fanforge url                  # prints the interface address, with the token
sudo systemctl status fanforge
sudo journalctl -u fanforge -f     # logs
sudo systemctl stop fanforge       # also hands the fans back to automatic
```

Open the address printed by `sudo fanforge url`. It ends with `#token=...`; the token is regenerated every time the
service starts, so run the command again after a restart. The token is deliberately **not** written to the journal.

### Start at boot (optional)

```bash
sudo systemctl enable fanforge
```

Only useful once the driver is also loaded at boot (an open decision, see [`ROADMAP.md`](ROADMAP.md)). Until then
the unit starts at boot, finds no driver and is skipped; start it by hand after loading the module.

## Safety properties of the unit

- **Fans return to automatic on stop**, even if the daemon was killed: `ExecStopPost` runs `fanforge auto`.
  This closes the known limitation in [`SECURITY.md`](SECURITY.md) for `systemctl stop`/crash; it cannot help if the
  whole machine freezes.
- A missing driver (exit code 3) is not retried in a loop.
- The service is sandboxed: read-only filesystem except `/sys`, no home directory, no new privileges, a system call
  filter, only loopback networking and only the `CAP_DAC_OVERRIDE` capability. `systemd-analyze security` rates it
  2.0 OK. The API still binds `127.0.0.1` only.

## Uninstall

```bash
sudo packaging/uninstall.sh
```

Stops and disables the service (which sends `0,0` to the fans) and removes `/opt/fanforge`, the unit and the
wrapper. It never touches the kernel driver.

## Testing the installer without root

```bash
DESTDIR=/tmp/fanforge-root packaging/install.sh --no-systemctl
DESTDIR=/tmp/fanforge-root packaging/uninstall.sh --no-systemctl
```
