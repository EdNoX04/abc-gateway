# Adaptive Backbone Compression (ABC) Gateway
### A system for data compression on a backbone network

**Problem.** Backbone links are expensive and capacity-constrained. We want to
cut the bytes that traverse them — reducing bandwidth utilisation and improving
effective throughput — without breaking the four hard constraints below.

**Constraints we optimise for (chosen for this design):**

| Constraint | What it means | How the design honours it |
|---|---|---|
| **Lossless** | Backbone carries arbitrary tunnelled traffic; reconstruction must be exact | Every codec is reversible; each compressed flow is verified byte-for-byte; expansion falls back to passthrough |
| **Low latency** | Compression must not stall real-time traffic | Per-flow serialization-delay budget (≤5 ms); control/real-time classes capped at the fastest codec; small packets bypass |
| **CPU / cost budget** | Gateways have finite, costed compute | Entropy probe skips incompressible traffic; a CPU governor sheds expensive codecs as load rises |
| **Max ratio** | Squeeze bandwidth as hard as the budget allows | When latency and CPU headroom exist, the policy escalates to the strongest permitted codec, with trained dictionaries for repetitive flows |

These constraints pull against each other — max ratio wants slow, heavy codecs;
low latency and CPU budget want light ones. The system's job is to **resolve that
tension per flow, adaptively**, rather than picking one codec globally.

---

![ABC Gateway architecture](architecture.svg)

## 1. Where compression happens

```
   Site / DC A          ABC Gateway A            backbone link             ABC Gateway B          Site / DC B
  ┌───────────┐   ingress: classify+compress   ════════════════════   egress: decompress+verify   ┌───────────┐
  │  routers  │ ───────────────────────────▶ │  compressed segment  │ ───────────────────────────▶ │  routers  │
  └───────────┘                               ════════════════════                                   └───────────┘
```

Compression is **link-local and transparent**: it is applied at the ingress
gateway of a backbone segment and undone at the egress gateway. Endpoints and
applications are unaware. This is the classic "WAN optimisation / IP payload
compression" placement (cf. IETF IPComp, RFC 3173) and has three advantages:

1. **No end-to-end coordination.** Only the two gateways on a link must agree.
2. **Aggregation.** A gateway sees many flows, enabling shared dictionaries and
   cross-flow redundancy elimination.
3. **Safe fallback.** If a packet doesn't benefit, it is forwarded uncompressed
   with a 1-bit header flag — never worse than the baseline.

---

## 2. The per-flow decision pipeline

Every flow (or coalesced packet batch) runs this pipeline at the ingress gateway:

```
flow ─▶ [1 Entropy probe] ─▶ [2 Small-packet guard] ─▶ [3 Class ceiling]
          │ ≥7.5 b/byte             │ <512 B                 │
          ▼ bypass                  ▼ bypass                 ▼
        passthrough              passthrough        [4 CPU governor] ─▶ [5 Latency-budget pick] ─▶ [6 Lossless verify] ─▶ send
```

1. **Entropy probe.** Sample up to 64 KB and estimate Shannon entropy. Encrypted
   or already-compressed traffic sits at ~8.0 bits/byte and compresses to ~1.0×.
   Spending CPU on it is pure waste, so anything ≥7.5 bits/byte is **bypassed**.
2. **Small-packet guard.** Below ~512 B, codec headers and framing erase the
   gain; these pass through.
3. **Class ceiling.** Traffic class sets the *maximum* codec tier. Control plane
   (BGP/keepalives) and real-time (voice/video signalling) are capped at the
   fast tier to protect latency; bulk/elastic (backups, replication, log
   shipping) may use the strongest tier.
4. **CPU governor.** The gateway tracks its own utilisation. Above ~65 % it drops
   the ceiling one tier; above ~85 % it falls back to the fast tier only. This
   keeps the gateway from becoming the bottleneck under load.
5. **Latency-budget pick.** Among the remaining permitted codecs, choose the
   **strongest whose serialization delay ≤ 5 ms** for this flow's size.
6. **Lossless verify + safety.** Decompress-and-compare on a sampled basis; if a
   payload ever expands, send the original. The result is never worse than no
   compression.

---

## 3. Codec tiers

A small ladder of lossless codecs spans the speed/ratio space. Production would
use LZ4 / Zstandard / Brotli; the reference implementation uses stdlib
stand-ins (zlib, LZMA) so it runs anywhere.

| Tier | Production codec | Stand-in | Role |
|---|---|---|---|
| 1 · fast | LZ4 | zlib level 1 | Latency-critical & high-volume flows |
| 2 · balanced | Zstandard ~level 3 | zlib level 6 | Default for web/API traffic |
| 3 · max | Zstd-19 / Brotli-11 | LZMA preset 6 | Bulk/elastic flows with CPU headroom |
| 0 · passthrough | — | — | Bypass (opaque / small / no-gain) |

**Trained dictionaries.** Backbone traffic is highly repetitive (the same JSON
schemas, log templates, HTTP headers recur constantly). Zstd dictionaries
trained per traffic class let *small* messages compress as if they were large,
which is exactly where generic codecs are weakest.

---

## 4. Measured results

