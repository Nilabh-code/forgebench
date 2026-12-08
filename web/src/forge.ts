/* ForgeBench — the single app-state hook: SSE run stream, GPU polling,
   stage machine, toasts, modals, validation, keyboard, PNG export. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, lossPoints, runsList, subscribeRun } from './api'
import type {
  BenchResult, BenchSample, CompareResult, GpuInfo, MetricPoint, RailSlot,
  RunConfig, RunRecord, RunSummary, StageInfo, StageName, StageState,
  TrainProgress, ValidateInfo,
} from './types'

export const STAGE_ORDER: StageName[] = ['bench_base', 'finetune', 'bench_ft', 'verify', 'compare', 'report']

export const SLOT_OF: Record<StageName, RailSlot> = {
  bench_base: 'bench', finetune: 'finetune', bench_ft: 'finetune',
  verify: 'verify', compare: 'compare', report: 'card',
}

export const SLOTS: RailSlot[] = ['start', 'bench', 'finetune', 'verify', 'compare', 'card']

export const STAGE_LABEL: Record<StageName, string> = {
  bench_base: 'Bench base', finetune: 'Fine-tune', bench_ft: 'Bench FT',
  verify: 'Verify', compare: 'Compare', report: 'Result card',
}

export type View = RailSlot | 'history'

export interface Toast {
  id: number
  kind: 'ok' | 'err' | 'warn' | 'info'
  text: string
  sticky?: boolean
}

export interface FieldState {
  status: 'idle' | 'checking' | 'ok' | 'warn' | 'error'
  message?: string
  rows?: number | null
}

export type ModalKind = 'gpu' | 'cancel' | 'pause' | 'shortcuts' | null

export const DEFAULT_CONFIG: RunConfig = {
  model: '',
  dataset: '',
  lora_r: 16,
  lora_alpha: 32,
  lr: 2e-4,
  epochs: 3,
  max_seq_len: 2048,
  eval_slice: 0.15,
}

const AUTO_ADVANCE_MS = 1200
const GPU_POLL_MS = 2000
const VRAM_WARN_GB = 15
const ESTIMATED_GB = 11.5

let toastSeq = 1

export function useForge() {
  /* ---------------- view + navigation ---------------- */
  const [view, setView] = useState<View>('start')
  const [hashRoute, setHashRoute] = useState<string>('')

  /* ---------------- history ---------------- */
  const [history, setHistory] = useState<RunSummary[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)

  /* ---------------- run state ---------------- */
  const [runId, setRunId] = useState<string | null>(null)
  const [run, setRun] = useState<RunRecord | null>(null)
  const [stageStates, setStageStates] = useState<Record<string, StageState>>({})
  const [currentStage, setCurrentStage] = useState<StageName | null>(null)
  const [runError, setRunError] = useState<string | null>(null)
  const [readOnly, setReadOnly] = useState(false)
  const [followStage, setFollowStage] = useState(true)

  /* ---------------- stream data ---------------- */
  const [logs, setLogs] = useState<string[]>([])
  const [metrics, setMetrics] = useState<MetricPoint[]>([])
  const [train, setTrain] = useState<TrainProgress>({})
  const [benchBase, setBenchBase] = useState<BenchResult | null>(null)
  const [benchFt, setBenchFt] = useState<BenchResult | null>(null)
  const [compareData, setCompareData] = useState<CompareResult | null>(null)
  const [samples, setSamples] = useState<BenchSample[]>([])

  /* ---------------- gpu ---------------- */
  const [gpu, setGpu] = useState<GpuInfo | null>(null)
  const [gpuSpark, setGpuSpark] = useState<number[]>([])
  const gpuSparkRef = useRef<number[]>([])
  const vramWarnedRef = useRef(false)

  /* ---------------- elapsed clock ---------------- */
  const [now, setNow] = useState(() => Date.now())

  /* ---------------- logs drawer ---------------- */
  const [logsOpen, setLogsOpen] = useState(false)
  const [newLines, setNewLines] = useState(0)
  const logsLenRef = useRef(0)

  /* ---------------- start form ---------------- */
  const [config, setConfig] = useState<RunConfig>(DEFAULT_CONFIG)
  const [modelField, setModelField] = useState<FieldState>({ status: 'idle' })
  const [datasetField, setDatasetField] = useState<FieldState>({ status: 'idle' })
  const [launching, setLaunching] = useState(false)

  /* ---------------- modals / toasts ---------------- */
  const [modal, setModal] = useState<ModalKind>(null)
  const [toasts, setToasts] = useState<Toast[]>([])
  const pendingLaunchRef = useRef<RunConfig | null>(null)

  /* ---------------- card export ---------------- */
  const [exporting, setExporting] = useState(false)
  const [exportedFile, setExportedFile] = useState<string | null>(null)
  const cardRef = useRef<HTMLDivElement | null>(null)

  /* ---------------- timers ---------------- */
  const advanceTimerRef = useRef<number | null>(null)
  const esRef = useRef<(() => void) | null>(null)

  /* ================= toasts ================= */
  const toast = useCallback((kind: Toast['kind'], text: string, sticky = false) => {
    const id = toastSeq++
    setToasts(ts => [...ts.slice(-4), { id, kind, text, sticky }])
    if (!sticky) window.setTimeout(() => setToasts(ts => ts.filter(t => t.id !== id)), 5000)
  }, [])
  const dismissToast = useCallback((id: number) => {
    setToasts(ts => ts.filter(t => t.id !== id))
  }, [])

  /* ================= history ================= */
  const loadHistory = useCallback(async () => {
    try {
      const list = runsList(await api.runs())
      setHistory(list)
      setHistoryError(null)
    } catch {
      setHistoryError('History store unavailable.')
    }
  }, [])

  useEffect(() => { void loadHistory() }, [loadHistory])

  /* ================= hash routes (#/card/<id>) ================= */
  useEffect(() => {
    const onHash = () => setHashRoute(window.location.hash.replace(/^#\/?/, ''))
    onHash()
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  /* ================= elapsed tick ================= */
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [])

  /* ================= gpu polling (2 s while a run is active) ================= */
  const runActive = runId != null && !readOnly &&
    run != null && (run.status === 'running' || run.status == null)

  const pollGpu = useCallback(async () => {
    try {
      const g = await api.gpu()
      setGpu(g)
      const usedMib = Math.max(0, g.total_mib - g.free_mib)
      const arr = gpuSparkRef.current
      arr.push(usedMib)
      if (arr.length > 30) arr.shift()
      setGpuSpark([...arr])
      if (usedMib / 1024 > VRAM_WARN_GB && !vramWarnedRef.current) {
        vramWarnedRef.current = true
        toast('warn', `VRAM over ${VRAM_WARN_GB} GB — ${ (usedMib / 1024).toFixed(1) } GB used.`)
      }
    } catch { /* gpu endpoint flaky — keep last */ }
  }, [toast])

  useEffect(() => {
    void pollGpu()
    if (!runActive) return
    const t = window.setInterval(() => void pollGpu(), GPU_POLL_MS)
    return () => window.clearInterval(t)
  }, [pollGpu, runActive])

  /* ================= data loaders per stage ================= */
  const loadRunData = useCallback(async (id: string, stages?: Record<string, Partial<StageInfo>>) => {
    const st = (name: StageName): StageState => (stages?.[name]?.state as StageState) ?? 'pending'
    try {
      if (st('bench_base') === 'done' || st('bench_base') === 'running') {
        api.bench(id, 'base').then(setBenchBase).catch(() => undefined)
      }
      if (st('bench_ft') !== 'pending') {
        api.bench(id, 'ft').then(setBenchFt).catch(() => undefined)
      }
      if (st('finetune') !== 'pending') {
        api.loss(id).then(p => {
          const pts = lossPoints(p)
          if (pts.length > 0) setMetrics(pts)
        }).catch(() => undefined)
      }
      if (st('compare') !== 'pending' || st('report') !== 'pending') {
        api.compare(id).then(setCompareData).catch(() => undefined)
        api.samples(id).then(r => setSamples((r.samples as BenchSample[]) ?? [])).catch(() => undefined)
      }
    } catch { /* ignore partial */ }
  }, [])

  /* ================= SSE stream ================= */
  const applyStageDone = useCallback((stage: StageName) => {
    if (!runId) return
    // fetch data for the finished stage
    if (stage === 'bench_base') api.bench(runId, 'base').then(setBenchBase).catch(() => undefined)
    if (stage === 'bench_ft') api.bench(runId, 'ft').then(setBenchFt).catch(() => undefined)
    if (stage === 'compare' || stage === 'report') {
      api.compare(runId).then(setCompareData).catch(() => undefined)
      api.samples(runId).then(r => setSamples((r.samples as BenchSample[]) ?? [])).catch(() => undefined)
    }
    if (stage === 'verify') void loadRunData(runId)
    // toast
    const msg: Partial<Record<StageName, string>> = {
      bench_base: 'Bench done', finetune: 'Fine-tune done', bench_ft: 'FT bench done',
      verify: 'Verify done', compare: 'Compare ready', report: 'Run complete',
    }
    toast('ok', `${msg[stage] ?? stage} — see stage view.`)
  }, [runId, toast, loadRunData])

  const scheduleAdvance = useCallback((stage: StageName) => {
    if (advanceTimerRef.current != null) window.clearTimeout(advanceTimerRef.current)
    advanceTimerRef.current = window.setTimeout(() => {
      advanceTimerRef.current = null
      if (!followStageRef.current) return
      const idx = STAGE_ORDER.indexOf(stage)
      const next = STAGE_ORDER[idx + 1]
      if (!next) return
      const slot = SLOT_OF[next]
      setView(slot === 'card' ? 'card' : slot)
    }, AUTO_ADVANCE_MS)
  }, [])

  const followStageRef = useRef(true)
  useEffect(() => { followStageRef.current = followStage }, [followStage])

  const openStream = useCallback((id: string) => {
    esRef.current?.()
    esRef.current = subscribeRun(id, rawEv => {
      const ev = rawEv as { type: string; stage?: string; state?: string; line?: string; text?: string; message?: string; data?: Record<string, unknown> }
      switch (ev.type) {
        case 'stage': {
          const name = (ev.stage ?? '') as StageName
          const state = (ev.state ?? 'running') as StageState
          if (name && STAGE_ORDER.includes(name)) {
            setStageStates(s => ({ ...s, [name]: state }))
            if (state === 'running') {
              setCurrentStage(name)
              setRun(r => (r ? { ...r, stage: name, status: 'running' } : r))
              if (followStageRef.current) {
                const slot = SLOT_OF[name]
                setView(slot)
              }
            }
            if (state === 'done') {
              applyStageDone(name)
              scheduleAdvance(name)
            }
            if (state === 'failed') {
              setStageStates(s => ({ ...s, [name]: 'failed' }))
              toast('err', `Stage ${STAGE_LABEL[name]} failed.`, true)
            }
          }
          break
        }
        case 'log': {
          const line = (ev.line ?? ev.text ?? (ev.data?.text as string) ?? '').toString()
          if (line) setLogs(ls => [...ls.slice(-499), line])
          break
        }
        case 'metric': {
          const d = (ev.data ?? ev) as Record<string, unknown>
          const step = Number(d.step ?? 0)
          const loss = Number(d.loss ?? NaN)
          if (isFinite(loss)) setMetrics(ms => [...ms.slice(-999), { step, loss, lr: d.lr != null ? Number(d.lr) : undefined, epoch: d.epoch != null ? Number(d.epoch) : undefined }])
          setTrain(t => ({
            ...t,
            step: d.step != null ? Number(d.step) : t.step,
            total_steps: d.total_steps != null ? Number(d.total_steps) : t.total_steps,
            epoch: d.epoch != null ? Number(d.epoch) : t.epoch,
            total_epochs: d.total_epochs != null ? Number(d.total_epochs) : t.total_epochs,
            loss: isFinite(loss) ? loss : t.loss,
            lr: d.lr != null ? Number(d.lr) : t.lr,
            eta_s: d.eta_s != null ? Number(d.eta_s) : t.eta_s,
            step_time_s: d.step_time_s != null ? Number(d.step_time_s) : t.step_time_s,
          }))
          break
        }
        case 'sample': {
          if (ev.data) setSamples(ss => [...ss, ev.data as BenchSample])
          break
        }
        case 'done': {
          setRun(r => (r ? { ...r, status: 'done' } : r))
          if (!followStageRef.current) setView('card')
          else setView('card')
          break
        }
        case 'error': {
          const m = ev.message ?? (ev.data?.message as string) ?? 'Run error.'
          setRunError(m)
          setRun(r => (r ? { ...r, status: 'failed' } : r))
          toast('err', m, true)
          break
        }
        default: break
      }
    })
  }, [applyStageDone, scheduleAdvance, toast])

  /* close stream on unmount */
  useEffect(() => () => { esRef.current?.() }, [])

  /* ================= launch ================= */
  const doLaunch = useCallback(async (cfg: RunConfig) => {
    setLaunching(true)
    try {
      const { run_id } = await api.createRun({ ...cfg })
      setRunId(run_id)
      setRun({ run_id, config: cfg, model: cfg.model, dataset: cfg.dataset, status: 'running', stage: 'bench_base' })
      setStageStates({ bench_base: 'running' })
      setCurrentStage('bench_base')
      setRunError(null)
      setReadOnly(false)
      setFollowStage(true)
      setLogs([])
      setMetrics([])
      setTrain({})
      setBenchBase(null)
      setBenchFt(null)
      setCompareData(null)
      setSamples([])
      setExportedFile(null)
      vramWarnedRef.current = false
      gpuSparkRef.current = []
      setGpuSpark([])
      setView('bench')
      openStream(run_id)
      toast('info', `Run started — ${cfg.model} · ${cfg.dataset}`)
      void loadHistory()
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e)
      if (msg.startsWith('409')) toast('warn', 'A run is already active — cancel it first.')
      else toast('err', `Launch failed: ${msg}`, true)
    } finally {
      setLaunching(false)
    }
  }, [openStream, toast, loadHistory])

  const requestLaunch = useCallback((cfg: RunConfig) => {
    pendingLaunchRef.current = cfg
    setModal('gpu') // M1 always shown briefly; resolves via gpu state
    // If GPU looks free, auto-resolve immediately.
    const g = gpu
    const freeGb = g ? g.free_mib / 1024 : Infinity
    const busy = g?.busy ?? false
    if (!busy && freeGb >= ESTIMATED_GB) {
      setModal(null)
      void doLaunch(cfg)
    }
  }, [gpu, doLaunch])

  const resolveGpuModal = useCallback((mode: 'pause' | 'anyway' | 'cancel') => {
    const cfg = pendingLaunchRef.current
    setModal(null)
    if (mode === 'cancel' || !cfg) return
    if (mode === 'pause') setModal('pause')
    else void doLaunch(cfg)
  }, [doLaunch])

  const confirmPause = useCallback(() => {
    setModal(null)
    if (pendingLaunchRef.current) void doLaunch(pendingLaunchRef.current)
  }, [doLaunch])

  /* ================= cancel / retry / rerun ================= */
  const cancelRun = useCallback(async () => {
    setModal(null)
    if (!runId) return
    try {
      await api.cancel(runId)
      toast('info', 'Run canceled — saved to history as partial.')
      setRun(r => (r ? { ...r, status: 'canceled' } : r))
      setStageStates(s => {
        const n = { ...s }
        if (currentStage) n[currentStage] = 'canceled'
        return n
      })
      setReadOnly(false)
      setView('start')
      void loadHistory()
    } catch (e) {
      toast('err', `Cancel failed: ${e instanceof Error ? e.message : e}`)
    }
  }, [runId, currentStage, toast, loadHistory])

  const retryRun = useCallback(async () => {
    if (!runId) return
    try {
      await api.retry(runId)
      setStageStates(s => {
        const n = { ...s }
        // reset downstream: simplest contract — everything pending except start
        for (const k of Object.keys(n)) n[k] = 'pending'
        return n
      })
      setRunError(null)
      setRun(r => (r ? { ...r, status: 'running' } : r))
      openStream(runId)
      setView('bench')
      setFollowStage(true)
      toast('info', 'Retrying from the failed stage.')
    } catch (e) {
      toast('err', `Retry failed: ${e instanceof Error ? e.message : e}`)
    }
  }, [runId, openStream, toast])

  const rerunConfig = useCallback((cfg: Partial<RunConfig>) => {
    setConfig(c => ({ ...c, ...cfg }))
    setView('start')
    setReadOnly(false)
  }, [])

  /* ================= open a run (live or replay) ================= */
  const openRun = useCallback(async (id: string, replay: boolean) => {
    try {
      const rec = await api.run(id)
      setRunId(id)
      setRun(rec)
      setReadOnly(replay)
      setRunError(null)
      setLogs([])
      setMetrics([])
      setTrain({})
      setCompareData(null)
      setBenchBase(null)
      setBenchFt(null)
      setSamples([])
      const stages: Record<string, StageState> = {}
      const raw = rec.stages ?? {}
      for (const name of STAGE_ORDER) {
        stages[name] = (raw[name]?.state as StageState) ?? 'pending'
      }
      // infer from status when stages absent
      if (rec.status === 'done') for (const n of STAGE_ORDER) if (stages[n] === 'pending') stages[n] = 'done'
      setStageStates(stages)
      const last = [...STAGE_ORDER].reverse().find(n => stages[n] === 'done' || stages[n] === 'running') ?? 'bench_base'
      setCurrentStage(last)
      setFollowStage(false)
      await loadRunData(id, raw)
      const slot = SLOT_OF[last]
      setView(slot === 'card' ? 'card' : slot)
      if (!replay) openStream(id)
    } catch (e) {
      toast('err', `Could not open run: ${e instanceof Error ? e.message : e}`)
    }
  }, [loadRunData, openStream, toast])

  /* ================= validation (S1) ================= */
  const validateTimerRef = useRef<number | null>(null)
  const validateBoth = useCallback((model: string, dataset: string, which: 'model' | 'dataset' | 'both') => {
    if (validateTimerRef.current != null) window.clearTimeout(validateTimerRef.current)
    validateTimerRef.current = window.setTimeout(async () => {
      validateTimerRef.current = null
      const checkModel = which === 'model' || which === 'both'
      const checkDataset = which === 'dataset' || which === 'both'
      if (checkModel) {
        if (!model.trim()) { setModelField({ status: 'idle' }); }
        else {
          setModelField({ status: 'checking' })
          try {
            const v = (await api.validate(model.trim(), dataset.trim())) as ValidateInfo & Record<string, unknown>
            const mv = (v.model ?? v) as ValidateInfo
            const ok = mv.ok ?? true
            setModelField(ok
              ? { status: 'ok', message: '✓ resolves' }
              : { status: 'error', message: mv.message ?? 'Not found on HF (private or gated?) — check spelling, or use a local path.' })
          } catch {
            setModelField({ status: 'error', message: 'Could not verify — check the id or use a local path.' })
          }
        }
      }
      if (checkDataset) {
        if (!dataset.trim()) { setDatasetField({ status: 'idle' }); }
        else {
          setDatasetField({ status: 'checking' })
          try {
            const v = await api.validate(model.trim(), dataset.trim())
            const dv = (v.dataset ?? v) as ValidateInfo
            const ok = dv.ok ?? true
            const rows = dv.rows ?? null
            if (!ok) setDatasetField({ status: 'error', message: dv.message ?? 'Unparseable — first line is not valid JSON.' })
            else if (rows != null && rows < 200) setDatasetField({ status: 'warn', message: `Only ${rows.toLocaleString()} rows — fine-tune will be quick but weak.`, rows })
            else setDatasetField({ status: 'ok', message: rows != null ? `✓ ${rows.toLocaleString()} rows` : '✓ valid', rows })
          } catch {
            setDatasetField({ status: 'error', message: 'Could not verify — check the id or use a local .jsonl.' })
          }
        }
      }
    }, 300)
  }, [])

  const formValid = modelField.status === 'ok' || modelField.status === 'warn'
    ? datasetField.status === 'ok' || datasetField.status === 'warn'
      ? config.model.trim() !== '' && config.dataset.trim() !== ''
      : false
    : false

  const launch = useCallback(() => {
    if (!config.model.trim() || !config.dataset.trim()) {
      toast('warn', 'Pick a model and a dataset first.')
      return
    }
    validateBoth(config.model, config.dataset, 'both')
    requestLaunch(config)
  }, [config, requestLaunch, toast, validateBoth])

  /* ================= run-derived values ================= */
  const elapsedS = useMemo(() => {
    if (!run) return 0
    const startIso = (run.started_at as string | undefined) ?? run.created_at
    const start = startIso ? new Date(startIso).getTime() : NaN
    if (!isFinite(start)) return 0
    const endIso = run.finished_at ?? (run.status === 'running' || run.status == null ? null : run.finished_at)
    const end = run.status === 'done' || run.status === 'failed' || run.status === 'canceled'
      ? (run.finished_at ? new Date(run.finished_at).getTime() : now)
      : (endIso ? new Date(endIso as string).getTime() : now)
    return Math.max(0, (end - start) / 1000)
  }, [run, now])

  const slotState = useCallback((slot: RailSlot): 'pending' | 'active' | 'done' | 'failed' => {
    if (slot === 'start') return runId ? 'done' : 'active'
    const stageOf = (s: StageName): StageState => stageStates[s] ?? 'pending'
    if (slot === 'bench') {
      const s = stageOf('bench_base')
      if (s === 'done') return 'done'
      if (s === 'failed') return 'failed'
      if (s === 'running') return 'active'
      return 'pending'
    }
    if (slot === 'finetune') {
      const f = stageOf('finetune'); const b = stageOf('bench_ft')
      if (b === 'done') return 'done'
      if (f === 'failed' || b === 'failed') return 'failed'
      if (f === 'running' || b === 'running') return 'active'
      if (f === 'done') return 'active'
      return 'pending'
    }
    if (slot === 'verify') {
      const s = stageOf('verify')
      if (s === 'done') return 'done'
      if (s === 'failed') return 'failed'
      if (s === 'running') return 'active'
      return 'pending'
    }
    if (slot === 'compare') {
      const s = stageOf('compare')
      if (s === 'done') return 'done'
      if (s === 'failed') return 'failed'
      if (s === 'running') return 'active'
      return 'pending'
    }
    // card
    const s = stageOf('report')
    if (s === 'done') return 'done'
    if (s === 'running') return 'active'
    if (run?.status === 'done') return 'done'
    return 'pending'
  }, [runId, stageStates, run])

  const frontierSlot = useCallback((): RailSlot => {
    let last: StageName = 'bench_base'
    for (const s of STAGE_ORDER) {
      const st = stageStates[s] ?? 'pending'
      if (st !== 'pending') last = s
    }
    if (run?.status === 'done') return 'card'
    return SLOT_OF[last]
  }, [stageStates, run])

  /* ================= navigation ================= */
  const gotoSlot = useCallback((slot: RailSlot) => {
    const state = slotState(slot)
    if (slot !== 'start' && state === 'pending' && !runId) return
    setView(slot)
    if (slot !== frontierSlot()) setFollowStage(false)
    else setFollowStage(true)
    if (slot === 'card') window.location.hash = runId ? `#/card/${runId}` : ''
  }, [slotState, runId, frontierSlot])

  const goLive = useCallback(() => {
    setFollowStage(true)
    const slot = frontierSlot()
    setView(slot === 'card' ? 'card' : slot)
  }, [frontierSlot])

  /* ================= logs drawer ================= */
  useEffect(() => {
    if (logs.length > logsLenRef.current) {
      const delta = logs.length - logsLenRef.current
      logsLenRef.current = logs.length
      if (!logsOpen) setNewLines(n => n + delta)
    }
  }, [logs, logsOpen])

  const toggleLogs = useCallback(() => {
    setLogsOpen(o => {
      if (!o) setNewLines(0)
      return !o
    })
  }, [])

  /* ================= card export + copy ================= */
  const savePng = useCallback(async () => {
    if (!cardRef.current || exporting) return
    setExporting(true)
    try {
      const html2canvas = (await import('html2canvas')).default
      const canvas = await html2canvas(cardRef.current, {
        scale: 2,
        backgroundColor: '#FFFFFF',
        width: 1200,
        height: 675,
        logging: false,
      })
      const url = canvas.toDataURL('image/png')
      const a = document.createElement('a')
      a.href = url
      a.download = `forgebench-${runId ?? 'card'}.png`
      a.click()
      setExportedFile(a.download)
      toast('ok', `Saved ${a.download} (2400×1350).`)
    } catch (e) {
      toast('err', `Export failed: ${e instanceof Error ? e.message : e} — retry.`, true)
    } finally {
      setExporting(false)
    }
  }, [exporting, runId, toast])

  const summaryText = useCallback((): string => {
    const m = compareData?.metrics ?? []
    const lines = [
      `ForgeBench run ${runId ?? ''}`,
      `${run?.model ?? run?.config?.model ?? ''} · ${run?.dataset ?? run?.config?.dataset ?? ''}`,
    ]
    for (const met of m) {
      lines.push(`${met.label ?? met.name}: ${met.base ?? '—'} → ${met.ft ?? '—'}${met.delta != null ? ` (${met.delta > 0 ? '+' : ''}${met.delta})` : ''}`)
    }
    lines.push(`elapsed: ${Math.round(elapsedS)}s · QLoRA r=${run?.config?.lora_r ?? config.lora_r} α=${run?.config?.lora_alpha ?? config.lora_alpha} · lr ${run?.config?.lr ?? config.lr}`)
    return lines.join('\n')
  }, [compareData, runId, run, elapsedS, config])

  const copySummary = useCallback(async () => {
    const text = summaryText()
    try {
      await navigator.clipboard.writeText(text)
      toast('ok', 'Summary copied to clipboard.')
    } catch {
      toast('err', 'Clipboard blocked — summary not copied.')
    }
  }, [summaryText, toast])

  /* ================= keyboard shortcuts ================= */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) {
        if (e.key === 'Escape') (t as HTMLInputElement).blur()
        return
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return
      switch (e.key) {
        case 'Enter':
          if (view === 'start') { e.preventDefault(); launch() }
          break
        case 'l': case 'L':
          e.preventDefault(); toggleLogs(); break
        case 'h': case 'H':
          e.preventDefault(); setView('history'); void loadHistory(); break
        case '?':
          e.preventDefault(); setModal(m => (m === 'shortcuts' ? null : 'shortcuts')); break
        case 'Escape':
          if (modal) { setModal(null); if (modal === 'gpu') pendingLaunchRef.current = null }
          else if (logsOpen) setLogsOpen(false)
          break
        case 'p': case 'P':
          if (view === 'card') { e.preventDefault(); void savePng() }
          break
        case 'c': case 'C':
          if (view === 'card' || view === 'compare') { e.preventDefault(); void copySummary() }
          break
        case 'r': case 'R':
          if (view === 'history' || (view === 'start' && history.length > 0)) {
            const target = history[0]
            if (target) { e.preventDefault(); rerunConfig({ model: target.model, dataset: target.dataset }) }
          }
          break
        default: {
          const n = parseInt(e.key, 10)
          if (n >= 1 && n <= 6) {
            const slot = SLOTS[n - 1]
            if (slot) { e.preventDefault(); gotoSlot(slot) }
          }
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [view, launch, toggleLogs, loadHistory, modal, logsOpen, savePng, copySummary, history, rerunConfig, gotoSlot])

  /* hash route → open card for id */
  useEffect(() => {
    const m = hashRoute.match(/^card\/(.+)$/)
    if (m && m[1] !== runId && !readOnly) void openRun(m[1], false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hashRoute])

  /* ================= recent chips (from history) ================= */
  const recentModels = useMemo(() => {
    const seen: string[] = []
    for (const r of history) {
      const m = r.model as string | undefined
      if (m && !seen.includes(m) && seen.length < 5) seen.push(m)
    }
    return seen
  }, [history])
  const recentDatasets = useMemo(() => {
    const seen: string[] = []
    for (const r of history) {
      const d = r.dataset as string | undefined
      if (d && !seen.includes(d) && seen.length < 5) seen.push(d)
    }
    return seen
  }, [history])
  const recentRuns = useMemo(() => history.slice(0, 3), [history])

  return {
    // nav
    view, setView, gotoSlot, goLive, followStage, setFollowStage,
    // history
    history, historyError, loadHistory, recentRuns, recentModels, recentDatasets,
    // run
    runId, run, stageStates, currentStage, runError, readOnly, runActive,
    // stream
    logs, metrics, train, benchBase, benchFt, compareData, samples,
    // gpu
    gpu, gpuSpark,
    // clock
    elapsedS, now,
    // logs drawer
    logsOpen, toggleLogs, newLines, setNewLines,
    // form
    config, setConfig, modelField, datasetField, setModelField, setDatasetField,
    validateBoth, formValid, launch, launching,
    // actions
    doLaunch, requestLaunch, resolveGpuModal, confirmPause, cancelRun, retryRun,
    rerunConfig, openRun,
    // modals/toasts
    modal, setModal, toasts, toast, dismissToast,
    // card
    cardRef, exporting, exportFile: exportedFile, savePng, copySummary, summaryText,
    // derived
    slotState, frontierSlot,
  }
}

export type Forge = ReturnType<typeof useForge>