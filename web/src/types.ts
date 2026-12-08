/* ForgeBench — API contract types (backend child builds exactly this). */

export type StageName =
  | 'bench_base'
  | 'finetune'
  | 'bench_ft'
  | 'verify'
  | 'compare'
  | 'report'

export type StageState = 'pending' | 'running' | 'done' | 'failed' | 'canceled'

/** UI rail slot: start + 5 pipeline nodes. Backend stages map into slots. */
export type RailSlot = 'start' | 'bench' | 'finetune' | 'verify' | 'compare' | 'card'

export interface RunConfig {
  model: string
  dataset: string
  lora_r: number
  lora_alpha: number
  lr: number
  epochs: number
  max_seq_len: number
  eval_slice: number
}

export interface StageInfo {
  state: StageState
  started_at?: number | null
  ended_at?: number | null
  error?: string | null
  [k: string]: unknown
}

export interface RunRecord {
  run_id: string
  model?: string
  dataset?: string
  config?: Partial<RunConfig>
  status?: string // running | done | failed | canceled | partial
  stage?: StageName | string
  stages?: Record<string, Partial<StageInfo>>
  created_at?: string
  finished_at?: string | null
  error?: string | null
  /** convenience mirrors some backends include */
  summary?: Record<string, unknown>
  [k: string]: unknown
}

export interface RunSummary {
  run_id: string
  model?: string
  dataset?: string
  status?: string
  created_at?: string
  finished_at?: string | null
  duration_s?: number | null
  delta_err?: number | null
  eval_loss_base?: number | null
  eval_loss_ft?: number | null
  [k: string]: unknown
}

export interface GpuInfo {
  total_mib: number
  free_mib: number
  busy?: boolean
  temp_c?: number | null
  processes?: { pid?: number; name?: string; used_mib?: number }[]
}

export interface ValidateInfo {
  ok?: boolean
  rows?: number | null
  message?: string
  warn?: string | null
  [k: string]: unknown
}

export interface MetricPoint {
  step: number
  loss: number
  lr?: number
  epoch?: number
}

export interface TrainProgress {
  step?: number
  total_steps?: number
  epoch?: number
  total_epochs?: number
  loss?: number
  lr?: number
  eta_s?: number | null
  step_time_s?: number | null
  vram_gb?: number | null
  temp_c?: number | null
}

export interface BenchPromptRow {
  prompt?: string
  text?: string
  output?: string
  p50?: number
  p95?: number
  latency_s?: number
}

export interface BenchResult {
  tps?: number | null
  ttft?: number | null
  vram_peak_gb?: number | null
  eval_loss?: number | null
  accuracy?: number | null
  n_prompts?: number | null
  prompts?: BenchPromptRow[]
  samples?: BenchSample[]
  duration_s?: number | null
  [k: string]: unknown
}

export interface BenchSample {
  prompt?: string
  text?: string
  output?: string
  [k: string]: unknown
}

export interface CompareMetric {
  name: string
  label?: string
  base?: number | null
  ft?: number | null
  unit?: string
  better?: 'lower' | 'higher'
  delta?: number | null
  note?: string
}

export interface CompareResult {
  metrics?: CompareMetric[]
  loss_base?: MetricPoint[]
  loss_ft?: MetricPoint[]
  samples?: CompareSample[]
  duration_s?: number | null
  [k: string]: unknown
}

export interface CompareSample {
  prompt?: string
  base?: string
  ft?: string
}

export interface VerifyCheck {
  name?: string
  label?: string
  detail?: string
  state?: 'pass' | 'warn' | 'fail' | string
  value?: string
  ms?: number | null
}

export type SseEvent =
  | { type: 'stage'; stage?: string; state?: string; data?: Record<string, unknown> }
  | { type: 'log'; line?: string; text?: string; data?: Record<string, unknown> }
  | { type: 'metric'; data?: MetricPoint & Record<string, unknown> }
  | { type: 'sample'; data?: BenchSample }
  | { type: 'done'; stage?: string; data?: Record<string, unknown> }
  | { type: 'error'; message?: string; stage?: string; data?: Record<string, unknown> }
  | { type: string; data?: Record<string, unknown> }