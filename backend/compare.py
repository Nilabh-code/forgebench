"""compare.py — base-vs-FT delta payload (spec §3 GET /compare, §4 metrics).

Pure function of artifacts: bench_base.json + bench_ft.json + verify.json +
loss.jsonl under data/runs/<id>/. Always re-derivable (COMPARE/REPORT are pure).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import paths

_BENCH_KEYS = [
    ("ttft_ms", "ttft_ms", "lower"),
    ("decode_tps", "decode_tps", "higher"),
    ("itl_p50_ms", "itl_p50_ms", "lower"),
    ("itl_p95_ms", "itl_p95_ms", "lower"),
    ("e2e_ms", "e2e_ms", "lower"),
    ("throughput_prompts_min", "throughput_prompts_min", "higher"),
    ("vram_peak_mib", "vram_peak_mib", "lower"),
]


def _read(p: Path) -> dict | None:
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError:
        return None


def build(run_id: str) -> dict:
    """Delta payload: {bench: [{metric, base, ft, delta, delta_pct, direction}],
    loss: {eval_loss_base?, eval_loss_ft, curve_len}, verify: {...}, samples: n}."""
    base = _read(paths.run_dir(run_id) / "bench_base.json")
    ft = _read(paths.run_dir(run_id) / "bench_ft.json")
    verify = _read(paths.run_dir(run_id) / "verify.json")

    bench_rows = []
    for key, label, direction in _BENCH_KEYS:
        b = _get(base, key)
        f = _get(ft, key)
        if b is None and f is None:
            continue
        delta = (f - b) if (isinstance(b, (int, float)) and isinstance(f, (int, float))) else None
        pct = (delta / b * 100.0) if (delta is not None and b) else None
        bench_rows.append({
            "metric": label,
            "base": b,
            "ft": f,
            "delta": _r(delta),
            "delta_pct": _r(pct),
            "direction": direction,
        })

    loss_curve = paths.read_jsonl(paths.loss_path(run_id))
    eval_loss = None
    if verify:
        eval_loss = verify.get("eval_loss")
    if eval_loss is None and loss_curve:
        # fall back to last logged train loss as a weak proxy
        last = loss_curve[-1]
        eval_loss = last.get("loss")

    return {
        "run_id": run_id,
        "bench": bench_rows,
        "loss": {
            "eval_loss_ft": eval_loss,
            "curve_points": len(loss_curve),
            "curve_path": str(paths.loss_path(run_id)),
        },
        "verify": verify,
        "has_base_bench": base is not None,
        "has_ft_bench": ft is not None,
    }


def _get(d: dict | None, key: str):
    if not d:
        return None
    v = d.get(key)
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    return v


def _r(x, nd=3):
    return round(x, nd) if isinstance(x, (int, float)) else None


def rederive(run_id: str) -> dict:
    """Write compare.json for a run (the 're-derive' button path)."""
    payload = build(run_id)
    p = paths.run_dir(run_id) / "compare.json"
    p.write_text(json.dumps(payload, indent=2))
    return payload