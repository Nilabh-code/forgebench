"""Dataset loading: HF dataset id or local jsonl; seeded 15% eval split;
chat-format detection (instruction/output/conversations keys) with a plain-text
continuation fallback (spec §6 dataset.py + §4 error-rate definition).

Pure python + `datasets` (installed). Deterministic: same ref + seed => same split.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

CHAT_KEYS = ("instruction", "output", "conversations")


@dataclass
class DatasetSpec:
    ref: str
    kind: str                       # "hf" | "jsonl"
    rows: list[dict] = field(default_factory=list)
    chat: bool = False              # chat/instruct format detected
    prompt_key: str = "text"
    response_key: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.rows)

    def to_dict(self) -> dict:
        return {
            "ref": self.ref,
            "kind": self.kind,
            "n_rows": len(self.rows),
            "chat": self.chat,
            "error": self.error,
        }


def _detect_chat(row: dict) -> tuple[bool, str, str | None]:
    """Return (is_chat, prompt_key, response_key) for one record."""
    if "conversations" in row and isinstance(row["conversations"], list):
        return True, "conversations", None
    if "instruction" in row:
        resp = "output" if "output" in row else ("response" if "response" in row else None)
        return True, "instruction", resp
    if "prompt" in row and ("completion" in row or "response" in row):
        return True, "prompt", "completion" if "completion" in row else "response"
    return False, "text", None


def _row_text(row: dict, prompt_key: str) -> str:
    v = row.get(prompt_key)
    if isinstance(v, str):
        return v
    if isinstance(v, list):  # conversations -> flatten to text
        parts = []
        for turn in v:
            if isinstance(turn, dict):
                parts.append(str(turn.get("value", turn.get("content", ""))))
        return "\n".join(parts)
    if isinstance(v, dict):
        return json.dumps(v)
    return str(v or "")


def load(ref: str, seed: int = 42, eval_slice: float = 0.15) -> DatasetSpec:
    """Load rows from HF id or local jsonl; detect chat format; seeded split."""
    ref = (ref or "").strip()
    spec = DatasetSpec(ref=ref, kind="hf" if not _is_local(ref) else "jsonl")
    if not ref:
        spec.error = "empty dataset ref"
        return spec

    try:
        if spec.kind == "jsonl":
            p = Path(ref).expanduser()
            if not p.is_file():
                spec.error = f"jsonl not found: {p}"
                return spec
            rows = []
            with open(p) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        rows.append({"text": line})  # plain-text line fallback
        else:
            from datasets import load_dataset

            ds = load_dataset(ref, split="train")
            rows = [dict(r) for r in ds]
    except Exception as e:
        spec.error = f"load failed: {str(e)[:300]}"
        return spec

    if not rows:
        spec.error = "dataset has 0 rows"
        return spec

    spec.rows = rows
    chat_flags = [_detect_chat(r) for r in rows[: min(len(rows), 50)]]
    chat_votes = sum(1 for c, _, _ in chat_flags if c)
    spec.chat = chat_votes > len(chat_flags) / 2
    if spec.chat:
        # use the majority's key names
        _, pk, rk = max(chat_flags, key=lambda x: 1)  # any chat row; keys are uniform in practice
        spec.prompt_key, spec.response_key = pk, rk
    else:
        spec.prompt_key, spec.response_key = "text", None
    return spec


def _is_local(ref: str) -> bool:
    p = Path(ref).expanduser()
    return p.is_file() and p.suffix in (".jsonl", ".json", ".ndjson")


def split(rows: list[dict], seed: int = 42, eval_slice: float = 0.15) -> tuple[list[dict], list[dict]]:
    """Seeded shuffle -> (train, eval). Eval gets ceil(n * eval_slice), >= 1 when n > 1."""
    n = len(rows)
    if n <= 1:
        return rows, []
    rng = random.Random(seed)
    idx = list(range(n))
    rng.shuffle(idx)
    n_eval = max(1, round(n * eval_slice))
    n_eval = min(n_eval, n - 1)
    eval_idx = set(idx[:n_eval])
    train = [r for i, r in enumerate(rows) if i not in eval_idx]
    ev = [r for i, r in enumerate(rows) if i in eval_idx]
    return train, ev


def has_reference(rows: list[dict]) -> bool:
    """True when rows carry a reference/completion field (containment accuracy possible)."""
    for r in rows[:20]:
        if isinstance(r, dict) and any(
            k in r for k in ("output", "response", "completion", "answer", "target")
        ):
            return True
    return False


def to_messages(row: dict, spec: DatasetSpec) -> list[dict] | None:
    """Chat rows -> [{role, content}] messages, or None when not chat-shaped."""
    if not spec.chat:
        return None
    try:
        if spec.prompt_key == "conversations":
            msgs = []
            for turn in row.get("conversations", []):
                if not isinstance(turn, dict):
                    continue
                role = str(turn.get("from", turn.get("role", "user"))).lower()
                role = {"human": "user", "gpt": "assistant", "user": "user",
                        "assistant": "assistant", "system": "system"}.get(role, "user")
                content = str(turn.get("value", turn.get("content", "")))
                msgs.append({"role": role, "content": content})
            return msgs or None
        if spec.prompt_key == "prompt" and "completion" in row:
            return [
                {"role": "user", "content": str(row["prompt"])},
                {"role": "assistant", "content": str(row["completion"])},
            ]
        pk, rk = spec.prompt_key, spec.response_key
        msgs = [{"role": "user", "content": str(row.get(pk, ""))}]
        if rk and row.get(rk) is not None:
            msgs.append({"role": "assistant", "content": str(row[rk])})
        return msgs
    except Exception:
        return None


def render_prompt(row: dict, spec: DatasetSpec, tokenizer=None) -> str:
    """One row -> model input text.

    Chat format + tokenizer with a chat template -> apply_chat_template
    (generation prompt when the row has no response). Otherwise plain-text
    continuation formatting: prompt (and response, for training pairs).
    """
    if tokenizer is not None and getattr(tokenizer, "chat_template", None):
        msgs = to_messages(row, spec)
        if msgs:
            has_response = any(m["role"] == "assistant" for m in msgs)
            try:
                return tokenizer.apply_chat_template(
                    msgs, tokenize=False, add_generation_prompt=not has_response
                )
            except Exception:
                pass
    txt = _row_text(row, spec.prompt_key)
    rk = spec.response_key
    if rk and row.get(rk) is not None:
        return txt + "\n" + str(row[rk])
    return txt


def render_probe(row: dict, spec: DatasetSpec, tokenizer=None) -> str:
    """One row -> GENERATION probe: user turn only, assistant left open.

    Bench probes for eval rows that carry a reference: the model generates
    the answer and containment scores it against `ref`. render_prompt()
    bakes the answer into the input (add_generation_prompt=False), which
    makes generation an instant EOS — empty output, zero containment.
    """
    if tokenizer is not None and getattr(tokenizer, "chat_template", None):
        msgs = to_messages(row, spec)
        if msgs:
            trimmed = list(msgs)
            while trimmed and trimmed[-1].get("role") == "assistant":
                trimmed.pop()
            if trimmed:
                try:
                    return tokenizer.apply_chat_template(
                        trimmed, tokenize=False, add_generation_prompt=True
                    )
                except Exception:
                    pass
    return _row_text(row, spec.prompt_key)


def render_response(row: dict, spec: DatasetSpec) -> str | None:
    if spec.response_key and row.get(spec.response_key) is not None:
        return str(row[spec.response_key])
    return None