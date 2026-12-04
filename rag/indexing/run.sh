#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_DIR"

if [[ ! -s data/RAG_data/processed/chunks.jsonl ]]; then
  echo "缺少 data/RAG_data/processed/chunks.jsonl；请先完成第一阶段。" >&2
  exit 1
fi

echo "[1/5] 确认 Docling 基础镜像"
if ! docker image inspect flight-rag-pipeline:v1 >/dev/null 2>&1; then
  docker compose --profile rag build rag-pipeline
fi

echo "[2/5] 构建一体化检索镜像"
docker compose --profile rag-search build rag-search

echo "[3/5] 下载本地 BGE-M3 和 reranker 模型（已有文件会复用）"
docker compose --profile rag run --rm --no-deps rag-pipeline \
  python model_layer/download.py

echo "[4/5] 启动检索容器，向量化并写入 Qdrant（已有切片会跳过）"
docker compose --profile rag-search up -d --wait --wait-timeout 180 rag-search
docker compose --profile rag-index run --rm --no-deps rag-indexer \
  python rag/indexing/build.py "$@"

if [[ -s data/RAG_data/task_memory/chunks.jsonl ]]; then
  echo "[4/5] 追加项目任务记忆"
  docker compose --profile rag-index run --rm --no-deps rag-indexer \
    python rag/indexing/build.py \
      --input data/RAG_data/task_memory/chunks.jsonl
fi

echo "[5/5] 检查已建库的检索服务"
python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=15)))"
echo "完成。健康检查：http://127.0.0.1:8765/health"