### 4.1 Raw codec behaviour (real measurements)

Measured on representative payloads with the standard library
(`bench` reproducible via the simulation engine):

| Payload | Entropy | fast (zlib-1) | balanced (zlib-6) | max (lzma) |
|---|---|---|---|---|
| Logs (text) | 5.09 b | 6.4× @ 264 MB/s | 8.1× @ 98 MB/s | 11.8× @ 2 MB/s |
| JSON (API) | 4.35 b | 11.2× @ 445 MB/s | 16.9× @ 171 MB/s | 22.2× @ 4 MB/s |
| HTML (web) | 4.60 b | 128× @ 923 MB/s | 262× @ 424 MB/s | 1076× @ 27 MB/s |
| Media / TLS (random) | 8.00 b | **1.00×** @ 46 MB/s | 1.00× @ 43 MB/s | 1.00× @ 7 MB/s |

Two findings drive the whole design: (a) compressible traffic yields enormous
ratios, and (b) high-entropy traffic yields **nothing** yet still costs real CPU
— hence the entropy bypass, and hence why "just turn on max compression
everywhere" is the wrong answer.

### 4.2 End-to-end gateway simulation

Running the adaptive policy over a realistic mixed workload (logs, JSON, HTML,
video, TLS bulk, BGP keepalive, RTP) — `backbone_sim.py`:

```
Total in : 8,053,053 bytes
Total out: 3,932,731 bytes
Bandwidth saved: 4,120,322 bytes  (51.2% reduction, overall 2.05×)
Avg added latency/flow: 2.30 ms   (budget 5.0 ms)
Lossless across all flows: YES ✓
```

Notable adaptive behaviour observed in the run:
- The 3.5 MB of opaque video/TLS traffic was **bypassed** (no CPU burned).
- A 1.68 MB bulk flow was downgraded from balanced to **fast** because the
  balanced codec's serialization delay would have exceeded the 5 ms budget.
- Compressible web/bulk flows hit 6×–263×, pulling the overall link to 2.05×.
- Every compressed flow passed byte-for-byte verification.

The 51 % figure is deliberately *honest*: a backbone carries lots of already-
encrypted traffic, which caps the achievable ratio. The system's value is
extracting maximum gain from the compressible fraction while spending zero on the
rest.

### 4.3 Why "just compress everything" is the wrong answer

The naive approach — run the strongest codec on every flow — is the obvious
strawman. Running it against the adaptive policy on identical traffic
(`baseline_compare.py`):

![Naive vs adaptive](comparison.png)

| Metric | Naive (compress all) | Adaptive (ABC) |
|---|---|---|
| Bandwidth saved | 55.2 % | 52.4 % |
| CPU work (units) | 39.1 | **5.9** |
| Avg added latency | 60.4 ms | **1.79 ms** |
| Latency-budget breaches | 48 | **6** |

**Adaptive achieves ~95 % of the bandwidth savings for ~15 % of the CPU**, and
keeps latency inside budget where naive blows it on nearly every flow. That CPU
gap is the whole argument: it maps directly to gateway cost and to whether the
box can keep up with line rate. The remaining 6 adaptive breaches are very large
bulk flows — addressed by windowed chunking (see §7).

---

## 5. Operational considerations

- **Header & negotiation.** Each segment carries a 1-byte descriptor (codec id +
  dictionary id). Gateways negotiate supported codecs/dictionaries at peering
  time; unknown ⇒ passthrough.
- **Packet vs flow.** For latency-sensitive paths, compress per packet. For
  elastic bulk, coalesce into windows to feed the codec more context and raise
  the ratio.
- **Failure modes.** Decompression error at egress ⇒ drop+retransmit signal;
  gateway overload ⇒ governor forces passthrough (graceful degradation, never an
  outage).
- **Security.** Compressing then encrypting can leak length information
  (CRIME/BREACH-style). Mitigation: only compress *inside* already-trusted
  segments, and never compress across a flow that mixes attacker-controlled and
  secret data.
- **Cost model.** Bandwidth saved × link $/GB vs gateway CPU $/hour. The entropy
  bypass and CPU governor are what keep this ratio firmly positive.

---

## 6. What's in this project

| File | Purpose |
|---|---|
| `frontend/` | **React (Vite + Tailwind) app** — the full interactive demo. `cd frontend && npm install && npm run dev`. |
| `demo.html` | Same demo as a single static file — open it directly, no install. |
| `architecture.svg` | One-page architecture + decision-pipeline diagram (see below). |
| `backbone_sim.py` | Simulation engine. Real codecs, the full adaptive policy, lossless verification, JSON results. Run `python3 backbone_sim.py`. |
| `sim_results.json` | Machine-readable output of the last simulation run. |
| `DESIGN.md` | This document. |

---

## 7. Future work

- Swap stand-in codecs for real **Zstd + trained dictionaries** (largest single
  win for small repetitive messages).
- **Cross-flow dedup** (content-defined chunking) to catch redundancy *between*
  flows, not just within one.
- **Online learning** of class→codec policy from observed ratios per peer link.
- Hardware offload (DPU/SmartNIC) to move the CPU governor's ceiling up.
