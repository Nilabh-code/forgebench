# ForgeBench — Screens & Flows (UIUX deliverable)

Owner of this doc: **uiux**. Consumers: codewriter (endpoints implied per screen, §9), design3d (tokens referenced by role, §10).
Working name: **ForgeBench**. Everything below is one local SPA — no page reloads, no routing library needed; stage views are in-shell panels.

## 0. Design stance (the five answers)

1. **Who**: Nilabh, 16, on his own PC, mid-experiment. He wants to see the run breathe and grab a result card fast.
2. **One job of this screen**: drive one model from raw checkpoint to verified fine-tune with as few decisions as possible.
3. **Proof**: the numbers themselves — real TPS, real loss curve, real sample outputs. No decoration pretending to be data.
4. **Tone**: cockpit, instrument, instant. Not corporate, not gamified, not "AI SaaS landing page".
5. **Constraint**: local SPA on the same box as the GPU; every chart must update from a stream without blocking; dark-first (his PC, night runs), light theme optional via token swap.

Core interaction idea (drives every screen below): **the pipeline is unattended after one click.** The UI is an observation deck with a cancel/retry escape hatch, not a wizard that gates each stage behind a "Next" button. Screens S3–S5 are stage views inside the monitor shell; S6/S7 are terminal views; S8 is a sibling archive.

## 1. Global shell

```
+--------------------------------------------------------------------------+
| FORGEBENCH  ● run "qwen2.5-3b · fineweb-10k"   STAGE 3/6 FINE-TUNE  42m  |  <- top status bar
|                                    GPU 11.2/16 GB ▁▂▃▅▆▇  71°C  [logs]   |
+------------+-------------------------------------------------------------+
|  RAIL      |  MAIN PANEL (active stage view)                              |
|  1 START   |                                                              |
|  ✓ BENCH   |                                                              |
|  ▶ FTUNE   |                                                              |
|  ○ VERIFY  |                                                              |
|  ○ COMPARE |                                                              |
|  ○ CARD    |                                                              |
|            |                                                              |
|  ---       |                                                              |
|  ○ HISTORY |                                                              |
+------------+-------------------------------------------------------------+
| LOG DRAWER (toggle L): streaming stderr/stdout tail, autoscroll           |
+--------------------------------------------------------------------------+
```

Shell rules:

- **Top status bar** is sticky, 48 px. Left: wordmark + current run identity (model · dataset slug). Center: stage chip `STAGE n/6 NAME` with the pipeline state colors. Right: elapsed clock (tabular-nums, ticks 1 s), GPU mini-readout (VRAM used/total, temp) refreshed every 2 s from `/api/gpu`, and a `[logs]` button.
- **Left rail** = the 6 stages + HISTORY. Stage items show three states: pending (○, muted), active (▶, accent, subtle 1.2 s pulse), done (✓, ok color), failed (✕, danger). Clicking any **done** or **active** stage opens its view without losing the live run; a floating `⦿ LIVE` pill appears when you're viewing a non-current stage, one click returns to the frontier. Clicking a **pending** stage does nothing (it has no data yet) except shake + tooltip "runs after <previous stage>" — the rail is progress-first, not free navigation.
- **Log drawer** slides from the bottom (not a modal — the monitor must stay usable), height 240 px, resizable by drag, autoscroll pinned to tail; if the user scrolls up, autoscroll pauses and a `↓ N new lines` chip appears; `L` toggles.
- One `h1` per view, landmark `nav` for rail, `main` for panel, `status` region for the log tail. Focus ring always visible; rail items are ≥ 44 px tall.

## 2. Screen inventory

