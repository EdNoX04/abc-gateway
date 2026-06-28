#!/usr/bin/env python3
"""Generate the ABC Gateway pitch deck (pptx) with python-pptx."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))

# palette (matches the live demo)
BG      = "0B1020"
PANEL   = "121C38"
PANEL2  = "0E1730"
INK     = "E8EDFF"
MUTED   = "9DB0D6"
INDIGO  = "6D8BFF"
FUCHSIA = "C06BFF"
GREEN   = "39D98A"
AMBER   = "FFB454"
RED     = "FF6B8A"
SLATE   = "5F74A3"

EMUW, EMUH = Inches(13.333), Inches(7.5)
HEAD = "Calibri"
BODY = "Calibri"

prs = Presentation()
prs.slide_width = EMUW
prs.slide_height = EMUH
BLANK = prs.slide_layouts[6]


def C(hexs): return RGBColor.from_string(hexs)


def slide(bg=BG):
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, EMUW, EMUH)
    r.fill.solid(); r.fill.fore_color.rgb = C(bg); r.line.fill.background()
    r.shadow.inherit = False
    # send to back
    sp = r._element; sp.getparent().remove(sp); s.shapes._spTree.insert(2, sp)
    return s


def text(s, x, y, w, h, runs, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         font=BODY, anchor=MSO_ANCHOR.TOP, italic=False, space_after=4, line_spacing=None):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    if isinstance(runs, str):
        runs = [(runs, {})]
    first = True
    for line in runs:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align; p.space_after = Pt(space_after)
        if line_spacing: p.line_spacing = line_spacing
        if isinstance(line, str): line = [(line, {})]
        if isinstance(line, tuple): line = [line]
        for seg, opt in line:
            r = p.add_run(); r.text = seg
            r.font.name = opt.get("font", font)
            r.font.size = Pt(opt.get("size", size))
            r.font.bold = opt.get("bold", bold)
            r.font.italic = opt.get("italic", italic)
            r.font.color.rgb = C(opt.get("color", color))
    return tb


def card(s, x, y, w, h, fill=PANEL, radius=0.09, shadow=True, line=None):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    try: sh.adjustments[0] = radius
    except Exception: pass
    sh.fill.solid(); sh.fill.fore_color.rgb = C(fill)
    if line: sh.line.color.rgb = C(line); sh.line.width = Pt(1)
    else: sh.line.fill.background()
    if shadow:
        el = sh._element.spPr
        ef = el.makeelement(qn('a:effectLst'), {}); el.append(ef)
        sdw = ef.makeelement(qn('a:outerShdw'),
              {'blurRad':'90000','dist':'30000','dir':'5400000','rotWithShape':'0'}); ef.append(sdw)
        clr = sdw.makeelement(qn('a:srgbClr'), {'val':'000000'}); sdw.append(clr)
        a = clr.makeelement(qn('a:alpha'), {'val':'34000'}); clr.append(a)
    else:
        sh.shadow.inherit = False
    return sh


def dot(s, x, y, d, color):
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    o.fill.solid(); o.fill.fore_color.rgb = C(color); o.line.fill.background()
    o.shadow.inherit = False
    return o


def arrow(s, x, y, w, h, color=INDIGO):
    a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    a.fill.solid(); a.fill.fore_color.rgb = C(color); a.line.fill.background()
    a.shadow.inherit = False
    return a


# ============================ Slide 1 — Title ============================
s = slide()
for i, c in enumerate([INDIGO, FUCHSIA, GREEN, INDIGO, SLATE]):
    dot(s, 0.9 + i * 0.42, 1.55, 0.22, c)
text(s, 0.9, 2.0, 11.5, 1.6,
     [[("Adaptive Backbone", {"color": INK})], [("Compression Gateway", {"color": INDIGO})]],
     size=50, bold=True, font=HEAD, line_spacing=1.0)
text(s, 0.92, 4.15, 10.8, 0.9,
     "Cutting backbone bandwidth without breaking latency, CPU budget, or correctness.",
     size=20, color=MUTED)
text(s, 0.92, 5.0, 11, 0.5,
     [[("Per-flow codec selection", {"color": GREEN, "bold": True}),
       ("  ·  compress at ingress, decompress at egress  ·  lossless by construction", {"color": MUTED})]],
     size=15)
text(s, 0.92, 6.7, 11, 0.4,
     "Problem Statement 1 — Data compression on a backbone network", size=13, color=SLATE)

# ============================ Slide 2 — Problem ============================
s = slide()
text(s, 0.9, 0.55, 11.5, 0.8, "The problem", size=34, bold=True, font=HEAD)
text(s, 0.9, 1.45, 11.5, 0.9,
     "Backbone links are expensive and capacity-bound. We want fewer bytes on the wire — "
     "but a real network can't just “turn on max compression”. Four constraints pull against each other.",
     size=17, color=MUTED)
cons = [
    ("Lossless", "Backbone tunnels arbitrary traffic — reconstruction must be exact.", GREEN),
    ("Low latency", "Compression can't stall real-time or control-plane packets.", INDIGO),
    ("CPU / cost budget", "Gateways have finite, costed compute. Wasted cycles = wasted money.", AMBER),
    ("Max ratio", "Squeeze bandwidth as hard as the budget will allow.", FUCHSIA),
]
x0, y0, cw, ch, gx, gy = 0.9, 2.7, 5.7, 1.85, 0.35, 0.3
for i, (t, d, c) in enumerate(cons):
    cx = x0 + (i % 2) * (cw + gx); cy = y0 + (i // 2) * (ch + gy)
    card(s, cx, cy, cw, ch)
    dot(s, cx + 0.35, cy + 0.4, 0.28, c)
    text(s, cx + 0.85, cy + 0.32, cw - 1.1, 0.5, t, size=19, bold=True, color=c)
    text(s, cx + 0.85, cy + 0.92, cw - 1.1, 0.8, d, size=14, color=MUTED)
text(s, 0.9, 6.75, 11.5, 0.5,
     [[("The job: ", {"bold": True, "color": INK}),
       ("resolve that tension per flow, adaptively — not with one global codec.", {"color": MUTED})]],
     size=15)

# ============================ Slide 3 — Key insight ============================
s = slide()
text(s, 0.9, 0.55, 11.5, 0.8, "Key insight: no single codec wins", size=34, bold=True, font=HEAD)
text(s, 0.9, 1.45, 11.6, 0.9,
     "Measured on real traffic. Compressible data yields huge ratios; encrypted/media data yields nothing — "
     "yet still burns CPU. That asymmetry is the whole design.", size=17, color=MUTED)
# two big stat cards
card(s, 0.9, 2.75, 5.7, 2.1)
text(s, 1.25, 3.0, 5.0, 0.5, "Compressible (logs, JSON, HTML)", size=15, color=MUTED)
text(s, 1.25, 3.5, 5.0, 1.0, [[("6× – 263×", {"color": GREEN, "bold": True})]], size=46, font=HEAD)
text(s, 1.25, 4.45, 5.0, 0.4, "bandwidth reduction", size=14, color=MUTED)
card(s, 6.95, 2.75, 5.45, 2.1)
text(s, 7.3, 3.0, 4.8, 0.5, "Encrypted / media (TLS, video)", size=15, color=MUTED)
text(s, 7.3, 3.5, 4.8, 1.0, [[("1.00×", {"color": RED, "bold": True}),
                              ("  but full CPU", {"color": MUTED, "size": 18})]], size=46, font=HEAD)
text(s, 7.3, 4.45, 4.8, 0.4, "compressing it is pure waste", size=14, color=MUTED)
card(s, 0.9, 5.15, 11.5, 1.5, fill=PANEL2)
text(s, 1.25, 5.4, 11.0, 0.5,
     [[("So the gateway must ", {"color": INK}),
       ("detect compressibility first", {"color": INDIGO, "bold": True}),
       (", then pick the lightest codec that still meets the ratio goal —", {"color": INK})]], size=16)
text(s, 1.25, 5.95, 11.0, 0.5,
     "spending CPU only where it pays off, and never blowing the latency budget.", size=16, color=MUTED)

# ============================ Slide 4 — Architecture ============================
s = slide()
text(s, 0.9, 0.5, 11.5, 0.8, "Architecture — where compression happens", size=30, bold=True, font=HEAD)
text(s, 0.9, 1.35, 11.6, 0.6,
     "Link-local and transparent: applied at the ingress gateway, undone at egress. Endpoints are unaware.",
     size=15, color=MUTED)
# path row
row_y = 2.35; bh = 1.25
boxes = [("Site / DC A", "mixed traffic", SLATE, PANEL2),
         ("Gateway A", "ingress · compress", INDIGO, PANEL),
         ("Gateway B", "egress · decompress", INDIGO, PANEL),
         ("Site / DC B", "exact original", SLATE, PANEL2)]
xs = [0.9, 3.4, 8.6, 11.1]; bw = [2.1, 2.4, 2.4, 2.1]
# link behind the middle
card(s, 5.95, row_y + 0.42, 2.55, 0.4, fill="2A2D6E", radius=0.5, shadow=False)
card(s, 5.95, row_y + 0.42, 1.3, 0.4, fill=INDIGO, radius=0.5, shadow=False)
for (t, d, c, f), x, w in zip(boxes, xs, bw):
    card(s, x, row_y, w, bh, fill=f)
    text(s, x, row_y + 0.28, w, 0.4, t, size=16, bold=True, align=PP_ALIGN.CENTER, color=INK)
    text(s, x, row_y + 0.72, w, 0.4, d, size=12, align=PP_ALIGN.CENTER, color=MUTED)
text(s, 5.95, row_y - 0.32, 2.55, 0.3, "backbone link", size=11, align=PP_ALIGN.CENTER, color=MUTED)
text(s, 5.6, row_y + 0.92, 3.2, 0.3, "~51% fewer bytes", size=12, align=PP_ALIGN.CENTER, color=GREEN, bold=True)
for ax in (3.05, 8.25, 10.75):
    arrow(s, ax, row_y + 0.5, 0.32, 0.24)
# pipeline
text(s, 0.9, 4.15, 11.5, 0.5, "Per-flow decision pipeline (Gateway A)", size=18, bold=True, color=INK)
steps = [("1", "Entropy\nprobe", "≥7.5 b/byte\n→ bypass"),
         ("2", "Small-pkt\nguard", "<512 B\n→ pass"),
         ("3", "Class\nceiling", "control/RT\n→ fast cap"),
         ("4", "CPU\ngovernor", "load high\n→ shed tiers"),
         ("5", "Latency\nbudget", "strongest\n≤5 ms"),
         ("6", "Lossless\nverify", "byte-exact\nor pass")]
pw, ph, pgap, py = 1.78, 1.45, 0.16, 4.85
px = 0.9
for i, (n, title, sub) in enumerate(steps):
    f = "13351F" if n == "6" else PANEL
    lc = GREEN if n == "6" else None
    card(s, px, py, pw, ph, fill=f, line=lc)
    text(s, px + 0.18, py + 0.16, pw - 0.3, 0.35,
         [[(n + " ", {"color": (GREEN if n=="6" else INDIGO), "bold": True})]], size=14)
    text(s, px + 0.18, py + 0.5, pw - 0.3, 0.55,
         [[(l, {})] for l in title.split("\n")], size=14, bold=True, color=INK, line_spacing=0.95)
    text(s, px + 0.18, py + 1.0, pw - 0.3, 0.4,
         [[(l, {})] for l in sub.split("\n")], size=11, color=MUTED, line_spacing=0.95)
    if i < 5:
        arrow(s, px + pw + 0.0, py + 0.55, 0.16, 0.3,
              color=(GREEN if i == 4 else INDIGO))
    px += pw + pgap

# ============================ Slide 5 — Codec ladder ============================
s = slide()
text(s, 0.9, 0.55, 11.5, 0.8, "The codec ladder", size=34, bold=True, font=HEAD)
text(s, 0.9, 1.45, 11.6, 0.6,
     "A small ladder of lossless codecs spans the speed/ratio space. The policy climbs only as high as the budget allows.",
     size=16, color=MUTED)
ladder = [
    ("passthrough", "bypass · 1.0× · ~0 CPU", "opaque / small / no-gain traffic", SLATE),
    ("lz-fast  (LZ4)", "~260+ MB/s", "latency-critical & high-volume flows", GREEN),
    ("lz-balanced  (Zstd-3)", "strong ratio, modest CPU", "default for web / API traffic", INDIGO),
    ("lz-max  (Zstd-19 / Brotli)", "max ratio, heavy CPU", "bulk / elastic flows with headroom", FUCHSIA),
]
ly = 2.45
for name, perf, role, c in ladder:
    card(s, 0.9, ly, 11.5, 1.0)
    dot(s, 1.25, ly + 0.36, 0.28, c)
    text(s, 1.75, ly + 0.18, 5.0, 0.5, name, size=18, bold=True, color=c)
    text(s, 1.75, ly + 0.6, 6.0, 0.35, role, size=13, color=MUTED)
    text(s, 8.2, ly + 0.3, 4.0, 0.5, perf, size=14, color=INK, align=PP_ALIGN.RIGHT)
    ly += 1.12
text(s, 0.9, 7.0, 11.5, 0.4,
     [[("Plus per-class trained dictionaries", {"color": INK, "bold": True}),
       (" — so small, repetitive messages compress like large ones.", {"color": MUTED})]], size=14)

# ============================ Slide 6 — Results ============================
s = slide()
text(s, 0.9, 0.55, 11.5, 0.8, "Results — end-to-end simulation", size=34, bold=True, font=HEAD)
text(s, 0.9, 1.45, 11.6, 0.6,
     "Realistic mixed workload (logs, JSON, HTML, video, TLS, BGP, RTP) through the adaptive gateway.",
     size=16, color=MUTED)
stats = [("51.2%", "bandwidth saved", GREEN),
         ("2.05×", "overall ratio", INDIGO),
         ("1.79 ms", "avg added latency", INDIGO),
         ("100%", "lossless verified", GREEN)]
sw, sgap = 2.78, 0.24; sx = 0.9; sy = 2.7
for v, l, c in stats:
    card(s, sx, sy, sw, 2.0)
    text(s, sx, sy + 0.45, sw, 0.9, v, size=40, bold=True, color=c, align=PP_ALIGN.CENTER, font=HEAD)
    text(s, sx, sy + 1.4, sw, 0.4, l, size=13, color=MUTED, align=PP_ALIGN.CENTER)
    sx += sw + sgap
card(s, 0.9, 5.05, 11.5, 1.65, fill=PANEL2)
text(s, 1.25, 5.3, 11.0, 0.5,
     [[("Honest by design: ", {"color": AMBER, "bold": True}),
       ("the cap comes from encrypted traffic the gateway correctly refuses to compress.", {"color": INK})]],
     size=16)
text(s, 1.25, 5.9, 11.0, 0.7,
     "Value isn't a single ratio — it's extracting maximum gain from the compressible fraction "
     "while spending zero CPU on the rest, all within the latency budget.", size=14, color=MUTED)

# ============================ Slide 7 — Baseline comparison ============================
s = slide()
text(s, 0.9, 0.55, 11.5, 0.8, "Why “just compress everything” fails", size=32, bold=True, font=HEAD)
text(s, 0.9, 1.4, 11.6, 0.6,
     "Same traffic, two strategies: naive (max codec on every flow) vs the adaptive policy.",
     size=16, color=MUTED)
# white card holding the chart
card(s, 0.9, 2.15, 8.3, 4.6, fill="FFFFFF")
img = os.path.join(HERE, "comparison.png")
if os.path.exists(img):
    s.shapes.add_picture(img, Inches(1.05), Inches(2.55), width=Inches(8.0))
# takeaway column
card(s, 9.45, 2.15, 2.95, 4.6, fill=PANEL)
text(s, 9.75, 2.5, 2.4, 0.5, "Takeaway", size=18, bold=True, color=INDIGO)
text(s, 9.75, 3.15, 2.45, 1.2,
     [[("≈95%", {"color": GREEN, "bold": True, "size": 34})], [("of the savings", {"color": MUTED, "size": 13})]],
     size=34, font=HEAD, line_spacing=0.95)
text(s, 9.75, 4.35, 2.45, 1.2,
     [[("15%", {"color": GREEN, "bold": True, "size": 34})], [("of the CPU", {"color": MUTED, "size": 13})]],
     size=34, font=HEAD, line_spacing=0.95)
text(s, 9.75, 5.65, 2.45, 1.0,
     "Naive blows the 5 ms budget on 48 flows; adaptive on 6. CPU = cost = can the box keep up.",
     size=12.5, color=MUTED)

# ============================ Slide 8 — Demo + future (close) ============================
s = slide()
text(s, 0.9, 0.8, 11.5, 0.9, "Working demo + what's next", size=34, bold=True, font=HEAD, color=INK)
card(s, 0.9, 2.0, 5.7, 4.3, fill=PANEL)
text(s, 1.25, 2.3, 5.0, 0.5, "Live demo (React)", size=20, bold=True, color=INDIGO)
for i, t in enumerate([
    "Animated backbone topology with live packets",
    "Real in-browser gzip on generated traffic",
    "Bandwidth / CPU / latency meters update live",
    "Sliders: traffic intensity + CPU budget",
    "Watch the governor downgrade tiers in real time"]):
    dot(s, 1.3, 3.05 + i * 0.62, 0.14, GREEN)
    text(s, 1.6, 2.95 + i * 0.62, 4.8, 0.5, t, size=14, color=INK)
card(s, 6.95, 2.0, 5.45, 4.3, fill=PANEL)
text(s, 7.3, 2.3, 5.0, 0.5, "Roadmap", size=20, bold=True, color=FUCHSIA)
for i, t in enumerate([
    "Real Zstd + trained per-class dictionaries",
    "Cross-flow dedup (content-defined chunking)",
    "Online learning of class → codec policy",
    "Hardware offload (DPU / SmartNIC) for higher ceilings",
    "Windowed chunking to remove large-flow breaches"]):
    dot(s, 7.35, 3.05 + i * 0.62, 0.14, FUCHSIA)
    text(s, 7.65, 2.95 + i * 0.62, 4.5, 0.5, t, size=14, color=INK)
text(s, 0.9, 6.75, 11.5, 0.5,
     [[("Adaptive Backbone Compression Gateway", {"color": INK, "bold": True}),
       ("   ·   React + FastAPI + Python   ·   lossless · low-latency · cost-aware", {"color": MUTED})]],
     size=13, align=PP_ALIGN.CENTER)

out = os.path.join(HERE, "pitch_deck.pptx")
prs.save(out)
print("Saved", out)
