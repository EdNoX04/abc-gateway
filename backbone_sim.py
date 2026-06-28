#!/usr/bin/env python3
"""
Adaptive Backbone Compression (ABC) Gateway — simulation engine.

Models a compression gateway placed at the ingress of a backbone link. Each
flow that arrives is classified, screened for compressibility, and assigned a
codec by a policy that balances four competing constraints:

    * Lossless        — every codec is lossless; we verify byte-for-byte.
    * Low latency     — small / latency-sensitive flows use a fast codec or
                        bypass entirely; a per-flow serialization-delay budget
                        is enforced.
    * CPU / cost      — a CPU governor downgrades the codec when the gateway's
                        modelled CPU utilisation is high; high-entropy traffic
                        is bypassed so we never burn cycles for ~1.0x ratio.
    * Max ratio       — when latency and CPU headroom allow, the policy escalates
                        to the strongest codec the budget permits.

Run:  python3 backbone_sim.py
Uses only the Python standard library.
"""
from __future__ import annotations

import bz2
import json
import lzma
import math
import os
import random
import time
import zlib
from collections import Counter
from dataclasses import dataclass, field, asdict

random.seed(7)

# --------------------------------------------------------------------------- #
# Codec catalogue. throughput_mbps is a calibrated reference rate used to model
# serialization/latency cost; actual ratios are measured live on real bytes.
# --------------------------------------------------------------------------- #
CODECS = {
    "passthrough": dict(fn=lambda d: d,                 inv=lambda d: d,
                        mbps=100_000, cpu=0.0,  tier=0),
    "lz-fast":     dict(fn=lambda d: zlib.compress(d, 1), inv=zlib.decompress,
                        mbps=260,     cpu=0.20, tier=1),   # ~LZ4 stand-in
    "lz-balanced": dict(fn=lambda d: zlib.compress(d, 6), inv=zlib.decompress,
                        mbps=150,     cpu=0.45, tier=2),   # ~Zstd-3 stand-in
    "lz-max":      dict(fn=lambda d: lzma.compress(d, preset=6), inv=lzma.decompress,
                        mbps=12,      cpu=0.90, tier=3),   # ~Zstd-19/Brotli stand-in
}

# Per-class default ceiling. Latency-critical classes never exceed lz-fast.
CLASS_MAX_TIER = {
    "control":  1,   # routing/keepalives — tiny, latency critical
    "realtime": 1,   # voice/video signalling, gaming
    "web":      2,   # HTTP/API/JSON/HTML
    "bulk":     3,   # backups, replication, logs shipping — elastic
    "opaque":   0,   # already encrypted/compressed — bypass
}

ENTROPY_BYPASS_BITS = 7.5    # >= this ⇒ effectively incompressible ⇒ bypass
SMALL_PACKET_BYTES  = 512    # below this, compression overhead rarely pays off
LATENCY_BUDGET_MS   = 5.0    # max serialization delay we'll add per flow


# --------------------------------------------------------------------------- #
# Synthetic but realistic traffic generators
# --------------------------------------------------------------------------- #
def gen_logs(n: int) -> bytes:
    lv = ["INFO", "WARN", "ERROR", "DEBUG"]
    out = [f"2026-06-28T10:{i%60:02d}:{i%60:02d}Z {random.choice(lv)} "
           f"svc=api req={random.randint(1000,9999)} "
           f"lat_ms={random.randint(1,400)} path=/v1/users/{random.randint(1,500)} status=200"
           for i in range(n)]
    return "\n".join(out).encode()

def gen_json(n: int) -> bytes:
    objs = ['{"id":%d,"user":"user_%d","active":true,"role":"member","score":%d,"city":"Bengaluru"}'
            % (i, i % 200, random.randint(0, 100)) for i in range(n)]
    return ("[" + ",".join(objs) + "]").encode()

def gen_html(n: int) -> bytes:
    block = ('<div class="card"><h2>Title</h2><p>Lorem ipsum dolor sit amet '
             'consectetur adipiscing.</p><a href="/link">more</a></div>')
    return ("<html><body>" + block * n + "</body></html>").encode()

def gen_opaque(nbytes: int) -> bytes:
    return os.urandom(nbytes)            # TLS / video / image: incompressible