| # | Screen | State-machine anchor | Reachable from |
|---|--------|---------------------|----------------|
| S1 | Start / onboarding | IDLE | portal launch, rail `1 START`, history `New run` |
| S2 | Pipeline monitor (shell + stage views) | BENCH_BASE → VERIFY | auto after S1 submit, rail |
| S2a | Baseline bench results (stage view) | end of BENCH_BASE | auto, rail ✓ |
| S2b | Fine-tune progress (stage view) | FINETUNE | auto, rail |
| S2c | Verify — "check everything" (stage view) | VERIFY | auto, rail |
| S3 | Compare — base vs fine-tuned | COMPARE | auto, rail, S2c `See diff` |
| S4 | Result card (hero, screenshotable) | REPORT | auto-arrival, rail, S3 `Finish` |
| S5 | Run history | (outside pipeline) | rail, top bar logo |
| M1 | GPU busy / OOM-risk modal | pre-launch gate | S1 submit |
| M2 | Cancel confirm modal | any running stage | monitor `Cancel` |
| M3 | Pause-serve confirm modal | M1 action | M1 `Pause serve` |
| M4 | Shortcuts sheet (`?`) | global | `?` |
| T1 | Toasts (stage done, run failed, PNG saved) | global | events |

Every screen below gets: wireframe, components, interactions, and the four states (empty / loading / error / success) where they apply.

## 3. S1 — Start / onboarding (IDLE)

Purpose: name the run in two fields and fire it.

```
+--------------------------------------------------------------------------+
|  FORGEBENCH                                                    [HISTORY]  |
|                                                                            |
|  New run                                                                   |
|                                                                            |
|  MODEL                                                                     |
|  +--------------------------------------------------------------------+  |
|  | qwen/qwen2.5-3b                              [verify]  ✓ resolves  |  |
|  +--------------------------------------------------------------------+  |
|  qwen/qwen2.5-3b · pruned-1.1b · llama-3.2-1b-instruct · [local path…]    |
|                                                                            |
|  DATASET                                                                   |
|  +--------------------------------------------------------------------+  |
|  | tiiuae/fineweb-sample-10k                     [verify]  ✓ 10,000 rows | |
|  +--------------------------------------------------------------------+  |
|  fineweb-sample-10k · your-data.jsonl · [browse…]                          |
|                                                                            |
|  ADVANCED ▸ (lora r / alpha, lr, epochs — defaults good, collapse)        |
|                                                                            |
|  +--------------------------------------------------------------+        |
|  |  ▶  LAUNCH RUN                                       Enter ↵  |        |
|  +--------------------------------------------------------------+        |
|  Recent: "qwen2.5-3b · fineweb" (2h ago, err 12.4%→7.1%)  [rerun]        |
+--------------------------------------------------------------------------+
```

Components:

