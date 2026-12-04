#!/usr/bin/env bash
set -euo pipefail

cd /app/backend
bash start.sh &
webui_pid=$!

install_pipe_when_ready() {
    for _ in $(seq 1 300); do
        if ! kill -0 "$webui_pid" 2>/dev/null; then
            return
        fi
        if curl -fsS http://127.0.0.1:8080/health >/dev/null 2>&1 \
            && python - <<'PY'
import sqlite3
from pathlib import Path

path = Path("/app/backend/data/webui.db")
if not path.is_file():
    raise SystemExit(1)
db = sqlite3.connect(path)
try:
    count = db.execute("SELECT COUNT(*) FROM user").fetchone()[0]
except sqlite3.Error:
    raise SystemExit(1)
raise SystemExit(0 if count else 1)
PY
        then
            python /backend/openwebui/install_pipe.py
            echo "Flight-planning Pipe is installed."
            return
        fi
        sleep 2
    done
    echo "Open WebUI started, but no user was created within the Pipe installation window." >&2
}

install_pipe_when_ready &
wait "$webui_pid"
