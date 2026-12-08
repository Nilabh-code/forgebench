/* ForgeBench — S5 run history (table + filters + replay + rerun). */
import { useMemo, useState } from 'react'
import type { Forge } from './forge'
import type { RunSummary } from './types'
import { fmtDate, fmtDuration } from './format'

type Filter = 'all' | 'complete' | 'failed'

function resultChip(r: RunSummary): { cls: string; label: string } {
  const s = (r.status ?? '').toLowerCase()
  if (s === 'done' || s === 'complete' || s === 'completed') return { cls: 'res-ok', label: '✓ COMPLETE' }
  if (s === 'failed' || s === 'error' || s === 'oom') return { cls: 'res-bad', label: s === 'oom' ? '✕ OOM' : '✕ FAILED' }
  if (s === 'canceled' || s === 'cancelled') return { cls: 'res-part', label: '⏹ CANCELED' }
  if (s === 'running') return { cls: 'res-part', label: '▶ RUNNING' }
  return { cls: 'res-part', label: `◷ ${(r.status ?? 'partial').toUpperCase()}` }
}

function durationOf(r: RunSummary): string {
  if (r.duration_s != null) return fmtDuration(r.duration_s)
  if (r.created_at && r.finished_at) {
    const d = (new Date(r.finished_at).getTime() - new Date(r.created_at).getTime()) / 1000
    if (isFinite(d) && d > 0) return fmtDuration(d)
  }
  return '—'
}

export function HistoryScreen({ f }: { f: Forge }) {
  const [filter, setFilter] = useState<Filter>('all')
  const [q, setQ] = useState('')

  const rows = useMemo(() => {
    return f.history.filter(r => {
      const s = (r.status ?? '').toLowerCase()
      if (filter === 'complete' && !(s === 'done' || s === 'complete' || s === 'completed')) return false
      if (filter === 'failed' && !(s === 'failed' || s === 'error' || s === 'canceled' || s === 'cancelled')) return false
      if (q) {
        const hay = `${r.model ?? ''} ${r.dataset ?? ''}`.toLowerCase()
        if (!hay.includes(q.toLowerCase())) return false
      }
      return true
    })
  }, [f.history, filter, q])

  return (
    <section className="screen" aria-label="run history">
      <div className="page-head">
        <div>
          <div className="stencil">archive</div>
          <h1 style={{ margin: '6px 0 0' }}>Run history</h1>
        </div>
        <span className="spacer" />
        <button className="btn btn-forge" onClick={() => f.setView('start')}>＋ New run</button>
      </div>

      <div className="hist-filters">
        {(['all', 'complete', 'failed'] as Filter[]).map(fl => (
          <button key={fl} className={`chip${filter === fl ? ' on' : ''}`} onClick={() => setFilter(fl)}>
            {fl[0].toUpperCase() + fl.slice(1)}
          </button>
        ))}
        <input
          value={q}
          placeholder="search model / dataset…"
          onChange={e => setQ(e.target.value)}
          aria-label="search runs"
        />
      </div>

      {f.historyError ? (
        <div className="banner danger" style={{ marginTop: 20 }}>
          <b>✕ {f.historyError}</b>
          <span className="spacer" />
          <button className="btn" onClick={() => void f.loadHistory()}>Retry</button>
        </div>
      ) : rows.length === 0 ? (
        <div className="empty-state" style={{ marginTop: 20 }}>
          {f.history.length === 0
            ? <>No runs yet — the first one starts in 30 seconds.<br /><br /><button className="btn btn-forge" onClick={() => f.setView('start')}>＋ New run</button></>
            : 'nothing matches the filter.'}
        </div>
      ) : (
        <div className="hist-wrap">
          <table className="hist-table">
            <thead>
              <tr><th>date</th><th>model / dataset</th><th>result</th><th>time</th><th>Δ error</th><th /></tr>
            </thead>
            <tbody>
              {rows.map(r => {
                const chip = resultChip(r)
                const dErr = r.delta_err != null
                  ? `${r.delta_err > 0 ? '+' : '−'}${Math.abs(r.delta_err * 100).toFixed(1)}%`
                  : r.eval_loss_base != null && r.eval_loss_ft != null
                    ? `${r.eval_loss_base.toFixed(2)}→${r.eval_loss_ft.toFixed(2)}`
                    : '—'
                return (
                  <tr
                    key={r.run_id}
                    onClick={() => void f.openRun(r.run_id, true)}
                    title="read-only replay"
                  >
                    <td>{fmtDate(r.created_at)}</td>
                    <td>{r.model ?? ''} · {r.dataset ?? ''}</td>
                    <td><span className={`res-chip ${chip.cls}`}>{chip.label}</span></td>
                    <td className="tnum">{durationOf(r)}</td>
                    <td className="tnum">{dErr}</td>
                    <td>
                      <span className="open" onClick={e => { e.stopPropagation(); void f.openRun(r.run_id, true) }}>[open]</span>
                      {' '}
                      <span className="open" onClick={e => { e.stopPropagation(); f.rerunConfig({ model: r.model, dataset: r.dataset }) }} title="rerun config (R)">[rerun]</span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="hist-note">row click = read-only replay · [rerun] = 1-click config replay</div>
    </section>
  )
}