- Two **pickers**, not free-text-only. Each field: a text input (accepts HF id `org/repo[:variant]` OR a local path) + a chip row of **recent values** (last 5 model ids, last 5 datasets, from run history). Chips are one-click fill.
- Inline **validate-on-blur + validate-on-type** per §6. Success state shows `✓ resolves` / `✓ 10,000 rows` right-aligned in the field; failure shows the error line under the field (never red-border-only — icon + message).
- **ADVANCED** disclosure: lr, epochs, LoRA r/alpha, eval slice size. All prefilled with sensible defaults; collapsed by default. Values show next to the Result card later (brief requires learning rate there) so they must be captured, not hidden forever.
- **LAUNCH RUN** button: the single primary action, 48 px, verb + object, shows `Enter ↵` hint. Disabled until both fields valid (tooltip on hover of disabled: what's missing).
- **Recent runs** strip: last 3 configs, each `[rerun]` chip = 1-click replay of a past config.

Interactions: Tab model → dataset → ADVANCED → LAUNCH. `Enter` in either picker submits when both valid. Chip click fills + validates instantly.

States:

- **Empty** (first ever launch): chip rows show nothing; inputs show example placeholder `qwen/qwen2.5-3b` and helper "HF id or local path". This is also the default.
- **Loading**: each picker shows a spinner while `/api/validate` runs (HF resolve / path stat / row count). Field keeps focus; submit stays disabled until resolves.
- **Error**: per §6 rules — inline under field, `aria-invalid="true"`, `aria-describedby` → the error line. Submit not disabled by async failures, it revalidates on click and focuses the broken field.
- **Success**: both fields ✓ + (GPU check passes or M1 resolved) → button flips from disabled to enabled with a 150 ms scale/settle. Then submit → M1 if needed → S2.

## 4. S2 — Pipeline monitor (shell)

The stage views S2a–S2c live inside this shell. Shared monitor chrome:

```
+--------------------------------------------------------------------------+
|  STAGE 3/6  ● FINE-TUNE            [ ⏹ Cancel ]   [ ⦿ LIVE ]  elapsed 31m |
+--------------------------------------------------------------------------+
|  stage strip (visual, mirrors rail):                                      |
|  ✓ bench  ▶ finetune  ○ verify  ○ compare  ○ card                         |
+--------------------------------------------------------------------------+
|  <stage view content>                                                     |
+--------------------------------------------------------------------------+
|  log drawer: [tail ▾]  epoch 2 step 410/900 loss 1.31 …                   |
+--------------------------------------------------------------------------+
```

Shared components & interactions:

- **Stage strip**: horizontal 5-node progress (the 5 post-start stages). Done nodes filled ok, active node accent with an indeterminate shimmer (respects reduced-motion: static accent), pending nodes hairline. Node click = rail click.
- **Cancel** (`⏹`, danger-outline): opens M2 confirm ("Cancel the run? Completed stages stay in history.") → on confirm, stage marked `canceled`, run saved to history as partial, UI returns to S1 with the config prefilled.
- **Retry stage**: appears only on a failed stage view (S2a/b/c error state) — reruns just that stage, downstream stages reset to pending.
- **GPU stats**: mini area sparkline of VRAM-used over the run (60 s window) in the top bar, plus temp; hover shows exact values. Danger threshold line at 15 GB — crossing it toasts a warn once per run.
- **Elapsed clock** in the stage header, tabular-nums.

### S2a — Baseline bench results

```
+--------------------------------------------------------------------------+
|  BASELINE BENCH                                    ✓ done in 3m 12s       |
|  qwen/qwen2.5-3b · raw checkpoint                                         |
+--------------------------------------------------------------------------+
|  +-----------+  +-----------+  +-----------+  +-----------+               |
|  | TPS       |  | TTFT      |  | VRAM peak |  | eval loss |               |
|  | 48.2 t/s  |  | 0.31 s    |  | 9.8 GB    |  | 2.41      |               |
|  | 5 prompts |  | median    |  | 16 GB cap |  | held-out  |               |
|  +-----------+  +-----------+  +-----------+  +-----------+               |
|  latency p50/p95 per prompt: 0.42/0.61 s …  (table, right-aligned)       |
|  sample outputs (5 prompts, raw)                     [expand]             |
|                                          next: FINE-TUNE ▸ (auto)         |
+--------------------------------------------------------------------------+
```

- Metric tiles: value (large, tabular-nums) + unit + method caption ("median of 5", "peak allocated"). These exact tiles are reused in S3/S4 — same component, different delta treatment.
- Per-prompt latency table: hairline rows, sticky header, numbers right-aligned.
- Sample outputs: 5 generations from the fixed eval prompt set, truncated with expand. These are the *same prompts* re-run in S2c/S3 — that sameness is what makes Compare honest.
- **Auto-advance**: on stage success, 1.2 s pause (so the eye lands) then the strip advances; a toast `Bench done — 48.2 t/s` fires. No click required.
- States: loading = skeleton tiles (matched dimensions, no CLS) + log drawer streaming `loading model…`; error (e.g. OOM at load) = danger banner with reason + `Retry stage` + `Edit config` (back to S1, config kept); success = as above. Empty never shows — stage only exists once run.

### S2b — Fine-tune progress (live)

```
+--------------------------------------------------------------------------+
|  FINE-TUNE (unsloth QLoRA)                    epoch 2/3 · 410/900 steps   |
|  ██████████████████░░░░░░░░░░  46%   ETA ~18m   loss 1.31 ↓               |
+--------------------------------------------------------------------------+
|  loss curve (live)                                    lr 2e-4 · r=16     |
|  3.0 ┤\                                                                   |
|      | \___          <-- appends per step, x = step, y = loss             |
|  1.0 ┤     \____                                              [csv]      |
+--------------------------------------------------------------------------+
|  VRAM 11.2 GB ▁▂▃▅  temp 71°C   step time 2.1s   [ ⏹ Cancel ]             |
+--------------------------------------------------------------------------+
```

- Live loss curve: appended from the trainer's log stream (codewriter decides capture; UI contract = `{step, loss, lr}` events). Chart never blocks; updates batched ≤ 1 Hz. `tabular-nums` on all readouts.
- Progress bar with % , step counter, ETA (computed client-side from recent step times; hidden until 50 steps so the first ETA isn't noise).
- Cancel lives here too (same M2).
- States: loading = "preparing trainer…" (unsloth import/quantize — log drawer explains); error = OOM/NaN banner → `Retry stage` (suggests r−4 or batch−1 as *text hints*, user decides) + `Cancel run`; success = bar fills, tile `loss 2.41 → 1.31` flashes once, auto-advance to VERIFY.

### S2c — Verify ("check everything")

```
+--------------------------------------------------------------------------+
|  RELOAD + VERIFY                        checking fine-tuned checkpoint   |
+--------------------------------------------------------------------------+
|  ✓ model loads            adapter merged / loaded cleanly    0.9 s        |
|  ✓ all 5 eval prompts     generate non-empty, sane length                 |
|  ✓ tokenizer              no <unk> growth vs baseline                      |
|  ✓ eval loss              1.31 on held-out slice                          |
|  ✕ latency regression     p95 0.94s vs 0.61s baseline        [warn not fail]|
|                                                                          |
|  4/5 checks passed · 1 warning                [ See diff ▸ ]  (auto →)    |
+--------------------------------------------------------------------------+
```

- Checklist UI: one row per check, dot + word + detail + measured value (semantic color never color alone). Warning rows are amber dot + "warning" word, not failures.
- Any hard fail → stage error state: banner names the failing check, `Retry stage` and `Cancel run`; partial results kept.
- On pass: auto-advance to COMPARE (S3). `See diff` = same destination, one click early.

## 5. S3 — Compare (base vs fine-tuned)

```
+--------------------------------------------------------------------------+
|  BASE  vs  FINE-TUNED                  qwen2.5-3b · 3 epochs · 31m total |
+--------------------------------------------------------------------------+
|  METRICS            BASE        FT          Δ                            |
|  eval loss          2.41        1.31       −45.6%  ▼                      |
|  eval acc (slice)   61.2%       78.4%      +17.2   ▲                      |
|  TPS                48.2        44.1       −8.5%   ▼ (adapter overhead)   |
|  p95 latency        0.61s       0.94s      +54%    ▲                      |
+--------------------------------------------------------------------------+
|  [loss curves overlaid]      [TPS bars]      [VRAM bars]                  |
|   base ──  ft ──              one bar pair, one chart                     |
+--------------------------------------------------------------------------+
|  SAMPLE OUTPUTS — same 5 prompts                                          |
|  prompt 3: "Explain QLoRA…"                                               |
|  base:  "QLoRA is…"          ft: "QLoRA freezes…"        [side-by-side]   |
+--------------------------------------------------------------------------+
|                                            [ Finish → result card ▸ ]    |
+--------------------------------------------------------------------------+
```

Layout rules: numbers in the **table** (comparison belongs in a table), curves in the **chart** (overlay = one line base muted, one line FT accent). Delta column carries the arrow + sign; a delta is only colored ok/danger when direction is good/bad for that metric (loss ↓ good, latency ↓ good) — direction logic is explicit, not "green = up".
Charts: base series in `--fg-muted`, FT series in `--accent`, hairline gridlines, no chartjunk, animate in once (600 ms, `--ease-out`), static under reduced motion. Every chart has a text alternative on hover/focus (values table) and a `[csv]` export.
Sample outputs: the 5 fixed eval prompts, base and FT generations stacked per prompt, diff-highlight optional-off by default (highlight can lie). This section is the "sanity" payload — real text, no lorem.
Interactions: `Finish →` advances to the result card (or auto after 2 s if untouched — no, decide: **auto-advance**, consistent with the unattended pipeline; the button is for humans who want to pause).
States: loading = skeleton charts while S3 data assembles; error = if verify failed and user forced here, banner "verify had 1 failure" + failing row; success = as above.

## 6. S4 — Result card (hero, screenshotable)

Purpose: the screenshot. It must read perfectly as a single image — this drives the layout: self-contained, centered, high contrast, no chrome.

```
+--------------------------------------------------------------------------+
|  ╔══════════════════════════════════════════════════════════════════╗    |
|  ║   FORGEBENCH · RUN REPORT                                        ║    |
|  ║                                                                  ║    |
|  ║   qwen2.5-3b  +  fineweb-sample-10k                             ║    |
|  ║   QLoRA fine-tune · 3 epochs · lr 2e-4 · r=16 α=32              ║    |
|  ║                                                                  ║    |
|  ║   eval loss   2.41 → 1.31   −45.6%                              ║    |
|  ║   acc         61.2% → 78.4% +17.2 pts                           ║    |
|  ║   TPS         48.2 → 44.1   44 t/s served                       ║    |
|  ║   time        31m 12s  (bench 3m · ft 26m · verify 2m)           ║    |
|  ║                                                                  ║    |
|  ║   [loss curve overlay — the one chart, large]                   ║    |
|  ║                                                                  ║    |
|  ║   Dec 9, 2026 · RTX 5060 Ti 16GB · unsloth QLoRA               ║    |
|  ╚══════════════════════════════════════════════════════════════════╝    |
|                                                                          |
|  [ ⤓ Save PNG ]   [ ⧉ Copy summary ]   [ Compare ]   [ New run ]        |
+--------------------------------------------------------------------------+
```

- The card is a fixed-aspect DOM element (1200×675, 16:9) rendered at devicePixelRatio ×2 for the PNG export — that's what makes it screenshotable: nothing else on screen, predictable crop, all key stats in one frame.
- Content contract (from brief): project name presented nicely (model + dataset as the headline pair), time taken (total + per-stage breakdown), learning rate, error rate (eval loss + acc delta, both labelled), hardware/stack footer line.
- Actions row (below the card, not inside it — chrome never enters the screenshot): `Save PNG` (html2canvas or headless chrome per codewriter; button shows spinner, locks width, success toast `Saved to ~/forgebench/runs/<id>/card.png`), `Copy summary` (plain-text metrics block to clipboard), `Compare` (back to S3), `New run` (S1, config cleared but chips kept).
- States: loading = skeleton card while image renders (card frame visible immediately); error = if export fails, toast + `Retry export`; success = toast + the PNG filename shown next to the button.
- Reduced motion / no-JS: the card is real DOM text at load — it renders even with JS half-broken (export is the only JS-dependent part).

## 7. S5 — Run history

```
+--------------------------------------------------------------------------+
|  RUN HISTORY                                       [ New run ]           |
+--------------------------------------------------------------------------+
|  DATE        MODEL/DATASET              RESULT      TIME   ΔERR   ⋯       |
|  Dec 9 14:02  qwen2.5-3b · fineweb      ✓ complete  31m   −45.6% [open]   |
|  Dec 8 22:40  gemma-2-2b · your.jsonl   ✕ OOM@ft    6m    —     [open]    |
|  Dec 7 18:11  qwen2.5-1.5b · fineweb   ⏹ canceled  12m   —     [open]    |
+--------------------------------------------------------------------------+
```

- Table, hairline rows, sticky header, right-aligned numbers (time, Δ). Result cell = dot + word (complete / failed / canceled / partial), never color alone.
- Row click → **read-only replay**: the same S2a–S4 views rendered from the stored run, with a `READ-ONLY` chip in the top bar and no Cancel button; rail works the same. `Rerun` button on the replay header (1 click, config prefilled).
- Filter chips at top: All / Complete / Failed. Search over model/dataset strings.
- States: empty = "No runs yet — the first one starts in 30 seconds." + `[New run]` CTA (this is the genuine first-launch state); loading = skeleton rows; error = "History store unavailable" + retry (sqlite read failure — rare, name it plainly).

## 8. Modals & toasts

- **M1 GPU busy / OOM risk** (shown on submit when free VRAM < estimate): body = "Basalt/rhyolite serve is using 9.1 GB. This run estimates 11.2 GB. Options:" buttons `Pause serve & run` (primary; M3 confirms the pause), `Run anyway` (ghost; warn chip stays in top bar for the run), `Cancel`. Focus trapped, `Esc` = Cancel, focus returns to LAUNCH button.
- **M2 Cancel confirm**: danger-outline primary `Cancel run`, ghost `Keep running`. Esc closes.
- **M3 Pause serve confirm**: names what pauses, `Resume later` hint (manual resume from wherever serve lives).
- **M4 Shortcuts sheet** (`?`): the table in §9. Esc/`?` closes.
- **Toasts**: bottom-right, `role=status` polite for success/info, `role=alert` for failure. Stage-done, run-failed, PNG-saved, VRAM-warn. Actionable toasts (run failed) never auto-dismiss.
- All modals: ≥ 44 px close target with real name, backdrop click = Esc-equivalent, focus in/trap/return.

## 9. Happy-path flow — every click, start → result card

```
portal launch
   │  (S1 shown; defaults/chips prefilled)
   ▼
[1] type/paste MODEL  ──or──  click a recent chip
[2] type/paste DATASET ──or── click a recent chip
   │  (inline validation runs live; both fields must show ✓)
   ▼
[3] click ▶ LAUNCH RUN          ← the only required click
   │
   ├─ GPU check passes ────────────────────────────────┐
   └─ GPU busy → M1: [4] Pause serve & run / Run anyway│
   ▼                                                   │
 IDLE → BENCH_BASE   (auto)   S2a fills, 1.2s pause   │
   ▼ auto                                            │
 FINETUNE          (auto)   S2b live loss curve      │
   ▼ auto                                            │
 BENCH_FT + VERIFY (auto)   S2c checklist            │
   ▼ auto                                            │
 COMPARE           (auto)   S3 graphs                │
   ▼ auto                                            │
 REPORT            (auto)   S4 result card           │
   ▼                                                 │
[5] ⤓ Save PNG           ← optional; everything above is 3 clicks max
```

Click budget: **3 clicks** (2 chip-fills optional → then LAUNCH; worst case with typing = 0 clicks on chips + 1 LAUNCH + optional M1 + optional Save PNG = 2–4). Rerun of a past config = **1 click** from the S1 recent strip or history replay. There is no "Next" anywhere in the pipeline — auto-advance is the contract; Cancel and Retry-stage are the only pipeline controls.

Escape hatches (non-happy path): `⏹ Cancel` on monitor → M2 → S1 prefilled. Failed stage → `Retry stage` (re-runs just that stage) or `Cancel run`. VRAM warn toast during FT → user may cancel or let it ride.

## 10. Onboarding validation rules (S1)

| Rule | Trigger | Response |
|---|---|---|
| V1 empty model | submit with empty field | error under field: "Pick a model — an HF id or a local path." focus field |
| V2 malformed HF id | typed text has no `org/repo` shape, not a path | inline error: "`org/repo` expected — e.g. `qwen/qwen2.5-3b`" (live, on type, debounced 300 ms) |
| V3 HF resolve fails | `/api/validate` 404/gated | error: "Not found on HF (private or gated?) — check spelling, or use a local path." |
| V4 local path missing | path doesn't exist / no `config.json` | error: "No model at this path — needs a directory with `config.json`." + `[browse…]` |
| V5 empty dataset | submit empty | error: "Pick a dataset — HF id or a local `.jsonl`." |
| V6 dataset unparseable | jsonl first-line fails JSON parse | error: "Line 1 isn't valid JSON: <first 60 chars>." |
| V7 tiny dataset | rows < 200 | **warn** (not blocking): "Only N rows — fine-tune will be quick but weak." |
| V8 big model | estimated params > 9B on 16 GB | **warn**: "~9B+ on this GPU may OOM under QLoRA — continue anyway is fine." |
| V9 GPU busy | free VRAM < estimate | M1 modal (pause serve / run anyway / cancel) |
| V10 both valid | ✓✓ | LAUNCH enables, `Enter` hint appears |

All async validations run on blur + debounced-on-type; the field shows a spinner while checking; submit re-validates everything synchronously on click and focuses the first broken field. Errors are icon + message + `aria-describedby`; hints sit above errors.

## 11. Keyboard shortcuts (decided set — small on purpose)

| Key | Where | Action |
|---|---|---|
| `Enter` | S1 valid form | Launch run |
| `L` | any stage view | Toggle log drawer |
| `1`–`6` | monitor | Jump to stage view 1–6 (done/active only) |
| `H` | any | History |
| `?` | any | Shortcuts sheet |
| `Esc` | modal/drawer | Close; focus returns to trigger |
| `P` | S4 | Save PNG |
| `C` | S3/S4 | Copy summary |
| `R` | S5 replay / S1 recent | Rerun that config |

No modifier conflicts, no single-letter actions inside inputs (guard: shortcuts disabled while focus is in a text field), all discoverable via `?`.

## 12. Motion & state contract (handoff to design3d/codewriter)

- Stage transitions: chip/strip color change 300 ms `--ease`; no layout shift (fixed-height strip).
- Log drawer: slide 200 ms; autoscroll pause on user scroll; `↓ N new lines` chip fades in.
- Charts: draw-in once 600 ms `--ease-out`, then static; live-appended points just appear (no per-point animation).
- Auto-advance delay between stages: 1.2 s (so the eye lands on the finished stage) — configurable constant, not per-stage improvisation.
- Reduced motion: kills shimmer, draw-in, drawer slide (instant), toast fade ≤ 120 ms opacity only; progress bars update instantly.
- CLS budget ≤ 0.1: skeletons match final tile dimensions; result card is fixed-aspect from first paint.

## 13. Handoff notes

**To codewriter** — endpoints these screens imply: `GET /api/validate?model=&dataset=` (resolve/count/sample), `GET /api/gpu` (2 s poll), `POST /api/run` (config → run id), `GET /api/runs` (history), `GET /api/run/<id>` (replay bundle), `GET /api/run/<id>/events` (stage + `{step,loss,lr}` stream + log tail; SSE preferred), `POST /api/run/<id>/cancel`, `POST /api/run/<id>/retry/<stage>`, `POST /api/serve/pause|resume`, `POST /api/run/<id>/export-png`. State machine per brief: IDLE→BENCH_BASE→FINETUNE→BENCH_FT→VERIFY→COMPARE→REPORT with CANCELED/FAILED terminal-ish states; retry resets downstream only.

**To design3d** — I reference roles, not hexes: `--accent` = active stage + FT series + primary button; `--ok/--warn/--danger` = stage states + delta arrows; `--fg-muted` = base series + pending rail; card = highest-contrast surface, 16:9, one shadow token max. Signature device should be cheap and must not touch the result card's legibility (card = flat, typographic, instrument-like).

## Evidence block

AC — screen inventory + per-screen wireframe/components/interactions/states — checked: all 8 screens + 4 modals + toasts specified with ASCII wireframes — pass
AC — required screens covered (onboarding, monitor, baseline, finetune, compare, hero card, history) — checked: §3–§7 — pass
AC — happy-path flow with every click — checked: §9 diagram + click budget (2–4 clicks, rerun = 1) — pass
AC — onboarding validation rules — checked: §6, V1–V10 incl. bad id / missing dataset / GPU busy — pass
AC — few-clicks path + keyboard shortcuts — checked: §9 + §11 — pass
Not verified: rendered pixels (this is a spec doc, no HTML built yet); contrast ratios deferred to design3d's token block; auto-advance delay 1.2 s is a proposal until codewriter confirms event timing.
