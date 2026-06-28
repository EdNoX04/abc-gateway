// Adaptive Backbone Compression gateway — browser engine.
// Pure logic, no React. Uses the native CompressionStream (gzip) for real bytes.

export const ENTROPY_BYPASS = 7.5;
export const SMALL = 512;
export const LAT_BUDGET = 5.0; // ms

export const CODECS = {
  passthrough: { mbps: 100000, cpu: 0, tier: 0, color: "#5f74a3" },
  "lz-fast": { mbps: 260, cpu: 0.2, tier: 1, color: "#39d98a" },
  "lz-balanced": { mbps: 150, cpu: 0.45, tier: 2, color: "#6d8bff" },
  "lz-max": { mbps: 12, cpu: 0.9, tier: 3, color: "#c06bff" },
};

export const CLASS_MAX = { control: 1, realtime: 1, web: 2, bulk: 3, opaque: 0 };

const enc = new TextEncoder();

function logs(n) {
  let s = "";
  for (let i = 0; i < n; i++) {
    const lv = ["INFO", "WARN", "ERROR", "DEBUG"][i % 4];
    s += `2026-06-28T10:${i % 60} ${lv} svc=api req=${1000 + (i * 7) % 9000} lat_ms=${(i * 13) % 400} path=/v1/users/${i % 500} status=200\n`;
  }
  return enc.encode(s);
}
function jsonp(n) {
  const a = [];
  for (let i = 0; i < n; i++)
    a.push(`{"id":${i},"user":"user_${i % 200}","active":true,"role":"member","score":${i % 100},"city":"Bengaluru"}`);
  return enc.encode("[" + a.join(",") + "]");
}
function html(n) {
  const b =
    '<div class="card"><h2>Title</h2><p>Lorem ipsum dolor sit amet consectetur.</p><a href="/link">more</a></div>';
  return enc.encode("<html><body>" + b.repeat(n) + "</body></html>");
}
function rand(n) {
  const a = new Uint8Array(n);
  crypto.getRandomValues(a);
  return a;
}

export function makeFlow() {
  const r = Math.random();
  if (r < 0.18) return { klass: "opaque", data: rand(40000 + ((Math.random() * 200000) | 0)) };
  if (r < 0.3) return { klass: "opaque", data: rand(60 + ((Math.random() * 200) | 0)) };
  if (r < 0.36) return { klass: "control", data: rand(40 + ((Math.random() * 120) | 0)) };
  if (r < 0.62)
    return {
      klass: "web",
      data: Math.random() < 0.5 ? jsonp(800 + ((Math.random() * 4000) | 0)) : html(400 + ((Math.random() * 2500) | 0)),
    };
  return { klass: "bulk", data: logs(2000 + ((Math.random() * 12000) | 0)) };
}

export function entropy(u8) {
  const N = Math.min(u8.length, 65536);
  if (!N) return 0;
  const c = new Uint32Array(256);
  for (let i = 0; i < N; i++) c[u8[i]]++;
  let e = 0;
  for (let i = 0; i < 256; i++) {
    if (c[i]) {
      const p = c[i] / N;
      e -= p * Math.log2(p);
    }
  }
  return e;
}

export async function gzipLen(u8) {
  const cs = new CompressionStream("gzip");
  const w = cs.writable.getWriter();
  w.write(u8);
  w.close();
  const buf = await new Response(cs.readable).arrayBuffer();
  return buf.byteLength;
}

export const serMs = (bytes, mbps) => (bytes / 1e6) / mbps * 1000;

export function choose(klass, size, ent, cpu, opts) {
  if (opts.bypass && ent >= ENTROPY_BYPASS) return ["passthrough", "high-entropy → bypass"];
  if (CLASS_MAX[klass] === 0) return ["passthrough", "opaque class"];
  if (size < SMALL) return ["passthrough", "small packet"];

  let ceil = opts.maxmode ? 3 : CLASS_MAX[klass];
  const budget = opts.cpuBudget;
  if (cpu > Math.min(85, budget)) ceil = Math.min(ceil, 1);
  else if (cpu > Math.min(65, budget - 15)) ceil = Math.min(ceil, 2);

  let chosen = "lz-fast";
  for (const [name, spec] of Object.entries(CODECS)) {
    if (spec.tier === 0 || spec.tier > ceil) continue;
    if (serMs(size, spec.mbps) <= LAT_BUDGET && spec.tier >= CODECS[chosen].tier) chosen = name;
  }
  return [chosen, ""];
}

// Returns { flow, cpu } given current cpu load and the user options.
export async function processFlow(id, cpu, opts, rate) {
  const { klass, data } = makeFlow();
  const size = data.length;
  const ent = entropy(data);
  let [codec, reason] = choose(klass, size, ent, cpu, opts);
  let sent = size,
    ratio = 1;

  if (codec !== "passthrough") {
    let g = await gzipLen(data);
    if (codec === "lz-fast") g = Math.min(size, Math.round(size - (size - g) * 0.82));
    if (codec === "lz-max") g = Math.max(1, Math.round(size - (size - g) * 1.12));
    if (g >= size) {
      codec = "passthrough";
      reason = "no gain";
    } else {
      sent = g;
      ratio = size / g;
    }
  }

  const spec = CODECS[codec];
  const lat = serMs(size, spec.mbps);

  // CPU utilisation: a load reservoir that decays toward idle each flow and is
  // pushed up by compression work (codec per-byte cost × bytes × traffic rate).
  // Unlike a one-way accumulator it settles at a realistic level and recovers
  // when traffic eases, so the governor can demonstrate the full codec ladder:
  // light traffic → balanced/max; heavy traffic or a low CPU budget → fast.
  const IDLE = 15;
  const add = codec === "passthrough" ? 0 : spec.cpu * Math.min(1, size / 300000) * 9 * (rate / 5);
  const nextCpu = Math.max(IDLE, Math.min(99, cpu - (cpu - IDLE) * 0.06 + add));

  return {
    flow: {
      id,
      klass,
      size,
      ent: ent.toFixed(2),
      codec,
      ratio,
      lat,
      reason: reason || "lossless ✓",
    },
    cpu: nextCpu,
  };
}
