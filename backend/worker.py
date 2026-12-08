"""worker.py — subprocess entry: runs the full state machine for ONE run (§1, §2).

Spawned by the parent as `python -m backend.worker <run_id> [--retry]`.
Owns the CUDA context; a crash/OOM here never kills the dashboard.

Writes JSON-lines events {type: stage|log|metric|sample|done|error, ...} to
data/runs/<id>/events.jsonl AND mirrors them to stdout (the file is the
replayable source of truth the parent SSE hub tails).

Stage flow: BENCH_BASE -> FINETUNE -> BENCH_FT -> VERIFY -> COMPARE -> REPORT
-> DONE. Cancel = SIGTERM -> CANCELED (terminal; FINETUNE keeps its checkpoint).
Fail -> FAILED(stage) with the error stored. Retry (--retry) re-enters the
failed/canceled stage; FINETUNE resumes from the latest checkpoint.
"""
from __future__ import annotations

import json
import re
import signal
import sys
import time
import unicodedata
from pathlib import Path

from . import bench, compare, dataset as ds, paths, statemachine as sm, store, verify


# ---------------------------------------------------------------- events

class Emitter:
    """Append-only JSONL event writer (file + stdout mirror)."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.path = paths.events_path(run_id)

    def __call__(self, etype: str, data=None, **extra) -> None:
        ev = {"type": etype, "ts": time.time()}
        if isinstance(data, dict) and etype in ("stage", "done", "error"):
            ev.update(data)
        elif data is not None:
            ev["data"] = data
        ev.update(extra)
        line = json.dumps(ev, default=str)
        with open(self.path, "a") as f:
            f.write(line + "\n")
        print(line, flush=True)

    def log(self, message: str) -> None:
        self("log", {"message": message})

    def metric(self, name, value, side=None):
        store.add_metric(self.run_id, name, value, side)
        self("metric", {"name": name, "value": value, "side": side})

    def sample(self, data):
        self("sample", data)


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- containment

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = re.sub(r"[^\w\s]", "", s)
    return " ".join(s.split())


def containment_accuracy(pairs: list[tuple[str, str]]) -> float | None:
    """Fraction of eval generations containing the reference (normalized)."""
    if not pairs:
        return None
    hits = sum(1 for gen, ref in pairs if _norm(ref) and _norm(ref) in _norm(gen))
    return hits / len(pairs)


def _make_bench_emitter(em: Emitter):
    """emit(name, value, side) for bench.run_side: metrics -> store, samples -> events."""

    def _emit(name, value, side=None):
        if name.startswith("sample."):
            parts = name.split(".")
            em("sample", {"side": parts[1] if len(parts) > 1 else side,
                          "index": int(parts[2]) if len(parts) > 2 else None,
                          **(value if isinstance(value, dict) else {})})
        else:
            em.metric(name, value, side)

    return _emit


# ---------------------------------------------------------------- stages

def _load_inputs(cfg: dict) -> tuple[ds.DatasetSpec, list, list]:
    spec = ds.load(cfg["dataset"], seed=int(cfg.get("seed", 42)),
                   eval_slice=float(cfg.get("eval_slice", 0.15)))
    if not spec.ok:
        raise RuntimeError(f"dataset '{cfg['dataset']}': {spec.error}")
    train_rows, eval_rows = ds.split(spec.rows, seed=int(cfg.get("seed", 42)),
                                     eval_slice=float(cfg.get("eval_slice", 0.15)))
    return spec, train_rows, eval_rows


def stage_bench_base(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "BENCH_BASE", "status": "RUNNING"})
    store.stage_start(run_id, "BENCH_BASE")
    _, train_rows, eval_rows = _load_inputs(cfg)
    prompts = bench.probe_set(eval_rows, seed=int(cfg.get("seed", 42)))
    # persist the probe set so BENCH_FT uses the exact same prompts (§4)
    (paths.run_dir(run_id) / "prompts.json").write_text(json.dumps(prompts))
    em.log(f"benchmarking base {cfg['model']} on {len(prompts)} probes")
    res = bench.run_side(run_id, "base", cfg["model"], None, prompts, cfg,
                         emit=_make_bench_emitter(em), cancel_check=cancel)
    em("stage", {"stage": "BENCH_BASE", "status": "DONE",
                 "metrics": {k: res.get(k) for k in
                             ("ttft_ms", "decode_tps", "itl_p95_ms",
                              "throughput_prompts_min", "vram_peak_mib")}})
    store.stage_finish(run_id, "BENCH_BASE", "DONE",
                       {"n_prompts": res["n_prompts"]})


def stage_finetune(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "FINETUNE", "status": "RUNNING"})
    store.stage_start(run_id, "FINETUNE")
    spec, train_rows, eval_rows = _load_inputs(cfg)
    tcfg = dict(cfg)
    tcfg.update({"train_rows": train_rows, "eval_rows": eval_rows,
                 "dataset": cfg["dataset"]})
    from . import train as train_mod

    try:
        summary = train_mod.train(run_id, tcfg, emit=em.metric,
                                  cancel_check=cancel, resume=True,
                                  log=em.log)
    except train_mod.TrainCancel:
        raise Cancelled from None
    cfg["_adapter_dir"] = summary["adapter_dir"]
    (paths.run_dir(run_id) / "train_summary.json").write_text(
        json.dumps(summary, indent=2))
    em("stage", {"stage": "FINETUNE", "status": "DONE", "summary": summary})
    store.stage_finish(run_id, "FINETUNE", "DONE", summary)


def stage_bench_ft(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "BENCH_FT", "status": "RUNNING"})
    store.stage_start(run_id, "BENCH_FT")
    adapter = cfg.get("_adapter_dir") or str(paths.run_dir(run_id) / "adapter")
    prompts = json.loads((paths.run_dir(run_id) / "prompts.json").read_text())
    em.log(f"benchmarking fine-tuned model (adapter: {adapter})")
    res = bench.run_side(run_id, "ft", cfg["model"], adapter, prompts, cfg,
                         emit=_make_bench_emitter(em), cancel_check=cancel)

    # containment accuracy over eval-side probes that carry a reference (§4).
    # Rebuild the SAME seeded sample order as bench.probe_set so refs line up.
    import random as _random

    pairs = []
    samples_file = paths.sample_path(run_id, "ft")
    if samples_file.exists():
        samples = json.loads(samples_file.read_text()).get("samples", [])
        _, _, eval_rows = _load_inputs(cfg)
        seed = int(cfg.get("seed", 42))
        rng = _random.Random(seed)
        k = min(bench.N_EVAL_PICKS, len(eval_rows))
        picked = rng.sample(eval_rows, k) if eval_rows else []
        refs = []
        for r in picked:
            for key in ("output", "response", "completion", "answer", "target"):
                if isinstance(r, dict) and r.get(key) is not None:
                    refs.append(str(r[key]))
                    break
        eval_samples = [s for s in samples if not s.get("canned")]
        for s, ref in zip(eval_samples, refs):
            pairs.append((s.get("output", ""), ref))
        acc = containment_accuracy(pairs)
        if acc is not None:
            em.metric("containment_accuracy", acc, "ft")
            res["containment_accuracy"] = acc
            (paths.run_dir(run_id) / "bench_ft.json").write_text(
                json.dumps(res, indent=2))
    em("stage", {"stage": "BENCH_FT", "status": "DONE",
                 "metrics": {k: res.get(k) for k in
                             ("ttft_ms", "decode_tps", "containment_accuracy")}})
    store.stage_finish(run_id, "BENCH_FT", "DONE",
                       {"n_prompts": res["n_prompts"]})


def stage_verify(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "VERIFY", "status": "RUNNING"})
    store.stage_start(run_id, "VERIFY")
    adapter = cfg.get("_adapter_dir") or str(paths.run_dir(run_id) / "adapter")
    samples_file = paths.sample_path(run_id, "ft")
    samples = (json.loads(samples_file.read_text()).get("samples", [])
               if samples_file.exists() else [])
    canned = [s for s in samples if s.get("canned")]
    prompts_path = paths.run_dir(run_id) / "prompts.json"
    rt_text = None
    if prompts_path.exists():
        prompts = json.loads(prompts_path.read_text())
        if prompts and prompts[0].get("text"):
            rt_text = prompts[0]["text"]
    out = verify.run_all(run_id, cfg["model"], adapter, canned, rt_text)
    em("stage", {"stage": "VERIFY", "status": "DONE",
                 "n_pass": out["n_pass"], "n_warn": out["n_warn"],
                 "n_fail": out["n_fail"],
                 "checks": [{"name": c["name"], "status": c["status"]}
                            for c in out["checks"]]})
    store.stage_finish(run_id, "VERIFY", "DONE",
                       {"n_pass": out["n_pass"], "n_fail": out["n_fail"]})


def stage_compare(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "COMPARE", "status": "RUNNING"})
    store.stage_start(run_id, "COMPARE")
    payload = compare.rederive(run_id)
    em("stage", {"stage": "COMPARE", "status": "DONE",
                 "n_metrics": len(payload.get("bench", []))})
    store.stage_finish(run_id, "COMPARE", "DONE",
                       {"n_metrics": len(payload.get("bench", []))})


def stage_report(run_id: str, cfg: dict, em: Emitter, cancel) -> None:
    em("stage", {"stage": "REPORT", "status": "RUNNING"})
    store.stage_start(run_id, "REPORT")
    d = paths.run_dir(run_id)

    def _rj(name):
        p = d / name
        return json.loads(p.read_text()) if p.exists() else {}

    base, ft = _rj("bench_base.json"), _rj("bench_ft.json")
    tsum = _rj("train_summary.json")
    run = store.get_run(run_id)
    created = run.get("created_at") if run else None
    headline = {
        "model": cfg["model"],
        "dataset": cfg["dataset"],
        "lora_r": cfg.get("lora_r"),
        "lr": cfg.get("lr"),
        "epochs": cfg.get("epochs"),
        "time_taken_s": round(time.time() - created, 1) if created else None,
        "eval_loss": tsum.get("final_loss"),
        "containment_accuracy": ft.get("containment_accuracy"),
        "decode_tps_base": base.get("decode_tps"),
        "decode_tps_ft": ft.get("decode_tps"),
        "ttft_ms_base": base.get("ttft_ms"),
        "ttft_ms_ft": ft.get("ttft_ms"),
        "vram_peak_mib": ft.get("vram_peak_mib") or base.get("vram_peak_mib"),
        "train_steps": tsum.get("steps"),
        "train_runtime_s": tsum.get("train_runtime_s"),
    }
    store.set_headline(run_id, headline)
    (d / "report.json").write_text(json.dumps(headline, indent=2))
    # best-effort viewable-anywhere artifacts (same as the CLI produces)
    try:
        from . import cli

        cli.render_card(run_id, cfg)
        cli.render_loss_png(run_id)
    except Exception:
        pass
    em("stage", {"stage": "REPORT", "status": "DONE", "headline": headline})
    store.stage_finish(run_id, "REPORT", "DONE", headline)


_STAGES = {
    "BENCH_BASE": stage_bench_base,
    "FINETUNE": stage_finetune,
    "BENCH_FT": stage_bench_ft,
    "VERIFY": stage_verify,
    "COMPARE": stage_compare,
    "REPORT": stage_report,
}


# ---------------------------------------------------------------- driver

def _first_incomplete_stage(run_id: str) -> str | None:
    done = {s["name"] for s in store.list_stages(run_id)
            if s["status"] == "DONE"}
    for st in sm.STAGE_ORDER:
        if st.value not in done:
            return st.value
    return None


def run(run_id: str, retry: bool = False) -> int:
    store.init_db()
    cfg = paths.read_run_config(run_id)
    if cfg is None:
        print(f"worker: no config for run {run_id}", file=sys.stderr)
        return 2
    em = Emitter(run_id)

    cancel_flag = {"c": False}

    def cancel():
        if cancel_flag["c"]:
            raise Cancelled

    def on_term(signum, frame):
        cancel_flag["c"] = True

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    if retry:
        # re-enter the failed/canceled stage (spec §2); FINETUNE resumes via ckpt
        stages = {s["name"]: s for s in store.list_stages(run_id)}
        target = None
        for st in sm.STAGE_ORDER:
            s = stages.get(st.value)
            if s and s["status"] in ("FAILED", "RUNNING", "CANCELED"):
                target = st.value
                break
        if target is None:
            target = _first_incomplete_stage(run_id)
        if target is None:
            target = "COMPARE"  # everything done -> re-derive
        em.log(f"retry: re-entering {target}")
        store.update_run(run_id, status="RUNNING", stage=target)
        start_idx = [s.value for s in sm.STAGE_ORDER].index(target)
        queue = [s.value for s in sm.STAGE_ORDER][start_idx:]
    else:
        store.update_run(run_id, status="RUNNING", stage="BENCH_BASE")
        queue = [s.value for s in sm.STAGE_ORDER]
        # fresh run: truncate stale event log if the dir was reused
        paths.truncate_events(run_id)
        em.log(f"worker started for run {run_id}")

    for name in queue:
        fn = _STAGES[name]
        store.update_run(run_id, stage=name)
        try:
            fn(run_id, cfg, em, cancel)
        except Cancelled:
            store.stage_finish(run_id, name, "CANCELED")
            store.update_run(run_id, status="CANCELED", stage=name,
                             finished_at=time.time())
            em("done", {"status": "CANCELED", "stage": name})
            em.log("canceled (SIGTERM)")
            return 0
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            store.stage_finish(run_id, name, "FAILED", {"error": err})
            store.update_run(run_id, status="FAILED", stage=name,
                             finished_at=time.time())
            em("error", {"stage": name, "error": err,
                         "traceback": _tb()})
            em("done", {"status": "FAILED", "stage": name})
            return 1
        _free_gpu()
        # reload cfg in case a stage stored _adapter_dir
        fresh = paths.read_run_config(run_id)
        if fresh:
            cfg.update({k: v for k, v in fresh.items() if k.startswith("_")})

    store.update_run(run_id, status="DONE", stage="DONE",
                     finished_at=time.time())
    em("done", {"status": "DONE"})
    return 0


def _tb() -> str:
    import traceback

    return traceback.format_exc()[-2000:]


def _free_gpu() -> None:
    """Release stage-local memory between stages (shared-GPU box: every MiB counts)."""
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print("usage: python -m backend.worker <run_id> [--retry]",
              file=sys.stderr)
        return 2
    run_id = argv[0]
    retry = "--retry" in argv[1:]
    return run(run_id, retry=retry)


if __name__ == "__main__":
    raise SystemExit(main())