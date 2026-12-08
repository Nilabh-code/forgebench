/* ForgeBench — shared UI atoms (PAPER sticker theme). */
import type { ReactNode } from 'react'
import type { Forge, Toast } from './forge'

/* ---------------- top status bar ---------------- */

const STAGE_CHIP_LABEL: Record<string, string> = {
  start: 'IDLE', bench: 'STAGE 1/5 · BENCH BASE', finetune: 'STAGE 2/5 · FINE-TUNE',
  verify: 'STAGE 3/5 · VERIFY', compare: 'STAGE 4/5 · COMPARE', card: 'STAGE 5/5 · RESULT',
}

export function TopBar({ f }: { f: Forge }) {
  const runLabel = f.run
    ? `run “${(f.run.model as string) ?? f.run.config?.model ?? ''} · ${(f.run.dataset as string) ?? f.run.config?.dataset ?? ''}”`
    : null
  const slot = f.view === 'history' ? null : f.view
  const chip = slot ? STAGE_CHIP_LABEL[slot] ?? 'RUN' : 'HISTORY'
  const chipCls =
    f.view === 'history' ? 'stagechip idle'
      : f.run?.status === 'done' ? 'stagechip done'
        : f.run?.status === 'failed' ? 'stagechip failed'
          : f.runId ? 'stagechip' : 'stagechip idle'

  const gpu = f.gpu
  const usedGb = gpu ? (gpu.total_mib - gpu.free_mib) / 1024 : null
  const totGb = gpu ? gpu.total_mib / 1024 : null
  const sparkMax = Math.max(1, ...f.gpuSpark)

  return (
    <div className="topbar">
      <button className="wordmark" onClick={() => f.gotoSlot('start')} title="ForgeBench — home">
        Forge<em>Bench</em>
      </button>
      {runLabel && <span className="runchip">{runLabel}</span>}
      <span className={chipCls}>{chip}</span>
      {f.readOnly && <span className="rochip">READ-ONLY</span>}
      <span className="spacer" />
      {gpu && (
        <span className="gpupill" title={`GPU: ${usedGb?.toFixed(1)} / ${totGb?.toFixed(1)} GB used`}>
          GPU <b className="tnum">{usedGb?.toFixed(1)}/{totGb?.toFixed(0)} GB</b>
          <span className="bars" aria-hidden>
            {f.gpuSpark.slice(-6).map((v, i) => (
              <i key={i} style={{ height: `${Math.max(2, (v / sparkMax) * 12)}px` }} />
            ))}
          </span>
          {gpu.temp_c != null && <span className="tnum">{Math.round(gpu.temp_c)}°C</span>}
          {gpu.busy && <span style={{ color: 'var(--warn-text)', fontWeight: 700 }}>busy</span>}
        </span>
      )}
      {f.runId && f.run?.status === 'running' && (
        <span className="elapsed tnum">⏱ {fmtClockS(f.elapsedS)}</span>
      )}
      <button className="btn btn-sm" onClick={f.toggleLogs} title="Toggle log drawer (L)">
        {f.logsOpen ? '▾ logs' : '▴ logs'}{f.newLines > 0 && !f.logsOpen ? ` (${f.newLines})` : ''}
      </button>
      <button className="btn btn-sm" onClick={() => { f.setView('history'); void f.loadHistory() }} title="History (H)">
        history
      </button>
    </div>
  )
}

function fmtClockS(sec: number): string {
  const s = Math.max(0, Math.floor(sec))
  const m = Math.floor(s / 60)
  return `${m}m ${String(s % 60).padStart(2, '0')}s`
}

/* ---------------- left rail ---------------- */

const RAIL_ITEMS: { slot: 'start' | 'bench' | 'finetune' | 'verify' | 'compare' | 'card'; n: string; label: string }[] = [
  { slot: 'start', n: '1', label: 'Start' },
  { slot: 'bench', n: '2', label: 'Bench base' },
  { slot: 'finetune', n: '3', label: 'Fine-tune' },
  { slot: 'verify', n: '4', label: 'Verify' },
  { slot: 'compare', n: '5', label: 'Compare' },
  { slot: 'card', n: '6', label: 'Result card' },
]

