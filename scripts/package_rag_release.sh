#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version="${1:-v1.1.0}"
data_root="${project_root}/data/RAG_data"
output_root="${project_root}/release_assets"

for required in raw processed task_memory vector_index; do
    if [[ ! -d "${data_root}/${required}" ]]; then
        echo "缺少 RAG 数据目录：${data_root}/${required}" >&2
        exit 1
    fi
done

if ! command -v zstd >/dev/null 2>&1; then
    echo "未找到 zstd。请先安装 zstd，或把 Conda 的 bin 目录加入 PATH。" >&2
    exit 1
fi

mkdir -p "${output_root}"
corpus_archive="${output_root}/flight-rag-corpus-${version}.tar.zst"
index_archive="${output_root}/flight-rag-qdrant-index-${version}.tar.zst"

echo "[1/2] 打包原始语料、清洗切片和任务记忆……"
tar -C "${project_root}/data" \
    -cf - RAG_data/raw RAG_data/processed RAG_data/task_memory \
    | zstd -T0 -6 -f -o "${corpus_archive}"

echo "[2/2] 打包 Qdrant 向量索引……"
if [[ -z "$(find "${data_root}/vector_index" -type f ! -readable -print -quit)" ]]; then
    tar -C "${project_root}/data" -cf - RAG_data/vector_index
else
    if ! command -v docker >/dev/null 2>&1; then
        echo "向量索引含有仅容器 root 可读的文件，且当前未找到 Docker。" >&2
        exit 1
    fi
    echo "检测到 Qdrant 所有者权限，使用只读容器完整打包索引。" >&2
    docker run --rm --entrypoint tar \
        -v "${project_root}/data:/data:ro" \
        flight-rag-search:v1 \
        -C /data -cf - RAG_data/vector_index
fi | zstd -T0 -6 -f -o "${index_archive}"

echo "完成："
du -h "${corpus_archive}" "${index_archive}"
