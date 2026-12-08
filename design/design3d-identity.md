# ForgeBench — Visual Identity

**Author:** DESIGN3D · **Project:** AIO Model Training + Testing Dashboard (working name *ForgeBench*)
**Scope:** name, color, type, grid/spacing, chart + motion rules, hero-card treatment, one signature 3D device, and a paste-ready token block.
**Lineage:** inherits the shadcn `new-york` / neutral / CSS-variable vocabulary already used in `~/affectui` (baseColor neutral, `cssVariables: true`), then forks its own accent and warm-dark surfaces so ForgeBench reads as *its* product, not a theme clone.

---

## 0. Decision summary (one screen)

| Axis | Call | Why (one line) |
|---|---|---|
| Name | **ForgeBench** | Ties to Nilabh's "Tech Forge" brand; "bench" is literally what the product does. |
| Theme | **Dark-first** (warm charcoal), light as a token swap | Cockpit/GPU telemetry + charts + a screenshot hero all pop on dark. |
| Accent | **Forge Orange `#FF6A2B`** with a molten gradient | The forge metaphor *is* the product; heat = finetuning. Distinct from the sea of blue/violet AI dashboards. |
| Chart convention | **Base = cool cyan, Fine-tuned = hot orange** | The compare screen becomes instantly readable with zero legend training. |
| Type | Space Grotesk (display) / Inter (UI) / JetBrains Mono (data) | Engineered display face + dense-UI workhorse + instrumentation numerals. |
| Signature device | **The Forged Slab** (CSS 3D tilt + molten rim-light + ember bloom + SVG grain) | One device, zero libs, GPU-cheap; turns the result card into a physical forged plaque. |
| Base grid | 12-col, 240px pipeline rail, 4px spacing root | Guided-flow cockpit needs a stage rail; 4px keeps everything on a clean rhythm. |

---

## 1. Name candidates + tagline

> Working name is already *ForgeBench*. Keep it — it is the strongest of the three and it is on-brand.