export function Rail({ f }: { f: Forge }) {
  return (
    <nav className="rail" aria-label="pipeline">
      <div className="stencil">pipeline</div>
      {RAIL_ITEMS.map((it, i) => {
        const state = f.slotState(it.slot)
        const cls = [
          state === 'done' ? 'done' : '',
          state === 'active' ? 'active' : '',
          state === 'failed' ? 'failed' : '',
          state === 'pending' ? 'pending' : '',
          f.view === it.slot ? 'current-view' : '',
        ].filter(Boolean).join(' ')
        const clickable = it.slot === 'start' || state !== 'pending' || f.runId != null
        const dot = state === 'done' ? '✓' : state === 'failed' ? '✕' : state === 'active' ? '▶' : it.n
        return (
          <button
            key={it.slot}
            className={cls}
            disabled={!clickable}
            title={clickable ? `Stage ${it.n} — ${it.label}` : `runs after stage ${i}`}
            onClick={() => f.gotoSlot(it.slot)}
          >
            <span className="dot">{dot}</span>
            {it.n} · {it.label}
          </button>
        )
      })}
      <div className="sep" />
      <button
        className={f.view === 'history' ? 'current-view done' : 'pending'}
        onClick={() => { f.setView('history'); void f.loadHistory() }}
        title="Run history (H)"
      >
        <span className="dot">◷</span>History
      </button>
      <div className="sep" />
      <div className="stencil" style={{ padding: '4px 8px', lineHeight: 1.7 }}>
        keys: 1–6 stages · L logs<br />H history · ? shortcuts
      </div>
    </nav>
  )
}

/* ---------------- stage strip ---------------- */

const STRIP_NODES: { slot: 'bench' | 'finetune' | 'verify' | 'compare' | 'card'; label: string }[] = [
  { slot: 'bench', label: 'bench' },
  { slot: 'finetune', label: 'finetune' },
  { slot: 'verify', label: 'verify' },
  { slot: 'compare', label: 'compare' },
  { slot: 'card', label: 'card' },
]

export function StageStrip({ f }: { f: Forge }) {
  return (
    <div className="strip" role="group" aria-label="stage progress">
      {STRIP_NODES.map((n, i) => {
        const state = f.slotState(n.slot)
        const cls = [
          'node',
          state === 'done' ? 'done' : state === 'failed' ? 'failed' : state === 'active' ? 'active' : '',
          f.view === n.slot ? 'viewing' : '',
        ].filter(Boolean).join(' ')
        return (
          <span key={n.slot} style={{ display: 'contents' }}>
            {i > 0 && <span className={`link${f.slotState(STRIP_NODES[i - 1].slot) === 'done' ? ' done' : ''}`} />}
            <button className={cls} onClick={() => f.gotoSlot(n.slot)} title={n.label}>
              <i />{n.label}
            </button>
          </span>
        )
      })}
    </div>
  )
}

/* ---------------- log drawer ---------------- */

