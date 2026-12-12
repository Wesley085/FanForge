# web/: Vue interface (planned)

**No scaffold yet.** Plan (see `docs/ROADMAP.md`, phase 3):

- Vue 3 + Vite + Tailwind. Consumes only the daemon's API (`docs/ARCHITECTURE.md`).
- Dashboard: temperatures (coretemp + driver sensors), current mode, limit; CPU/GPU/load.
- Controls: Auto, Quiet, Max, manual (slider) with a warning near the limit.
- **Do not display RPM** (fake on the AN515-54).
- English UI with Portuguese translation; errors are translated by their `error` code, not by the `message` text.
- Design question: how the UI obtains the write token without exposing it (see the roadmap).

API contract:

```
GET  /api/status
POST /api/fan   {"cpu":0-100,"gpu":0-100}   header X-FanForge-Token
POST /api/auto                              header X-FanForge-Token
```
