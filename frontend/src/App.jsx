import { useEffect, useRef, useState } from "react";
import { CODECS, processFlow } from "./engine.js";

const fmtMB = (b) => (b / 1e6).toFixed(2);

const LEGEND = [
  ["lz-fast", "#39d98a"],
  ["lz-balanced", "#6d8bff"],
  ["lz-max", "#c06bff"],
  ["passthrough (bypassed)", "#5f74a3"],
];

function Stat({ label, value, sub, accent }) {
  return (
    <div className="rounded-2xl border border-[#1d2b50] bg-gradient-to-b from-[#0e1730] to-[#0b1226] px-4 py-3">
      <div className="text-[11px] uppercase tracking-wider text-[#8aa0c9]">{label}</div>
      <div className="mt-0.5 text-2xl font-bold" style={accent ? { color: accent } : undefined}>
        {value} {sub && <span className="text-xs font-medium text-[#8aa0c9]">{sub}</span>}
      </div>
    </div>
  );
}

export default function App() {
  const [running, setRunning] = useState(false);
  const [stats, setStats] = useState({ inB: 0, outB: 0, latSum: 0, latN: 0, cpu: 30 });
  const [flows, setFlows] = useState([]);
  const [packets, setPackets] = useState([]);
  const [rate, setRate] = useState(5);
  const [cpuBudget, setCpuBudget] = useState(100);
  const [maxmode, setMaxmode] = useState(false);
  const [bypass, setBypass] = useState(true);

  // refs to avoid stale closures inside the interval
  const cpuRef = useRef(30);
  const idRef = useRef(0);
  const optsRef = useRef({});
  const rateRef = useRef(5);
  optsRef.current = { maxmode, bypass, cpuBudget };
  rateRef.current = rate;

  const addPacket = (color) => {
    const pid = Math.random().toString(36).slice(2);
    setPackets((p) => [...p, { pid, color }]);
    setTimeout(() => setPackets((p) => p.filter((x) => x.pid !== pid)), 900);
  };

  const step = async () => {
    const n = 1 + ((rateRef.current / 3) | 0);
    for (let i = 0; i < n; i++) {
      const { flow, cpu } = await processFlow(++idRef.current, cpuRef.current, optsRef.current, rateRef.current);
      cpuRef.current = cpu;
      addPacket(CODECS[flow.codec].color);
      setStats((s) => ({
        inB: s.inB + flow.size,
        outB: s.outB + (flow.codec === "passthrough" ? flow.size : Math.round(flow.size / flow.ratio)),
        latSum: s.latSum + flow.lat,
        latN: s.latN + 1,
        cpu,
      }));
      setFlows((f) => [flow, ...f].slice(0, 9));
    }
  };

  useEffect(() => {
    if (!running) return;
    const t = setInterval(step, 650);
    return () => clearInterval(t);
  }, [running]);

  const reset = () => {
    setRunning(false);
    cpuRef.current = 30;
    idRef.current = 0;
    setStats({ inB: 0, outB: 0, latSum: 0, latN: 0, cpu: 30 });
    setFlows([]);
    setPackets([]);
  };

  const saved = stats.inB ? (1 - stats.outB / stats.inB) * 100 : 0;
  const ratio = stats.inB ? stats.inB / stats.outB : 1;
  const avgLat = stats.latN ? stats.latSum / stats.latN : 0;
  const cpu = stats.cpu;
  const cpuColor = cpu > 85 ? "#ff6b8a" : cpu > 65 ? "#ffb454" : "#39d98a";

  return (
    <div className="min-h-full px-4 py-6 text-[#e8edff]">
      <div className="mx-auto max-w-5xl">
        <header className="mb-5">
          <h1 className="text-2xl font-bold">
            Adaptive Backbone Compression Gateway{" "}
            <span className="ml-2 rounded-full border border-[#1d2b50] bg-[#13203f] px-2 py-0.5 align-middle text-[11px] text-[#6d8bff]">
              live demo · React
            </span>
          </h1>
          <p className="mt-1 text-[#8aa0c9]">
            Compress at backbone ingress, decompress at egress. The gateway picks a codec per flow,
            balancing ratio, latency, CPU cost, and guaranteed lossless delivery. Compression uses
            the browser&apos;s native gzip on real generated payloads.
          </p>
        </header>

        {/* stats */}
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label="Offered (in)" value={fmtMB(stats.inB)} sub="MB" />
          <Stat label="On the wire" value={fmtMB(stats.outB)} sub="MB" />
          <Stat label="Bandwidth saved" value={`${saved.toFixed(1)}%`} accent="#39d98a" />
          <Stat label="Overall ratio" value={`${ratio.toFixed(2)}×`} />
          <Stat label="Avg added latency" value={avgLat.toFixed(2)} sub="ms" />
          <div className="rounded-2xl border border-[#1d2b50] bg-gradient-to-b from-[#0e1730] to-[#0b1226] px-4 py-3">
            <div className="text-[11px] uppercase tracking-wider text-[#8aa0c9]">Gateway CPU</div>
            <div className="mt-0.5 text-2xl font-bold">{cpu.toFixed(0)}%</div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-[#10182f]">
              <div className="h-full rounded-full transition-all" style={{ width: `${cpu}%`, background: cpuColor }} />
            </div>
          </div>
        </div>

        {/* controls + topology */}
        <div className="rounded-2xl border border-[#1d2b50] bg-gradient-to-b from-[#0e1730] to-[#0b1226] p-4">
          <div className="flex flex-wrap items-center gap-5">
            <button
              onClick={() => setRunning((r) => !r)}
              className="rounded-xl bg-gradient-to-r from-[#6d8bff] to-[#c06bff] px-5 py-2.5 font-bold text-white"
            >
              {running ? "⏸ Pause" : "▶ Start traffic"}
            </button>
            <button onClick={reset} className="rounded-xl border border-[#1d2b50] bg-[#15203f] px-5 py-2.5 font-bold">
              Reset
            </button>
            <label className="flex flex-col gap-1 text-xs text-[#8aa0c9]">
              Traffic intensity
              <input type="range" min="1" max="10" value={rate} onChange={(e) => setRate(+e.target.value)} className="w-40 accent-[#6d8bff]" />
            </label>
            <label className="flex flex-col gap-1 text-xs text-[#8aa0c9]">
              CPU budget · {cpuBudget}%
              <input type="range" min="20" max="100" value={cpuBudget} onChange={(e) => setCpuBudget(+e.target.value)} className="w-40 accent-[#6d8bff]" />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={maxmode} onChange={(e) => setMaxmode(e.target.checked)} /> Max-ratio mode
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={bypass} onChange={(e) => setBypass(e.target.checked)} /> Entropy bypass
            </label>
          </div>

          {/* topology */}
          <div className="relative mt-5 select-none">
            <div className="flex items-stretch justify-between gap-2 text-center text-xs">
              <Node title="Site / DC A" sub="" muted />
              <Node title="Gateway A" sub="ingress · compress" />
              <div className="relative flex flex-1 flex-col items-center justify-center">
                <div className="text-[#8aa0c9]">backbone link (compressed segment)</div>
                <div className="relative my-2 h-4 w-full overflow-hidden rounded-full bg-gradient-to-r from-[#2a3a6e] to-[#3a2a6e]">
                  <div className="h-full rounded-full bg-[#6d8bff]/50 transition-all" style={{ width: `${Math.max(0, 100 - saved * 0.9)}%` }} />
                </div>
                <div className="text-[11px] text-[#5f74a3]">
                  {stats.inB ? `${fmtMB(stats.outB)} MB sent vs ${fmtMB(stats.inB)} MB offered` : "idle"}
                </div>
                {/* packets */}
                {packets.map((p) => (
                  <span
                    key={p.pid}
                    className="pointer-events-none absolute top-[26px] h-3 w-3 rounded-full"
                    style={{ background: p.color, boxShadow: `0 0 8px ${p.color}`, animation: "packet-flow 0.9s linear forwards" }}
                  />
                ))}
              </div>
              <Node title="Gateway B" sub="egress · decompress" />
              <Node title="Site / DC B" sub="" muted />
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-4 text-xs text-[#8aa0c9]">
            {LEGEND.map(([label, color]) => (
              <span key={label}>
                <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-[3px] align-[-1px]" style={{ background: color }} />
                {label}
              </span>
            ))}
          </div>
        </div>

        {/* flows + policy */}
        <div className="mt-4 grid gap-4 lg:grid-cols-[1.35fr_1fr]">
          <div className="rounded-2xl border border-[#1d2b50] bg-gradient-to-b from-[#0e1730] to-[#0b1226] p-4">
            <b>Recent flows</b>
            <table className="mt-2 w-full border-collapse text-[12.5px]">
              <thead>
                <tr className="text-[11px] uppercase tracking-wide text-[#8aa0c9]">
                  <th className="border-b border-[#15203c] py-1.5 text-left">#</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Class</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Size</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Entropy</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Codec</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Ratio</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">+Lat</th>
                  <th className="border-b border-[#15203c] py-1.5 text-left">Decision</th>
                </tr>
              </thead>
              <tbody>
                {flows.length === 0 && (
                  <tr>
                    <td colSpan={8} className="py-6 text-center text-[#5f74a3]">
                      Press “Start traffic” to begin.
                    </td>
                  </tr>
                )}
                {flows.map((f) => (
                  <tr key={f.id}>
                    <td className="border-b border-[#15203c] py-1.5">{f.id}</td>
                    <td className="border-b border-[#15203c] py-1.5">{f.klass}</td>
                    <td className="border-b border-[#15203c] py-1.5">{(f.size / 1000).toFixed(1)} KB</td>
                    <td className="border-b border-[#15203c] py-1.5">{f.ent}</td>
                    <td className="border-b border-[#15203c] py-1.5 font-bold" style={{ color: CODECS[f.codec].color }}>
                      {f.codec}
                    </td>
                    <td className="border-b border-[#15203c] py-1.5">{f.ratio.toFixed(2)}×</td>
                    <td className="border-b border-[#15203c] py-1.5">{f.lat.toFixed(2)} ms</td>
                    <td className="border-b border-[#15203c] py-1.5 text-[#8aa0c9]">{f.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-2xl border border-[#1d2b50] bg-gradient-to-b from-[#0e1730] to-[#0b1226] p-4">
            <b>How the policy decides</b>
            <p className="mt-2 text-xs text-[#8aa0c9]">For every flow the gateway runs this pipeline:</p>
            <ol className="mt-1 list-decimal space-y-1.5 pl-5 text-xs leading-relaxed text-[#8aa0c9]">
              <li><b>Entropy probe</b> — ≥7.5 bits/byte (encrypted/media) ⇒ bypass. No CPU wasted on ~1.0× data.</li>
              <li><b>Small-packet guard</b> — &lt;512 B passes through; headers would dwarf any gain.</li>
              <li><b>Class ceiling</b> — control/realtime capped at the fast codec to protect latency.</li>
              <li><b>CPU governor</b> — as load climbs, expensive tiers are shed automatically.</li>
              <li><b>Latency budget</b> — pick the strongest codec whose serialization delay ≤ 5 ms.</li>
              <li><b>Lossless guarantee</b> — every codec is reversible; expansion falls back to passthrough.</li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}

function Node({ title, sub, muted }) {
  return (
    <div
      className={`flex w-28 flex-col justify-center rounded-xl border px-2 py-3 ${
        muted ? "border-[#1d2b50] bg-[#0b1226]" : "border-[#2b3c6b] bg-[#0e1730]"
      }`}
    >
      <div className={muted ? "text-[#8aa0c9]" : "font-bold text-[#e8edff]"}>{title}</div>
      {sub && <div className="mt-0.5 text-[11px] text-[#8aa0c9]">{sub}</div>}
    </div>
  );
}
