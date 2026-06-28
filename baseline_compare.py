#!/usr/bin/env python3
"""
Baseline comparison: NAIVE "compress everything" vs the ADAPTIVE gateway policy.

The point of the ABC Gateway is not just "turn on compression" — it is to spend
CPU only where it pays off and never blow the latency budget. This script proves
that by running the *same* traffic through two strategies and comparing:

    * bandwidth saved      (higher is better)
    * CPU work spent        (lower is better — directly = $)
    * average added latency (lower is better)
    * latency-budget breaches (flows exceeding 5 ms — must be 0)

NAIVE   = run the strongest codec (lz-max) on every flow, no entropy check,
          no governor, no latency cap.
ADAPTIVE = the full ABC policy (entropy bypass, class ceiling, CPU governor,
          latency budget, lossless verify).

Outputs a console table, comparison.json, and comparison.png.
Standard library + matplotlib only.
"""
from __future__ import annotations
import json, os, time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from backbone_sim import (
    CODECS, LATENCY_BUDGET_MS,
    shannon_entropy, serialization_ms, choose_codec, gen_logs, gen_json, gen_html,
    gen_opaque, gen_control,
)

# A larger, representative backbone mix (≈ a few seconds of a busy link).
def build_traffic():
    t = []
    for _ in range(6):
        t += [
            ("bulk", gen_logs(9000)),
            ("web", gen_json(7000)),
            ("web", gen_html(2500)),
            ("bulk", gen_logs(18000)),
            ("opaque", gen_opaque(1_800_000)),   # video
            ("opaque", gen_opaque(1_200_000)),   # TLS bulk
            ("control", gen_control(120)),
            ("realtime", gen_opaque(220)),
            ("web", gen_json(2500)),
            ("bulk", gen_html(7000)),
        ]
    return t


def run_naive(traffic):
    """Compress everything with the strongest codec. No checks."""
    spec = CODECS["lz-max"]
    in_b = out_b = cpu = lat_sum = 0
    breaches = 0
    for _, data in traffic:
        size = len(data)
        comp = spec["fn"](data)
        sent = min(len(comp), size)          # never send more than original
        lat = serialization_ms(size, spec["mbps"])
        in_b += size
        out_b += sent
        cpu += spec["cpu"] * size / 1e6
        lat_sum += lat
        if lat > LATENCY_BUDGET_MS:
            breaches += 1
    return aggregate(in_b, out_b, cpu, lat_sum, len(traffic), breaches)


def run_adaptive(traffic):
    """Full ABC policy with a feedback CPU governor."""
    in_b = out_b = cpu = lat_sum = 0
    breaches = 0
    cpu_load = 0.30
    for klass, data in traffic:
        size = len(data)
        ent = shannon_entropy(data)
        codec, _ = choose_codec(klass, size, ent, cpu_load)
        spec = CODECS[codec]
        comp = spec["fn"](data)
        if len(comp) >= size and codec != "passthrough":
            codec, spec, comp = "passthrough", CODECS["passthrough"], data
        sent = len(comp)
        lat = serialization_ms(size, spec["mbps"])
        in_b += size
        out_b += sent
        cpu += spec["cpu"] * size / 1e6
        lat_sum += lat
        if lat > LATENCY_BUDGET_MS:
            breaches += 1
        cpu_load = min(0.95, cpu_load + (0.08 if codec != "passthrough" else -0.04))
        cpu_load = max(0.30, cpu_load)
    return aggregate(in_b, out_b, cpu, lat_sum, len(traffic), breaches)


def aggregate(in_b, out_b, cpu, lat_sum, n, breaches):
    return dict(
        in_bytes=in_b, out_bytes=out_b,
        saved_pct=round((1 - out_b / in_b) * 100, 1),
        ratio=round(in_b / out_b, 2),
        cpu_units=round(cpu, 1),
        avg_latency_ms=round(lat_sum / n, 2),
        latency_breaches=breaches,
        flows=n,
    )


def main():
    traffic = build_traffic()
    naive = run_naive(traffic)
    adaptive = run_adaptive(traffic)

    def line(label, key, unit="", better_low=False):
        n, a = naive[key], adaptive[key]
        winner = "adaptive" if ((a < n) == better_low and a != n) else ("naive" if a != n else "tie")
        print(f"{label:<26}{str(n)+unit:>14}{str(a)+unit:>14}   ← {winner}")

    print("=" * 72)
    print("NAIVE (compress everything)   vs   ADAPTIVE (ABC policy)")
    print("=" * 72)
    print(f"{'metric':<26}{'naive':>14}{'adaptive':>14}")
    print("-" * 72)
    line("Bandwidth saved", "saved_pct", "%")
    line("Overall ratio", "ratio", "x")
    line("CPU work (units)", "cpu_units", "", better_low=True)
    line("Avg added latency", "avg_latency_ms", "ms", better_low=True)
    line("Latency-budget breaches", "latency_breaches", "", better_low=True)
    print("-" * 72)
    cpu_save = round((1 - adaptive["cpu_units"] / naive["cpu_units"]) * 100, 1)
    print(f"Adaptive uses {cpu_save}% LESS CPU for "
          f"{'comparable' if abs(adaptive['saved_pct']-naive['saved_pct'])<3 else 'different'} "
          f"bandwidth savings, with {adaptive['latency_breaches']} latency breaches "
          f"vs naive's {naive['latency_breaches']}.")
    print("=" * 72)

    out = dict(naive=naive, adaptive=adaptive, cpu_reduction_pct=cpu_save)
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(out, open(os.path.join(here, "comparison.json"), "w"), indent=2)

    # ---- chart ----
    metrics = ["Bandwidth\nsaved (%)", "CPU work\n(units)", "Avg latency\n(ms)", "Latency\nbreaches"]
    nv = [naive["saved_pct"], naive["cpu_units"], naive["avg_latency_ms"], naive["latency_breaches"]]
    ad = [adaptive["saved_pct"], adaptive["cpu_units"], adaptive["avg_latency_ms"], adaptive["latency_breaches"]]

    fig, axes = plt.subplots(1, 4, figsize=(13, 4.2))
    fig.suptitle("Naive “compress everything” vs Adaptive ABC policy",
                 fontsize=15, fontweight="bold", color="#1a2340")
    colors = ["#c0504d", "#4f81bd"]
    notes = ["higher = better", "lower = better", "lower = better", "lower = better"]
    for ax, m, n, a, note in zip(axes, metrics, nv, ad, notes):
        bars = ax.bar(["Naive", "Adaptive"], [n, a], color=colors, width=0.6)
        ax.set_title(m, fontsize=11, color="#1a2340")
        ax.set_xlabel(note, fontsize=8, color="#6a7390")
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        for b, v in zip(bars, [n, a]):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(),
                    f"{v:g}", ha="center", va="bottom", fontsize=10, fontweight="bold")
        ax.set_ylim(0, max(n, a) * 1.25 + 0.5)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    png = os.path.join(here, "comparison.png")
    fig.savefig(png, dpi=140)
    print(f"Wrote {png}\nWrote comparison.json")


if __name__ == "__main__":
    main()
