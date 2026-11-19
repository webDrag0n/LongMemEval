#!/usr/bin/env bash
# Experiment 2 v3: real sentence-transformers embeddings (not HashEmbedder).
# Uses _v3 suffix to distinguish from v2 (HashEmbedder) runs.
# Requires: ~/.cache/huggingface has all-MiniLM-L6-v2 downloaded + HF_HUB_OFFLINE=1
set -u
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
nvm use 22 >/dev/null 2>&1
cd /home/lzx/UserSim/usersim

# Offline mode: use cached model, no network
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

LOG=/tmp/exp2_runs_v3.log
echo "[$(date)] runner-v3 invoked" >> "$LOG"

for sys in mem0 simplemem graphiti memu amem memos; do
  for seed in 42 43 44; do
    RID="ds4flash_openclaw_${sys}_s${seed}_d30_v3"
    REPORT="runs/${RID}/report.json"
    if [ -f "$REPORT" ]; then
      echo "[$(date)] $sys seed=$seed SKIP (already done)" >> "$LOG"
      continue
    fi
    echo "[$(date)] $sys seed=$seed START" >> "$LOG"
    .venv/bin/python3 -m usersim run --seed "$seed" --days 30 --episodes 1 \
      --harness "mem_${sys}" --user-model ds-v4-flash \
      --run-id "$RID" >> "$LOG" 2>&1
    echo "[$(date)] $sys seed=$seed DONE exit=$?" >> "$LOG"
  done
done
echo "[$(date)] ALL EXPERIMENT2 v3 RUNS COMPLETE" >> "$LOG"
