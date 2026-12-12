# Draft: PR to Linuwu-Sense for the AN515-54

**Not sent.** Send only with the owner's approval and after extra testing (stress, suspend). It requires a fork of the
upstream repository on GitHub, only for the PR.

## Problem

`Nitro AN515-54` is not in the `acer_quirks` table in `src/linuwu_sense.c`. With no parameters the driver uses
`quirk_unknown` and does not create `nitro_sense`. With `nitro_v4=1` it works.

## Proposed change

Add a DMI entry to the `acer_quirks` table, next to the AN515-46/58 ones:

```c
{
    .callback = dmi_matched,
    .ident = "Acer Nitro AN515-54",
    .matches = {
        DMI_MATCH(DMI_SYS_VENDOR, "Acer"),
        DMI_MATCH(DMI_PRODUCT_NAME, "Nitro AN515-54"),
    },
    .driver_data = &quirk_acer_nitro_v4,
},
```

First check which quirk reproduces **exactly** what `nitro_v4=1` enables (in `find_quirks()` the parameter uses
`quirk_acer_nitro_v4`), and whether the keyboard/RGB should be left out (the AN515-54 has a single-zone keyboard, not
confirmed).

## Evidence to attach

Model/BIOS/kernel (`HARDWARE-AN515-54.md`), the results table (`EXPERIMENTS.md`), and the notes that the RPM is fake and
that the speed persists in the firmware.

## Checklist before the PR

- [ ] Stress test (CPU+GPU) and suspend/resume
- [ ] Confirm which `nitro_sense` files work (battery_limiter, etc.)
- [ ] Read the upstream contributing notes and commit style
- [ ] Lean commit: only the DMI entry plus a note in the supported-models list
