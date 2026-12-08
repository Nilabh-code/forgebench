"""bench.py — probe-set benchmarking with streamed generation timing + VRAM (spec §4).

Probe set: 8 canned task prompts + 24 sampled (seeded) from the held-out eval
slice — identical set for base and FT so the diff is fair.

Timing per prompt (streamed via TextIteratorStreamer):
  ttft_ms        request send -> first token
  decode_tps     output tokens (tokenizer-encoded, prompt excluded) / decode
                 wall time after the first token
  itl_p50/p95    inter-token latency percentiles (pooled over the batch)
  e2e_ms         per prompt; throughput_prompts_min over the batch

VRAM: torch.cuda memory_allocated/reserved + pynvml per-process usage sampled
every 250 ms; peak reported. 2 warmup generations are discarded before timing.

Works with plain transformers generate; the FT side loads base + adapter via
peft (unsloth FastModel is the training side, see train.py).
"""
from __future__ import annotations

import json
import random
import statistics
import threading
import time

from . import gpu, paths

#: The 8 fixed task prompts (deterministic; part of the probe set).
CANNED_PROMPTS = [
    "Explain what a neural network is in exactly two sentences.",
    "Write a haiku about morning coffee.",
    "List the first five prime numbers, nothing else.",
    "Summarize the plot of Cinderella in one sentence.",
    "Translate 'good morning' into French, German, and Spanish.",
    "A train travels 120 km in 2 hours. What is its average speed?",
    "Write a Python function that reverses a string.",
    "Name three differences between a laptop and a desktop computer.",
]

N_CANNED = len(CANNED_PROMPTS)
N_EVAL_PICKS = 24
WARMUP_DISCARDS = 2
VRAM_SAMPLE_INTERVAL = 0.25  # seconds


# ---------------------------------------------------------------- vram

def _torch_vram_mib() -> tuple[int, int]:
    """(allocated, reserved) MiB via torch.cuda; (0, 0) when unavailable."""
    try:
        import torch

        if not torch.cuda.is_available():
            return 0, 0
        alloc = torch.cuda.memory_allocated() // (1024 * 1024)
        reserved = torch.cuda.memory_reserved() // (1024 * 1024)
        return alloc, reserved
    except Exception:
        return 0, 0