export function LogDrawer({ f }: { f: Forge }) {
  if (!f.logsOpen) return null
  const lines = f.logs.slice(-200)
  const cls = (line: string): string => {
    if (/\[ok\]|done|✓/.test(line)) return 'ok'
    if (/\[ft\]|loss|epoch|step/.test(line)) return 'hot'
    if (/\[gpu\]|vram|temp/.test(line)) return 'gp'
    if (/error|fail|oom|nan/i.test(line)) return 'bad'
    return ''
  }
  return (
    <div className="drawer-slot">
      <div className="logdrawer" role="status" aria-label="log tail">
        <div className="lhead">
          <span className="stencil">log tail — streaming</span>
          <span className="mono" style={{ fontSize: 11, color: 'var(--faint)' }}>{f.logs.length} lines</span>
          <button className="btn btn-sm" onClick={f.toggleLogs}>close (L)</button>
        </div>
        <div className="loglines">
          {lines.length === 0 && <div className="ll" style={{ color: 'var(--faint)' }}>no log lines yet — the run writes here when it starts.</div>}
          {lines.map((l, i) => (
            <div key={i} className={`ll ${cls(l)}`}>{l}</div>
          ))}
          {f.newLines > 0 && (
            <button className="newlines-chip" onClick={() => { f.setNewLines(0) }}>
              ↓ {f.newLines} new lines
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

/* ---------------- toasts ---------------- */

export function Toasts({ f }: { f: Forge }) {
  return (
    <div className="toastwrap">
      {f.toasts.map((t: Toast) => (
        <div key={t.id} className={`toast ${t.kind}`} role={t.kind === 'err' ? 'alert' : 'status'}>
          <span className="tdot" />
          <span className="tx">{t.text}</span>
          <button className="tclose" onClick={() => f.dismissToast(t.id)} aria-label="dismiss">×</button>
        </div>
      ))}
    </div>
  )
}

/* ---------------- modal shell ---------------- */

export function Modal({ f, title, children, actions }: {
  f: Forge; title: string; children: ReactNode; actions: ReactNode
}) {
  return (
    <div
      className="modal-backdrop"
      onMouseDown={e => { if (e.target === e.currentTarget) { f.setModal(null); if (f.modal === 'gpu') f.resolveGpuModal('cancel') } }}
    >
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="mclose" onClick={() => { f.setModal(null); if (f.modal === 'gpu') f.resolveGpuModal('cancel') }} aria-label="Close">×</button>
        </div>
        <div className="mbody">{children}</div>
        <div className="mactions">{actions}</div>
      </div>
    </div>
  )
}

/* ---------------- modals M1–M4 ---------------- */

export function Modals({ f }: { f: Forge }) {
  if (f.modal === 'gpu') {
    const used = f.gpu ? (f.gpu.total_mib - f.gpu.free_mib) / 1024 : null
    return (
      <Modal f={f} title="GPU busy — OOM risk?" actions={
        <>
          <button className="btn" onClick={() => f.resolveGpuModal('cancel')}>Cancel</button>
          <button className="btn" onClick={() => f.resolveGpuModal('anyway')}>Run anyway</button>
          <button className="btn btn-forge" onClick={() => f.resolveGpuModal('pause')}>Pause serve &amp; run</button>
        </>
      }>
        <p>
          A server is using <b className="mono tnum">{used != null ? `${used.toFixed(1)} GB` : 'some VRAM'}</b>.
          This run estimates <b className="mono">11.2 GB</b>. Options:
        </p>
        <p style={{ marginTop: 10 }}>
          <span className="chip" style={{ cursor: 'default' }}>pause serve</span> frees the VRAM for training;
          <span className="chip" style={{ cursor: 'default', marginLeft: 6 }}>run anyway</span> shares the card (slower, OOM possible).
        </p>
      </Modal>
    )
  }
  if (f.modal === 'cancel') {
    return (
      <Modal f={f} title="Cancel the run?" actions={
        <>
          <button className="btn" onClick={() => f.setModal(null)}>Keep running</button>
          <button className="btn btn-forge btn-danger" onClick={() => void f.cancelRun()}>⏹ Cancel run</button>
        </>
      }>
        <p>Completed stages stay in history as a partial run. The config is kept on the start screen.</p>
      </Modal>
    )
  }
  if (f.modal === 'pause') {
    return (
      <Modal f={f} title="Pause the serve?" actions={
        <>
          <button className="btn" onClick={() => f.setModal('gpu')}>Back</button>
          <button className="btn btn-forge" onClick={f.confirmPause}>Pause &amp; launch</button>
        </>
      }>
        <p>Pauses whatever is serving on the GPU for this run. <b>Resume later</b> manually from wherever serve lives.</p>
      </Modal>
    )
  }
  if (f.modal === 'shortcuts') {
    return (
      <Modal f={f} title="Keyboard shortcuts" actions={
        <button className="btn" onClick={() => f.setModal(null)}>Close (Esc)</button>
      }>
        <table className="shortcut-table">
          <tbody>
            <tr><td><span className="kbd">Enter</span></td><td>launch run (start screen)</td></tr>
            <tr><td><span className="kbd">L</span></td><td>toggle log drawer</td></tr>
            <tr><td><span className="kbd">1</span>–<span className="kbd">6</span></td><td>jump to stage view (done/active only)</td></tr>
            <tr><td><span className="kbd">H</span></td><td>run history</td></tr>
            <tr><td><span className="kbd">?</span></td><td>this sheet</td></tr>
            <tr><td><span className="kbd">Esc</span></td><td>close modal / drawer</td></tr>
            <tr><td><span className="kbd">P</span></td><td>save result-card PNG</td></tr>
            <tr><td><span className="kbd">C</span></td><td>copy summary</td></tr>
            <tr><td><span className="kbd">R</span></td><td>rerun latest config</td></tr>
          </tbody>
        </table>
      </Modal>
    )
  }
  return null
}

/* ---------------- error banner with retry ---------------- */

export function StageErrorBanner({ f, stageLabel }: { f: Forge; stageLabel: string }) {
  return (
    <div className="banner danger">
      <b>✕ {stageLabel} failed.</b>
      <span>{f.runError ?? 'Check the log drawer for the reason (OOM? NaN loss?).'}</span>
      <span className="spacer" />
      <button className="btn btn-forge" onClick={() => void f.retryRun()}>↻ Retry stage</button>
      <button className="btn" onClick={() => f.setView('start')}>Edit config</button>
      <button className="btn btn-danger" onClick={() => f.setModal('cancel')}>⏹ Cancel run</button>
    </div>
  )
}