def gen_control(nbytes: int) -> bytes:
    return os.urandom(nbytes // 2) + b"\x00" * (nbytes - nbytes // 2)


# --------------------------------------------------------------------------- #
# Core gateway logic
# --------------------------------------------------------------------------- #
@dataclass
class FlowResult:
    flow_id: int
    klass: str
    orig_bytes: int
    codec: str
    sent_bytes: int
    ratio: float
    entropy_bits: float
    added_latency_ms: float
    cpu_units: float
    bypass_reason: str = ""
    lossless_ok: bool = True


def shannon_entropy(data: bytes, sample: int = 65536) -> float:
    s = data[:sample]
    if not s:
        return 0.0
    counts = Counter(s)
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def serialization_ms(nbytes: int, mbps: float) -> float:
    return (nbytes / 1e6) / mbps * 1000.0


def choose_codec(klass: str, size: int, entropy: float, cpu_load: float):
    """Return (codec_name, bypass_reason). cpu_load in [0,1]."""
    # 1. Opaque / high-entropy: never worth it.
    if entropy >= ENTROPY_BYPASS_BITS:
        return "passthrough", "high-entropy (incompressible)"
    if CLASS_MAX_TIER.get(klass, 0) == 0:
        return "passthrough", "class bypass"
    # 2. Tiny packets: overhead dominates, keep it cheap.
    if size < SMALL_PACKET_BYTES:
        return "passthrough", "below small-packet threshold"

    ceiling = CLASS_MAX_TIER.get(klass, 2)

    # 3. CPU governor: shed expensive tiers as the gateway saturates.
    if cpu_load > 0.85:
        ceiling = min(ceiling, 1)
    elif cpu_load > 0.65:
        ceiling = min(ceiling, 2)

    # 4. Pick the strongest codec whose serialization delay fits the budget.
    chosen = "lz-fast"
    for name, spec in CODECS.items():
        if spec["tier"] == 0 or spec["tier"] > ceiling:
            continue
        if serialization_ms(size, spec["mbps"]) <= LATENCY_BUDGET_MS:
            if spec["tier"] >= CODECS[chosen]["tier"]:
                chosen = name
    return chosen, ""


def process_flow(flow_id, klass, data, cpu_load) -> FlowResult:
    size = len(data)
    entropy = shannon_entropy(data)
    codec, reason = choose_codec(klass, size, entropy, cpu_load)
    spec = CODECS[codec]

    comp = spec["fn"](data)
    # Never send more than we received: fall back to passthrough if it expanded.
    if len(comp) >= size and codec != "passthrough":
        codec, spec, comp, reason = "passthrough", CODECS["passthrough"], data, \
            reason or "no gain (expanded)"

    sent = len(comp)
    # Verify losslessness on the compressed path.
    lossless = True
    if codec != "passthrough":
        try:
            lossless = spec["inv"](comp) == data
        except Exception:
            lossless = False

    return FlowResult(
        flow_id=flow_id, klass=klass, orig_bytes=size, codec=codec,
        sent_bytes=sent, ratio=round(size / sent, 2) if sent else 1.0,
        entropy_bits=round(entropy, 2),
        added_latency_ms=round(serialization_ms(size, spec["mbps"]), 3),
        cpu_units=round(spec["cpu"] * size / 1e6, 3),
        bypass_reason=reason, lossless_ok=lossless,
    )


def build_traffic():
    """A realistic morning mix on a backbone link."""
    return [
        ("bulk",     gen_logs(8000)),
        ("web",      gen_json(8000)),
        ("web",      gen_html(3000)),
        ("bulk",     gen_logs(20000)),
        ("opaque",   gen_opaque(2_000_000)),     # video stream
        ("opaque",   gen_opaque(1_500_000)),     # TLS bulk
        ("control",  gen_control(120)),          # BGP keepalive
        ("realtime", gen_opaque(200)),           # RTP packet (small+opaque)
        ("web",      gen_json(2000)),
        ("bulk",     gen_html(8000)),
    ]


def run():
    traffic = build_traffic()
    cpu_load = 0.30                       # modelled gateway load, rises with work
    results = []
    for i, (klass, data) in enumerate(traffic):
        r = process_flow(i, klass, data, cpu_load)
        results.append(r)
        # crude feedback: each compressing flow nudges modelled CPU up
        cpu_load = min(0.95, cpu_load + (0.08 if r.codec != "passthrough" else 0.0))

    total_in = sum(r.orig_bytes for r in results)
    total_out = sum(r.sent_bytes for r in results)
    saved = total_in - total_out
    all_lossless = all(r.lossless_ok for r in results)
    avg_latency = sum(r.added_latency_ms for r in results) / len(results)

    print("=" * 92)
    print("ADAPTIVE BACKBONE COMPRESSION GATEWAY — simulation run")
    print("=" * 92)
    hdr = f"{'#':>2} {'class':<9}{'in':>10}{'codec':>13}{'ratio':>7}{'+lat(ms)':>9}{'entropy':>8}  note"
    print(hdr)
    print("-" * 92)
    for r in results:
        note = "LOSSLESS✓" if r.lossless_ok else "LOSS✗"
        if r.bypass_reason:
            note = r.bypass_reason
        print(f"{r.flow_id:>2} {r.klass:<9}{r.orig_bytes:>10,}{r.codec:>13}"
              f"{r.ratio:>6.2f}x{r.added_latency_ms:>9.2f}{r.entropy_bits:>8.2f}  {note}")
    print("-" * 92)
    print(f"Total in : {total_in:>12,} bytes")
    print(f"Total out: {total_out:>12,} bytes")
    print(f"Bandwidth saved: {saved:,} bytes  ({saved/total_in*100:.1f}% reduction, "
          f"overall {total_in/total_out:.2f}x)")
    print(f"Avg added latency/flow: {avg_latency:.2f} ms   "
          f"(budget {LATENCY_BUDGET_MS} ms)")
    print(f"Lossless across all flows: {'YES ✓' if all_lossless else 'NO ✗'}")
    print("=" * 92)

    summary = dict(
        total_in=total_in, total_out=total_out, saved=saved,
        reduction_pct=round(saved / total_in * 100, 1),
        overall_ratio=round(total_in / total_out, 2),
        avg_added_latency_ms=round(avg_latency, 3),
        all_lossless=all_lossless,
        flows=[asdict(r) for r in results],
    )
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "sim_results.json")
    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"Wrote {out_path}")
    return summary


if __name__ == "__main__":
    run()