def _pynvml_used_mib() -> int:
    """Max per-process GPU memory on the selected device via pynvml."""
    try:
        import pynvml

        from . import gpu

        pynvml.nvmlInit()
        h = pynvml.nvmlDeviceGetHandleByIndex(gpu.select_device())
        procs = pynvml.nvmlDeviceGetComputeRunningProcesses(h)
        vals = [(p.usedGpuMemory or 0) // (1024 * 1024) for p in procs]
        return max(vals) if vals else 0
    except Exception:
        return 0


class VramSampler:
    """Samples torch.cuda + pynvml every VRAM_SAMPLE_INTERVAL; tracks peaks."""

    def __init__(self, interval: float = VRAM_SAMPLE_INTERVAL):
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.peak_torch_alloc = 0
        self.peak_torch_reserved = 0
        self.peak_device = 0

    def start(self) -> None:
        self._stop.clear()

        def loop():
            while not self._stop.wait(self.interval):
                a, r = _torch_vram_mib()
                d = _pynvml_used_mib()
                self.peak_torch_alloc = max(self.peak_torch_alloc, a)
                self.peak_torch_reserved = max(self.peak_torch_reserved, r)
                self.peak_device = max(self.peak_device, d)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        # final sample (generation may have ended between intervals)
        a, r = _torch_vram_mib()
        d = _pynvml_used_mib()
        self.peak_torch_alloc = max(self.peak_torch_alloc, a)
        self.peak_torch_reserved = max(self.peak_torch_reserved, r)
        self.peak_device = max(self.peak_device, d)
        return {
            "vram_peak_mib": max(self.peak_torch_reserved, self.peak_device),
            "vram_torch_alloc_peak_mib": self.peak_torch_alloc,
            "vram_torch_reserved_peak_mib": self.peak_torch_reserved,
            "vram_device_peak_mib": self.peak_device,
        }


# ---------------------------------------------------------------- helpers

def percentile(vals: list[float], p: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def probe_set(eval_rows: list[dict], seed: int = 42, n_eval: int = N_EVAL_PICKS) -> list[dict]:
    """Deterministic probe set: canned prompts + seeded eval-slice picks.

    Each entry: {"text": str, "ref": str|None, "canned": bool}.
    Rendering happens later with the tokenizer (chat template aware).
    """
    picks: list[dict] = []
    if eval_rows:
        rng = random.Random(seed)
        k = min(n_eval, len(eval_rows))
        sampled = rng.sample(eval_rows, k)
        for r in sampled:
            ref = None
            if isinstance(r, dict):
                for key in ("output", "response", "completion", "answer", "target"):
                    if r.get(key) is not None:
                        ref = str(r[key])
                        break
            picks.append({"row": r, "ref": ref, "canned": False})
    return [
        {"row": None, "ref": None, "canned": True, "text": t} for t in CANNED_PROMPTS
    ] + picks


def render_probes(prompts: list[dict], tokenizer) -> list[str]:
    from . import dataset as ds

    out = []
    for p in prompts:
        if p.get("text") is not None and p.get("row") is None:
            out.append(p["text"])
        elif p.get("row") is not None:
            out.append(ds.render_prompt(p["row"], _spec_for(p), tokenizer))
        else:
            out.append(str(p.get("row") or ""))
    return out


def _spec_for(p: dict):
    from . import dataset as ds

    row = p.get("row") or {}
    spec = ds.DatasetSpec(ref="", kind="jsonl", rows=[row])
    # reuse chat detection on the single row
    is_chat, pk, rk = ds._detect_chat(row)
    spec.chat, spec.prompt_key, spec.response_key = is_chat, pk, rk
    return spec


# ---------------------------------------------------------------- generation

def _generate_timed(model, tokenizer, prompt: str, max_new_tokens: int) -> dict:
    """One streamed generation with per-token timestamps."""
    from transformers import TextIteratorStreamer

    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    streamer = TextIteratorStreamer(
        tokenizer, skip_prompt=True, skip_special_tokens=True, timeout=600
    )
    gen_kwargs = dict(
        **inputs,
        max_new_tokens=max_new_tokens,
        do_sample=False,
        streamer=streamer,
        pad_token_id=tokenizer.pad_token_id,
    )
    t_start = time.perf_counter()
    th = threading.Thread(target=model.generate, kwargs=gen_kwargs)
    th.start()

    first_t: float | None = None
    last_t: float | None = None
    itls: list[float] = []
    parts: list[str] = []
    for piece in streamer:
        t = time.perf_counter()
        parts.append(piece)
        if first_t is None:
            first_t = t
        elif last_t is not None:
            itls.append((t - last_t) * 1000.0)
        last_t = t
    th.join()
    t_end = time.perf_counter()

    text = "".join(parts)
    n_out = len(tokenizer.encode(text, add_special_tokens=False)) if text else 0
    ttft_ms = (first_t - t_start) * 1000.0 if first_t else (t_end - t_start) * 1000.0
    decode_wall = (last_t - first_t) if (first_t and last_t and last_t > first_t) else 0.0
    decode_tps = (n_out / decode_wall) if (n_out and decode_wall > 0) else None
    e2e_ms = (t_end - t_start) * 1000.0
    return {
        "text": text,
        "out_tokens": n_out,
        "ttft_ms": ttft_ms,
        "decode_tps": decode_tps,
        "itl_ms_list": itls,
        "e2e_ms": e2e_ms,
    }


# ---------------------------------------------------------------- bench run

def load_for_bench(model_ref: str, adapter_path: str | None = None, quantize: bool = False):
    """(model, tokenizer). FT side = base + peft adapter. Uses select_device().

    quantize=True loads the base in 4-bit NF4 (bitsandbytes) — used when a
    co-tenant (basalt serve) leaves too little free VRAM for a full-precision
    load (§7 risk 1). Returns (model, tok, load_mode) with load_mode in
    {"bf16", "fp32", "nf4"} so the payload records what was actually measured.
    """
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from . import gpu

    dev = gpu.select_device()
    tok = AutoTokenizer.from_pretrained(model_ref)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    cuda_ok = torch.cuda.is_available()
    device_map = f"cuda:{dev}" if cuda_ok else "cpu"
    cap = torch.cuda.get_device_capability(dev) if cuda_ok else (0, 0)
    dtype = torch.bfloat16 if (cuda_ok and cap >= (8, 0)) else torch.float32
    mode = "bf16" if dtype is torch.bfloat16 else "fp32"

    kwargs: dict = {"device_map": device_map}
    if quantize and cuda_ok:
        from transformers import BitsAndBytesConfig

        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype,
        )
        mode = "nf4"
    try:
        model = AutoModelForCausalLM.from_pretrained(model_ref, dtype=dtype, **kwargs)
    except TypeError:  # older transformers: torch_dtype=
        model = AutoModelForCausalLM.from_pretrained(model_ref, torch_dtype=dtype, **kwargs)
    model.eval()
    if adapter_path:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter_path)
        model.eval()
    return model, tok, mode


