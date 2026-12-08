#!/usr/bin/env bash
# smoke.sh — the version-skew canary (spec §7 risk 2).
# 1) py_compile every backend module
# 2) import-check the pure-python modules
# 3) print versions of the skew-prone stack
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python

echo "== py_compile =="
for f in backend/*.py; do
  "$PY" -m py_compile "$f" && echo "  ok  $f"
done

echo "== import-check (pure python) =="
"$PY" - <<'EOF'
from backend import statemachine, paths, store, compare, dataset, modelspec, gpu
print("  ok  statemachine, paths, store, compare, dataset, modelspec, gpu")
EOF

echo "== import-check (full stack; may be slow on first CUDA init) =="
"$PY" - <<'EOF'
try:
    from backend import bench, train, verify, worker, events, api, app, cli
    print("  ok  bench, train, verify, worker, events, api, app, cli")
except Exception as e:
    print(f"  WARN full-stack import failed (expected mid-install): {type(e).__name__}: {e}")
    raise SystemExit(1)
EOF

echo "== doctor =="
"$PY" -m backend.cli doctor || true

echo "== versions =="
"$PY" - <<'EOF'
import importlib.metadata as md
for pkg in ("torch", "torchvision", "unsloth", "transformers", "trl", "peft",
            "datasets", "accelerate", "fastapi", "uvicorn", "pynvml"):
    try:
        print(f"  {pkg:14s} {md.version(pkg)}")
    except md.PackageNotFoundError:
        print(f"  {pkg:14s} MISSING")
import torch
print(f"  cuda available: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"  device: {torch.cuda.get_device_name(0)} (sm_{torch.cuda.get_device_capability(0)[0]}{torch.cuda.get_device_capability(0)[1]})")
EOF

echo "== smoke: OK =="