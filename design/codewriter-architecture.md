# ForgeBench — architecture (codewriter)

Decisions, one why each. No menus. Everything below is what I will build.

## 1. Tech stack

| Layer | Pick | Why |
|---|---|---|
| Backend | **FastAPI + uvicorn**, Python 3.13 venv via `uv` | Async SSE for log/metric streaming for free; Nilabh already runs FastAPI (rag-simplified); host python is 3.14 w/o ensurepip so a fresh uv venv is mandatory. |
| Training engine | **unsloth QLoRA** + `trl`/`peft`/`transformers`/`datasets`, torch cu128 | Brief mandates unsloth; cu128 is the known-good wheel line for sm_120. |
| Frontend | **React 19 + Vite + TypeScript + Tailwind (CSS vars) + shadcn-style components** | It is literally Nilabh's house stack (~/affectui: Vite 8 / React 19 / shadcn new-york). Same conventions = zero learning cost, and shadcn gives the "sharp" look cheap. |
| Charts | **Recharts** | Declarative React line/bar charts; loss curves + base-vs-FT bars are 90% of the graphing need; no canvas plumbing like Chart.js. |
| Realtime | **SSE** (`EventSource`), not websockets | One-directional stream (server→UI) is exactly our shape; SSE is plain HTTP, survives proxies, trivial in FastAPI. Client→server actions are REST POSTs. |
| Training execution | **Subprocess worker** (`backend/worker.py`, one process per run) | unsloth training owns the CUDA context; a training crash/OOM must not kill the dashboard. Cancel = SIGTERM. Backend spawns via `asyncio.create_subprocess_exec`. |
| Log streaming | Worker writes **JSON-lines events to stdout**; backend tails the pipe and fans out over SSE | Structured events (stage changes, metric ticks, log lines, errors) instead of scraping raw text; replayable by keeping the same file on disk. |
| Run-history store | **SQLite** (`data/forgebench.db`, WAL) for runs/stages/indexable scalars; **JSONL + JSON files** under `data/runs/<run_id>/` for loss curves, logs, samples, checkpoints | SQLite = queryable history with zero deps; big arrays and artifacts don't belong in a DB row. |
| Config/secrets | `config.toml` (repo root) + env; HF token from the standard `~/.cache/huggingface/token` | No custom secret store for a single-user local app; config.toml holds port, data dir, GPU thresholds, pause-hook command. |
| GPU probing | **pynvml** | Sees all GPU processes incl. the C++ basalt engine (not just python ones); no subprocess parsing. |
| Port | **8330** | 8080/8111/8112/8320/8321/8765 are taken on this box. |

## 2. Pipeline state machine

States: `IDLE → BENCH_BASE → FINETUNE → BENCH_FT → VERIFY → COMPARE → REPORT → DONE`

Transitions & rules:

- Linear happy path; each stage completion auto-advances (UI shows a stage stepper).
- **Cancel** allowed in `BENCH_BASE`, `FINETUNE`, `BENCH_FT`, `VERIFY` → `CANCELED` (terminal). Worker gets SIGTERM; FINETUNE keeps its checkpoint dir so a retry can resume.
- **Fail** in any running stage → `FAILED(stage)` with the error string stored.
- **Retry**: `POST /api/runs/{id}/retry` re-enters the failed state. `FINETUNE` retry resumes from latest checkpoint (per-epoch `save` + `save_steps`); bench/verify retries just re-run.
- `COMPARE` and `REPORT` are **pure functions of artifacts** — always re-derivable, so a "re-derive" button can rebuild them any time from a finished run.
- One active run at a time (single GPU); starting a new run while one is active returns 409.

## 3. API surface (concrete)

