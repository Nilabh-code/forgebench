/* ForgeBench — S1 Start / onboarding screen. */
import { useEffect, useRef } from 'react'
import type { Forge } from './forge'
import { fmtLr, fmtRelative } from './format'

function FieldMark({ f, which }: { f: Forge; which: 'model' | 'dataset' }) {
  const s = which === 'model' ? f.modelField : f.datasetField
  if (s.status === 'checking') return <span className="spinner" aria-label="validating" />
  if (s.status === 'ok') return <span className="okmark">{s.message ?? '✓ ok'}</span>
  if (s.status === 'warn') return <span className="warnmark">⚠ {s.message}</span>
  if (s.status === 'error') return <span className="errmark">✕</span>
  return null
}

export function StartScreen({ f }: { f: Forge }) {
  const modelRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!f.config.model && !f.config.dataset) modelRef.current?.focus()
  }, [f.config.model, f.config.dataset])

  const setCfg = (patch: Partial<Forge['config']>) => f.setConfig(c => ({ ...c, ...patch }))

  return (
    <section className="screen" id="s-start" aria-label="new run">
      <div className="start-wrap">
        <div className="stencil">new run</div>
        <h1 style={{ margin: '6px 0 4px' }}>Forge a model</h1>
        <div className="page-sub" style={{ marginBottom: 8 }}>
          bench the raw checkpoint → QLoRA fine-tune → verify → result card. Unattended after one click.
        </div>

        {/* MODEL picker */}
        <div className="field">
          <label className="stencil" htmlFor="model-input">model</label>
          <div className="inputrow">
            <input
              id="model-input" ref={modelRef}
              value={f.config.model}
              placeholder="qwen/qwen2.5-3b"
              aria-invalid={f.modelField.status === 'error'}
              aria-describedby="model-help"
              onChange={e => { setCfg({ model: e.target.value }); f.validateBoth(e.target.value, f.config.dataset, 'model') }}
              onBlur={() => f.validateBoth(f.config.model, f.config.dataset, 'model')}
              onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); f.launch() } }}
              spellCheck={false}
            />
            <FieldMark f={f} which="model" />
          </div>
          <div id="model-help" className={f.modelField.status === 'error' ? 'fielderr' : f.modelField.status === 'warn' ? 'fieldwarn' : undefined}>
            {f.modelField.status === 'error' && <>✕ {f.modelField.message}</>}
            {f.modelField.status === 'warn' && <>⚠ {f.modelField.message}</>}
            {f.modelField.status === 'idle' && <span className="stencil" style={{ textTransform: 'none', letterSpacing: 0 }}>HF id org/repo or a local path</span>}
          </div>
          <div className="chips">
            {f.recentModels.length === 0 && f.config.model === '' && (
              <>
                <span className="chip-label">recent:</span>
                <button className="chip" onClick={() => { setCfg({ model: 'qwen/qwen2.5-3b' }); f.validateBoth('qwen/qwen2.5-3b', f.config.dataset, 'both') }}>qwen/qwen2.5-3b</button>
                <button className="chip" onClick={() => { setCfg({ model: 'qwen/qwen2.5-1.5b' }); f.validateBoth('qwen/qwen2.5-1.5b', f.config.dataset, 'both') }}>qwen/qwen2.5-1.5b</button>
              </>
            )}
            {f.recentModels.map(m => (
              <button key={m} className="chip" onClick={() => { setCfg({ model: m }); f.validateBoth(m, f.config.dataset, 'both') }}>{m}</button>
            ))}
          </div>
        </div>

        {/* DATASET picker */}
        <div className="field">
          <label className="stencil" htmlFor="dataset-input">dataset</label>
          <div className="inputrow">
            <input
              id="dataset-input"
              value={f.config.dataset}
              placeholder="tiiuae/fineweb-sample-10k"
              aria-invalid={f.datasetField.status === 'error'}
              aria-describedby="dataset-help"
              onChange={e => { setCfg({ dataset: e.target.value }); f.validateBoth(f.config.model, e.target.value, 'dataset') }}
              onBlur={() => f.validateBoth(f.config.model, f.config.dataset, 'dataset')}
              onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); f.launch() } }}
              spellCheck={false}
            />
            <FieldMark f={f} which="dataset" />
          </div>
          <div id="dataset-help" className={f.datasetField.status === 'error' ? 'fielderr' : f.datasetField.status === 'warn' ? 'fieldwarn' : undefined}>
            {f.datasetField.status === 'error' && <>✕ {f.datasetField.message}</>}
            {f.datasetField.status === 'warn' && <>⚠ {f.datasetField.message}</>}
            {f.datasetField.status === 'idle' && <span className="stencil" style={{ textTransform: 'none', letterSpacing: 0 }}>HF id or a local .jsonl</span>}
          </div>
          <div className="chips">
            {f.recentDatasets.length === 0 && f.config.dataset === '' && (
              <>
                <span className="chip-label">recent:</span>
                <button className="chip" onClick={() => { setCfg({ dataset: 'tiiuae/fineweb-sample-10k' }); f.validateBoth(f.config.model, 'tiiuae/fineweb-sample-10k', 'both') }}>fineweb-sample-10k</button>
                <button className="chip" onClick={() => { setCfg({ dataset: 'your-data.jsonl' }); f.validateBoth(f.config.model, 'your-data.jsonl', 'both') }}>your-data.jsonl</button>
              </>
            )}
            {f.recentDatasets.map(d => (
              <button key={d} className="chip" onClick={() => { setCfg({ dataset: d }); f.validateBoth(f.config.model, d, 'both') }}>{d}</button>
            ))}
          </div>
        </div>

        {/* ADVANCED disclosure */}
        <details className="adv">
          <summary>
            ADVANCED ▾&nbsp;<span className="mono" style={{ fontSize: 11, color: 'var(--faint)', fontWeight: 400 }}>defaults are good — tweak if you know</span>
          </summary>
          <div className="body">
            <div className="kv">
              <span className="stencil">learning rate</span>
              <input value={f.config.lr} type="number" step="any" onChange={e => setCfg({ lr: Number(e.target.value) })} />
            </div>
            <div className="kv">
              <span className="stencil">epochs</span>
              <input value={f.config.epochs} type="number" min={1} onChange={e => setCfg({ epochs: Number(e.target.value) })} />
            </div>
            <div className="kv">
              <span className="stencil">lora r</span>
              <input value={f.config.lora_r} type="number" min={1} onChange={e => setCfg({ lora_r: Number(e.target.value) })} />
            </div>
            <div className="kv">
              <span className="stencil">lora α</span>
              <input value={f.config.lora_alpha} type="number" min={1} onChange={e => setCfg({ lora_alpha: Number(e.target.value) })} />
            </div>
            <div className="kv">
              <span className="stencil">max seq len</span>
              <input value={f.config.max_seq_len} type="number" min={128} step={128} onChange={e => setCfg({ max_seq_len: Number(e.target.value) })} />
            </div>
            <div className="kv">
              <span className="stencil">eval slice</span>
              <input value={f.config.eval_slice} type="number" min={0.01} max={1} step={0.01} onChange={e => setCfg({ eval_slice: Number(e.target.value) })} />
            </div>
          </div>
        </details>

        <button
          className="launch"
          disabled={f.launching}
          onClick={f.launch}
          title={!f.formValid && f.config.model && f.config.dataset ? 'waiting on validation' : undefined}
        >
          ▶ &nbsp;{f.launching ? 'LAUNCHING…' : 'LAUNCH RUN'} <small>Enter ↵</small>
        </button>
        <div className="footer-note">
          QLoRA · lr {fmtLr(f.config.lr)} · r={f.config.lora_r} α={f.config.lora_alpha} · {f.config.epochs} epochs · seq {f.config.max_seq_len}
        </div>

        {/* Recent runs strip */}
        {f.recentRuns.length > 0 && (
          <div className="recent">
            <div className="stencil" style={{ marginTop: 8 }}>recent</div>
            {f.recentRuns.map(r => (
              <div className="row" key={r.run_id}>
                “{r.model ?? ''} · {r.dataset ?? ''}” — {fmtRelative(r.created_at)}
                {r.delta_err != null && (
                  <span className={r.delta_err < 0 ? 'delta-up' : 'delta-dn'}>
                    err {r.delta_err > 0 ? '+' : ''}{(r.delta_err * 100).toFixed(1)}%
                  </span>
                )}
                <button className="rerun" onClick={() => f.rerunConfig({ model: r.model, dataset: r.dataset })} title="1-click config replay (R)">
                  [rerun]
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}