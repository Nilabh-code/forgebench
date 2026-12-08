"""train.py — unsloth QLoRA fine-tune (spec §4 loss curves + §7 risks 5/7).

unsloth FastLanguageModel (4-bit NF4 QLoRA) + trl SFTTrainer:
- gradient checkpointing on
- per-epoch save + save_steps; resume from latest ckpt/ on retry
- TrainerCallback appends {step, epoch, loss, lr, grad_norm, tps} JSON lines
  to data/runs/<id>/loss.jsonl (engine-agnostic — works with any Trainer)
- batch size auto-sized from the free-VRAM probe when possible (§7 risk 1/7)
- OOM is reported upward with memory numbers so a retry can use less

NOTE on API surface: written against the documented unsloth FastModel /
trl SFTTrainer API (unsloth 2026.x, trl 1.x). If unsloth's exact kwargs drift,
the failure modes are isolated here — bench/verify/compare don't touch this
module's internals.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import paths


class TrainCancel(Exception):
    """Raised inside callbacks when the worker got SIGTERM."""


def auto_batch_size(free_mib: int, seq_len: int, model_params_b: float = 0.0) -> int:
    """Pick a per-device batch size from measured free VRAM.

    Heuristic sized for <=9B QLoRA on 16 GB: start at 4, shrink to 1 when VRAM
    is tight; grows with headroom. model_params_b scales the estimate (bigger
    base -> smaller batch). Honest heuristic, not a measurement.
    """
    if free_mib <= 0:
        return 1
    # rough per-sample footprint scale: seq_len and params both shrink headroom
    scale = 1.0
    if seq_len > 2048:
        scale *= 2048.0 / seq_len
    if model_params_b > 3.0:
        scale *= 3.0 / model_params_b
    effective = free_mib * scale
    if effective >= 12000:
        return 8
    if effective >= 8000:
        return 4
    if effective >= 4000:
        return 2
    return 1


def make_loss_callback(run_id: str, cancel_check=None):
    """TrainerCallback writing one JSON line per log step to loss.jsonl.

    Also mirrors the point into the events file via emit (worker passes a
    callable), and raises TrainCancel when the worker is being canceled.
    """
    from transformers import TrainerCallback  # engine-agnostic (trl re-export varies)

    loss_path = paths.loss_path(run_id)

    class LossCallback(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kwargs):
            if cancel_check:
                cancel_check()
            if not logs:
                return
            loss = logs.get("loss")
            if loss is None:
                return
            point = {
                "step": int(state.global_step),
                "epoch": round(float(getattr(state, "epoch", 0.0) or 0.0), 4),
                "loss": float(loss),
                # key names drift across transformers versions — try all
                "lr": logs.get("lr") or logs.get("learning_rate"),
                "grad_norm": logs.get("grad_norm"),
                "tps": logs.get("train_tokens_per_second")
                or logs.get("tokens_per_second"),
                "ts": time.time(),
            }
            with open(loss_path, "a") as f:
                f.write(json.dumps(point) + "\n")

        def on_train_begin(self, args, state, control, **kwargs):
            if cancel_check:
                cancel_check()

    return LossCallback()


def train(
    run_id: str,
    cfg: dict,
    emit=None,
    cancel_check=None,
    resume: bool = True,
    log=None,
) -> dict:
    """Run the QLoRA SFT job. Returns a summary dict {steps, final_loss, ...}.

    cfg keys used: model, dataset_ref (resolved elsewhere), train_rows,
    eval_rows, lora_r, lora_alpha, lr, epochs, max_seq_len, batch_size (or
    None -> auto), save_steps, seed. emit(name, value, side=None) receives
    metric points; log(msg) receives human-readable progress lines.
    """
    from unsloth import FastLanguageModel
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    import torch

    from . import dataset as ds
    from . import gpu

    model_ref = cfg["model"]
    max_seq_len = int(cfg.get("max_seq_len", 2048))
    lora_r = int(cfg.get("lora_r", 16))
    lora_alpha = int(cfg.get("lora_alpha", 32))
    lr = float(cfg.get("lr", 2e-4))
    epochs = int(cfg.get("epochs", 3))
    seed = int(cfg.get("seed", 42))

    def _emit(name, value, side=None):
        if emit:
            emit(name, value, side)

    def _log(msg):
        if log:
            log(msg)

    # Kaggle: T4x2 sm_75 is fp16-only — pin the freest device, pick dtype by capability
    dev = gpu.select_device()
    if torch.cuda.is_available():
        torch.cuda.set_device(dev)
    cap = torch.cuda.get_device_capability(dev) if torch.cuda.is_available() else (0, 0)
    use_bf16 = torch.cuda.is_available() and cap >= (8, 0)
    _log(f"device cuda:{dev} (sm_{cap[0]}{cap[1]}), {'bf16' if use_bf16 else 'fp16'}")

    # ---- model + tokenizer (unsloth FastModel path)
    _log(f"loading {model_ref} (4-bit NF4 QLoRA)")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_ref,
        max_seq_length=max_seq_len,
        load_in_4bit=True,
        dtype=None,  # let unsloth pick (bfloat16 on Ampere+, fp16 on Turing)
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=lora_r,
        lora_alpha=lora_alpha,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        lora_dropout=0.0,
        bias="none",
        use_gradient_checkpointing="unsloth",  # True keeps old semantics
        random_state=seed,
    )
    n_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    _emit("train.trainable_params", n_trainable)

    # ---- data
    spec = ds.DatasetSpec(
        ref=cfg.get("dataset", ""),
        kind="jsonl",
        rows=cfg.get("train_rows", []),
    )
    # chat detection from the rows themselves
    if cfg.get("train_rows"):
        votes = sum(1 for r in cfg["train_rows"][:50] if ds._detect_chat(r)[0])
        spec.chat = votes > max(1, len(cfg["train_rows"][:50])) / 2
        if spec.chat:
            _, pk, rk = ds._detect_chat(cfg["train_rows"][0])
            spec.prompt_key, spec.response_key = pk, rk

    texts = [ds.render_prompt(r, spec, tokenizer) for r in cfg.get("train_rows", [])]
    train_ds = Dataset.from_list([{"text": t} for t in texts])

    eval_rows = cfg.get("eval_rows") or []
    eval_ds = None
    if eval_rows:
        eval_texts = [ds.render_prompt(r, spec, tokenizer) for r in eval_rows]
        eval_ds = Dataset.from_list([{"text": t} for t in eval_texts])

    # ---- batch size: auto from free VRAM probe when possible (§7 risk 1)
    batch = cfg.get("batch_size")
    if not batch:
        st = gpu.probe()
        if st.error is None and st.free_mib > 0:
            batch = auto_batch_size(st.free_mib, max_seq_len)
            _log(f"gpu probe: {st.free_mib} MiB free -> batch_size={batch}")
        else:
            batch = 2
            _log("gpu probe unavailable -> conservative batch_size=2")
    grad_accum = max(1, 4 // max(1, batch // 2)) if batch >= 4 else 4

    save_steps = int(cfg.get("save_steps", 50))
    ckpt_root = paths.run_dir(run_id) / "ckpt"
    ckpt_root.mkdir(parents=True, exist_ok=True)
    resume_path = paths.latest_checkpoint(run_id) if resume else None
    if resume_path:
        _log(f"resuming from {resume_path.name}")

    _emit("train.start", {"epochs": epochs, "lr": lr, "lora_r": lora_r,
                          "batch_size": batch, "grad_accum": grad_accum,
                          "n_train": len(train_ds), "resume": str(resume_path) if resume_path else None})

    t0 = time.time()
    try:
        trainer = SFTTrainer(
            model=model,
            processing_class=tokenizer,  # trl 1.x: tokenizer arg renamed
            train_dataset=train_ds,
            eval_dataset=eval_ds,
            args=SFTConfig(
                output_dir=str(ckpt_root),
                num_train_epochs=epochs,
                learning_rate=lr,
                lr_scheduler_type="cosine",
                warmup_steps=10,
                per_device_train_batch_size=batch,
                gradient_accumulation_steps=grad_accum,
                max_length=max_seq_len,  # trl 1.x SFTConfig field name
                logging_steps=5,
                save_strategy="epoch",
                save_steps=save_steps,
                save_total_limit=2,
                eval_strategy="epoch" if eval_ds else "no",
                gradient_checkpointing=True,
                bf16=use_bf16,
                fp16=torch.cuda.is_available() and not use_bf16,
                report_to=[],
                seed=seed,
                dataset_text_field="text",
                dataset_num_proc=1,
            ),
            callbacks=[make_loss_callback(run_id, cancel_check)],
        )
        result = trainer.train(resume_from_checkpoint=str(resume_path) if resume_path else None)
    except torch.cuda.OutOfMemoryError as e:
        st = gpu.probe()
        raise RuntimeError(
            f"CUDA OOM during FINETUNE (batch={batch}, seq_len={max_seq_len}, "
            f"gpu_free_now={st.free_mib}MiB, torch_reserved="
            f"{torch.cuda.memory_reserved() // (1024 * 1024)}MiB). "
            f"Retry with a smaller batch. Original: {e}"
        ) from e

    # ---- final adapter save
    adapter_dir = paths.run_dir(run_id) / "adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    _emit("train.adapter_saved", {"path": str(adapter_dir)})

    final_loss = None
    loss_points = paths.read_jsonl(paths.loss_path(run_id))
    if loss_points:
        final_loss = loss_points[-1].get("loss")
    summary = {
        "steps": int(getattr(result, "global_step", 0) or 0),
        "train_runtime_s": round(time.time() - t0, 1),
        "final_loss": final_loss,
        "n_loss_points": len(loss_points),
        "batch_size": batch,
        "adapter_dir": str(adapter_dir),
        "epoch": getattr(result, "epoch", None),
    }
    _emit("train.done", summary)

    # release training memory before the next stage loads the bench model
    del trainer, model, result
    import gc

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return summary