def run_side(
    run_id: str,
    side: str,
    model_ref: str,
    adapter_path: str | None,
    prompts: list[dict],
    cfg: dict,
    emit=None,
    cancel_check=None,
) -> dict:
    """Bench one side end-to-end; writes bench_<side>.json + samples/<side>.json.

    prompts: probe_set() entries (canned + eval picks); rendered with the
    loaded tokenizer. emit(name, value, side) and cancel_check() are optional.
    """
    import torch

    max_new_tokens = int(cfg.get("max_new_tokens", 128))
    seed = int(cfg.get("seed", 42))

    # Load with OOM fallback: full precision first; if a co-tenant (basalt)
    # leaves too little free VRAM (§7 risk 1), retry the base in 4-bit NF4.
    # gc.collect() matters: a failed from_pretrained leaves partial weights
    # alive in reference cycles (held by the exception's traceback frames)
    # that empty_cache() alone cannot release.
    load_mode = None
    oom = None
    try:
        model, tok, load_mode = load_for_bench(model_ref, adapter_path)
    except torch.cuda.OutOfMemoryError as first:
        oom = first
    if oom is not None:
        import gc

        oom.__traceback__ = None  # release frames holding the partial model
        del oom
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        model, tok, load_mode = load_for_bench(model_ref, adapter_path, quantize=True)
        if emit:
            emit("bench.load_fallback", {"side": side, "mode": "nf4",
                                         "reason": "insufficient free VRAM"})
    texts = render_probes(prompts, tok)

    def _emit(name, value, sd=None):
        if emit:
            emit(name, value, sd)

    # warmup: 2 discarded generations (allocator/JIT warm)
    for i in range(min(WARMUP_DISCARDS, len(texts))):
        _generate_timed(model, tok, texts[i], max_new_tokens)
    if cancel_check:
        cancel_check()

    free_at_start = gpu.probe().free_mib
    sampler = VramSampler()
    sampler.start()

    per_prompt = []
    samples = []
    itl_pool: list[float] = []
    wall_start = time.perf_counter()
    for i, (p, text) in enumerate(zip(prompts, texts)):
        if cancel_check:
            cancel_check()
        r = _generate_timed(model, tok, text, max_new_tokens)
        itl_pool.extend(r["itl_ms_list"])
        per_prompt.append({
            "i": i,
            "canned": bool(p.get("canned")),
            "e2e_ms": r["e2e_ms"],
            "ttft_ms": r["ttft_ms"],
            "out_tokens": r["out_tokens"],
            "decode_tps": r["decode_tps"],
        })
        samples.append({
            "i": i,
            "canned": bool(p.get("canned")),
            "prompt": text[:2000],
            "output": r["text"][:2000],
            "out_tokens": r["out_tokens"],
            "e2e_ms": round(r["e2e_ms"], 1),
        })
        if emit:
            emit(f"sample.{side}.{i}", {"prompt": text[:300], "output": r["text"][:300]})
    wall = time.perf_counter() - wall_start

    vram = sampler.stop()

    result = {
        "side": side,
        "model": model_ref,
        "adapter": adapter_path,
        "load_mode": load_mode,
        "n_prompts": len(texts),
        "warmup_discards": WARMUP_DISCARDS,
        "max_new_tokens": max_new_tokens,
        "seed": seed,
        "ttft_ms": _mean([p["ttft_ms"] for p in per_prompt]),
        "decode_tps": _mean([p["decode_tps"] for p in per_prompt if p["decode_tps"]]),
        "itl_p50_ms": percentile(itl_pool, 50),
        "itl_p95_ms": percentile(itl_pool, 95),
        "e2e_ms": _mean([p["e2e_ms"] for p in per_prompt]),
        "e2e_ms_p50": percentile([p["e2e_ms"] for p in per_prompt], 50),
        "e2e_ms_p95": percentile([p["e2e_ms"] for p in per_prompt], 95),
        "throughput_prompts_min": (len(texts) / wall * 60.0) if wall > 0 else None,
        "batch_wall_s": round(wall, 2),
        "vram_free_at_start_mib": free_at_start,
        **vram,
        "per_prompt": per_prompt,
        "finished_at": time.time(),
    }

    # persist
    d = paths.run_dir(run_id)
    (d / f"bench_{side}.json").write_text(json.dumps(result, indent=2))
    paths.sample_path(run_id, side).write_text(json.dumps(
        {"side": side, "model": model_ref, "samples": samples}, indent=2
    ))
    for key in ("ttft_ms", "decode_tps", "itl_p50_ms", "itl_p95_ms",
                "e2e_ms", "throughput_prompts_min", "vram_peak_mib"):
        if result.get(key) is not None:
            _emit(key, result[key], side)

    # free GPU memory before the next stage
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return result


def _mean(vals) -> float | None:
    vals = [v for v in vals if v is not None]
    return statistics.fmean(vals) if vals else None