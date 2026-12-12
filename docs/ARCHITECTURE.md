# Architecture

```
+---------------+  HTTP+JSON   +--------------------------+  sysfs   +--------------+  WMI   +---------+
| Vue UI (web/) | -----------> | Python daemon (root)     | -------> | Linuwu-Sense | -----> | BIOS/EC |
| browser       | 127.0.0.1    | safety, sysfs, server    |          | (kernel)     |        | (Acer)  |
+---------------+  + token     +--------------------------+          +--------------+        +---------+
                                   ^ reads coretemp (kernel hwmon)
```

## Components (`daemon/fanforge/`)

| Module | Responsibility |
|---|---|
| `sysfs.py` | Locates `nitro_sense/fan_speed`, the driver's hwmon and `coretemp`; reads temperatures; writes `CPU,GPU`. The root path is configurable, so it is testable without hardware. Raises `DriverNotLoaded` when the module is absent. |
| `safety.py` | `FanController`: the single write path (`set_fans`), validates 0-100, applies the limits, `restore_auto`, `watchdog_tick`, exit handlers. Tracks the **requested** state. |
| `server.py` | `ThreadingHTTPServer` on loopback; `GET /api/status`, `POST /api/fan`, `POST /api/auto`; token, `Host` and `Origin` checks; serves the built web UI (`web/dist`) with strict headers; watchdog thread. |
| `config.py` | Options from an optional TOML file (`limit_c`, `hard_limit_c`, `sustain_ticks`, `hot_action`, `port`, `poll_interval`, `token_file`, `sysfs_root`). |
| `i18n.py` | English/Portuguese message catalog (`FANFORGE_LANG`, then the locale). |
| `__main__.py` | CLI: `status`, `set`, `auto`, `serve`. Exit codes: 0 ok, 1 invalid input, 2 safety limit, 3 driver not loaded, 4 permission denied. |

## API

```
GET  /api/status  -> {"coretemp_pkg":57.0,"acer_temps":[59,57,66],"requested":{"cpu":0,"gpu":0},
                      "auto":true,"limit_c":80.0,"hard_limit_c":95.0,"driver_version":"25.701",
                      "writable":true}   (writable: is the X-FanForge-Token sent with the request accepted?)
POST /api/fan     {"cpu":60,"gpu":60}   (header X-FanForge-Token)  -> status | 400 | 403 | 409 | 503
POST /api/auto    {}                    (header X-FanForge-Token)  -> status
```

Errors are JSON: `{"error": "<code>", "message": "<localized text>"}`. Codes: `invalid_host`,
`invalid_token` (403), `invalid_input` (400), `too_hot` (409, blocked by the temperature limit),
`invalid_origin` (403), `driver_not_loaded` (503), `not_found` (404). A UI should translate by `error`, not by `message`.
There is deliberately **no RPM field**.

## Safety flow

```
start -> write 0,0 -> serve -> set_fans(cpu, gpu)
                                |- validate 0-100
                                |- median of 3 coretemp readings >= limit?  yes -> 0,0 (or 100,100 with hot_action=max) + 409
                                '- write cpu,gpu ; requested = (cpu, gpu)
watchdog (every 2 s): manual and coretemp >= limit for 3 ticks in a row? -> 0,0 (hot_action=auto) or 100,100 (hot_action=max, kept)
                       coretemp >= hard limit 95 C in one sample? -> 0,0
exit / SIGINT / SIGTERM -> 0,0
```

## Decisions and rationale

- **Python, standard library only**: no dependencies; easy to audit, package and run as root.
- **Requested state kept in the daemon**: the value read back from `fan_speed` does not reflect the hardware.
- **`coretemp` as the reference**: it is the kernel's sensor; the driver's are complementary. CPU temperature
  has turbo spikes, so limits use a median or a sustained condition, never a single sample.
- **No RPM**: the reading is fake on the AN515-54. Other models may report real RPM, so this may become a per-model flag.
- **Decoupled UI**: any front end (Vue, CLI, widget) talks only to the API.
- **English first, Portuguese supported**: messages come from `i18n.py`; API errors carry stable codes.

## Extensibility (other models)

`sysfs.py` already accepts both `nitro_sense` and `predator_sense`. To support the in-kernel path (the `pwm*`
hwmon files of a future `acer-wmi`), add an alternative backend with the same interface
(`read_temps`, `write_fan_speed`).
