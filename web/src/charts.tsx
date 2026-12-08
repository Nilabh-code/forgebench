/* ForgeBench — Recharts wrappers (PAPER styling rules).
   Grid rgba(20,20,20,.12); base series #2F6FED, FT series #F0561D; 2.5–3.5px strokes. */
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { MetricPoint } from './types'

const GRID = 'rgba(20,20,20,0.12)'
const BASE = '#2F6FED'
const FT = '#F0561D'
const INK = '#141414'
const MUTED = '#57534E'

const tooltipStyle = {
  contentStyle: {
    background: '#FFFFFF',
    border: '2px solid #141414',
    borderRadius: 8,
    boxShadow: '3px 3px 0 #141414',
    fontFamily: '"JetBrains Mono", monospace',
    fontSize: 12,
  },
  labelStyle: { color: MUTED, fontFamily: '"JetBrains Mono", monospace', fontSize: 11 },
}

const axisProps = {
  tick: { fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fill: MUTED },
  stroke: GRID,
  tickLine: false,
}

/* ---------------- live loss curve (S2b) ---------------- */

export function LiveLossChart({ points }: { points: MetricPoint[] }) {
  if (points.length === 0) {
    return (
      <div className="skeleton" style={{ height: 200 }} aria-label="loss curve loading" />
    )
  }
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={points} margin={{ top: 8, right: 12, bottom: 4, left: -14 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="0" vertical={false} />
        <XAxis dataKey="step" {...axisProps} minTickGap={40} />
        <YAxis {...axisProps} width={54} domain={['auto', 'auto']} />
        <Tooltip {...tooltipStyle} />
        <Line
          type="monotone" dataKey="loss" name="fine-tuned (live)"
          stroke={FT} strokeWidth={3} dot={false}
          activeDot={{ r: 5, fill: FT, stroke: INK, strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}

/* ---------------- overlaid base vs FT loss (S3) ---------------- */

export function OverlayLossChart({
  base, ft,
}: { base: MetricPoint[]; ft: MetricPoint[] }) {
  // Merge on index of the shared x (step).
  const maxLen = Math.max(base.length, ft.length)
  const data = Array.from({ length: maxLen }, (_, i) => ({
    step: ft[i]?.step ?? base[i]?.step ?? i,
    base: base[i]?.loss ?? null,
    ft: ft[i]?.loss ?? null,
  }))
  if (maxLen === 0) {
    return <div className="skeleton" style={{ height: 200 }} aria-label="loss chart loading" />
  }
  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: -14 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="step" {...axisProps} minTickGap={40} />
        <YAxis {...axisProps} width={54} domain={['auto', 'auto']} />
        <Tooltip {...tooltipStyle} />
        <Legend
          wrapperStyle={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: MUTED }}
          iconType="plainline"
        />
        <Line
          type="monotone" dataKey="base" name="base"
          stroke={BASE} strokeWidth={2.5} strokeDasharray="5 5" dot={false}
          isAnimationActive={false} connectNulls
        />
        <Line
          type="monotone" dataKey="ft" name="fine-tuned"
          stroke={FT} strokeWidth={3.5} dot={false}
          isAnimationActive={false} connectNulls
        />
      </LineChart>
    </ResponsiveContainer>
  )
}

/* ---------------- TPS bars (S3) ---------------- */

export function TpsBars({ base, ft }: { base: number | null; ft: number | null }) {
  const data = [
    { name: 'base', tps: base ?? 0, fill: BASE },
    { name: 'tuned', tps: ft ?? 0, fill: FT },
  ]
  return (
    <div>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: -14 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="name" {...axisProps} tickLine={false} />
          <YAxis {...axisProps} width={54} unit="" />
          <Tooltip {...tooltipStyle} cursor={{ fill: 'rgba(20,20,20,0.05)' }} />
          <Bar dataKey="tps" name="decode t/s" radius={[6, 6, 0, 0]} isAnimationActive={false}>
            {data.map((d, i) => <Cell key={i} fill={d.fill} stroke={INK} strokeWidth={2} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <div className="legend" style={{ justifyContent: 'center' }}>
        <span className="mono tnum" style={{ fontWeight: 700 }}>{base != null ? base.toFixed(1) : '—'} t/s base</span>
        <span className="mono tnum" style={{ fontWeight: 700 }}>{ft != null ? ft.toFixed(1) : '—'} t/s tuned</span>
      </div>
    </div>
  )
}