- `GET  /api/health` — liveness + version.
- `GET  /api/gpu` — `{total_mib, free_mib, busy, processes[]}` via pynvml.
- `POST /api/runs` — body `{model, dataset, lora_r=16, lora_alpha=32, lr=2e-4, epochs=3, max_seq_len=2048, eval_slice=0.15}`; validates model/dataset, GPU headroom; creates run row; spawns worker. Returns `{run_id}`.
- `GET  /api/runs` — history list (id, name, model, status, created_at, headline metrics).
- `GET  /api/runs/{id}` — full run record + per-stage states/timings.
- `GET  /api/runs/{id}/events` — **SSE**: `{event: stage|log|metric|sample|done|error, ...}`.
- `POST /api/runs/{id}/cancel`
- `POST /api/runs/{id}/retry`
- `GET  /api/runs/{id}/bench?side=base|ft` — bench metrics payload.
- `GET  /api/runs/{id}/loss` — loss-curve series (step, epoch, loss, lr, grad_norm, tps).
- `GET  /api/runs/{id}/compare` — derived base-vs-FT payload (deltas, chart series).
- `GET  /api/runs/{id}/samples` — side-by-side base/FT generations for the fixed probe prompts.
- `GET  /card/{id}` — card-only page (fixed 1600×900) used for PNG export.
- Static: FastAPI mounts `web/dist` at `/` (prod), vite dev server proxies `/api` in dev.

## 4. Metrics collection — how, precisely

**TPS / latency / TTFT (`backend/bench.py`)**
- Fixed probe set: 32 prompts, deterministic (seeded; 8 canned task prompts + 24 sampled from the held-out eval slice). Same set for base and FT → fair diff.
- Generation is **streamed** (per-token callback). Measure:
  - `ttft_ms` = request send → first token.
  - `decode_tps` = output tokens (tokenizer-encoded length, excluding prompt) ÷ decode wall time after first token.
  - `itl_p50/p95` = inter-token latency percentiles.
  - `e2e_ms` per prompt; `throughput_prompts_min` over the batch.
- VRAM: `torch.cuda.memory_allocated/reserved` + pynvml per-process usage, sampled every 250 ms during bench, peak reported.
- Warmup: 2 discarded generations before timing (allocator/JIT warm).

**Loss curves (`backend/train.py`)**
- A `TrainerCallback` writes one JSON line per log step to `data/runs/<id>/loss.jsonl`: `{step, epoch, loss, lr, grad_norm, tps}`. unsloth's FastModel path is driven through `SFTTrainer`, so the callback is engine-agnostic. The UI tail-reads this file through the same SSE pipe (worker re-emits on flush).

**"Error rate" definition**
- Held-out slice: fixed 15% of the dataset (seeded split, stored in the run record).
- Primary metric: **eval loss on the held-out slice** (task-agnostic, always computable).
- Secondary metric: **containment accuracy** — when a sample has a reference/completion field, fraction of eval samples whose generation contains the reference answer (normalized: case/whitespace/punct-insensitive). Reported alongside; the result card shows eval loss as the headline and accuracy as a delta when available.

**"Check everything" (`backend/verify.py`)** — 5 checks, each pass/fail + detail:
1. Adapter loads over base and `merge_and_unload()` succeeds (proves mergeability); we ship the adapter, not a merged model.
2. Degeneracy scan on 8 canned prompts: no n-gram repetition loops (max 4-gram repeat ≤ 3), length in [min,max] band, clean decode (no replacement chars / lone surrogates).
3. Tokenizer parity: base vs FT tokenizer vocab size + chat template hash equal (else warn — template drift is the classic unsloth bug).
4. VRAM budget: peak gen memory < free VRAM at start, else fail with the number.
5. Chat template sanity: one round-trip `encode(chat)` → `decode` equals input text.

## 5. Screenshot / export mode

