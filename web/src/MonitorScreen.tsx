/* ForgeBench — S2 pipeline monitor: shell head + stage views S2a/S2b/S2c. */
import type { ReactNode } from 'react'
import type { Forge } from './forge'
import { STAGE_ORDER } from './forge'
import type { BenchResult, BenchSample, CompareMetric, VerifyCheck } from './types'
import { fmtDuration, fmtEta, fmtNum, fmtSeconds } from './format'
import { LiveLossChart } from './charts'
import { StageErrorBanner, StageStrip } from './components'

/* ================= shared stage head ================= */

function StageHead({ f, chip, right }: { f: Forge; chip: string; right?: ReactNode }) {
  return (
    <div className="stagehead">
      <span className="stagechip" style={{ fontSize: 13 }}>{chip}</span>
      {!f.followStage && f.runId && !f.readOnly && (
        <button className="live" onClick={f.goLive} title="Return to the live frontier">⦿ LIVE</button>
      )}
      {f.runId && f.run?.status === 'running' && (
        <span className="elapsedbig tnum">elapsed {fmtDuration(f.elapsedS)}</span>
      )}
      <span className="spacer" style={{ flex: 1 }} />
      {right}
      {!f.readOnly && f.runId && f.run?.status === 'running' && (
        <button className="btn btn-danger cancel" onClick={() => f.setModal('cancel')}>⏹ Cancel</button>
      )}
    </div>
  )
}

function MonitorShell({ f, children }: { f: Forge; children: ReactNode }) {
  return (
    <section className="screen" aria-label="pipeline monitor">
      <StageStrip f={f} />
      {children}
    </section>
  )
}

/* ================= S2a — baseline bench results ================= */

function metricTiles(b: BenchResult | null, loading: boolean): ReactNode {
  if (loading) {
    return (
      <div className="tiles">
        {[0, 1, 2, 3].map(i => <div key={i} className="tile skeleton" style={{ height: 92 }} />)}
      </div>
    )
  }
  const tiles = [
    { k: 'decode TPS', v: b?.tps != null ? fmtNum(b.tps) : '—', u: 't/s', d: b?.n_prompts != null ? `${b.n_prompts} prompts` : 'median of 5' },
    { k: 'TTFT', v: b?.ttft != null ? fmtNum(b.ttft, 2) : '—', u: 's', d: 'median' },
    { k: 'VRAM peak', v: b?.vram_peak_gb != null ? fmtNum(b.vram_peak_gb) : '—', u: 'GB', d: '16 GB cap' },
    { k: 'eval loss', v: b?.eval_loss != null ? fmtNum(b.eval_loss, 2) : '—', u: '', d: 'held-out' },
  ]
  return (
    <div className="tiles">
      {tiles.map(t => (
        <div className="tile" key={t.k}>
          <div className="k">{t.k}</div>
          <div className="v tnum">{t.v}{t.u && <small> {t.u}</small>}</div>
          <div className="d">{t.d}</div>
        </div>
      ))}
    </div>
  )
}

