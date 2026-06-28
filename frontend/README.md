# ABC Gateway — React demo

Interactive frontend for the Adaptive Backbone Compression gateway. Same engine
as `../demo.html`, rebuilt as a Vite + React + Tailwind app.

## Run

```bash
npm install
npm run dev        # http://localhost:5174
```

No backend needed — compression runs in the browser via the native
`CompressionStream` (gzip) API on real generated payloads.

## Layout

| File | Purpose |
|---|---|
| `src/engine.js` | Pure logic: traffic generation, entropy probe, gzip sizing, the adaptive codec policy. |
| `src/App.jsx` | UI: live stats, animated topology, per-flow table, controls. |

## Controls

- **Traffic intensity** — flows generated per tick.
- **CPU budget** — lowers the codec ceiling as the gateway's modelled load approaches it.
- **Max-ratio mode** — lets every class escalate to the strongest codec.
- **Entropy bypass** — toggle the skip-incompressible-traffic optimisation on/off to see its impact.
