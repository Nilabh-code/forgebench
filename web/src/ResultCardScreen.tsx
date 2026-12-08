/* ForgeBench — S4 result card (hero, screenshotable, html2canvas @2x export). */
import { useEffect, useRef, useState } from 'react'
import type { Forge } from './forge'
import type { CompareMetric } from './types'
import { fmtDuration, fmtLr, fmtNum } from './format'

const EXPORT_W = 1200
const EXPORT_H = 675

function pick(metrics: CompareMetric[] | undefined, key: string): CompareMetric | undefined {
  return metrics?.find(m => m.name.toLowerCase().includes(key.toLowerCase()))
}

export function ResultCardScreen({ f }: { f: Forge }) {
  const cmp = f.compareData
  const metrics = cmp?.metrics ?? []
  const cfg = f.run?.config ?? f.config
  const model = (f.run?.model ?? cfg.model ?? '') as string
  const dataset = (f.run?.dataset ?? cfg.dataset ?? '') as string

  const lossM = pick(metrics, 'loss')
  const accM = pick(metrics, 'acc')
  const tpsM = pick(metrics, 'tps')
  const ttftM = pick(metrics, 'ttft')
  const vramM = pick(metrics, 'vram')
  const verifyPassed = f.stageStates.verify !== 'failed' && (f.stageStates.verify === 'done' || f.run?.status === 'done')

  // Fit the fixed 1200×675 slab into the available width via CSS scale.
  const wrapRef = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)
  useEffect(() => {
    const el = wrapRef.current
    if (!el) return
    const update = () => {
      const w = el.clientWidth
      setScale(Math.min(1, w / EXPORT_W))
    }
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const stampText = verifyPassed
    ? '✓ CHECK EVERYTHING: PASSED'
    : f.stageStates.verify === 'failed' ? '✕ VERIFY: 1 FAILURE' : '◷ RUN INCOMPLETE'

  return (
    <section className="screen" aria-label="result card">
      <div className="result-stage">
        <div className="card-scale-wrap" ref={wrapRef} style={{ maxWidth: EXPORT_W }}>
          <div style={{ width: EXPORT_W * scale, height: EXPORT_H * scale, position: 'relative' }}>
            <div
              ref={f.cardRef}
              className="slab"
              style={{ transform: `scale(${scale})`, transformOrigin: 'top left' }}
            >
              <div className="halftone" />
              <div className="card-inner">
                <div className="card-eyebrow">
                  <span className="stencil">ForgeBench · run {f.runId ?? '—'} · {new Date().toLocaleDateString('en-CA')}</span>
                  <span className="ember" />
                </div>
                <div className="card-model">
                  {model} &nbsp;·&nbsp; {dataset} &nbsp;·&nbsp; QLoRA {cfg.epochs ?? 3} epochs · lr {fmtLr(cfg.lr)} · r={cfg.lora_r} α={cfg.lora_alpha}
                </div>
                <div className="card-title">FORGE BENCH<span className="ul" style={{ width: '100%' }} /></div>

                <div className="statgrid">
                  <div className="stat">
                    <div className="k">time taken</div>
                    <div className="v tnum">{f.elapsedS > 0 ? fmtDuration(f.elapsedS) : '—'}</div>
                    <div className="d">bench + ft + verify, unattended</div>
                  </div>
                  <div className="stat">
                    <div className="k">learning rate</div>
                    <div className="v tnum">{fmtLr(cfg.lr)}</div>
                    <div className="d">QLoRA · r={cfg.lora_r} α={cfg.lora_alpha}</div>
                  </div>
                  <div className="stat">
                    <div className="k">error rate</div>
                    <div className="v tnum">
                      {lossM?.base != null ? fmtNum(lossM.base, 2) : '—'} → {lossM?.ft != null ? fmtNum(lossM.ft, 2) : '—'}
                    </div>
                    <div className={`d ${lossM && lossM.ft != null && lossM.base != null && lossM.ft < lossM.base ? 'up' : ''}`}>
                      {accM?.base != null && accM?.ft != null
                        ? `acc ${(accM.base <= 1 ? accM.base * 100 : accM.base).toFixed(1)} → ${(accM.ft <= 1 ? accM.ft * 100 : accM.ft).toFixed(1)}`
                        : 'eval loss, held-out'}
                    </div>
                  </div>
                  <div className="stat">
                    <div className="k">decode TPS</div>
                    <div className="v tnum">
                      {tpsM?.base != null ? fmtNum(tpsM.base) : '—'} → {tpsM?.ft != null ? fmtNum(tpsM.ft) : '—'}
                    </div>
                    <div className="d">
                      {tpsM?.ft != null ? `${fmtNum(tpsM.ft, 0)} t/s served` : ''}
                      {ttftM?.ft != null ? ` · TTFT ${fmtNum(ttftM.ft, 2)}s` : ''}
                    </div>
                  </div>
                  <div className="stat">
                    <div className="k">VRAM peak</div>
                    <div className="v tnum">
                      {fmtNum(vramM?.ft ?? f.benchFt?.vram_peak_gb ?? (f.gpu ? (f.gpu.total_mib - f.gpu.free_mib) / 1024 : null))}
                      <small> / {f.gpu ? fmtNum(f.gpu.total_mib / 1024, 0) : '16'} GB</small>
                    </div>
                    <div className="d">16 GB cap · this box</div>
                  </div>
                  <div className="stat">
                    <div className="k">eval loss</div>
                    <div className="v tnum">
                      {lossM?.base != null ? fmtNum(lossM.base, 2) : '—'} → {lossM?.ft != null ? fmtNum(lossM.ft, 2) : '—'}
                    </div>
                    <div className={`d ${lossM && lossM.ft != null && lossM.base != null && lossM.ft < lossM.base ? 'up' : ''}`}>
                      held-out slice · {Math.round((cfg.eval_slice ?? 0.15) * 100)}% of data
                    </div>
                  </div>
                </div>

                <div className="card-foot">
                  <span className={`stamp${verifyPassed ? '' : ' bad'}`}>{stampText}</span>
                  <span className="meta">
                    {new Date().toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}
                    {' · '}unsloth QLoRA{' · '}ForgeBench
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="card-actions">
          <button className="btn btn-forge" onClick={() => void f.savePng()} disabled={f.exporting}>
            {f.exporting ? '⏳ exporting…' : '⤓ Save PNG'} <span className="mono" style={{ opacity: 0.8, fontWeight: 400 }}>(2400×1350)</span>
            <span className="kbd-hint">P</span>
          </button>
          <button className="btn" onClick={() => void f.copySummary()}>⧉ Copy summary <span className="kbd-hint">C</span></button>
          <button className="btn" onClick={() => f.gotoSlot('compare')}>← Compare</button>
          <button className="btn" onClick={() => f.setView('start')}>New run</button>
        </div>
        {f.exportFile && <div className="export-note">saved: {f.exportFile}</div>}
      </div>
    </section>
  )
}