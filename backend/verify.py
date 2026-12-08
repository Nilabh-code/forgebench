"""verify.py — the 5 "check everything" checks (spec §4).

Each check returns {name, status: pass|fail|warn, detail}. The worker runs
them after BENCH_FT and stores the list in data/runs/<id>/verify.json.

1. mergeability   — adapter loads over base, merge_and_unload() succeeds.
2. degeneracy     — 8 canned prompts: no 4-gram repeat loops (<=3), length in
                    [min,max] band, clean decode (no U+FFFD / lone surrogates).
3. tokenizer parity — base vs FT vocab size + chat template hash equal.
4. vram budget    — peak gen memory < free VRAM at start, else fail w/ numbers.
5. chat round-trip — one encode(chat)->decode equals the input text.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

from . import paths


def _check(name: str, status: str, detail: dict) -> dict:
    return {"name": name, "status": status, "detail": detail}


# ---------------------------------------------------------------- 1. mergeability

def check_mergeable(model_ref: str, adapter_dir: str | None) -> dict:
    if not adapter_dir or not Path(adapter_dir).exists():
        return _check("mergeable", "fail", {"error": f"no adapter at {adapter_dir}"})
    import torch
    from transformers import AutoModelForCausalLM
    from peft import PeftModel

    try:
        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        try:
            base = AutoModelForCausalLM.from_pretrained(
                model_ref, dtype=dtype, device_map="cpu")
        except TypeError:
            base = AutoModelForCausalLM.from_pretrained(
                model_ref, torch_dtype=dtype, device_map="cpu")
        ft = PeftModel.from_pretrained(base, adapter_dir)
        merged = ft.merge_and_unload()
        n = sum(p.numel() for p in merged.parameters())
        del merged, ft, base
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        return _check("mergeable", "pass",
                      {"params": n, "note": "adapter ships unmerged; merge verified"})
    except Exception as e:
        return _check("mergeable", "fail", {"error": str(e)[:300]})


# ---------------------------------------------------------------- 2. degeneracy

_NGRAM_RE = re.compile(r"\S+")


def _max_ngram_repeat(text: str, n: int = 4) -> int:
    words = _NGRAM_RE.findall(text.lower())
    if len(words) < n:
        return 1
    from collections import Counter

    counts = Counter(tuple(words[i:i + n]) for i in range(len(words) - n + 1))
    return max(counts.values()) if counts else 1


def check_degeneracy(samples: list[dict], min_len: int = 8, max_len: int = 1024) -> dict:
    """Run over the FT-side canned samples (bench samples file)."""
    bad = []
    for s in samples:
        text = s.get("output", "")
        issues = []
        rep = _max_ngram_repeat(text)
        if rep > 3:
            issues.append(f"4-gram repeats x{rep}")
        tl = len(text.strip())
        if tl < min_len:
            issues.append(f"too short ({tl} chars)")
        if tl > max_len:
            issues.append(f"too long ({tl} chars)")
        if "\ufffd" in text:
            issues.append("replacement char (U+FFFD)")
        # lone surrogates
        if any(0xD800 <= ord(c) <= 0xDFFF for c in text):
            issues.append("lone surrogate")
        if issues:
            bad.append({"i": s.get("i"), "issues": issues,
                        "excerpt": text[:120]})
    status = "pass" if not bad else "fail"
    return _check("degeneracy", status,
                  {"n": len(samples), "n_bad": len(bad), "bad": bad[:8]})


# ---------------------------------------------------------------- 3. tokenizer parity

def _template_hash(tokenizer) -> str | None:
    tmpl = getattr(tokenizer, "chat_template", None)
    if not tmpl:
        return None
    if isinstance(tmpl, dict):
        tmpl = json.dumps(tmpl, sort_keys=True)
    return hashlib.sha256(str(tmpl).encode()).hexdigest()[:16]


def check_tokenizer_parity(base_ref: str, adapter_dir: str | None) -> dict:
    from transformers import AutoTokenizer

    try:
        base_tok = AutoTokenizer.from_pretrained(base_ref)
        ft_tok = (AutoTokenizer.from_pretrained(adapter_dir)
                  if adapter_dir and Path(adapter_dir).exists() else base_tok)
        bv, fv = base_tok.vocab_size, ft_tok.vocab_size
        bt, ft_ = _template_hash(base_tok), _template_hash(ft_tok)
        detail = {"base_vocab": bv, "ft_vocab": fv,
                  "base_template_hash": bt, "ft_template_hash": ft_}
        if bv != fv:
            detail["reason"] = "vocab size drift"
            return _check("tokenizer_parity", "warn", detail)
        if bt != ft_:
            detail["reason"] = "chat template drift (classic unsloth bug)"
            return _check("tokenizer_parity", "warn", detail)
        return _check("tokenizer_parity", "pass", detail)
    except Exception as e:
        return _check("tokenizer_parity", "fail", {"error": str(e)[:300]})


# ---------------------------------------------------------------- 4. vram budget

def check_vram_budget(bench_ft: dict | None) -> dict:
    if not bench_ft:
        return _check("vram_budget", "warn", {"error": "no bench_ft payload"})
    peak = bench_ft.get("vram_peak_mib")
    free = bench_ft.get("vram_free_at_start_mib")
    if peak is None or free is None:
        return _check("vram_budget", "warn",
                      {"peak_mib": peak, "free_at_start_mib": free})
    detail = {"peak_mib": peak, "free_at_start_mib": free,
              "headroom_mib": free - peak}
    if peak < free:
        return _check("vram_budget", "pass", detail)
    detail["reason"] = f"peak {peak} MiB >= free-at-start {free} MiB"
    return _check("vram_budget", "fail", detail)


# ---------------------------------------------------------------- 5. chat round-trip

def check_chat_roundtrip(tokenizer, prompt_text: str) -> dict:
    """encode(chat-formatted text) -> decode == input text."""
    if not getattr(tokenizer, "chat_template", None):
        return _check("chat_roundtrip", "warn",
                      {"reason": "tokenizer has no chat template — skipped"})
    try:
        enc = tokenizer(prompt_text, add_special_tokens=False, return_tensors=None)
        decoded = tokenizer.decode(enc["input_ids"], skip_special_tokens=False)
        # tolerate BOS/EOS wrappers: compare stripped cores
        ok = decoded.strip() == prompt_text.strip() or prompt_text.strip() in decoded
        # normalization-tolerant comparison
        norm = lambda s: unicodedata.normalize("NFC", " ".join(s.split()))
        if not ok:
            ok = norm(decoded) == norm(prompt_text)
        return _check("chat_roundtrip", "pass" if ok else "warn",
                      {"equal": ok,
                       "decoded_excerpt": decoded[:150],
                       "input_excerpt": prompt_text[:150]})
    except Exception as e:
        return _check("chat_roundtrip", "fail", {"error": str(e)[:300]})


# ---------------------------------------------------------------- runner

def run_all(run_id: str, model_ref: str, adapter_dir: str | None,
            bench_ft_samples: list[dict], roundtrip_text: str | None = None) -> list[dict]:
    """Execute all 5 checks; return the list (also written to verify.json)."""
    results = [
        check_mergeable(model_ref, adapter_dir),
        check_degeneracy(bench_ft_samples),
        check_tokenizer_parity(model_ref, adapter_dir),
        check_vram_budget(_read_json(paths.run_dir(run_id) / "bench_ft.json")),
    ]
    if roundtrip_text:
        from transformers import AutoTokenizer

        try:
            tok = (AutoTokenizer.from_pretrained(adapter_dir)
                   if adapter_dir and Path(adapter_dir).exists()
                   else AutoTokenizer.from_pretrained(model_ref))
            results.append(check_chat_roundtrip(tok, roundtrip_text))
        except Exception as e:
            results.append(_check("chat_roundtrip", "fail", {"error": str(e)[:200]}))
    else:
        results.append(_check("chat_roundtrip", "warn", {"reason": "no probe text"}))

    out = {
        "checks": results,
        "n_pass": sum(1 for r in results if r["status"] == "pass"),
        "n_warn": sum(1 for r in results if r["status"] == "warn"),
        "n_fail": sum(1 for r in results if r["status"] == "fail"),
        "eval_loss": None,
    }
    p = paths.run_dir(run_id) / "verify.json"
    p.write_text(json.dumps(out, indent=2))
    return out


def _read_json(p: Path) -> dict | None:
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError:
        return None