"""GPU probing via pynvml: total/free/per-process usage, busy detection,
pause/resume hook runner from config.toml (spec §1 + §7 risk 1).

The GPU is shared with the basalt serve on this box — every probe must
degrade gracefully when the device is busy or pynvml cannot enumerate
processes.
"""
from __future__ import annotations

import subprocess
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

_mib = 1024 * 1024


@dataclass
class GpuProc:
    pid: int
    name: str = ""
    used_mib: int = 0


@dataclass
class GpuStatus:
    index: int = 0
    name: str = "unknown"
    total_mib: int = 0
    used_mib: int = 0
    free_mib: int = 0
    busy: bool = False
    processes: list[GpuProc] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "name": self.name,
            "total_mib": self.total_mib,
            "used_mib": self.used_mib,
            "free_mib": self.free_mib,
            "busy": self.busy,
            "processes": [p.__dict__ for p in self.processes],
            "error": self.error,
        }


def _nvml():
    import pynvml  # lazy: keeps module importable if pynvml missing

    pynvml.nvmlInit()
    return pynvml


def device_count() -> int:
    """Number of CUDA devices visible (0 on failure)."""
    try:
        pynvml = _nvml()
        return pynvml.nvmlDeviceGetCount()
    except Exception:
        return 0


def select_device(index: int | None = None) -> int:
    """Device to use: config-pinned index, else the device with most free VRAM.

    Kaggle T4x2 = two ~15GB sm_75 devices — pick whichever is freer.
    """
    if index is not None:
        return index
    cfg_index = (paths.load_config().get("gpu") or {}).get("device_index")
    if cfg_index is not None:
        return int(cfg_index)
    env = __import__("os").environ.get("FORGEBENCH_GPU")
    if env is not None and env.isdigit():
        return int(env)
    best, best_free = 0, -1
    try:
        pynvml = _nvml()
        for i in range(pynvml.nvmlDeviceGetCount()):
            h = pynvml.nvmlDeviceGetHandleByIndex(i)
            free = pynvml.nvmlDeviceGetMemoryInfo(h).free
            if free > best_free:
                best, best_free = i, free
    except Exception:
        best = 0
    return best


def probe(index: int | None = None) -> GpuStatus:
    """Status of one device (default: select_device()). Never raises."""
    if index is None:
        index = select_device()
    st = GpuStatus(index=index)
    try:
        pynvml = _nvml()
        h = pynvml.nvmlDeviceGetHandleByIndex(index)
        st.name = pynvml.nvmlDeviceGetName(h)
        if isinstance(st.name, bytes):
            st.name = st.name.decode()
        mem = pynvml.nvmlDeviceGetMemoryInfo(h)
        st.total_mib = mem.total // _mib
        st.used_mib = mem.used // _mib
        st.free_mib = mem.free // _mib
        try:
            procs = pynvml.nvmlDeviceGetComputeRunningProcesses(h)
        except Exception:
            procs = []
        for p in procs:
            name = ""
            try:
                nh = pynvml.nvmlDeviceGetHandleByIndex(index)
                # resolve process name via /proc when available (cheap, no shell)
                cmdline = Path(f"/proc/{p.pid}/comm").read_text().strip()
                name = cmdline
            except Exception:
                name = ""
            st.processes.append(
                GpuProc(pid=p.pid, name=name, used_mib=(p.usedGpuMemory or 0) // _mib)
            )
        st.busy = st.used_mib > 0 or bool(st.processes)
    except Exception as e:  # pynvml init fail, no device, driver hiccup
        st.error = str(e)
        st.busy = True  # assume busy when we cannot see
    return st


def free_mib(index: int | None = None) -> int:
    return probe(index).free_mib


def all_devices() -> list[GpuStatus]:
    """Probe every visible device (doctor + Kaggle multi-GPU awareness)."""
    try:
        n = device_count()
    except Exception:
        n = 0
    return [probe(i) for i in range(max(n, 1))]


def has_headroom(min_free_mib: int | None = None, index: int | None = None) -> bool:
    cfg = paths.load_config()
    if min_free_mib is None:
        min_free_mib = int(cfg.get("gpu_min_free_mib", 2048))
    return probe(index).free_mib >= min_free_mib


def run_hook(which: str = "pause_command", index: int | None = None) -> dict:
    """Run the configured pause/resume shell hook when the GPU is busy.

    which: 'pause_command' | 'resume_command' in config.toml [gpu].
    Returns {ran, cmd, returncode, output}; no-op when unset.
    """
    cfg = paths.load_config().get("gpu", {}) or {}
    cmd = (cfg.get(which) or "").strip()
    out = {"ran": False, "cmd": cmd, "returncode": None, "output": ""}
    if not cmd:
        return out
    st = probe(index)
    if which == "pause_command" and not st.busy:
        out["output"] = "gpu already idle"
        return out
    try:
        proc = subprocess.run(
            shlex.split(cmd), capture_output=True, text=True, timeout=120
        )
        out.update(ran=True, returncode=proc.returncode,
                   output=(proc.stdout + proc.stderr).strip()[:2000])
    except Exception as e:
        out["output"] = f"hook error: {e}"
    return out