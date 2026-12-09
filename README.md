# ForgeBench

**Bench it. Forge it. Prove it.**

An all-in-one model training + testing dashboard. Pick a model and a dataset, hit
launch, and it runs the whole lifecycle on your own machine:

1. **Bench base** — the raw model, measured: decode TPS, TTFT, ITL p50/p95, VRAM
2. **Fine-tune** — unsloth QLoRA (4-bit NF4) on your dataset, live loss curve
3. **Bench tuned** — the fine-tuned model, same probes, same rig
4. **Verify** — 5 checks: loads · generations sane · adapter applied · loss dropped · TPS healthy
5. **Compare** — base vs fine-tuned deltas, overlaid curves, side-by-side samples
6. **Result card** — a screenshotable plaque: time taken, learning rate, error rate, TPS, VRAM

One click starts it; it runs unattended. Cancel and retry-a-stage are the only
controls you ever need.

## Quickstart

```bash
./run.sh            # builds web/ if needed, serves http://127.0.0.1:8330
```

Requirements: NVIDIA GPU + CUDA, `uv` (or any python ≥3.13). The venv is created
by you, once:

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python torch --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -e .
uv pip install --python .venv/bin/python --force-reinstall --no-deps torchvision --index-url https://download.pytorch.org/whl/cu128
```

> torch + torchvision must both come from the cu128 index — a PyPI torchvision's
> compiled ops don't match torch cu128 and unsloth refuses to import.

Headless (no server, no UI):

```bash
.venv/bin/python -m backend.cli run --model Qwen/Qwen2.5-0.5B-Instruct --dataset examples/demo-dataset.jsonl
.venv/bin/python -m backend.cli doctor     # stack + GPU health check
```

A headless run writes the full artifact set to `data/runs/<id>/` — including a
self-contained `card.html` and a `loss.png` you can open anywhere.

## Kaggle

The engine is portable by design: zero hardcoded paths (`FORGEBENCH_DATA_DIR`),
every config setting has a code default, multi-GPU aware (picks the freest
device), capability-based bf16/fp16 (fp16 on Turing T4), batch auto-sized from
free VRAM.

- **Batch kernel** — `kaggle/forgebench-kernel.ipynb` (+ `kernel-metadata.json`):
  clones this repo, installs the stack, runs `backend.cli` on a T4; artifacts
  land in `/kaggle/working/outputs`. Push with `kaggle kernels push -p kaggle/`.
- **Dashboard notebook** — `notebooks/forgebench-kaggle.ipynb`: same engine plus
  the full PAPER UI served on :8330 behind a free cloudflared tunnel.
- `/kaggle/working` is ephemeral — output the data dir as a Kaggle dataset to
  keep run history across sessions.

## Layout

```
backend/     FastAPI app + SSE events + pipeline engine
  cli.py       headless runner (run | doctor)
  worker.py    subprocess that executes the state machine
  statemachine.py / store.py / events.py
  bench.py train.py verify.py compare.py dataset.py modelspec.py gpu.py
web/         Vite + React 19 + TS — PAPER sticker theme, Recharts, html2canvas export
  src/forge.ts   single state hook (SSE machine, auto-advance, shortcuts)
design/      brief + 3 bot design docs + approved mockup (source of truth for visuals)
examples/    demo-dataset.jsonl (211 rows, strict ANSWER: format tasks)
scripts/     smoke.sh
```

Design docs in `design/` were produced by three commissioned bots (codewriter →
architecture, design3d → identity, uiux → screens) and are kept as the spec.
Visual identity: **PAPER** — cream halftone background, white sticker panels with
ink borders and hard shadows, forge-orange accent, blue = base / orange =
fine-tuned charts.

## Notes

- Single active run at a time (409 on conflict); history in `data/forgebench.db` (SQLite, gitignored).
- Runs survive a dashboard refresh — the UI reconnects and replays the event log.
- Shared GPU: if another process holds VRAM, bench falls back to 4-bit load and
  training auto-sizes its batch; the UI warns instead of dying.

*Built by Nilabh + Hermes agents (codewriter / design3d / uiux). Dec 2026.*