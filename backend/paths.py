"""Run-directory layout: data/runs/<run_id>/{config.json,events.jsonl,loss.jsonl,samples/,ckpt/}.

Pure python (stdlib only). Everything on disk hangs off `repo_root()/data_dir()`.
"""
from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

#: Code defaults — config.toml is OPTIONAL; every setting has one of these.
CODE_DEFAULTS = {
    "port": 8330,
    "gpu_min_free_mib": 2048,
    "lora_r": 16,
    "lora_alpha": 32,
    "lr": 2e-4,
    "epochs": 3,
    "max_seq_len": 2048,
    "eval_slice": 0.15,
    "seed": 42,
    "max_new_tokens": 128,
    "save_steps": 50,
}


def _config_path() -> Path:
    """config.toml: repo root if present, else cwd. Optional everywhere."""
    p = REPO_ROOT / "config.toml"
    return p if p.exists() else Path("config.toml")


def _load_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


def load_config() -> dict:
    """Parsed config.toml ({} when absent — CODE_DEFAULTS apply)."""
    return _load_toml(_config_path())


def defaults() -> dict:
    """Effective defaults: CODE_DEFAULTS overlaid with config.toml [defaults]."""
    d = dict(CODE_DEFAULTS)
    cfg_defaults = load_config().get("defaults") or {}
    for k, v in cfg_defaults.items():
        if v is not None:
            d[k] = v
    return d


#: Kaggle kernel working dir — presence (or KAGGLE_USERNAME) marks Kaggle mode.
KAGGLE_WORKING = Path("/kaggle/working")


def platform() -> str:
    """'kaggle' inside a Kaggle kernel (pooled free GPUs), else 'local'.

    Detection: /kaggle/working exists, or KAGGLE_USERNAME is set (kernels
    always export it). Nothing else in the backend branches on this — it
    only picks the data dir and labels /api/health.
    """
    if KAGGLE_WORKING.is_dir() or os.environ.get("KAGGLE_USERNAME"):
        return "kaggle"
    return "local"


def data_dir() -> Path:
    """Data dir resolution order:

    1. $FORGEBENCH_DATA_DIR (explicit override — also what `cli --out` sets)
    2. Kaggle: /kaggle/working/forgebench-data (runs/, models/, datasets/)
    3. config.toml `data_dir`, relative to cwd (repo-local ./data as specced)

    Everything on disk (forgebench.db, runs/, adapters) hangs off this.
    The HF cache keeps its default location on both platforms.
    """
    env = os.environ.get("FORGEBENCH_DATA_DIR")
    if env:
        d = Path(env).expanduser()
    elif platform() == "kaggle":
        d = KAGGLE_WORKING / "forgebench-data"
    else:
        d = Path(load_config().get("data_dir", "data"))
        if not d.is_absolute():
            d = Path.cwd() / d
    try:
        d.mkdir(parents=True, exist_ok=True)
        if platform() == "kaggle" and not env:
            for sub in ("runs", "models", "datasets"):
                (d / sub).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass  # unwritable outside a kernel (e.g. / on a PC) — still return the path
    return d


def repo_root() -> Path:
    return REPO_ROOT


def db_path() -> Path:
    return data_dir() / "forgebench.db"


def runs_dir() -> Path:
    d = data_dir() / "runs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_dir(run_id: str) -> Path:
    d = runs_dir() / run_id
    (d / "samples").mkdir(parents=True, exist_ok=True)
    (d / "ckpt").mkdir(parents=True, exist_ok=True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path(run_id: str) -> Path:
    return run_dir(run_id) / "config.json"


def write_run_config(run_id: str, cfg: dict) -> Path:
    p = config_path(run_id)
    p.write_text(json.dumps(cfg, indent=2))
    return p


def read_run_config(run_id: str) -> dict | None:
    p = config_path(run_id)
    if not p.exists():
        return None
    return json.loads(p.read_text())


def events_path(run_id: str) -> Path:
    return run_dir(run_id) / "events.jsonl"


def truncate_events(run_id: str) -> None:
    """Clear the event log (used when a run is retried from scratch)."""
    p = events_path(run_id)
    if p.exists():
        p.write_text("")


def loss_path(run_id: str) -> Path:
    return run_dir(run_id) / "loss.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # partial line during writes — skip
    return out


def latest_checkpoint(run_id: str) -> Path | None:
    """Most recent checkpoint-* dir under ckpt/, or None."""
    ck = run_dir(run_id) / "ckpt"
    cands = sorted(
        (p for p in ck.glob("checkpoint-*") if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
    )
    return cands[-1] if cands else None


def samples_dir(run_id: str) -> Path:
    return run_dir(run_id) / "samples"


def sample_path(run_id: str, side: str) -> Path:
    return samples_dir(run_id) / f"{side}.json"


def _env_int(name: str, default: int) -> int:
    v = os.environ.get(name)
    return int(v) if v else default


def port() -> int:
    return _env_int("PORT", int(load_config().get("port", 8330)))