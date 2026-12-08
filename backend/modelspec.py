"""Model spec: resolve + validate an HF model id or local dir (config.json present).

Pure python except for the HF Hub call (huggingface_hub), which is optional —
when offline and unresolvable we still accept local paths.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import paths


@dataclass
class ModelSpec:
    ref: str                 # HF id or local path, as given
    kind: str                # "hf" | "local"
    resolved: str            # local dir path when kind == "local"
    config: dict | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict:
        return {
            "ref": self.ref,
            "kind": self.kind,
            "resolved": self.resolved,
            "config": self.config,
            "error": self.error,
        }


def _hf_token() -> str | None:
    import os

    tok = os.environ.get("HF_TOKEN")
    if tok:
        return tok
    p = Path.home() / ".cache" / "huggingface" / "token"
    if p.exists():
        return p.read_text().strip() or None
    return None


def validate(ref: str) -> ModelSpec:
    """Resolve `ref`: local dir with config.json, or HF id with a fetchable config.json."""
    ref = (ref or "").strip()
    if not ref:
        return ModelSpec(ref=ref, kind="unknown", resolved="", error="empty model ref")

    local = Path(ref).expanduser()
    if local.is_absolute() or ref.startswith((".", "~", "/")):
        if not local.is_dir():
            return ModelSpec(ref=ref, kind="local", resolved=str(local),
                             error=f"local dir not found: {local}")
        cfg_path = local / "config.json"
        if not cfg_path.exists():
            return ModelSpec(ref=ref, kind="local", resolved=str(local),
                             error=f"no config.json in {local}")
        try:
            cfg = json.loads(cfg_path.read_text())
        except json.JSONDecodeError as e:
            return ModelSpec(ref=ref, kind="local", resolved=str(local),
                             error=f"bad config.json: {e}")
        return ModelSpec(ref=ref, kind="local", resolved=str(local), config=cfg)

    # HF id: validate resolvability (network, best effort)
    try:
        from huggingface_hub import hf_hub_download, HfApi

        api = HfApi(token=_hf_token())
        info = api.model_info(ref)
        cfg = None
        try:
            p = hf_hub_download(ref, "config.json", token=_hf_token())
            cfg = json.loads(Path(p).read_text())
        except Exception as e:
            return ModelSpec(ref=ref, kind="hf", resolved=ref,
                             error=f"config.json fetch failed: {e}")
        return ModelSpec(ref=ref, kind="hf", resolved=ref, config=cfg,
                         ) if cfg else ModelSpec(
                             ref=ref, kind="hf", resolved=ref,
                             error=f"model_info ok but config.json empty: {ref}")
    except ImportError:
        return ModelSpec(ref=ref, kind="hf", resolved=ref,
                         error="huggingface_hub not installed")
    except Exception as e:
        msg = str(e)
        if "401" in msg or "Gated" in msg or "Unauthorized" in msg:
            return ModelSpec(ref=ref, kind="hf", resolved=ref,
                             error=f"auth needed for {ref} (set HF token)")
        return ModelSpec(ref=ref, kind="hf", resolved=ref,
                         error=f"unresolvable: {msg[:200]}")


def model_name(ref: str) -> str:
    """Display name from a ref: last path component, minus org."""
    ref = ref.rstrip("/")
    return ref.split("/")[-1] or ref


def is_local_dir(ref: str) -> bool:
    local = Path(ref).expanduser()
    return local.is_dir() and (local / "config.json").exists()