#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/Pool1/Hobby/Computer Collection"
SCRIPT="$ROOT/collection_catalog.py"
LOG="$ROOT/Collection_Catalog/server.log"
HOST="0.0.0.0"
PORT="8080"

echo "=== Rebuilding collection catalog ==="
cd "$ROOT"
python3 "$SCRIPT" build "$ROOT"

echo
echo "=== Stopping existing catalog server ==="

# Match only this collection_catalog.py server instance.
mapfile -t PIDS < <(
    pgrep -f "python3 .*collection_catalog\.py serve .*Computer Collection.*--port ${PORT}" || true
)

if ((${#PIDS[@]})); then
    echo "Stopping PID(s): ${PIDS[*]}"
    kill "${PIDS[@]}"

    # Give the server a few seconds to exit cleanly.
    for _ in {1..20}; do
        still_running=0
        for pid in "${PIDS[@]}"; do
            if kill -0 "$pid" 2>/dev/null; then
                still_running=1
            fi
        done
        (( still_running == 0 )) && break
        sleep 0.25
    done

    # Force-stop anything that did not exit.
    for pid in "${PIDS[@]}"; do
        if kill -0 "$pid" 2>/dev/null; then
            echo "PID $pid did not exit cleanly; forcing stop."
            kill -9 "$pid"
        fi
    done
else
    echo "No existing catalog server found."
fi

echo
echo "=== Starting catalog server ==="
mkdir -p "$(dirname "$LOG")"

nohup python3 "$SCRIPT" serve "$ROOT" \
    --host "$HOST" \
    --port "$PORT" \
    >>"$LOG" 2>&1 &

NEW_PID=$!
sleep 1

if kill -0 "$NEW_PID" 2>/dev/null; then
    echo "Catalog server started successfully."
    echo "PID:  $NEW_PID"
    echo "Port: $PORT"
    echo "Log:  $LOG"
else
    echo "ERROR: Catalog server failed to start."
    echo "Check: $LOG"
    exit 1
fi
