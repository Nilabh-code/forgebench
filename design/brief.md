# Project brief — AIO Model Training + Testing Dashboard (working name: ForgeBench)

You are one of three design bots (codewriter, design3d, uiux) commissioned by Nilabh
to design ONE project together. Read this whole brief, do YOUR part, write your
deliverable to the path in your section. Final chat reply: <= 15 lines (decisions +
your file path). No fluff.

## What the product is

A local all-in-one web dashboard portal for Nilabh's own testing. It runs the full
model lifecycle in one guided flow:

1. **START** — on launch it asks: which MODEL and which DATASET (HF model id or
   local path; HF dataset id or local jsonl). Validate inputs.
2. **LAUNCH + BASELINE BENCH** — load the model, benchmark it: tokens/sec (TPS),
   time-to-first-token, VRAM usage, latency, throughput, etc.
3. **FINE-TUNE** — unsloth QLoRA fine-tune on the chosen dataset, live progress.
4. **RELOAD + VERIFY** — load the fine-tuned version, re-benchmark, sanity-check
   outputs ("check everything").
5. **COMPARE** — nice graphs of the improvement: base vs fine-tuned (TPS, loss /
   error rate, sample outputs side by side).
6. **RESULT CARD** — a screenshotable hero screen: project name (nicely presented),
   time taken, learning rate, error rate, and other stats.

Non-goals: multi-user, cloud auth, billing. It is Nilabh's personal testing
cockpit on his own PC.

## Environment / constraints

- Runs on Nilabh's PC: Ubuntu 26.04, RTX 5060 Ti 16 GB (sm_120), i5-13400F,
  30 GB RAM. torch cu128 wheels work; CUDA 13 UMD. No sudo needed. `uv` available.
- Known-good reference venv: ~/qwen-ui-builder/.venv (py3.13, torch 2.11+cu128,
  unsloth installed). Host python3 is 3.14 without ensurepip — new venvs via uv.
- Single user, local-first; no runtime cloud dependency (HF downloads OK).
- GPU is shared: the Basalt/rhyolite serve may hold VRAM — portal must handle
  "GPU busy / OOM risk" gracefully (detect, warn, maybe offer to pause serve).
- Models targeted are small (<= ~9B QLoRA on 16 GB) but don't hard-assume size.
- All code goes into ONE public GitHub repo (Nilabh-code account).
- Nilabh is 16, ships real products, likes things that look sharp and feel fast.

## Your deliverable

### codewriter -> ~/forgebench/design/codewriter-architecture.md
Architecture doc. Decide (with one-line why each):
- Tech stack: backend (FastAPI? plain?), frontend (vanilla JS? React? htmx?),
  charts lib, how training runs (subprocess worker? in-process? log streaming
  mechanism), run-history store (sqlite?), config/secrets handling.
- Pipeline state machine: states + transitions (IDLE -> BENCH_BASE -> FINETUNE ->
  BENCH_FT -> VERIFY -> COMPARE -> REPORT), what can be canceled/retried.
- Metrics collection: HOW is TPS measured, how are loss curves captured from
  unsloth/trainer, how is "error rate" defined (eval loss? accuracy on held-out
  slice?), what "check everything" verifies (load works, generations sane,
  adapter merged or not).
- Screenshot/export mode: how the result card is rendered to an image (html2canvas?
  server-side PNG? headless chrome?).
- Public repo layout: full file tree with one-line responsibility per file.
- Key risks + mitigations (VRAM contention, unsloth version pin, tokenizer quirks,
  long-run resume).
Be concrete: real names, real endpoints, real file tree. No menus of options —
pick one and justify.

### design3d -> ~/forgebench/design/design3d-identity.md
Visual identity doc. Deliver:
- 3 product NAME candidates + a tagline each (one strong recommendation).
- Light/dark decision + full color system with hex values (bg, surface, text,
  accent, success/error/warn, chart palette).
- Typography choices (names + weights + where each is used).
- Layout grid + spacing scale.
- Chart/graph styling rules (colors, gridlines, animation).
- Motion rules (durations, easings, what animates).
- The "screenshotable hero/result card" treatment — what makes it pop.
- Decorative/3D elements (CSS 3D? three.js? gradients? noise?) — pick ONE
  signature visual device, cheap to render.
- A paste-ready CSS custom-properties (style tokens) block implementing the above.

### uiux -> ~/forgebench/design/uiux-screens.md
Screens + flows doc. Deliver:
- Full screen inventory (every screen the portal has).
- Per screen: layout wireframe (ASCII art ok), components, interactions, and
  states (empty / loading / error / success). Must cover at minimum:
  onboarding (model+dataset picker with validation), live pipeline monitor
  (stage progress, streaming logs, GPU stats, cancel), baseline bench results,
  fine-tune progress, compare screen (base vs FT graphs), result/hero card,
  run history.
- The happy-path flow diagram (start -> result card) with every click.
- Onboarding validation rules (bad model id, missing dataset, GPU busy).
- How the user gets from "portal started" to "screenshotable result" in as few
  clicks as possible; keyboard shortcuts if any.

## Shared context you can reuse

- Nilabh's GitHub: Nilabh-code (gh CLI authenticated).
- He prefers short replies and sharp utility over decoration-for-decoration's sake.
- Existing repos for style reference if you want to peek: ~/affectui (Vite React
  19 + shadcn registry), ~/video-engine (three.js), ~/open-webui.