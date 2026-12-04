#!/usr/bin/env bash
set -Eeuo pipefail

qdrant_pid=""
api_pid=""
cleanup() {
  trap - EXIT TERM INT
  if [[ -n "$api_pid" ]]; then kill "$api_pid" 2>/dev/null || true; fi
  if [[ -n "$qdrant_pid" ]]; then kill "$qdrant_pid" 2>/dev/null || true; fi
  if [[ -n "$api_pid" ]]; then wait "$api_pid" 2>/dev/null || true; fi
  if [[ -n "$qdrant_pid" ]]; then wait "$qdrant_pid" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 143' TERM INT

cd /qdrant
./qdrant &
qdrant_pid=$!

for ((attempt = 0; attempt < 60; attempt++)); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6333/healthz', timeout=1)" 2>/dev/null; then
    break
  fi
  if ! kill -0 "$qdrant_pid" 2>/dev/null; then
    echo "Qdrant stopped during startup" >&2
    exit 1
  fi
  if (( attempt == 59 )); then
    echo "Qdrant did not become ready within 60 seconds" >&2
    exit 1
  fi
  sleep 1
done

cd /workspace
uvicorn rag.retrieval.api:app --host 0.0.0.0 --port 8765 --workers 1 &
api_pid=$!
wait -n "$qdrant_pid" "$api_pid"
echo "RAG service process stopped unexpectedly" >&2
exit 1