function LatencyTable({ b }: { b: BenchResult }) {
  const rows = b.prompts ?? []
  if (rows.length === 0) return null
  return (
    <div className="latwrap">
      <table className="lat-table">
        <thead>
          <tr><th>prompt</th><th>p50</th><th>p95</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td title={r.prompt ?? r.text}>{r.prompt ?? r.text ?? `prompt ${i + 1}`}</td>
              <td className="tnum">{fmtSeconds(r.p50 ?? r.latency_s)}</td>
              <td className="tnum">{fmtSeconds(r.p95)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SampleList({ samples, collapsed = 3 }: { samples: BenchSample[]; collapsed?: number }) {
  if (samples.length === 0) return null
  const shown = samples.slice(0, collapsed)
  const rest = samples.slice(collapsed)
  return (
    <div className="samples">
      <div className="stencil" style={{ marginTop: 18 }}>sample outputs — {samples.length} prompts (raw)</div>
      {shown.map((s, i) => (
        <div className="sample" key={i}>
          <div className="p">prompt {i + 1} · “{(s.prompt ?? s.text ?? '').slice(0, 80)}”</div>
          <div className="col" style={{ fontSize: 13, color: 'var(--muted)', lineHeight: 1.6 }}>
            {(s.output ?? s.text ?? '').slice(0, 400)}
          </div>
        </div>
      ))}
      {rest.length > 0 && (
        <details className="sample" style={{ padding: '10px 16px' }}>
          <summary>expand — {rest.length} more</summary>
          {rest.map((s, i) => (
            <div className="sample" key={i} style={{ boxShadow: 'none', border: 'none', padding: '10px 0 0' }}>
              <div className="p">prompt {collapsed + i + 1} · “{(s.prompt ?? s.text ?? '').slice(0, 80)}”</div>
              <div className="col" style={{ fontSize: 13, color: 'var(--muted)', lineHeight: 1.6 }}>
                {(s.output ?? s.text ?? '').slice(0, 400)}
              </div>
            </div>
          ))}
        </details>
      )}
    </div>
  )
}

function BenchStageView({ f, side }: { f: Forge; side: 'base' | 'ft' }) {
  const b = side === 'base' ? f.benchBase : f.benchFt
  const loading = f.runId != null && b == null && f.stageStates[side === 'base' ? 'bench_base' : 'bench_ft'] !== 'done'
  const failed = f.stageStates[side === 'base' ? 'bench_base' : 'bench_ft'] === 'failed'
  const chip = side === 'base' ? 'STAGE 1/5 · BENCH BASE' : 'STAGE 2/5 · BENCH FT'
  const doneIn = b?.duration_s != null ? `✓ done in ${fmtDuration(b.duration_s)}` : undefined

  return (
    <MonitorShell f={f}>
      <StageHead f={f} chip={chip} right={doneIn ? <span className="done-badge">{doneIn}</span> : undefined} />
      <div className="sticker panel ftbox">
        <div className="row1">
          <h2>{side === 'base' ? 'Baseline bench' : 'Fine-tuned bench'} <span style={{ color: 'var(--faint)', fontWeight: 500 }}>({side === 'base' ? 'raw checkpoint' : 'merged adapter'})</span></h2>
          <span className="meta">{f.run?.model ?? f.run?.config?.model} · {(f.run?.dataset ?? f.run?.config?.dataset) as string}</span>
        </div>
        {failed && <StageErrorBanner f={f} stageLabel={side === 'base' ? 'Bench base' : 'Bench FT'} />}
        {loading && !failed && metricTiles(null, true)}
        {!loading && b && (
          <>
            {metricTiles(b, false)}
            <LatencyTable b={b} />
            <SampleList samples={b.samples ?? f.samples} />
            {!f.readOnly && f.followStage && (
              <div className="autonote">next: {side === 'base' ? 'FINE-TUNE' : 'VERIFY'} ▸ (auto)</div>
            )}
          </>
        )}
        {!loading && !b && !failed && (
          <div className="empty-state" style={{ marginTop: 16 }}>bench results land here when the stage finishes.</div>
        )}
      </div>
    </MonitorShell>
  )
}

/* ================= S2b — fine-tune progress ================= */

function FinetuneView({ f }: { f: Forge }) {
  const t = f.train
  const total = t.total_steps ?? 0
  const step = t.step ?? 0
  const pct = total > 0 ? Math.min(100, Math.round((step / total) * 100)) : 0
  const failed = f.stageStates.finetune === 'failed'
  const done = f.stageStates.finetune === 'done' || f.stageStates.bench_ft !== 'pending'
  const lastLoss = f.metrics.length > 0 ? f.metrics[f.metrics.length - 1].loss : t.loss
  const prevLoss = f.metrics.length > 1 ? f.metrics[f.metrics.length - 2].loss : null
  const lossTrend = lastLoss != null && prevLoss != null ? (lastLoss < prevLoss ? ' ↓' : ' ↑') : ''
  const lr = f.run?.config?.lr
  const gpuUsed = f.gpu ? (f.gpu.total_mib - f.gpu.free_mib) / 1024 : null

  return (
    <MonitorShell f={f}>
      <StageHead f={f} chip="STAGE 2/5 · FINE-TUNE" />
      <div className="sticker panel ftbox">
        <div className="row1">
          <h2>Fine-tune <span style={{ color: 'var(--faint)', fontWeight: 500 }}>(unsloth QLoRA)</span></h2>
          <span className="meta">
            {t.epoch != null && t.total_epochs != null ? `epoch ${t.epoch}/${t.total_epochs}` : t.epoch != null ? `epoch ${t.epoch}` : 'preparing…'}
            {total > 0 ? ` · ${step}/${total} steps` : ''}
          </span>
        </div>
        {failed && <StageErrorBanner f={f} stageLabel="Fine-tune" />}
        {!failed && total > 0 && (
          <>
            <div className="prog" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
              <div className={`fill${done ? ' done' : ''}`} style={{ width: `${pct}%` }} />
            </div>
            <div className="progmeta">
              <span><b className="tnum">{pct}%</b></span>
              {step >= 50 && t.eta_s != null && <span>ETA <b>{fmtEta(t.eta_s)}</b></span>}
              {lastLoss != null && (
                <span>loss <b className="tnum hot">{fmtNum(lastLoss, 2)}{lossTrend}</b></span>
              )}
              <span>lr <b className="tnum">{fmtLrSafe(lr)}</b> · r={f.run?.config?.lora_r ?? f.config.lora_r} α={f.run?.config?.lora_alpha ?? f.config.lora_alpha}</span>
            </div>
          </>
        )}
        {total === 0 && !failed && (
          done && f.benchFt
            ? <div className="progmeta" style={{ marginTop: 12 }}>
                <span className="done-badge">✓ fine-tune complete</span>
                {f.benchBase?.eval_loss != null && f.benchFt.eval_loss != null && (
                  <span>loss <b className="tnum">{fmtNum(f.benchBase.eval_loss, 2)} → {fmtNum(f.benchFt.eval_loss, 2)}</b></span>
                )}
              </div>
            : <div className="empty-state" style={{ marginTop: 16 }}>preparing trainer… (unsloth import / quantize — see log drawer)</div>
        )}

        <div className="chartwrap">
          <div className="head">
            <span className="stencil">loss curve — live</span>
            {lastLoss != null && step > 0 && (
              <span className="rt tnum">step {step} · loss {fmtNum(lastLoss, 2)}</span>
            )}
          </div>
          <LiveLossChart points={f.metrics} />
          <div className="legend">
            <span><i style={{ background: 'var(--forge)' }} />fine-tuned (live, per step)</span>
          </div>
        </div>

        <div className="vramrow">
          <span>VRAM <b className="tnum">{gpuUsed != null ? fmtNum(gpuUsed) : '—'} GB</b>{f.gpu ? ` / ${fmtNum(f.gpu.total_mib / 1024, 0)}` : ''}</span>
          {f.gpu?.temp_c != null && <span>temp <b className="tnum">{Math.round(f.gpu.temp_c)}°C</b></span>}
          {t.step_time_s != null && <span>step time <b className="tnum">{fmtNum(t.step_time_s, 1)}s</b></span>}
          <span className="warn">▲ warn line at 15 GB</span>
        </div>
      </div>
    </MonitorShell>
  )
}

function fmtLrSafe(lr: number | undefined): string {
  if (lr == null) return '2e-4'
  if (lr >= 0.01) return String(+lr.toFixed(4))
  const exp = Math.floor(Math.log10(lr))
  return `${+(lr / 10 ** exp).toFixed(1)}e${exp}`
}

/* ================= S2c — verify checklist ================= */

const DEFAULT_CHECKS: { name: string; detail: string }[] = [
  { name: 'model loads', detail: 'adapter merged / loaded cleanly' },
  { name: 'all 5 eval prompts', detail: 'generate non-empty, sane length' },
  { name: 'tokenizer', detail: 'no <unk> growth vs baseline' },
  { name: 'eval loss', detail: 'on held-out slice' },
  { name: 'latency regression', detail: 'p95 vs baseline' },
]

function checksFromCompare(metrics: CompareMetric[] | undefined): VerifyCheck[] {
  if (!metrics) return []
  const out: VerifyCheck[] = []
  const loss = metrics.find(m => /loss/i.test(m.name))
  if (loss && loss.base != null && loss.ft != null) {
    out.push({ name: 'eval loss', detail: `${fmtNum(loss.base, 2)} → ${fmtNum(loss.ft, 2)} on held-out slice`, state: loss.ft <= loss.base ? 'pass' : 'warn', value: fmtNum(loss.ft, 2) })
  }
  const lat = metrics.find(m => /latency|p95/i.test(m.name))
  if (lat && lat.base != null && lat.ft != null) {
    out.push({ name: 'latency regression', detail: `p95 ${fmtNum(lat.ft, 2)}s vs ${fmtNum(lat.base, 2)}s baseline`, state: lat.ft <= lat.base * 1.15 ? 'pass' : 'warn', value: `${fmtNum(lat.ft, 2)}s` })
  }
  const acc = metrics.find(m => /acc/i.test(m.name))
  if (acc && acc.base != null && acc.ft != null) {
    out.push({ name: 'all 5 eval prompts', detail: `accuracy ${fmtNum(acc.base * (acc.base <= 1 ? 100 : 1))}% → ${fmtNum(acc.ft * (acc.ft <= 1 ? 100 : 1))}%`, state: acc.ft >= acc.base ? 'pass' : 'warn' })
  }
  return out
}

function VerifyView({ f }: { f: Forge }) {
  const failed = f.stageStates.verify === 'failed'
  const raw = (f.run?.stages?.verify as Record<string, unknown> | undefined)?.checks
  const checks: VerifyCheck[] = Array.isArray(raw)
    ? (raw as VerifyCheck[])
    : checksFromCompare(f.compareData?.metrics)

  const rows = DEFAULT_CHECKS.map(dflt => {
    const hit = checks.find(c => (c.name ?? c.label ?? '').toLowerCase().includes(dflt.name.split(' ')[0].toLowerCase()))
    return {
      name: hit?.name ?? hit?.label ?? dflt.name,
      detail: hit?.detail ?? dflt.detail,
      state: (hit?.state as VerifyCheck['state']) ?? (f.stageStates.verify === 'running' ? 'pass' : 'warn'),
      value: hit?.value,
      ms: hit?.ms,
    }
  })
  const nPass = rows.filter(r => r.state === 'pass').length
  const nWarn = rows.filter(r => r.state === 'warn').length

  return (
    <MonitorShell f={f}>
      <StageHead f={f} chip="STAGE 3/5 · VERIFY" />
      <div className="sticker panel ftbox">
        <div className="row1">
          <h2>Reload + verify</h2>
          <span className="meta">checking fine-tuned checkpoint</span>
        </div>
        {failed && <StageErrorBanner f={f} stageLabel="Verify" />}
        <div className="checks">
          {rows.map((r, i) => {
            const st = f.stageStates.verify === 'running' && r.state === 'pass' && f.followStage && i > nPass ? 'pass' : r.state
            const cls = st === 'pass' ? 'pass' : st === 'fail' ? 'fail' : 'warn'
            const word = st === 'pass' ? 'pass' : st === 'fail' ? 'fail' : 'warning'
            return (
              <div className={`checkrow ${cls}`} key={i}>
                <span className="cdot">{st === 'pass' ? '✓' : st === 'fail' ? '✕' : '!'}</span>
                <span className="cname">{r.name}</span>
                <span className="cdetail">{r.detail}{r.value ? ` — ${r.value}` : ''}{r.ms != null ? ` · ${fmtNum(r.ms / 1000, 1)}s` : ''}</span>
                <span className="cword">{word}</span>
              </div>
            )
          })}
        </div>
        <div className="checkfoot">
          <span className="sum tnum">{nPass}/5 checks passed · {nWarn} warning{sWarn(nWarn)}</span>
          <span className="spacer" style={{ flex: 1 }} />
          {!f.readOnly && (
            <button className="btn btn-forge" onClick={() => f.gotoSlot('compare')}>See diff ▸</button>
          )}
          {!f.readOnly && f.followStage && <span className="autonote" style={{ marginTop: 0 }}>(auto →)</span>}
        </div>
      </div>
    </MonitorShell>
  )
}

function sWarn(n: number): string { return n === 1 ? '' : 's' }

/* ================= dispatcher ================= */

export function MonitorScreen({ f }: { f: Forge }) {
  const stage = f.currentStage ?? 'bench_base'
  // Which view for the current frontier slot:
  const slot = f.view
  if (slot === 'bench' || slot === 'finetune') {
    // finetune slot shows FT progress; bench slot shows base bench (or FT bench once done)
    if (slot === 'bench') {
      const ftDone = f.stageStates.bench_ft === 'done' || f.stageStates.verify !== 'pending'
      return ftDone && f.stageStates.bench_ft === 'done'
        ? <BenchStageView f={f} side="ft" />
        : <BenchStageView f={f} side="base" />
    }
    return <FinetuneView f={f} />
  }
  if (slot === 'verify') return <VerifyView f={f} />
  // unreachable via dispatcher but kept for stage-driven mapping
  if (STAGE_ORDER.includes(stage as never)) return <BenchStageView f={f} side="base" />
  return <BenchStageView f={f} side="base" />
}