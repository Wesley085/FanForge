# Security

A badly controlled fan can overheat the laptop, and a root service with a local API can be abused. The project's rules:

## Thermal

1. **Limit**: a stable `coretemp_pkg` of `>= 80 C` (configurable) refuses manual speeds and returns the fans to
   automatic (`409` from the API). "Stable" means the **median of 3 readings**, because CPU temperature shows
   single-sample spikes to ~90 C even when idle (turbo; see `EXPERIMENTS.md`, experiment 8). The watchdog (2 s) returns
   to automatic if the temperature stays `>= 80 C` for **3 consecutive ticks (~6 s)**, or immediately above the
   **hard limit of 95 C**. Options `limit_c`, `hard_limit_c` and `sustain_ticks` are set in the TOML file.
   **`hot_action`** chooses the reaction to a sustained limit breach: `auto` (default) returns to automatic;
   `max` forces 100 % and keeps it there instead of flapping, which suits heavy loads where the CPU sits near the
   limit even at full fan speed. The hard limit always returns to automatic (the last resort is the BIOS). CLI:
   `--hot-action {auto,max}`.
2. **Automatic is always allowed**: `0,0` is never blocked.
3. **Explicit automatic on start and on exit** (`atexit`, SIGINT, SIGTERM). Reason: a manual speed **persists in the
   firmware**, even after the module is unloaded or the daemon dies.
4. **Never trust** the value read back from `fan_speed` or the RPM (both fake on this model); the "requested" state
   is tracked in the daemon.
5. **Known limitation:** if the process is killed with `SIGKILL` or the machine crashes, no cleanup runs. When run
   as the systemd service, `ExecStopPost=` sends `0,0` after any stop or crash of the daemon. Still planned: a TTL on
   manual speeds, for a frozen machine or a vanished client.
6. Prefer `fanforge set CPU GPU --for N`, which returns to automatic by itself.

## Local API

- Listens on `127.0.0.1` **only** (the server refuses any other bind).
- Validates the `Host` header (against DNS rebinding).
- Writes require a token (`X-FanForge-Token`), generated on every start and stored with mode `0600` in
  `/run/fanforge/token`. This stops a page open in the browser from sending commands (CSRF).
- Input is validated: integers from 0 to 100; the request body is capped at 1 KiB.
- **The token is never served.** `fanforge serve` prints an address with the token in the URL *fragment*
  (`http://127.0.0.1:8765/#token=...`); the fragment is never sent to the server, logs or `Referer`, and the UI keeps
  it in `sessionStorage` and removes it from the address bar. Without it the UI is read-only.
- Writes from a browser must also pass an **Origin check** (`invalid_origin`, 403).
- Static files carry `Content-Security-Policy` (`default-src 'self'`, no framing), `X-Content-Type-Options: nosniff` and
  `Referrer-Policy: no-referrer`; paths are resolved and confined to the web directory.
- The address with the token is printed to the daemon's output (journal when run as a service); treat that log as
  sensitive, like the token file.

## Driver

Third-party kernel module, not audited by this project, calling low-level WMI methods. Read the code before loading
it, use it for the current session only, and do not install it with `make install`. Details in `DRIVER.md`.

## The service

`packaging/fanforge.service` runs the daemon as root in a sandbox (read-only filesystem except `/sys`, no home, system
call filter, loopback only, `CAP_DAC_OVERRIDE` only; `systemd-analyze security` score 2.0). It starts with
`--no-print-token`, so the token never reaches the journal (which other users may read); `sudo fanforge url` reads it
from `/run/fanforge/token`. See `INSTALL.md`.

## Privileges

The daemon needs root only to write `fan_speed`. Future: a dedicated group plus tmpfiles/udev permissions so it can
run without root.

## Reporting a problem

Open an issue **without** logs that contain personal data. For vulnerabilities in the API or daemon, describe the
impact before publishing an exploit.
