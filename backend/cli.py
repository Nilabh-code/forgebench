"""cli.py — headless ForgeBench runner: no server needed (Kaggle-first).

    python -m backend.cli run --model X --dataset Y [--epochs N] [--lr F]
        [--lora-r N] [--lora-alpha N] [--max-seq-len N] [--out DIR]
    python -m backend.cli doctor

`run` executes the FULL state machine in-process (bench base → finetune →
bench ft → verify → compare → report), writing the same artifacts the worker
writes (events.jsonl, loss.jsonl, metrics, samples) plus two viewable-anywhere
artifacts: a self-contained PAPER-theme result-card HTML and a loss-curve PNG
(base-vs-FT overlay via matplotlib). Prints the headline summary JSON to stdout.

`doctor` checks python/torch/unsloth versions, CUDA availability, per-device
free VRAM, and disk space — prints a PASS/FAIL table. Runs on Kaggle's system
python (3.11) too: every import is guarded.

Portability: zero hardcoded /home paths. Data dir = $FORGEBENCH_DATA_DIR else
./data under cwd. config.toml optional — paths.CODE_DEFAULTS covers everything.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import uuid
from pathlib import Path


# ---------------------------------------------------------------- run

def cmd_run(args: argparse.Namespace) -> int:
    import os

    from backend import paths, store, worker

    if args.out:
        out = Path(args.out).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        os.environ["FORGEBENCH_DATA_DIR"] = str(out)

    store.init_db()
    d = paths.defaults()
    cfg = {
        "model": args.model,
        "dataset": args.dataset,
        "name": args.name or f"{args.model.split('/')[-1]}@{time.strftime('%m%d-%H%M')}",
        "lora_r": args.lora_r if args.lora_r is not None else d["lora_r"],
        "lora_alpha": args.lora_alpha if args.lora_alpha is not None else d["lora_alpha"],
        "lr": args.lr if args.lr is not None else d["lr"],
        "epochs": args.epochs if args.epochs is not None else d["epochs"],
        "max_seq_len": args.max_seq_len if args.max_seq_len is not None else d["max_seq_len"],
        "eval_slice": args.eval_slice if args.eval_slice is not None else d["eval_slice"],
        "seed": args.seed if args.seed is not None else d["seed"],
        "max_new_tokens": args.max_new_tokens if args.max_new_tokens is not None else d["max_new_tokens"],
        "save_steps": args.save_steps if args.save_steps is not None else d["save_steps"],
        "batch_size": args.batch_size,
    }
    run_id = args.run_id or f"cli-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    paths.write_run_config(run_id, cfg)
    store.create_run(run_id, cfg["name"], cfg["model"], cfg["dataset"], cfg)

    t0 = time.time()
    rc = worker.run(run_id)  # full state machine, in-process

    run_dir = paths.run_dir(run_id)
    card = render_card(run_id, cfg)
    png = render_loss_png(run_id)
    summary = {
        "run_id": run_id,
        "status": (store.get_run(run_id) or {}).get("status"),
        "rc": rc,
        "wall_s": round(time.time() - t0, 1),
        "run_dir": str(run_dir),
        "card_html": str(card) if card else None,
        "loss_png": str(png) if png else None,
        "headline": json.loads((run_dir / "report.json").read_text())
        if (run_dir / "report.json").exists() else None,
    }
    print(json.dumps(summary, indent=2))
    return rc


# ---------------------------------------------------------------- card HTML

_PAPER_CSS = """
:root{--paper:#FAF3E7;--ink:#141414;--card:#FFFFFF;--muted:#57534E;--faint:#8A8177;
--hairline:#E7DECD;--forge:#F0561D;--forge-dark:#C34212;--forge-soft:#FFE3D3;
--blue:#2F6FED;--yellow:#FFB020;--green:#15803D;--red:#DC2626;
--font-display:"Space Grotesk",system-ui,sans-serif;
--font-sans:"Inter",system-ui,sans-serif;
--font-mono:"JetBrains Mono",ui-monospace,monospace;
--dots:radial-gradient(circle,rgba(20,20,20,.08) 1px,transparent 1.4px)}
*{box-sizing:border-box;margin:0}
body{background:var(--paper);background-image:var(--dots);background-size:16px 16px;
color:var(--ink);font-family:var(--font-sans);font-size:14px;padding:28px}
.stencil{font-family:var(--font-mono);font-size:11px;text-transform:uppercase;
letter-spacing:.1em;color:var(--faint)}
.sticker{background:var(--card);border:2px solid var(--ink);border-radius:12px;
box-shadow:4px 4px 0 var(--ink);padding:18px}
h1{font-family:var(--font-display);font-weight:700;font-size:34px;letter-spacing:-.02em}
h1 em{font-style:normal;color:var(--forge)}
.wrap{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:18px}
.head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.runchip{font-family:var(--font-mono);font-size:12px;color:var(--muted);
background:var(--paper);border:2px solid var(--ink);border-radius:999px;padding:5px 14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}
.stat .k{font-family:var(--font-mono);font-size:11px;text-transform:uppercase;
letter-spacing:.08em;color:var(--faint)}
.stat .v{font-family:var(--font-display);font-weight:700;font-size:26px;margin-top:4px}
.stat .v small{font-size:13px;color:var(--muted);font-weight:500}
.stat.hot .v{color:var(--forge)}
.stat.good .v{color:var(--green)}
table{width:100%;border-collapse:collapse;font-family:var(--font-mono);font-size:12px}
th{text-align:left;color:var(--faint);text-transform:uppercase;letter-spacing:.06em;
font-size:10px;padding:6px 8px;border-bottom:2px solid var(--ink)}
td{padding:7px 8px;border-bottom:1px solid var(--hairline)}
td.num{text-align:right}
.delta-up{color:var(--green);font-weight:700}.delta-dn{color:var(--red);font-weight:700}
.checks{display:flex;gap:10px;flex-wrap:wrap}
.check{font-family:var(--font-mono);font-size:12px;font-weight:700;padding:6px 12px;
border-radius:999px;border:2px solid var(--ink);box-shadow:2px 2px 0 var(--ink)}
.check.pass{background:#DCFCE7;color:var(--green)}
.check.warn{background:#FEF3C7;color:#92400E}
.check.fail{background:#FEE2E2;color:var(--red)}
.foot{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.spark{background:var(--card);border:2px solid var(--ink);border-radius:12px;
box-shadow:4px 4px 0 var(--ink);padding:12px}
"""


def _fmt(v, nd=1, unit=""):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def render_card(run_id: str, cfg: dict | None = None) -> Path | None:
    """Self-contained PAPER-theme result card (inline CSS, mirrors design/mockup.html)."""
    from backend import paths

    d = paths.run_dir(run_id)

    def _rj(name):
        p = d / name
        return json.loads(p.read_text()) if p.exists() else {}

    base, ft = _rj("bench_base.json"), _rj("bench_ft.json")
    vrep, rep = _rj("verify.json"), _rj("report.json")
    if not rep:
        return None
    cfg = cfg or {}
    model_ref = cfg.get("model") or rep.get("model") or "?"

    checks = "".join(
        f'<span class="check {c["status"]}">{c["name"]} ✓</span>'
        if c["status"] == "pass"
        else f'<span class="check {c["status"]}">{c["name"]} '
        f'{"!" if c["status"] == "warn" else "✗"}</span>'
        for c in vrep.get("checks", [])
    ) or '<span class="stencil">no verify results</span>'

    rows = []
    for key, label, nd, unit, higher in (
        ("decode_tps", "decode tps", 1, "", True),
        ("ttft_ms", "ttft ms", 1, " ms", False),
        ("itl_p95_ms", "itl p95 ms", 1, " ms", False),
        ("e2e_ms", "e2e ms", 0, " ms", False),
        ("throughput_prompts_min", "prompts/min", 1, "", True),
        ("vram_peak_mib", "vram peak MiB", 0, "", False),
    ):
        b, f = base.get(key), ft.get(key)
        if b is None and f is None:
            continue
        delta = (f - b) if (isinstance(b, (int, float)) and isinstance(f, (int, float))) else None
        if delta is None:
            cls, dtxt = "", "—"
        else:
            good = (delta > 0) == higher
            cls = "delta-up" if good else "delta-dn"
            dtxt = f"{'+' if delta > 0 else ''}{delta:.1f}"
        rows.append(
            f"<tr><td>{label}</td><td class='num'>{_fmt(b, nd, unit)}</td>"
            f"<td class='num'>{_fmt(f, nd, unit)}</td>"
            f"<td class='num {cls}'>{dtxt}</td></tr>"
        )
    table = "".join(rows)

    # loss sparkline (inline SVG)
    pts = paths.read_jsonl(paths.loss_path(run_id))
    spark = ""
    if len(pts) >= 2:
        ys = [p["loss"] for p in pts if p.get("loss") is not None]
        xs = [p.get("step") or i for i, p in enumerate(pts) if p.get("loss") is not None]
        if len(ys) >= 2:
            w, h, pad = 560, 90, 8
            xmin, xmax = min(xs), max(xs)
            ymin, ymax = min(ys), max(ys)
            sx = lambda x: pad + (w - 2 * pad) * ((x - xmin) / (xmax - xmin) if xmax > xmin else 0.5)
            sy = lambda y: h - pad - (h - 2 * pad) * ((y - ymin) / (ymax - ymin) if ymax > ymin else 0.5)
            path = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(xs, ys))
            spark = (
                f'<div class="spark"><div class="stencil">train loss — {len(ys)} points '
                f'({ys[0]:.2f} → {ys[-1]:.2f})</div>'
                f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="margin-top:6px">'
                f'<polyline points="{path}" fill="none" stroke="#F0561D" stroke-width="2.5"/>'
                f"</svg></div>"
            )

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ForgeBench — result card {run_id}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
<style>{_PAPER_CSS}</style></head>
<body><div class="wrap">
  <div class="head">
    <div>
      <div class="stencil">forgebench · result card</div>
      <h1>FORGE<em>BENCH</em></h1>
      <div class="stencil" style="margin-top:6px">{model_ref} → QLoRA fine-tune</div>
    </div>
    <div style="text-align:right">
      <span class="runchip">run {run_id}</span>
      <div class="stencil" style="margin-top:8px">{time.strftime('%Y-%m-%d %H:%M', time.localtime(rep.get('_ts', __import__('time').time())))}</div>
    </div>
  </div>

  <div class="grid">
    <div class="sticker stat hot"><div class="k">time taken</div>
      <div class="v">{_fmt(rep.get('time_taken_s'), 0, 's')}<small> ({_fmt((rep.get('time_taken_s') or 0)/60, 1, ' min')})</small></div></div>
    <div class="sticker stat"><div class="k">learning rate</div>
      <div class="v">{_fmt(rep.get('lr'), 6)}<small> · lora r={rep.get('lora_r', '?')} · {rep.get('epochs', '?')} ep</small></div></div>
    <div class="sticker stat good"><div class="k">eval loss (error rate)</div>
      <div class="v">{_fmt(rep.get('eval_loss'), 3)}</div></div>
    <div class="sticker stat"><div class="k">containment accuracy</div>
      <div class="v">{_fmt((rep.get('containment_accuracy') or 0) * 100 if rep.get('containment_accuracy') is not None else None, 0, '%')}</div></div>
    <div class="sticker stat hot"><div class="k">decode tps (base → ft)</div>
      <div class="v">{_fmt(rep.get('decode_tps_base'), 1)} <small>→ {_fmt(rep.get('decode_tps_ft'), 1)}</small></div></div>
    <div class="sticker stat"><div class="k">ttft ms (base → ft)</div>
      <div class="v">{_fmt(rep.get('ttft_ms_base'), 0)} <small>→ {_fmt(rep.get('ttft_ms_ft'), 0)}</small></div></div>
    <div class="sticker stat"><div class="k">vram peak</div>
      <div class="v">{_fmt(rep.get('vram_peak_mib'), 0, ' MiB')}</div></div>
    <div class="sticker stat"><div class="k">dataset</div>
      <div class="v" style="font-size:15px">{cfg.get('dataset', rep.get('dataset', '?'))}</div></div>
  </div>

  <div class="sticker">
    <div class="stencil" style="margin-bottom:8px">base vs fine-tuned — same {ft.get('n_prompts', base.get('n_prompts', '?'))} probes</div>
    <table><thead><tr><th>metric</th><th style="text-align:right">base</th>
    <th style="text-align:right">fine-tuned</th><th style="text-align:right">Δ</th></tr></thead>
    <tbody>{table}</tbody></table>
  </div>

  {spark}

  <div class="sticker">
    <div class="stencil" style="margin-bottom:10px">check everything — {vrep.get('n_pass', 0)} pass · {vrep.get('n_warn', 0)} warn · {vrep.get('n_fail', 0)} fail</div>
    <div class="checks">{checks}</div>
  </div>

  <div class="foot">
    <span class="stencil">forged locally · forgebench</span>
    <span class="runchip">{cfg.get('model', '?').split('/')[-1]} · QLoRA 4-bit</span>
  </div>
</div></body></html>"""

    p = d / "card.html"
    p.write_text(html)
    return p


# ---------------------------------------------------------------- loss PNG

def render_loss_png(run_id: str) -> Path | None:
    """Loss curve + base-vs-FT overlay PNG via matplotlib. None if unavailable."""
    from backend import paths

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    d = paths.run_dir(run_id)

    def _rj(name):
        p = d / name
        return json.loads(p.read_text()) if p.exists() else {}

    base, ft = _rj("bench_base.json"), _rj("bench_ft.json")
    pts = paths.read_jsonl(paths.loss_path(run_id))
    if not pts and not (base or ft):
        return None

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150)
    fig.patch.set_facecolor("#FAF3E7")

    # left: train loss curve
    ax = axes[0]
    ax.set_facecolor("#FFFFFF")
    if pts:
        xs = [p.get("step", i) for i, p in enumerate(pts)]
        ys = [p.get("loss") for p in pts if p.get("loss") is not None]
        ax.plot(xs, ys, color="#F0561D", lw=2)
        ax.set_title("train loss", fontsize=11, fontweight="bold")
        ax.set_xlabel("step")
    else:
        ax.text(0.5, 0.5, "no loss points", ha="center", va="center",
                transform=ax.transAxes, color="#8A8177")
    for spine in ax.spines.values():
        spine.set_color("#141414")
    ax.tick_params(colors="#57534E", labelsize=8)

    # right: base vs FT overlay bars
    ax = axes[1]
    ax.set_facecolor("#FFFFFF")
    metrics = [("decode_tps", "decode tps"), ("ttft_ms", "ttft ms"),
               ("e2e_ms", "e2e ms"), ("vram_peak_mib", "vram MiB")]
    labels, bvals, fvals = [], [], []
    for key, label in metrics:
        b, f = base.get(key), ft.get(key)
        if isinstance(b, (int, float)) and isinstance(f, (int, float)):
            labels.append(label)
            bvals.append(b)
            fvals.append(f)
    if labels:
        import numpy as np

        x = np.arange(len(labels))
        w = 0.38
        ax.bar(x - w / 2, bvals, w, label="base", color="#2F6FED")
        ax.bar(x + w / 2, fvals, w, label="fine-tuned", color="#F0561D")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_yscale("log")
        ax.legend(fontsize=8, frameon=False)
        ax.set_title("base vs fine-tuned (log scale)", fontsize=11, fontweight="bold")
    else:
        ax.text(0.5, 0.5, "no bench data", ha="center", va="center",
                transform=ax.transAxes, color="#8A8177")
    for spine in ax.spines.values():
        spine.set_color("#141414")
    ax.tick_params(colors="#57534E", labelsize=8)

    fig.suptitle(f"ForgeBench — run {run_id}", fontweight="bold", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    p = d / "loss.png"
    fig.savefig(p, facecolor=fig.get_facecolor())
    plt.close(fig)
    return p


# ---------------------------------------------------------------- doctor

def cmd_doctor(_args: argparse.Namespace) -> int:
    rows: list[tuple[str, str, str, bool]] = []  # (check, value, status, ok)

    def add(check, value, ok=True):
        rows.append((check, str(value), "PASS" if ok else "FAIL", ok))

    add("python", sys.version.split()[0], sys.version_info >= (3, 10))

    try:
        import torch

        add("torch", torch.__version__, True)
        cuda = torch.cuda.is_available()
        add("cuda available", cuda, cuda)
        if cuda:
            for i in range(torch.cuda.device_count()):
                name = torch.cuda.get_device_name(i)
                cap = torch.cuda.get_device_capability(i)
                free, total = torch.cuda.mem_get_info(i)
                add(f"gpu{i} ({name} sm_{cap[0]}{cap[1]})",
                    f"{free / 2**20:.0f}/{total / 2**20:.0f} MiB free",
                    free / 2**20 >= 1024)
    except ImportError:
        add("torch", "MISSING", False)

    try:
        import importlib.metadata as md

        required = ("unsloth", "transformers", "trl", "peft", "datasets",
                    "accelerate")
        for pkg in required + ("fastapi", "matplotlib", "pynvml"):
            try:
                add(pkg, md.version(pkg), True)
            except md.PackageNotFoundError:
                # required-for-training packages FAIL when missing; the rest are optional
                add(pkg, "MISSING", pkg not in required)
    except ImportError:
        pass

    # disk space on the data dir
    try:
        from backend import paths

        dd = paths.data_dir()
        usage = shutil.disk_usage(dd)
        free_gb = usage.free / 2**30
        add("disk free (data dir)", f"{free_gb:.1f} GiB @ {dd}", free_gb >= 2.0)
    except Exception as e:
        add("disk free", f"error: {e}", False)

    w = max(len(r[0]) for r in rows) + 2
    print(f"{'CHECK'.ljust(w)}{'VALUE'.ljust(46)}STATUS")
    print("-" * (w + 52))
    n_fail = 0
    for check, value, status, ok in rows:
        print(f"{check.ljust(w)}{value.ljust(46)}{status}")
        n_fail += 0 if ok else 1
    print("-" * (w + 52))
    print(f"{'DOCTOR: ' + ('PASS' if n_fail == 0 else f'{n_fail} FAIL'):s}")
    return 0 if n_fail == 0 else 1


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="forgebench",
        description="ForgeBench headless runner (Kaggle-friendly: no server needed)",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run the full pipeline headless")
    r.add_argument("--model", required=True, help="HF model id or local dir")
    r.add_argument("--dataset", required=True, help="HF dataset id or local jsonl")
    r.add_argument("--epochs", type=int)
    r.add_argument("--lr", type=float)
    r.add_argument("--lora-r", type=int)
    r.add_argument("--lora-alpha", type=int)
    r.add_argument("--max-seq-len", type=int)
    r.add_argument("--eval-slice", type=float)
    r.add_argument("--seed", type=int)
    r.add_argument("--max-new-tokens", type=int)
    r.add_argument("--save-steps", type=int)
    r.add_argument("--batch-size", type=int, help="None -> auto from VRAM probe")
    r.add_argument("--out", help="output DIR (data dir for this run; default ./data)")
    r.add_argument("--name")
    r.add_argument("--run-id")

    sub.add_parser("doctor", help="environment check (PASS/FAIL table)")

    args = p.parse_args(argv)
    if args.cmd == "run":
        return cmd_run(args)
    return cmd_doctor(args)


if __name__ == "__main__":
    raise SystemExit(main())