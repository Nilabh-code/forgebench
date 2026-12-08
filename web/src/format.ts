/* ForgeBench — display formatting helpers. All numbers tabular-nums in UI. */

export function fmtDuration(sec: number | null | undefined): string {
  if (sec == null || !isFinite(sec) || sec < 0) return '—'
  const s = Math.round(sec)
  if (s < 60) return `${s}s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, '0')}s`
  const h = Math.floor(m / 60)
  return `${h}h ${String(m % 60).padStart(2, '0')}m`
}

/** Compact ETA like "~18m". */
export function fmtEta(sec: number | null | undefined): string {
  if (sec == null || !isFinite(sec) || sec <= 0) return '—'
  if (sec < 90) return `~${Math.round(sec)}s`
  const m = Math.round(sec / 60)
  return m >= 60 ? `~${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `~${m}m`
}

export function fmtNum(v: number | null | undefined, digits = 1): string {
  if (v == null || !isFinite(v)) return '—'
  return v.toFixed(digits)
}

export function fmtMib(mib: number | null | undefined): string {
  if (mib == null || !isFinite(mib)) return '—'
  return (mib / 1024).toFixed(1)
}

export function fmtSeconds(s: number | null | undefined, digits = 2): string {
  if (s == null || !isFinite(s)) return '—'
  return `${s.toFixed(digits)}s`
}

export function fmtLr(lr: number | null | undefined): string {
  if (lr == null || !isFinite(lr)) return '—'
  if (lr === 0) return '0'
  if (lr >= 0.01 || lr >= 1) return String(+lr.toFixed(4))
  const exp = Math.floor(Math.log10(lr))
  const mant = lr / 10 ** exp
  return `${+mant.toFixed(1)}e${exp}`
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return String(iso)
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) +
    ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', hour12: false })
}

export function fmtRelative(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  const diff = (Date.now() - d.getTime()) / 1000
  if (diff < 3600) return `${Math.max(1, Math.round(diff / 60))}m ago`
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`
  return `${Math.round(diff / 86400)}d ago`
}

export function fmtClock(totalSec: number): string {
  const s = Math.max(0, Math.floor(totalSec))
  const m = Math.floor(s / 60)
  return `${m}m ${String(s % 60).padStart(2, '0')}s`
}

/** Short id for chips: last path segment. */
export function shortId(id: string | undefined): string {
  if (!id) return '—'
  const parts = id.split('/')
  return parts[parts.length - 1] || id
}

export function modelDatasetLine(model?: string, dataset?: string): string {
  return `${shortId(model)} · ${shortId(dataset)}`
}

/** Delta with direction-aware goodness: lower-is-better for loss/latency, higher for tps/acc. */
export function deltaInfo(
  base: number | null | undefined,
  ft: number | null | undefined,
  better: 'lower' | 'higher',
): { text: string; good: boolean; arrow: string } | null {
  if (base == null || ft == null || !isFinite(base) || !isFinite(ft)) return null
  const diff = ft - base
  const up = diff > 0
  const arrow = up ? '▲' : diff < 0 ? '▼' : '—'
  let text: string
  if (base !== 0 && isFinite(diff / base)) {
    text = `${up ? '+' : '−'}${Math.abs((diff / base) * 100).toFixed(1)}% ${arrow}`
  } else {
    text = `${up ? '+' : '−'}${Math.abs(diff).toFixed(2)} ${arrow}`
  }
  const good = better === 'lower' ? diff < 0 : diff > 0
  return { text, good, arrow }
}