#!/usr/bin/env bash
# Push the ForgeBench Kaggle kernel and poll its status.
# Requires: kaggle CLI authed (~/.kaggle or KAGGLE_API_TOKEN).
set -euo pipefail
cd "$(dirname "$0")/../kaggle"
ID=$(grep -o '"id": *"[^"]*"' kernel-metadata.json | head -1 | sed 's/.*"id": *"//;s/"//')
kaggle kernels push -p .
echo "pushed $ID — polling (queue can be long on free tier)…"
for i in $(seq 1 60); do
  sleep 55
  ST=$(kaggle kernels status "$ID" 2>&1 | grep -o 'KernelWorkerStatus\.[A-Z_]*' | head -1 || true)
  echo "[$(date +%H:%M:%S)] $ST"
  case "$ST" in
    *COMPLETE*|*ERROR*|*CANCEL*) break ;;
  esac
done
echo "MONITOR_DONE"