1. **ForgeBench** — *"Bench it. Forge it. Prove it."* ← **RECOMMENDED**
   Three verbs = the three acts of the pipeline (baseline **bench** → QLoRA **forge** → compare/**prove**). Owns the "Tech Forge" channel brand, and "bench" tells you what it does before you click.
2. **Anvil** — *"Hammer a base model into a sharp one."*
   One word, tool-of-the-forge, punchy. Risk: too generic, collides with other dev tools; no "measurement" signal.
3. **Crucible** — *"The severe test that tempers a model."*
   A crucible refines raw metal by heat, and "a crucible test" means a severe trial — a perfect fit for bench+finetune+verify. Risk: longer word, less obvious than "bench."

**Verdict:** ship **ForgeBench**. Fallback wordmark styling if he ever renames: keep the molten gradient + slab treatment; they are name-agnostic.

---

## 2. Light / dark decision

**Dark-first. Canonical.** One warm-charcoal dark theme is the identity; a light theme ships as a token swap (`[data-theme="light"]`) but is *not* the design target.

Why dark wins here, concretely:
- It is a **personal testing cockpit** on his own PC — instrument-cluster/GPU-telemetry idiom is dark.
- **Charts, deltas, and the accent all gain contrast** on dark; molten orange on warm-charcoal is the whole brand.
- The **result card is meant to be screenshotted and shared** — a dark hero with an ember bloom + rim-light reads as a premium "plaque."
- Continuity with `~/affectui` dark (`#0a0a0a` family) so his existing components port cleanly.

Warm vs cool dark: surfaces carry a **whisper of warmth** (brown-charcoal, not blue-black) so the forge orange sits in the same temperature family. Cyan stays reserved for "base model / info" so the warm/cool split stays meaningful.

---

## 3. Color system (hex)

Dark is the source of truth. Alpha is expressed with `--*-rgb` triples so `rgb(var(--x-rgb) / a)` works everywhere.

### 3.1 Brand — the forge
| Token | Hex | Use |
|---|---|---|
| `--forge` | `#FF6A2B` | Primary accent: CTAs, active stage, primary chart series, wordmark core. |
| `--forge-hot` | `#FFA24C` | Gradient light end, rim-light, hover glow. |
| `--forge-deep` | `#DE3E0E` | Gradient dark end, pressed state, ember shadow. |
| `--grad-forge` | `135deg, #FFA24C → #FF6A2B 45% → #DE3E0E` | The signature gradient (rules, wordmark underline, card rim). |
| `--grad-magma` | `#17131F → #5B1D0C → #C2410C → #FF6A2B → #FFB25E → #FFE8D1` | Heat scale for loss/VRAM density ramps. |

### 3.2 Surfaces & text (dark)
| Token | Hex / rgb | Use |
|---|---|---|
| `--bg` | `#0C0A09` | App background (warm near-black). |
| `--surface-0` | `#141110` | Recessed panels, log wells, chart wells. |
| `--surface-1` | `#1A1614` | Cards, rails, modals. |
| `--surface-2` | `#221D1A` | Raised / hover / selected. |
| `--border` | `#2A2421` | Hairline borders (1px). |
| `--border-strong` | `#3A322D` | Emphasized borders, dividers on cards. |
| `--text` | `#F5F1EA` | Primary text (warm off-white). |
| `--text-muted` | `#A69E93` | Secondary text, axis labels. |
| `--text-faint` | `#6E675E` | Captions, disabled, gridline text. |

### 3.3 Semantic + chart
| Token | Hex | Use |
|---|---|---|
| `--success` | `#3ECF8E` | Improvement, delta-up, "verified", pass. |
| `--error` | `#FF5C57` | Failure, OOM, delta-down, cancel. |
| `--warn` | `#FBBF24` | **GPU busy / OOM risk**, pause-serve prompt. (Yellow, deliberately *not* orange, so it never collides with the brand.) |
| `--info` | `#38BDF8` | Links, neutral telemetry, **base-model chart series**. |
| `--chart-1..6` | `#FF6A2B, #38BDF8, #3ECF8E, #A78BFA, #FBBF24, #FB7185` | Categorical palette; 1 = fine-tuned, 2 = base (see §6). |
| `--grid-line` | `rgb(255 255 255 / 0.07)` | Chart gridlines. |

### 3.4 Light theme (token swap, not the target)
`--bg #FAF8F5 · --surface-0/1 #FFFFFF · --surface-2 #F2EEE8 · --border #E5DFD6 · --text #1C1917 · --text-muted #57534E · --text-faint #A8A29E`. Accent darkens to `#E05A17` for AA contrast on paper; `--grad-forge` re-tuned to `#F08030 → #E05A17`. Everything else (motion, grid, type, slab) is identical.

---

## 4. Typography

Three families, each with a fixed job. Load via `@fontsource/*` (Vite build): `@fontsource/space-grotesk`, `@fontsource/inter`, `@fontsource/jetbrains-mono`. No variable-font gymnastics; pin the weights below.

| Family | Weights | Where it is used |
|---|---|---|
| **Space Grotesk** | 500, 700 | Wordmark, screen titles, result-card headline, big stat numerals on the hero. Display only. |
| **Inter** | 400, 500, 600 | All UI text: buttons, labels, nav, table cells, body, tooltips. `font-feature-settings:"tnum"` on any tabular UI number. |
| **JetBrains Mono** | 400, 500, 700 | **Every metric**: TPS, TTFT, VRAM, loss, error rate, learning rate, timings, model/dataset ids, streaming logs, the entire result-card stat grid. |

Identity detail — **forge stencil labels:** section/eyebrow labels render in *JetBrains Mono, UPPERCASE, `letter-spacing: 0.08em`, `--text-faint`*. This is the recurring "engraved on metal" cue and it appears on every screen.

Type scale (px), tokens in §10: `11 · 12 · 13 · 14 · 16 · 18 · 20 · 24 · 32 · 40 · 56 · 72`.
- App chrome / dense UI base = **14px**; prose = 16px; mono micro (axis, captions) = 11px.
- Display tracking `-0.02em`; mono tracking `0`; stencil labels `+0.08em`.

---

## 5. Layout grid + spacing scale

**App shell (fixed):**
- Left **pipeline rail = 240px** — the 6 stages (START → BENCH → FINE-TUNE → VERIFY → COMPARE → RESULT) as a vertical stepper; active stage gets the forge gradient + glow. This *is* the guided flow, made visible.
- Top bar = 56px (run selector, GPU/VRAM pill, theme toggle, screenshot/export).
- Content area fluid; **app max 1440px**, content column capped **1200px**, result card capped **960px** (exported at 1200×675 — see §8).

**Grid:** 12 columns inside the content column. Gutter 16px (<768px) / 24px (≥768px). Outer margin 24px. Cards snap to column spans (stat cards = 3 or 4 col; charts = 6 or 12 col).

**Spacing scale — 4px root.** Every gap/pad comes from these tokens; no arbitrary px.
| Token | px | | Token | px |
|---|---|---|---|---|
| `--sp-1` | 4 | | `--sp-5` | 24 |
| `--sp-2` | 8 | | `--sp-6` | 32 |
| `--sp-3` | 12 | | `--sp-8` | 48 |
| `--sp-4` | 16 | | `--sp-10` | 64 |
| — | — | | `--sp-12` | 96 |
| — | — | | `--sp-16` | 128 |

**Radius:** `--r-xs 4 · --r-sm 6 · --r-md 8 · --r-lg 12 · --r-xl 16 · --r-full 999`. Cards 12, inputs/buttons 8, chips/pills full. "Sharp and fast" = keep radii small; the slab (§9) is the only soft, large-radius surface.

**Borders:** 1px hairlines (`--border`); emphasized card edges use `--border-strong` + the molten rim (§9). No 2px borders.

---

## 6. Chart / graph styling rules

(Charts are codewriter's lib call — assume Recharts on the React/Vite/shadcn stack; these rules are lib-agnostic.)

- **Series color convention (the important one):** *base model* always `--info` cyan `#38BDF8`; *fine-tuned* always `--forge` orange `#FF6A2B`. Never swap them. The compare screen then reads "cool got hot = it improved" with no legend.
- **Line:** 2px stroke, `stroke-linecap/linejoin: round`, no point markers except on hover. Area fill under a line = vertical gradient of the series color `20% → 0%` alpha.
- **Gridlines:** `--grid-line` (`white 7%`) only; horizontal lines, no vertical grid. Axis tick labels in JetBrains Mono 11px `--text-muted`. Zero heavy axes — let the data glow.
- **Bars (TPS/throughput):** grouped base-vs-tuned, corner radius `--r-xs`, tuned bar gets a 1px `--forge-hot` top edge.
- **Loss curves:** single series in `--forge`, or a `--grad-magma` heat fill when showing a 2-D density; log-scale toggle available.
- **Deltas:** every before→after stat renders as `base → tuned` with the delta arrow colored `--success` (improved) or `--error` (regressed), value in JetBrains Mono.
- **Animation:** draw-in on mount via `stroke-dashoffset`, **600ms `--ease-out`**, once per mount; hover crosshair + tooltip (surface-1 bg, 1px `--border-strong`, mono numbers). Stat numbers count up over 400ms. All suppressed under `prefers-reduced-motion`.
- **No 3D charts, no pie charts.** Flat 2D, crisp, dark.

---

## 7. Motion rules

| Token | Value | What uses it |
|---|---|---|
| `--dur-1` | 120ms | Micro: hover, toggle, chip select. |
| `--dur-2` | 200ms | Controls: buttons, menu, tooltip in/out. |
| `--dur-3` | 300ms | Stage/panel transitions, stepper advance. |
| `--dur-4` | 500ms | Hero/result reveal, modal in. |
| `--ease-out` | `cubic-bezier(0.16,1,0.3,1)` | Entrances (default). |
| `--ease-in-out` | `cubic-bezier(0.65,0,0.35,1)` | Moves between states. |
| `--ease-spring` | `cubic-bezier(0.34,1.56,0.64,1)` | The one overshoot: result-card "quench" reveal. |

**What animates (and only this):**
- Stage transitions: crossfade + 8px slide in the direction of the pipeline (`--ease-out`, `--dur-3`).
- Progress: width tween on stage/training bars with a slow forge shimmer sweep (only while a stage is *running*).
- Live log stream: new lines fade-in (opacity, `--dur-1`), **no layout shift** — append-only well.
- Stat count-ups and chart draw-ins (§6).
- **Result-card reveal = the "quench":** scale `0.96 → 1` + opacity + a single ember-glow pulse, `--dur-4` on `--ease-spring`. Once. This is the only springy moment in the app.
- GPU-busy warning: a slow `--warn` pulse (2s), never a strobe.

**What does not animate:** everything else. No floating decoration, no parallax on scroll, no looping background motion except the optional ember field (§9). `prefers-reduced-motion: reduce` kills all of the above except instant state changes.

---

## 8. The screenshotable hero / result card

Goal: a screen Nilabh can grab and post — it must look *forged*, not like a screenshot of a form.

**Format:** designed at **1200×675 (16:9)**, exported via html2canvas at **2× = 2400×1350**. Fixed size so every run's card is crop-consistent. Capped display width 960px on-screen.

**Layout (ASCII):**
```
┌──────────────────────────────────────────────────────────┐
│  FORGEBENCH  ·  run #014 · 2026-12-09        [ember ●]   │  ← stencil eyebrow (mono, tracked)
│                                                          │
│  Qwen2.5-3B · my-dataset.jsonl                           │  ← model + dataset, mono, muted
│                                                          │
│  ┌───────────────────────────────────────────────┐      │
│  │   FORGE BENCH            (Space Grotesk 700,  │      │
│  │   ▔▔▔▔▔▔▔▔▔▔  molten gradient underline)      │      │
│  └───────────────────────────────────────────────┘      │
│                                                          │
│   TIME          LEARNING RATE     ERROR RATE             │  ← 3-up stat grid (mono)
│   12m 04s       2e-4              8.4% → 3.1%  ▼ -63%    │     (delta in success green)
│                                                          │
│   TPS           TTFT              VRAM                   │
│   41 → 68 ▲     220 → 140 ms      9.2 / 16 GB            │
│                                                          │
│  "check everything: PASSED"   ·   [ Copy ] [ Screenshot ]│
└──────────────────────────────────────────────────────────┘
```

**What makes it pop (the treatment):**
1. **Ember bloom** — a radial `--forge` glow behind the wordmark (`--glow-forge`), so the name sits in heat.
2. **Molten rim-light** — a 1px `--grad-forge` top edge + `--rim-top` inset, so the card catches light like a metal slab (§9).
3. **Wordmark as the hero** — project/run name in Space Grotesk 700 with the gradient underline; everything else supports it.
4. **Before → after deltas everywhere** — error rate and TPS shown as `base → tuned` with a green/red delta arrow; the *improvement is the story*.
5. **Grain** — the SVG-noise overlay (§9) at ~3% so the dark bg never bands on export.
6. **A "forged" proof line** — `check everything: PASSED` in `--success` mono, stamped like a maker's mark.
7. **Actions** — `Copy` (markdown stats) + `Screenshot` (triggers the 2× PNG export); keyboard `S`.

---

## 9. Signature 3D device — **The Forged Slab**

**One device, chosen and committed.** No three.js required (three.js stays an *optional* ambient escalation, never the default — keep it cheap). The device is pure **CSS 3D + gradient + one inline SVG grain**, and it is applied to every hero/result surface (the result card, and the START screen's launch panel).

The metaphor: a surface is not a flat div, it is a **slab of forged metal** — it has thickness, it catches a hot rim-light, it sits in ember glow, and it has grain.

Construction (all cheap):
1. **Perspective parent** — `perspective: 1200px` on the wrapper; the slab is `transform-style: preserve-3d`.
2. **Pointer tilt** — slab `rotateX/rotateY ≤ 6°` follows the cursor via a transform (JS sets `--tilt-x/--tilt-y`); springs back on leave. This is the only 3D motion in the app.
3. **Molten rim-light** — a `::before` 1px line painted with `--grad-forge` along the top edge + `--rim-top` inset highlight, so the slab reads as lit from above-left by forge heat.
4. **Ember bloom** — a `::after` radial `--glow-forge` blurred behind the slab, giving it lift off the page.
5. **Grain** — one inline `<svg>` `feTurbulence` (fractalNoise, `baseFrequency 0.9`, desaturated) tiled as a background at ~3% opacity with `mix-blend-mode: overlay`. GPU-cheap, kills banding, sells the "metal" texture. Token `--noise` in §10.
6. **Quench reveal** — on first paint, the slab runs the §7 "quench" (scale 0.96→1 + one ember pulse) once.

Degrades cleanly: under `prefers-reduced-motion` the tilt is off and the slab is a static lit plaque (rim-light + bloom + grain all remain — the identity survives without motion). Under no-3D it is still a glowing, grained, rim-lit card.

**Why this over three.js / plain gradients:** it gives real depth and a physical "forge" signature for ~0 KB of library and one SVG filter, it is the single most screenshottable moment (the result card), and it reuses the same gradient/noise tokens everywhere else — one device, whole-app coherence.

---

## 10. Paste-ready style tokens (CSS custom properties)

Drop into the app's global stylesheet. Dark is `:root` default; light is the `[data-theme="light"]` swap.

```css
/* ============================================================
   ForgeBench — design tokens  (DESIGN3D)
   Dark-first. Paste into global.css; theme swap = data-theme.
   ============================================================ */

:root {
  color-scheme: dark;

  /* ---------- Brand: the forge ---------- */
  --forge:        #FF6A2B;
  --forge-hot:    #FFA24C;
  --forge-deep:   #DE3E0E;
  --forge-rgb:    255 106 43;

  --grad-forge:   linear-gradient(135deg, #FFA24C 0%, #FF6A2B 45%, #DE3E0E 100%);
  --grad-magma:   linear-gradient(90deg,
                    #17131F 0%, #5B1D0C 22%, #C2410C 46%,
                    #FF6A2B 68%, #FFB25E 86%, #FFE8D1 100%);

  /* ---------- Surfaces & text (warm charcoal, dark) ---------- */
  --bg:            #0C0A09;
  --surface-0:     #141110;
  --surface-1:     #1A1614;
  --surface-2:     #221D1A;
  --border:        #2A2421;
  --border-strong: #3A322D;
  --text:          #F5F1EA;
  --text-muted:    #A69E93;
  --text-faint:    #6E675E;
  --text-rgb:      245 241 234;

  /* ---------- Semantic ---------- */
  --success: #3ECF8E;
  --error:   #FF5C57;
  --warn:    #FBBF24;   /* GPU busy / OOM risk — yellow, never orange */
  --info:    #38BDF8;   /* links, telemetry, BASE-model series */

  /* ---------- Chart series (1 = fine-tuned, 2 = base) ---------- */
  --chart-1: #FF6A2B;
  --chart-2: #38BDF8;
  --chart-3: #3ECF8E;
  --chart-4: #A78BFA;
  --chart-5: #FBBF24;
  --chart-6: #FB7185;
  --grid-line: rgb(255 255 255 / 0.07);

  /* ---------- Typography ---------- */
  --font-display: "Space Grotesk", ui-sans-serif, system-ui, sans-serif;
  --font-sans:    "Inter", ui-sans-serif, system-ui, sans-serif;
  --font-mono:    "JetBrains Mono", ui-monospace, "SFMono-Regular", monospace;

  --text-2xs: 11px;  --text-xs: 12px;  --text-sm: 13px;
  --text-base: 14px; --text-md: 16px;  --text-lg: 18px;
  --text-xl: 20px;   --text-2xl: 24px; --text-3xl: 32px;
  --text-4xl: 40px;  --text-5xl: 56px; --text-display: 72px;

  --tracking-display: -0.02em;
  --tracking-mono: 0;
  --tracking-stencil: 0.08em;   /* UPPERCASE mono section labels */

  /* ---------- Spacing (4px root) ---------- */
  --sp-1: 4px;  --sp-2: 8px;   --sp-3: 12px; --sp-4: 16px;
  --sp-5: 24px; --sp-6: 32px;  --sp-8: 48px; --sp-10: 64px;
  --sp-12: 96px; --sp-16: 128px;

  /* ---------- Radius ---------- */
  --r-xs: 4px; --r-sm: 6px; --r-md: 8px;
  --r-lg: 12px; --r-xl: 16px; --r-full: 999px;

  /* ---------- Elevation / forge light ---------- */
  --shadow-card: 0 8px 24px rgb(0 0 0 / 0.40);
  --glow-forge:  0 0 40px rgb(var(--forge-rgb) / 0.25);
  --rim-top:     inset 0 1px 0 rgb(255 162 76 / 0.35);

  /* ---------- Motion ---------- */
  --dur-1: 120ms; --dur-2: 200ms; --dur-3: 300ms; --dur-4: 500ms;
  --ease-out:     cubic-bezier(0.16, 1, 0.3, 1);
  --ease-in-out:  cubic-bezier(0.65, 0, 0.35, 1);
  --ease-spring:  cubic-bezier(0.34, 1.56, 0.64, 1);

  /* ---------- Shell / grid ---------- */
  --rail: 240px; --topbar: 56px;
  --app-max: 1440px; --content-max: 1200px; --card-max: 960px;
  --card-export-w: 1200px; --card-export-h: 675px;   /* 16:9, export @2x */
  --gutter: 24px;

  /* ---------- Z-index ---------- */
  --z-base: 0; --z-sticky: 10; --z-overlay: 50;
  --z-toast: 100; --z-modal: 200;

  /* ---------- Grain (The Forged Slab) ---------- */
  --noise: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.5'/%3E%3C/svg%3E");
}

/* ---------- Light theme (token swap, not the target) ---------- */
[data-theme="light"] {
  color-scheme: light;
  --forge:        #E05A17;
  --forge-hot:    #F08030;
  --forge-deep:   #B8460E;
  --grad-forge:   linear-gradient(135deg, #F08030 0%, #E05A17 50%, #B8460E 100%);
  --bg:           #FAF8F5;
  --surface-0:    #FFFFFF;
  --surface-1:    #FFFFFF;
  --surface-2:    #F2EEE8;
  --border:       #E5DFD6;
  --border-strong:#D6CEC2;
  --text:         #1C1917;
  --text-muted:   #57534E;
  --text-faint:   #A8A29E;
  --text-rgb:     28 25 23;
  --grid-line:    rgb(0 0 0 / 0.07);
  --shadow-card:  0 8px 24px rgb(28 25 23 / 0.10);
  --glow-forge:   0 0 40px rgb(224 90 23 / 0.18);
  --rim-top:      inset 0 1px 0 rgb(240 128 48 / 0.30);
}

/* ---------- The Forged Slab (reference implementation) ---------- */
.slab-wrap { perspective: 1200px; }
.slab {
  position: relative;
  transform-style: preserve-3d;
  transform: rotateX(var(--tilt-x, 0deg)) rotateY(var(--tilt-y, 0deg));
  transition: transform var(--dur-2) var(--ease-out);
  background: var(--surface-1);
  border: 1px solid var(--border-strong);
  border-radius: var(--r-xl);
  box-shadow: var(--shadow-card), var(--rim-top);
}
.slab::before {              /* molten rim-light along the top edge */
  content: ""; position: absolute; inset: 0 0 auto 0; height: 1px;
  background: var(--grad-forge); border-radius: var(--r-xl) var(--r-xl) 0 0;
}
.slab::after {               /* ember bloom behind the slab */
  content: ""; position: absolute; inset: -18%; z-index: -1;
  background: radial-gradient(closest-side, rgb(var(--forge-rgb) / 0.30), transparent 70%);
  filter: blur(24px);
}
.slab .grain {               /* ~3% noise overlay, anti-banding */
  position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
  background-image: var(--noise); opacity: 0.03; mix-blend-mode: overlay;
}

/* ---------- Forge stencil label (recurring identity cue) ---------- */
.stencil {
  font-family: var(--font-mono);
  font-size: var(--text-2xs);
  text-transform: uppercase;
  letter-spacing: var(--tracking-stencil);
  color: var(--text-faint);
}

/* ---------- Reduced motion ---------- */
@media (prefers-reduced-motion: reduce) {
  .slab { transform: none; }
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
```

---

## 11. Hands-off / handed to the other bots

- **codewriter:** pick the chart lib (rules in §6 are lib-agnostic; Recharts assumed) and the export mechanism (§8 assumes html2canvas @2×). The slab tilt needs a ~10-line pointer handler that writes `--tilt-x/--tilt-y`.
- **uiux:** the 240px rail + 6-stage stepper (§5) is the spine of the screen inventory; the result card (§8) is one of your screens — the ASCII is a placement sketch, not your wireframe.
- **Not verified here:** exact AA contrast of `--forge` small text on `--bg` (use accent for graphics/large numerals, `--text` for body); the grain opacity may need ±1% once on a real display.

---

## 12. APPROVED DIRECTION — PAPER (2026-12-09, Nilabh picked from 5 palette directions)

The FORGE dark scheme above is the v1 reference. **The build uses PAPER:**

- **Background:** cream `#FAF3E7` with halftone ink dots (`radial-gradient` 1px dots @ 16px grid, 8% ink).
- **Panels = stickers:** white `#FFFFFF`, **2px `#141414` border, 4px hard offset shadow** (`4px 4px 0 #141414`); result card 3px border + 8px shadow. No soft shadows, no glow.
- **Ink text** `#141414` · muted `#57534E` · faint `#8A8177` · hairline dividers `#E7DECD`.
- **Accent:** forge orange `#F0561D` (dark `#C34212`, soft `#FFE3D3`) — kept from v1, darkened for paper contrast.
- **Chart rule kept, recolored:** base series = blue `#2F6FED`, fine-tuned = orange `#F0561D` (cool→hot still reads "improved").
- **Semantics:** success `#15803D` · error `#DC2626` · warn `#FFB020` (text `#B45309`).
- **Buttons/chips:** sticker buttons with press effect (hover lift +1px, active translate +2px with shadow shrink). Primary = orange fill, white text, ink border.
- **Result card:** sticker plaque — halftone orange corner patch, ink-outlined underline bar under the wordmark, stat tiles as mini stickers, "CHECK EVERYTHING: PASSED" as a rotated green stamp (maker's mark).
- **Dropped from v1:** ember bloom, grain overlay, pointer tilt, gradient wordmark, shimmer.
- **Fonts unchanged:** Space Grotesk (display) / Inter (UI) / JetBrains Mono (all data + stencil labels).

*— DESIGN3D (v1) + PAPER addendum*