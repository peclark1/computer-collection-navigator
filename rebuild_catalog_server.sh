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

SERVICE="computer-collection-catalog.service"

# A TrueNAS Post Init task may have registered a managed service.
# Never launch a competing nohup process when the unit is loaded.
if command -v systemctl >/dev/null 2>&1 &&
    [[ "$(systemctl show --property=LoadState --value "$SERVICE" 2>/dev/null || true)" == loaded ]]; then
    echo
    echo "=== Restarting managed catalog service ==="
    if (( EUID == 0 )); then
        systemctl restart "$SERVICE"
    else
        sudo systemctl restart "$SERVICE"
    fi
    for _ in {1..60}; do
        if systemctl is-active --quiet "$SERVICE" &&
            curl -fsS --max-time 1 "http://127.0.0.1:$PORT/api/status" >/dev/null 2>&1; then
            echo "Catalog service started successfully."
            echo "Logs: journalctl -u $SERVICE"
            exit 0
        fi
        sleep 1
    done
    echo "ERROR: Catalog service did not become ready."
    echo "Check: sudo journalctl -u $SERVICE -n 50"
    exit 1
fi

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
    --port "$PORT" --no-build \
    >>"$LOG" 2>&1 &

NEW_PID=$!
READY=0
for _ in {1..60}; do
    if ! kill -0 "$NEW_PID" 2>/dev/null; then
        break
    fi
    if curl -fsS --max-time 1 "http://127.0.0.1:$PORT/api/status" >/dev/null 2>&1; then
        READY=1
        break
    fi
    sleep 1
done

if (( READY )) && kill -0 "$NEW_PID" 2>/dev/null; then
    echo "Catalog server started successfully."
    echo "PID:  $NEW_PID"
    echo "Port: $PORT"
    echo "Log:  $LOG"
else
    echo "ERROR: Catalog server did not become ready."
    echo "Check: $LOG"
    exit 1
fi
