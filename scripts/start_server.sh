#!/bin/bash
# Launch the Chemistry Buddy FastAPI server (and optional ngrok tunnel).
#
# Edit the variables below to match your environment.

set -e

# ── Edit these ───────────────────────────────────────────────────────────────
CONDA_ENV="chembuddy"        # name of your conda env
PORT=8000                    # local port the FastAPI server binds to
NGROK_DOMAIN=""              # leave empty to skip ngrok (e.g. "guelphchembuddy.ngrok.app")
# ─────────────────────────────────────────────────────────────────────────────

cd "$(dirname "$0")/.."

# Activate conda
for cand in "$HOME/miniforge3" "$HOME/anaconda3" "$HOME/miniconda3"; do
    if [ -f "$cand/etc/profile.d/conda.sh" ]; then
        source "$cand/etc/profile.d/conda.sh"
        break
    fi
done
conda activate "$CONDA_ENV"

# Free the port if a previous server is still bound
lsof -ti:"$PORT" | xargs kill -9 2>/dev/null || true

NGROK_PID=""
if [ -n "$NGROK_DOMAIN" ]; then
    echo "Starting ngrok tunnel on $NGROK_DOMAIN ..."
    ngrok http "$PORT" --domain="$NGROK_DOMAIN" --log=stdout > /dev/null 2>&1 &
    NGROK_PID=$!
    sleep 2
    echo "Public URL: https://$NGROK_DOMAIN"
fi

trap '[ -n "$NGROK_PID" ] && kill $NGROK_PID 2>/dev/null; echo "Server stopped."' EXIT

echo "Starting FastAPI server on port $PORT ..."
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
