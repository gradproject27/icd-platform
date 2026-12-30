#!/bin/bash
#SBATCH --job-name=icd-replay-record
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=16
#SBATCH --mem=60G
#SBATCH --time=04:00:00
#SBATCH --output=/pool/home/%u/icd-replay-record-%j.log
# Serves Qwen3.8-27B (4-bit GGUF UD-IQ4_XS) with llama.cpp on this job's one GPU, records the
# demo's replay answers on the same node, then stops. The server listens on 127.0.0.1 only.
# Needs in $B (scratch): llama/ (the llama.cpp release and its cudart folder) and models/gguf/
# (the GGUF file); backend/.venv in the checkout. Steps: docs/ai1-demo-replay.md section 3.
# ICD_REPO: the checkout to record with (default ~/icd-main); REPLAY_OUT: where the files go
# (default ~/replay-new); REPLAY_SUFFIX: added to the file names, e.g. -nist.
set -u
B=/pool/scratch/$USER
LLAMA=$B/llama/llama-b13810
MODEL=$B/models/gguf/Qwen3.8-27B-UD-IQ4_XS.gguf
NAME=qwen3.8-27b-ud-iq4_xs
PORT=$((20000 + RANDOM % 10000))
REPO=${ICD_REPO:-$HOME/icd-main}
OUT=${REPLAY_OUT:-$HOME/replay-new}
SUFFIX=${REPLAY_SUFFIX:-}
mkdir -p "$OUT"
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
export LD_LIBRARY_PATH=$LLAMA:$B/llama/cudart-llama-b13810-bin-ubuntu-cuda-12.8-x64:${LD_LIBRARY_PATH:-}
"$LLAMA/llama-server" -m "$MODEL" --alias $NAME --host 127.0.0.1 --port $PORT \
  -ngl 999 -c 16384 -np 1 -fa on --jinja -t 16 \
  > "$OUT/llama-$SLURM_JOB_ID.log" 2>&1 &
SERVER=$!
for i in $(seq 1 120); do
  curl -sf http://127.0.0.1:$PORT/health >/dev/null && break
  kill -0 $SERVER 2>/dev/null || { echo "server exited"; tail -40 "$OUT/llama-$SLURM_JOB_ID.log"; exit 1; }
  sleep 5
done
curl -sf http://127.0.0.1:$PORT/health >/dev/null || { echo "server not ready"; tail -40 "$OUT/llama-$SLURM_JOB_ID.log"; kill $SERVER; exit 1; }
echo "$(date '+%F %T') model ready on port $PORT"
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
cd "$REPO/backend" && . .venv/bin/activate
export ICD_ANALYSIS_BACKEND=openai_http ICD_LLM_ENDPOINT=http://127.0.0.1:$PORT/v1/chat/completions
export ICD_LLM_MODEL=$NAME ICD_LLM_SITE=hpc ICD_LLM_NO_THINKING=1 ICD_LLM_API_KEY=local-not-used
export ICD_LLM_TIMEOUT_SECONDS=1800
unset ICD_RISK_CONFIG
python -m app.analysis.replay record fixture ../fixtures/correlation/events.json --out "$OUT/fixture$SUFFIX.json"
python -m app.analysis.replay record unsw-nb15 ../data/demo/unsw-nb15-demo-slice.csv --out "$OUT/unsw-nb15-demo-slice$SUFFIX.json"
echo "$(date '+%F %T') RECORD_DONE"
grep -E "eval time|prompt eval" "$OUT/llama-$SLURM_JOB_ID.log" | tail -4
kill $SERVER; wait $SERVER 2>/dev/null
