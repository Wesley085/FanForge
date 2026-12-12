# web/: Vue interface

A small single-page panel (Vue 3, Vite, Tailwind CSS 4, TypeScript). It talks only to the daemon's API
(`docs/ARCHITECTURE.md`) and is served by the daemon itself, from the same origin.

## What it shows and does

- A central gauge for the CPU package temperature, with the limit and hard limit marked and the zones colored
  (normal, warming up, hot), the driver's sensors and the driver version.
- The current fan mode (automatic, custom or maximum) and a temperature history of the last 3 minutes.
- Controls: Automatic, Maximum, and custom CPU/GPU sliders (applied only on request, with an optional link between them).
- **No RPM** anywhere (the driver's value is fake on the AN515-54).
- English by default; an EN/PT switch in the header changes the language and the browser remembers it.
  API errors are translated by their `error` code.

Structure: `src/App.vue` (layout and state), `src/components/Gauge.vue`, `src/components/HistoryChart.vue`,
`src/i18n.ts` (both languages), `src/api.ts` (daemon client).

## The token

`fanforge serve` prints an address ending in `#token=...`, and `sudo fanforge url` prints it for the service. Open that
exact address: the page keeps the token in the browser's `localStorage` and removes it from the address bar. Because it
sits in the URL fragment it is never sent to the server, to logs or in a `Referer`. No endpoint ever returns the token.

The panel always says where it stands: **read-only** (no token yet) or **session expired** (the daemon no longer
accepts the stored token, e.g. after a reboot), each with the command to run and a Copy button, and it disables the
controls. Pasting a fresh address into the same tab is picked up without a reload (`hashchange`). The daemon tells the
page whether its token is accepted through `writable` in `/api/status`.

## Build and run

```bash
cd web
npm install --ignore-scripts
npm run build              # type-checks, then writes web/dist
sudo python3 -m fanforge serve   # serves web/dist and prints the address with the token
```

Development with hot reload (the daemon must be running; the dev server proxies `/api` to it):

```bash
npm run dev                # http://127.0.0.1:5173/#token=<token printed by serve>
```

`web/dist/` and `node_modules/` are not committed. The daemon looks for `web/dist` next to the repository;
use `--web-dir` or the `web_dir` option to point elsewhere.

## Not done yet

A "Quiet" preset (it needs calibration first, we do not know that 40 % is quieter than automatic on this model),
a curve editor, and per-model feature flags.

## Icons

`public/` holds the favicon (`favicon.svg`, `favicon.ico`), the touch icon and the 192/512 px icons. They are
generated from one geometry by `python3 branding/make_icons.py` (needs Pillow); the mark is four fan blades inside
an open 270-degree arc, colored like the gauge zones. The wordmark logo for the READMEs is `branding/logo.png`.
