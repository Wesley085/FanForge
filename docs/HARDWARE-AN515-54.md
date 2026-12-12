# Reference hardware: Acer Nitro AN515-54

| Item | Value |
|---|---|
| DMI `sys_vendor` / `product_name` / `product_family` | `Acer` / `Nitro AN515-54` / `Nitro 5` |
| BIOS | V1.33 |
| CPU / chipset | Intel Coffee Lake (9th gen), Cannon Lake PCH |
| GPU | Intel UHD 630 + NVIDIA GTX 1650 Mobile/Max-Q (proprietary `nvidia` driver) |
| OS / kernel | Zorin OS 18.2, `7.0.0-44-generic` |
| Secure Boot | disabled (required to load the module unsigned) |
| Starting modules | stock `acer_wmi` loaded; no `platform_profile`, no fans in hwmon |

## What the kernel exposes without the driver

`hwmon`: `ACAD`, `BAT1`, `nvme`, `pch_cannonlake`, `coretemp` (hwmon4 on this machine), `iwlwifi_1`.
**No `fan*`/`pwm*` files**, which is why Linuwu-Sense is needed.

## WMI GUIDs present

Among the 22 exposed in `/sys/bus/wmi/devices/` are the ones Linuwu-Sense uses for gaming laptops:
`7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56` (gaming), `79772EC5-04B1-4BFD-843C-61E7F77B6CC9`,
`61EF69EA-865C-4BC3-A502-A0DEBA0CB531`, and the event GUID `676AA15E-6A47-4D9F-A2CC-1E6D18D14026`.
That was the first sign the driver had a chance of working.

## sysfs with Linuwu-Sense loaded

Base: `/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/`

- `nitro_sense/`: `fan_speed` (rw, `CPU,GPU` 0-100), `battery_limiter`, `battery_calibration`, `usb_charging`,
  `backlight_timeout`, `lcd_override`, `boot_animation_sound`, `version` (`25.701`).
- `hwmon/hwmonN/` (name `acer`): `fan1_input`, `fan2_input` (**fake RPM**), `temp1_input`..`temp3_input`
  (millidegrees C). `temp1` tracks the CPU (it matches `coretemp` under load); `temp2` and `temp3` did not react to a
  CPU load, and their exact meaning is not confirmed.
- `platform-profile`; choices in `/sys/firmware/acpi/platform_profile_choices`:
  `low-power quiet balanced balanced-performance performance`.
- Permissions: files are owned by root (0644), so writing requires root.

## Driver status for this model

The AN515-54 is **not** in Linuwu-Sense's DMI table (among others it lists AN515-46 and AN515-58). Without
`nitro_v4=1` (or `enable_all=1`) the driver falls back to `quirk_unknown`. With `nitro_v4=1` it works.
See `PR-UPSTREAM.md`.