- **Client-side html2canvas on a dedicated `/card/:id` route** — the card is DOM anyway; server-side headless chrome would add a chromium download for one button.
- Card route renders at a fixed 1600×900 aspect, project name (design3d's identity), time taken, LR, error-rate delta, TPS/TTFT/VRAM stats, base-vs-FT mini sparkline.
- Export button → PNG at 2× (3200×1800) via canvas scale, plus "copy stats JSON".
- Known pitfall + fix: html2canvas chokes on `oklch()` (Tailwind v4 / shadcn default tokens). The card subtree uses a **scoped class `.card-export` with explicit rgb/hex custom properties** so export is pixel-safe. Documented in README.

## 6. Public repo layout (`Nilabh-code/forgebench`)

```
forgebench/
├── README.md                  # setup + run + screenshot instructions
├── pyproject.toml             # uv project; pinned deps; torch cu128 index; [project.scripts]
├── uv.lock                    # the single source of truth for versions
├── config.toml                # port=8330, data_dir, gpu_min_free_mib, [gpu] pause_command hook
├── run.sh                     # one-shot: uv sync → build web if stale → start uvicorn
├── backend/
│   ├── app.py                 # FastAPI app factory, lifespan, static mount
│   ├── api.py                 # all routers from §3; validation of model/dataset ids
│   ├── events.py              # SSE hub: reads worker event files/pipes, fans out per run
│   ├── worker.py              # subprocess entry: runs the full state machine for one run
│   ├── statemachine.py        # states, legal transitions, cancel/retry rules
│   ├── bench.py               # probe set, streamed timing, VRAM sampling (§4)
│   ├── train.py               # unsloth QLoRA config, SFTTrainer, loss callback, resume
│   ├── verify.py              # the 5 "check everything" checks
│   ├── compare.py             # base-vs-FT delta computation → compare payload
│   ├── dataset.py             # HF id / local jsonl loading, seeded eval split
│   ├── modelspec.py           # resolve+validate HF model id or local path (config.json present?)
│   ├── gpu.py                 # pynvml probes, busy detection, pause-hook runner
│   ├── store.py               # sqlite schema + queries (runs, stages, metrics)
│   └── paths.py               # data/runs/<id>/{config.json,events.jsonl,loss.jsonl,samples/,ckpt/}
├── web/
│   ├── package.json
│   ├── vite.config.ts         # dev proxy /api → :8330
│   ├── index.html
│   └── src/
│       ├── main.tsx           # React root
│       ├── App.tsx            # router: screens + /card route
│       ├── api.ts             # typed fetch client + EventSource wrapper
│       ├── screens/
│       │   ├── start.tsx      # model+dataset picker with live validation
│       │   ├── pipeline.tsx   # stage stepper + streaming log viewer + GPU gauge + cancel
│       │   ├── bench.tsx      # baseline results table
│       │   ├── train.tsx      # live loss curve + progress
│       │   ├── verify.tsx     # 5-check pass/fail board
│       │   ├── compare.tsx    # base vs FT charts + side-by-side samples
│       │   ├── card.tsx       # hero result card (+ export)
│       │   └── history.tsx    # past runs, reopen/compare
│       └── components/        # loss-chart.tsx, bench-table.tsx, gauge.tsx, log-viewer.tsx, stage-stepper.tsx
├── data/                      # gitignored — forgebench.db + runs/
└── scripts/
    └── smoke.sh               # import-check + one tiny 2-step train run; the version-skew canary
```

Single repo, frontend built into `web/dist` and served by FastAPI — one process, one port, one `run.sh`.

## 7. Key risks + mitigations

1. **VRAM contention is real, right now** — basalt/rhyolite serve holds ~14.5/16 GB on this box. Mitigation: pynvml probe at run start and before each GPU stage; below `gpu_min_free_mib` → warn + offer the configured `pause_command` hook (e.g. his basalt stop script); auto-shrink training batch size from measured free memory rather than hardcoding.
2. **unsloth × torch × transformers version skew** (the #1 unsloth failure mode). Mitigation: everything pinned in one `uv.lock`; `scripts/smoke.sh` runs a 2-step micro-train on import so skew is caught in seconds, not mid-epoch.
3. **sm_120 wheel availability** — torch cu128 index URL pinned explicitly in pyproject (`[[tool.uv.index]]`), never default PyPI resolution.
4. **Tokenizer / chat-template quirks** — base-vs-FastModel template drift breaks eval silently. Mitigation: verify check #3 (vocab + template hash parity) and #5 (round-trip); one tokenizer source of truth everywhere.
5. **Long-run resume** — checkpoints every epoch + `save_steps`; FINETUNE retry resumes from `ckpt/` latest; run record stores the resume path. Cancel never orphans a checkpoint.
6. **html2canvas × oklch** — card export subtree uses scoped rgb/hex tokens (§5).
7. **OOM mid-train** — gradient checkpointing on; batch size auto-sized from the free-VRAM probe; worker reports the OOM as `FAILED(FINETUNE)` with the memory numbers so retry can use a smaller batch.

## 8. What I did NOT verify

- unsloth actually installed on this box: `~/qwen-ui-builder/.venv` from the brief does not exist here (checked); versions will be pinned fresh via `uv` at build time, and `smoke.sh` is the guard.
- Recharts/html2canvas rendering not exercised yet — that's the build phase.
