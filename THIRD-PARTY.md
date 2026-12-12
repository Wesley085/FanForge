# Third-party software

FanForge is licensed under GPL-3.0-or-later (see [LICENSE](LICENSE)). It depends on the software below. None of it
is copied into this repository, except as noted.

## Linuwu-Sense (kernel module)

- Project: <https://github.com/PXDiv/Div-Linuwu-Sense>, GPL-3.0. Tested commit: `a02ef398ea04c6a478a590e727683f831e6e08d8`.
- **Not included in this repository.** You fetch it yourself. `packaging/install-driver.sh` copies the source you
  give it to `/usr/src` on your machine, so that DKMS can build the module. FanForge talks to it only through sysfs.
- FanForge does not use the module's own `make install`, see [docs/DRIVER.md](docs/DRIVER.md).

## Web panel (`web/`)

Direct dependencies, as declared in `web/package.json` (the exact tree is pinned in `web/package-lock.json`):

| Package | Role | License |
|---|---|---|
| [Vue](https://github.com/vuejs/core) | runtime, included in the built panel | MIT |
| [Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) and `@tailwindcss/vite` | build time (generates the CSS) | MIT |
| [Vite](https://github.com/vitejs/vite) and `@vitejs/plugin-vue` | build time | MIT |
| [TypeScript](https://github.com/microsoft/TypeScript) | build time | Apache-2.0 |
| [vue-tsc](https://github.com/vuejs/language-tools) | build time (type check) | MIT |

Their transitive dependencies use permissive licenses as well (MIT, ISC, BSD, Apache-2.0, BlueOak-1.0.0, MPL-2.0).
`node_modules/` and the built `web/dist/` are not committed; run `npm install` to see every license in the tree.
These licenses are compatible with GPL-3.0.

The panel uses no web fonts and loads nothing from the network: everything is served by the local daemon.

## Python daemon (`daemon/`)

Standard library only: no third-party Python packages.

## Trademarks

"Acer", "Nitro", "NitroSense" and "Predator" are trademarks of their respective owners and are used only to indicate
compatibility. FanForge is unofficial and contains no material from Acer.
