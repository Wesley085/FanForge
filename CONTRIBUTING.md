# Contributing

Thanks for helping! The most valuable contribution right now is **testing on other Nitro models** and reporting what
happened.

## Safety first

Read [`docs/SECURITY.md`](docs/SECURITY.md) and [`docs/DRIVER.md`](docs/DRIVER.md). Test with the laptop idle, start at
**100 %** (the safe side), keep the undo command at hand, and **never** use the driver's `make install`. You are
responsible for your own hardware.

## Test report (open an issue with this template)

```
Model (cat /sys/class/dmi/id/product_name):
BIOS (cat /sys/class/dmi/id/bios_version):
Distro / kernel (uname -r):
Secure Boot disabled? (mokutil --sb-state):
Linuwu-Sense commit:
Parameter used (nitro_v4=1 / predator_v4=1 / enable_all=1):
Did nitro_sense/ or predator_sense/ appear? Files listed:
fan_speed 100,100 -> did you hear a change? 60,60? 40,40? Did 0,0 return to normal?
Does the RPM really vary (does fan1_input change by itself)? yes/no
Does the value persist after rmmod/insmod? yes/no
Attach experiments/speed-test-*.log (remove personal data)
```

## Code

- The daemon is Python 3.11+, **standard library only**. No new dependencies without discussion.
- Every write path goes through `FanController.set_fans`; do not write to `fan_speed` directly.
- Tests: `cd daemon && PYTHONPATH=.:tests python3 -m unittest discover -s tests -v` (no hardware, via `fakesys.py`).
  Changes to `safety.py` or `server.py` need tests.
- **Language:** code, comments, docs and commit messages in English. User-facing messages live in `fanforge/i18n.py` and
  must exist in both English and Portuguese.
- Small, atomic commits.
- Do not add support for a model without a real test report.

## License

By contributing you agree to the project's GPL-3.0-or-later license.
