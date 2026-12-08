/* ForgeBench — S3 Compare (base vs fine-tuned). */
import type { Forge } from './forge'
import type { CompareMetric, CompareSample } from './types'
import { fmtDuration, deltaInfo } from './format'
import { OverlayLossChart, TpsBars } from './charts'

const ROW_DEFS: { name: string; label: string; better: 'lower' | 'higher'; fmt: (v: number) => string; note?: string }[] = [
  { name: 'eval_loss', label: 'eval loss (held-out)', better: 'lower', fmt: v => v.toFixed(2) },
  { name: 'accuracy', label: 'eval accuracy (slice)', better: 'higher', fmt: v => (v <= 1 ? `${(v * 100).toFixed(1)}%` : `${v.toFixed(1)}%`) },
  { name: 'tps', label: 'decode TPS', better: 'higher', fmt: v => v.toFixed(1), note: 'adapter overhead' },
  { name: 'p95', label: 'p95 latency', better: 'lower', fmt: v => `${v.toFixed(2)}s` },
]

function pick(metrics: CompareMetric[] | undefined, key: string) {
  return metrics?.find(m => m.name.toLowerCase().includes(key.toLowerCase()))
}

export function CompareScreen({ f }: { f: Forge }) {
  const cmp = f.compareData
  const metrics = cmp?.metrics ?? []
  const samples: CompareSample[] = (cmp?.samples ?? f.samples as CompareSample[]) ?? []
  const baseLoss = cmp?.loss_base ?? []
  const ftLoss = cmp?.loss_ft ?? []
  const tpsM = pick(metrics, 'tps')
  const tpsBase = tpsM?.base ?? null
  const tpsFt = tpsM?.ft ?? null

  const rows = ROW_DEFS.map(def => {
    const m = pick(metrics, def.name.split('_')[0])
    const base = m?.base ?? null
    const ft = m?.ft ?? null
    const d = deltaInfo(base, ft, def.better)
    return { def, base, ft, d, note: m?.note ?? def.note }
  })

  const totalS = cmp?.duration_s ?? f.elapsedS

  return (
    <section className="screen" aria-label="compare">
      <div className="stencil">base vs fine-tuned</div>
      <h1 style={{ margin: '6px 0 4px' }}>The diff</h1>
      <div className="page-sub">
        {f.run?.model ?? f.run?.config?.model} · {f.run?.config?.epochs ?? f.config.epochs} epochs
        {totalS > 0 ? ` · ${fmtDuration(totalS)} total` : ''} · same 5 eval prompts
        {f.stageStates.verify === 'failed' && <span style={{ color: 'var(--red)', fontWeight: 700 }}> · verify had 1 failure</span>}
      </div>

      {!cmp && (
        <div className="empty-state" style={{ marginTop: 20 }}>
          compare data assembles after the verify stage — charts and deltas land here.
        </div>
      )}

      {cmp && (
        <>
          <table className="cmp-table">
            <thead>
              <tr><th>metric</th><th>base</th><th>fine-tuned</th><th>Δ</th></tr>
            </thead>
            <tbody>
              {rows.map(({ def, base, ft, d, note }) => (
                <tr key={def.name}>
                  <td>{def.label}</td>
                  <td className="tnum">{base != null ? def.fmt(base) : '—'}</td>
                  <td className="tnum">{ft != null ? def.fmt(ft) : '—'}</td>
                  <td>
                    {d ? (
                      <span className={d.good ? 'delta-up' : 'delta-dn'}>
                        {d.text}
                        {note && <span className="delta-note"> ({note})</span>}
                      </span>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="cmp-grid">
            <div className="chartwrap">
              <div className="head"><span className="stencil">loss curves — overlaid</span></div>
              <OverlayLossChart base={baseLoss} ft={ftLoss} />
              <div className="legend">
                <span><i style={{ background: 'var(--blue)' }} />base</span>
                <span><i style={{ background: 'var(--forge)' }} />fine-tuned</span>
              </div>
            </div>
            <div className="chartwrap">
              <div className="head"><span className="stencil">decode TPS — base vs tuned</span></div>
              <TpsBars base={tpsBase} ft={tpsFt} />
            </div>
          </div>

          {samples.length > 0 && (
            <div className="samples">
              <div className="stencil" style={{ marginTop: 24 }}>sample outputs — same 5 prompts</div>
              {samples.map((s, i) => (
                <div className="sample" key={i}>
                  <div className="p">prompt {i + 1} · “{(s.prompt ?? '').slice(0, 90)}”</div>
                  <div className="cols">
                    <div className="col base"><b>base</b>{s.base ?? '—'}</div>
                    <div className="col ft"><b>fine-tuned</b>{s.ft ?? '—'}</div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div style={{ textAlign: 'right', marginTop: 20, display: 'flex', gap: 12, justifyContent: 'flex-end' }}>
            <button className="btn" onClick={() => void f.copySummary()} title="Copy summary (C)">⧉ Copy summary</button>
            <button className="btn btn-forge" style={{ padding: '13px 28px', fontSize: 14 }} onClick={() => f.gotoSlot('card')}>
              Finish → result card ▸
            </button>
          </div>
        </>
      )}
    </section>
  )
}