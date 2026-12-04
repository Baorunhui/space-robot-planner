#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
    echo "用法：$0 <flight-rag-corpus-*.tar.zst> <flight-rag-qdrant-index-*.tar.zst>" >&2
    exit 2
fi

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
corpus_archive="$(realpath "$1")"
index_archive="$(realpath "$2")"

for archive in "${corpus_archive}" "${index_archive}"; do
    if [[ ! -f "${archive}" ]]; then
        echo "文件不存在：${archive}" >&2
        exit 1
    fi
    if tar --zstd -tf "${archive}" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then
        echo "压缩包包含不安全路径，拒绝解压：${archive}" >&2
        exit 1
    fi
done

mkdir -p "${project_root}/data/RAG_data"
echo "[1/2] 恢复 RAG 语料……"
tar --zstd -xf "${corpus_archive}" -C "${project_root}/data"
echo "[2/2] 恢复 Qdrant 向量索引……"
tar --zstd -xf "${index_archive}" -C "${project_root}/data"
echo "RAG 数据已恢复到 ${project_root}/data/RAG_data"
