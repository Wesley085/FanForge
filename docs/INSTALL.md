# Installing FanForge as a service

This installs the daemon and the web interface under `/opt/fanforge` and registers a systemd service. It does
**not** touch the kernel driver and does **not** enable anything at boot unless you ask for it.

## Prerequisites

1. The Linuwu-Sense module loaded, see [`DRIVER.md`](DRIVER.md): by hand for this session, or at boot with
   `packaging/install-driver.sh` (DKMS, with rollback to `acer_wmi`). While the module is absent the service is
   **skipped quietly** (`ConditionPathExists`), not failed. If the driver setup is installed, starting `fanforge` also
   starts `fanforge-driver` first.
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

Open the address printed by `sudo fanforge url` (it waits a few seconds if the service is still starting). It ends
with `#token=...`. The token is deliberately **not** written to the journal.

The token lasts until the next **boot**: restarting or crashing the service keeps it, so open pages keep working. After
a reboot the panel shows "Session expired" with the command to run; paste the new address in the same tab or open
it in a new one. A browser remembers the token, so a new tab without `#token=...` works while it is valid.

### Start at boot (optional)

```bash
sudo systemctl enable fanforge
```

Pair it with `sudo systemctl enable fanforge-driver` (see [`DRIVER.md`](DRIVER.md)) so the driver is loaded at boot
too. Without the driver setup, the unit starts at boot, finds no driver and is skipped; start it by hand after
loading the module.

## Updating

After pulling new code, rebuild the panel if `web/` changed, reinstall and restart (the installed copy under
`/opt/fanforge` does not follow the repository by itself):

```bash
(cd web && npm run build) && sudo packaging/install.sh && sudo systemctl restart fanforge
```

## Troubleshooting

| What you see | What it means and what to do |
|---|---|
| The panel says **Session expired** | The daemon no longer accepts the token this page holds (usually after a reboot). Run `sudo fanforge url` and open the address, in this tab or a new one. |
| The panel says **Read-only** | This browser has no token yet. Same fix: `sudo fanforge url`. |
| `sudo fanforge url`: "no token file" | The service is not running. `sudo systemctl status fanforge`: if it says a condition was not met, the driver is not loaded, see below. |
| `systemctl status fanforge` shows **"Condition ... was not met"** | The Linuwu-Sense module is not loaded, so the unit was skipped on purpose. `sudo systemctl start fanforge-driver` (if the driver setup is installed) or load it by hand ([`DRIVER.md`](DRIVER.md)). |
| The panel says the daemon is **not reachable** | The service is stopped or still starting. Check `sudo systemctl status fanforge` and `sudo journalctl -u fanforge -n 30`. |
| "cannot listen on 127.0.0.1:8765" (journal or terminal) | Another FanForge already holds the port: a `fanforge serve` started by hand while the service runs, or the reverse. Stop the one you do not want (Ctrl+C, or `systemctl stop fanforge`). The second one never touches the fans. |
| The fans stay loud after testing | A manual speed stays in the firmware. `sudo fanforge auto`. |
| The panel keeps returning to Automatic | The CPU stayed above the limit (80 C) for about 6 s. By design; see `hot_action` in [`SECURITY.md`](SECURITY.md). |
| Something is wrong at boot | Add `systemd.mask=fanforge-driver.service` to the kernel command line (GRUB: press `e`), or see the recovery notes in [`DRIVER.md`](DRIVER.md). |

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
