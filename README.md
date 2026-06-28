# Adaptive Backbone Compression (ABC) Gateway

A system for data compression on a backbone network. The gateway compresses at
the link ingress and decompresses at egress, choosing a codec **per flow** to
balance four competing constraints at once: **lossless**, **low latency**,
**CPU/cost budget**, and **maximum ratio**.

## What's inside

| File / folder | Purpose |
|---|---|
| `frontend/` | Live React (Vite + Tailwind) demo — **deploy this** |
| `demo.html` | Same demo as a single static file (no build, just open it) |
| `backbone_sim.py` | Simulation engine — `python3 backbone_sim.py` |
| `baseline_compare.py` | Naive-vs-adaptive proof + chart — `python3 baseline_compare.py` |
| `build_deck.py` | Regenerates the pitch deck |
| `DESIGN.md` | Full design report (architecture, results, trade-offs) |
| `architecture.svg`, `comparison.png` | Diagram + results chart |
| `pitch_deck.pptx` | Presentation |

## Live demo

```bash
cd frontend
npm install
npm run dev                # http://localhost:5174
```

Compression runs in the browser via the native `CompressionStream` API — **no
backend required**, so it hosts as a pure static site.

## Headline results

- **51.2%** bandwidth saved (2.05× overall), **1.79 ms** avg added latency, **100% lossless**.
- Vs naive "compress everything": **~95% of the savings for ~15% of the CPU**.

See `DESIGN.md` for the full write-up.

## Deploy to Vercel

1. Push this folder to GitHub (see below).
2. Vercel → **New Project** → import the repo.
3. **Root Directory:** `frontend`. Framework preset: **Vite** (auto-detected).
4. Deploy → live at `https://<project>.vercel.app`.

## Push to GitHub

```bash
cd "Files Compression/backbone-network"
git init
git add .
git commit -m "Adaptive Backbone Compression Gateway"
git branch -M main
git remote add origin https://github.com/<you>/abc-gateway.git
git push -u origin main
```
