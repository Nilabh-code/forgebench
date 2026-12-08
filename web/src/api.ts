/* ForgeBench — API client + SSE subscription. */
import type {
  BenchResult, CompareResult, GpuInfo, MetricPoint, RunRecord, RunSummary,
  SseEvent, ValidateInfo,
} from './types'

async function jget<T>(url: string): Promise<T> {
  const r = await fetch(url)
  if (!r.ok) throw new Error(`${r.status} ${r.statusText} — ${url}`)
  return (await r.json()) as T
}

async function jpost<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) {
    let msg = `${r.status}`
    try { const j = (await r.json()) as { detail?: string; error?: string }; msg = j.detail ?? j.error ?? msg } catch { /* ignore */ }
    const e = new Error(msg) as Error & { status?: number }
    e.status = r.status
    throw e
  }
  return (await r.json().catch(() => ({}))) as T
}

export const api = {
  health: () => jget<Record<string, unknown>>('/api/health'),
  gpu: () => jget<GpuInfo>('/api/gpu'),
  createRun: (config: Record<string, unknown>) =>
    jpost<{ run_id: string }>('/api/runs', config),
  validate: (model: string, dataset: string) =>
    jget<ValidateInfo>(`/api/validate?model=${encodeURIComponent(model)}&dataset=${encodeURIComponent(dataset)}`),
  runs: () => jget<RunSummary[] | { runs: RunSummary[] }>('/api/runs'),
  run: (id: string) => jget<RunRecord>(`/api/runs/${id}`),
  cancel: (id: string) => jpost<{ ok?: boolean }>(`/api/runs/${id}/cancel`),
  retry: (id: string) => jpost<{ ok?: boolean }>(`/api/runs/${id}/retry`),
  bench: (id: string, side: 'base' | 'ft') =>
    jget<BenchResult>(`/api/runs/${id}/bench?side=${side}`),
  loss: (id: string) =>
    jget<MetricPoint[] | { points?: MetricPoint[] }>(`/api/runs/${id}/loss`),
  compare: (id: string) => jget<CompareResult>(`/api/runs/${id}/compare`),
  samples: (id: string) =>
    jget<BenchResult | { samples?: unknown[] }>(`/api/runs/${id}/samples`),
}

/** Subscribe to a run's SSE stream. Returns an unsubscribe function. */
export function subscribeRun(
  runId: string,
  onEvent: (ev: SseEvent) => void,
  onError?: () => void,
): () => void {
  const es = new EventSource(`/api/runs/${runId}/events`)
  const handle = (raw: MessageEvent<string>) => {
    let ev: SseEvent
    try {
      ev = raw.data ? (JSON.parse(raw.data) as SseEvent) : { type: 'message' }
    } catch {
      ev = { type: 'message', data: { text: raw.data } }
    }
    // Some backends send `event: name` + JSON payload; normalize.
    if (raw.type && !('type' in (ev as object)) ) {
      ev = { ...(ev as object), type: raw.type } as SseEvent
    }
    onEvent(ev)
  }
  const names = ['stage', 'log', 'metric', 'sample', 'done', 'error', 'message']
  for (const n of names) es.addEventListener(n, handle as EventListener)
  es.onmessage = handle
  es.onerror = () => onError?.()
  return () => {
    for (const n of names) es.removeEventListener(n, handle as EventListener)
    es.close()
  }
}

/** Normalize a loss payload (array or {points}) into MetricPoint[]. */
export function lossPoints(p: MetricPoint[] | { points?: MetricPoint[] }): MetricPoint[] {
  return Array.isArray(p) ? p : (p.points ?? [])
}

/** Normalize the /api/runs list payload. */
export function runsList(p: RunSummary[] | { runs: RunSummary[] }): RunSummary[] {
  return Array.isArray(p) ? p : (p.runs ?? [])
}