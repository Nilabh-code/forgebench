"""api.py — all routers from spec §3, with model/dataset validation.

Endpoints:
  GET  /api/health · GET /api/gpu
  POST /api/runs · GET /api/runs · GET /api/runs/{id}
  GET  /api/runs/{id}/events (SSE)
  POST /api/runs/{id}/cancel · POST /api/runs/{id}/retry
  GET  /api/runs/{id}/bench?side= · GET /api/runs/{id}/loss
  GET  /api/runs/{id}/compare · GET /api/runs/{id}/samples
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import compare, dataset as ds, events, gpu, modelspec, paths, statemachine as sm, store

router = APIRouter(prefix="/api")

#: run_id -> asyncio subprocess handle (in-process registry; pid file is backup)
_WORKERS: dict[str, asyncio.subprocess.Process] = {}


# ---------------------------------------------------------------- models

class RunRequest(BaseModel):
    model: str
    dataset: str
    name: str | None = None
    lora_r: int | None = None
    lora_alpha: int | None = None
    lr: float | None = None
    epochs: int | None = None
    max_seq_len: int | None = None
    eval_slice: float | None = Field(None, ge=0.01, le=0.5)
    seed: int | None = None
    max_new_tokens: int | None = None
    batch_size: int | None = None  # None -> auto-sized from VRAM probe
    save_steps: int | None = None


def _with_defaults(req: RunRequest) -> dict:
    """Run config = request body merged over config.toml [defaults] + CODE_DEFAULTS."""
    defaults = paths.defaults()
    body = req.model_dump(exclude_none=True)
    cfg = {k: body.get(k, defaults.get(k)) for k in
           ("lora_r", "lora_alpha", "lr", "epochs", "max_seq_len",
            "eval_slice", "seed", "max_new_tokens", "save_steps")}
    cfg.update({k: v for k, v in body.items() if k not in cfg})
    cfg["model"] = req.model
    cfg["dataset"] = req.dataset
    cfg["batch_size"] = req.batch_size
    cfg["name"] = req.name
    return cfg


def _pid_path(run_id: str) -> Path:
    return paths.run_dir(run_id) / "worker.pid"


def _worker_pid(run_id: str) -> int | None:
    """Live worker pid: in-process registry, else pid file (survives restarts)."""
    proc = _WORKERS.get(run_id)
    if proc is not None and proc.returncode is None:
        return proc.pid
    p = _pid_path(run_id)
    if p.exists():
        try:
            pid = int(p.read_text().strip())
            os.kill(pid, 0)
            return pid
        except (ValueError, ProcessLookupError, PermissionError):
            return None
    return None


async def _spawn_worker(run_id: str, retry: bool = False) -> None:
    cmd = [sys.executable, "-m", "backend.worker", run_id]
    if retry:
        cmd.append("--retry")
    proc = await asyncio.create_subprocess_exec(
        *cmd, cwd=str(paths.repo_root()),
        stdout=null_writer(), stderr=null_writer(),
    )
    _WORKERS[run_id] = proc
    _pid_path(run_id).write_text(str(proc.pid))


def null_writer():
    return asyncio.subprocess.DEVNULL


# ---------------------------------------------------------------- health / gpu

@router.get("/health")
async def health():
    from . import __version__

    env: dict = {"platform": paths.platform()}
    try:
        import torch

        env["torch_version"] = torch.__version__
        if torch.cuda.is_available():
            env["gpu_name"] = torch.cuda.get_device_name(0)
    except Exception:
        pass
    return {"ok": True, "version": __version__, "time": time.time(), "env": env}


@router.get("/gpu")
async def get_gpu():
    return gpu.probe().to_dict()


@router.get("/validate")
async def validate(model: str = "", dataset: str = ""):
    """Picker validation: model resolves? dataset loads + row count?"""
    from . import dataset as ds, modelspec

    out: dict = {}
    if model.strip():
        ms = modelspec.validate(model.strip())
        out["model"] = {
            "ok": ms.ok,
            "kind": ms.kind,
            "message": ms.error or f"{ms.kind}: {ms.resolved or ms.ref}",
        }
    if dataset.strip():
        try:
            dspec = ds.load(dataset.strip())
            n = len(dspec.rows)
            out["dataset"] = {
                "ok": dspec.ok,
                "rows": n if dspec.ok else None,
                "message": dspec.error
                or f"{n} rows · {'chat' if dspec.chat else 'text'} format",
                "warn": "under 200 rows — small dataset"
                if dspec.ok and n < 200
                else None,
            }
        except Exception as e:  # noqa: BLE001 — picker must never 500
            out["dataset"] = {"ok": False, "rows": None, "message": str(e),
                              "warn": None}
    return out


# ---------------------------------------------------------------- runs CRUD

@router.post("/runs", status_code=201)
async def create_run(req: RunRequest):
    active = store.active_run()
    if active:
        raise HTTPException(
            409,
            detail={
                "error": "a run is already active (single GPU)",
                "active_run_id": active["id"],
                "stage": active["stage"],
            },
        )

    # validate model
    mspec = modelspec.validate(req.model)
    if not mspec.ok:
        raise HTTPException(422, detail={"error": f"model: {mspec.error}"})
    # validate dataset (loads rows; HF download happens here)
    merged = _with_defaults(req)
    dspec = ds.load(req.dataset, seed=int(merged.get("seed", 42)),
                    eval_slice=float(merged.get("eval_slice", 0.15)))
    if not dspec.ok:
        raise HTTPException(422, detail={"error": f"dataset: {dspec.error}"})

    # GPU headroom check — warn (and fire pause hook) rather than reject (§7 risk 1)
    gput = gpu.probe()
    gpu_warn = None
    min_free = int(paths.load_config().get("gpu_min_free_mib", 2048))
    if gput.error:
        gpu_warn = f"gpu probe failed: {gput.error}"
    elif gput.free_mib < min_free:
        hook = gpu.run_hook("pause_command")
        gpu_warn = (
            f"GPU busy: {gput.free_mib} MiB free < {min_free} MiB min "
            f"(pause hook: {'ran' if hook['ran'] else 'unset/failed'})"
        )

    run_id = uuid.uuid4().hex[:12]
    name = req.name or f"{modelspec.model_name(req.model)}@{time.strftime('%m%d-%H%M')}"
    cfg = _with_defaults(req)
    cfg["_gpu_warn"] = gpu_warn
    paths.write_run_config(run_id, cfg)
    store.create_run(run_id, name, req.model, req.dataset, cfg)
    await _spawn_worker(run_id)
    return {"run_id": run_id, "name": name, "gpu_warning": gpu_warn}


@router.get("/runs")
async def list_runs():
    runs = store.list_runs()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "model": r["model"],
            "dataset": r["dataset"],
            "status": r["status"],
            "stage": r["stage"],
            "created_at": r["created_at"],
            "finished_at": r["finished_at"],
            "headline": r["headline"],
        }
        for r in runs
    ]


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    r["stages"] = store.list_stages(run_id)
    r["worker_pid"] = _worker_pid(run_id)
    return r


# ---------------------------------------------------------------- events (SSE)

@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    if not store.get_run(run_id):
        raise HTTPException(404, "run not found")

    async def gen():
        # heartbeat while idle so proxies don't kill the stream
        async for chunk in events.event_generator(run_id):
            if await request.is_disconnected():
                return
            yield chunk

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers=events.sse_headers()
    )


# ---------------------------------------------------------------- cancel / retry

@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    if sm.is_terminal(r["stage"]) or r["status"] in ("DONE", "CANCELED", "FAILED"):
        raise HTTPException(409, f"run already finished ({r['status']})")
    if not sm.can_cancel(r["stage"]):
        raise HTTPException(409, f"stage {r['stage']} is not cancelable")
    pid = _worker_pid(run_id)
    if pid:
        os.kill(pid, signal.SIGTERM)
        return {"canceled": True, "pid": pid, "stage": r["stage"]}
    # worker already gone: mark canceled directly
    store.update_run(run_id, status="CANCELED", finished_at=time.time())
    return {"canceled": True, "pid": None, "stage": r["stage"]}


@router.post("/runs/{run_id}/retry")
async def retry_run(run_id: str):
    r = store.get_run(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    if _worker_pid(run_id):
        raise HTTPException(409, "worker still running — cancel first")
    if r["status"] not in ("FAILED", "CANCELED"):
        raise HTTPException(409, f"run is {r['status']} — retry needs FAILED/CANCELED")
    active = store.active_run()
    if active and active["id"] != run_id:
        raise HTTPException(409, f"another run is active ({active['id']})")
    await _spawn_worker(run_id, retry=True)
    return {"retrying": True, "run_id": run_id, "stage": r["stage"]}


# ---------------------------------------------------------------- run payloads

@router.get("/runs/{run_id}/bench")
async def get_bench(run_id: str, side: str = "base"):
    if side not in ("base", "ft"):
        raise HTTPException(422, "side must be 'base' or 'ft'")
    p = paths.run_dir(run_id) / f"bench_{side}.json"
    if not p.exists():
        # fall back to the metrics table
        m = store.metrics_for(run_id, side)
        if not m:
            raise HTTPException(404, f"no bench_{side} yet")
        return {"side": side, "metrics": m}
    return json.loads(p.read_text())


@router.get("/runs/{run_id}/loss")
async def get_loss(run_id: str):
    pts = paths.read_jsonl(paths.loss_path(run_id))
    return {"run_id": run_id, "points": pts, "n": len(pts)}


@router.get("/runs/{run_id}/compare")
async def get_compare(run_id: str):
    if not store.get_run(run_id):
        raise HTTPException(404, "run not found")
    return compare.build(run_id)


@router.get("/runs/{run_id}/samples")
async def get_samples(run_id: str):
    out = {}
    for side in ("base", "ft"):
        p = paths.sample_path(run_id, side)
        out[side] = (json.loads(p.read_text()) if p.exists() else {"samples": []})
    return {"run_id": run_id, **out}