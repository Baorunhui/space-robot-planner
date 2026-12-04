#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

SCOPE="all"
MODE="all"
BUILD=1
WORKERS=3

usage() {
  sed -n '2,30p' "$0" | sed -n 's/^# //p'
}

# 一键抓取并解析完整 NASA Standards + LLIS 语料。
#
# 用法：
#   ./rag/run_full_pipeline.sh
#   ./rag/run_full_pipeline.sh --agency-only
#   ./rag/run_full_pipeline.sh --download-only
#   ./rag/run_full_pipeline.sh --parse-only --skip-build
#
# 选项：
#   --agency-only    只抓 84 份 NASA 总部级标准，不抓 231 份中心级标准
#   --download-only  只抓取原始文件
#   --parse-only     只解析已有 data/RAG_data/raw/
#   --skip-build     跳过 Docker 镜像构建
#   --workers N      下载并发数，默认 3，建议不要超过 6
#   -h, --help       显示帮助

while (($#)); do
  case "$1" in
    --agency-only) SCOPE="agency" ;;
    --download-only) MODE="download" ;;
    --parse-only) MODE="parse" ;;
    --skip-build) BUILD=0 ;;
    --workers)
      shift
      WORKERS="${1:?--workers requires a number}"
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1" >&2; usage; exit 2 ;;
  esac
  shift
done

AVAILABLE_KIB="$(df -Pk "$PROJECT_DIR" | awk 'NR==2 {print $4}')"
REQUIRED_KIB=$((2 * 1024 * 1024))
echo "工作目录可用空间：$((AVAILABLE_KIB / 1024)) MiB"
if (( AVAILABLE_KIB < REQUIRED_KIB )); then
  echo "至少需要预留 2 GiB，当前空间不足。" >&2
  exit 1
fi

START_SECONDS=$SECONDS
if (( BUILD )); then
  echo "[1/3] 构建/更新 Docling 处理镜像"
  docker compose --profile rag build rag-pipeline
fi

if [[ "$MODE" != "parse" ]]; then
  echo "[2/3] 抓取 NASA Standards（scope=$SCOPE）与 LLIS"
  docker compose --profile rag run --rm --no-deps rag-pipeline \
    python rag/acquisition/fetch.py \
      --output data/RAG_data/raw \
      --standards-scope "$SCOPE" \
      --workers "$WORKERS"
fi

if [[ "$MODE" != "download" ]]; then
  echo "[3/3] Docling 解析、清洗和切片"
  docker compose --profile rag run --rm --no-deps rag-pipeline \
    python rag/processing/run.py \
      --input data/RAG_data/raw \
      --output data/RAG_data/processed \
      --sources 02_nasa_standards 10_nasa_llis
fi

ELAPSED=$((SECONDS - START_SECONDS))
echo "完成，用时 $((ELAPSED / 3600))h $(((ELAPSED % 3600) / 60))m $((ELAPSED % 60))s"
echo "原始语料：$PROJECT_DIR/data/RAG_data/raw"
echo "清洗切片：$PROJECT_DIR/data/RAG_data/processed"
