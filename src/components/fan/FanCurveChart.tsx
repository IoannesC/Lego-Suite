import { FC, useId } from "react";

type Props = { curve: Record<string, any> };

const W = 300;
const H = 150;
const PAD = { l: 34, r: 10, t: 10, b: 22 };
const ACCENT = "#3b9cff";

const FanCurveChart: FC<Props> = ({ curve }) => {
  const uid = useId().replace(/:/g, "");
  const temps = Object.keys(curve)
    .filter((k) => /^\d+$/.test(k))
    .map(Number)
    .sort((a, b) => a - b);
  if (temps.length < 2) return null;

  const pw = W - PAD.l - PAD.r;
  const ph = H - PAD.t - PAD.b;
  const x = (t: number) =>
    PAD.l + ((t - temps[0]) / (temps[temps.length - 1] - temps[0])) * pw;
  const y = (v: number) => PAD.t + ph - ((v - 5) / 110) * ph;

  const pts = temps.map((t) => ({ t, px: x(t), py: y(Number(curve[t])) }));
  let d = `M ${pts[0].px} ${pts[0].py}`;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const mx = (a.px + b.px) / 2;
    d += ` C ${mx} ${a.py}, ${mx} ${b.py}, ${b.px} ${b.py}`;
  }
  const baseY = PAD.t + ph;
  const area = `${d} L ${pts[pts.length - 1].px} ${baseY} L ${pts[0].px} ${baseY} Z`;

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      <defs>
        <linearGradient id={`fill${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={ACCENT} stopOpacity="0.45" />
          <stop offset="100%" stopColor={ACCENT} stopOpacity="0.02" />
        </linearGradient>
      </defs>
      <rect
        x={PAD.l}
        y={PAD.t}
        width={pw}
        height={ph}
        rx="6"
        fill="rgba(255,255,255,0.05)"
      />
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line
            x1={PAD.l}
            x2={W - PAD.r}
            y1={y(Math.max(v, 5))}
            y2={y(Math.max(v, 5))}
            stroke="rgba(255,255,255,0.12)"
            strokeDasharray="3 3"
          />
          <text
            x={PAD.l - 5}
            y={y(Math.max(v, 5)) + 3}
            fontSize="8"
            fill="#9ca3af"
            textAnchor="end"
          >
            {v}%
          </text>
        </g>
      ))}
      {pts.map((p) => (
        <text
          key={p.t}
          x={p.px}
          y={H - 7}
          fontSize="8"
          fill="#9ca3af"
          textAnchor="middle"
        >
          {p.t}°
        </text>
      ))}
      <path d={area} fill={`url(#fill${uid})`} />
      <path
        d={d}
        fill="none"
        stroke={ACCENT}
        strokeOpacity="0.3"
        strokeWidth="6"
        strokeLinecap="round"
      />
      <path
        d={d}
        fill="none"
        stroke="#7cc0ff"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      {pts.map((p) => (
        <g key={p.t}>
          <circle cx={p.px} cy={p.py} r="4.5" fill="#0f172a" />
          <circle cx={p.px} cy={p.py} r="3" fill={ACCENT} />
        </g>
      ))}
    </svg>
  );
};

export default FanCurveChart;
