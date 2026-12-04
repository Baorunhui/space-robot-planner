#!/usr/bin/env python3
"""One-time download of the two local BGE models into the local model directory."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import requests
from huggingface_hub import snapshot_download
from tqdm.auto import tqdm


def download_modelscope_weight(name: str, target: Path) -> None:
    """Resume the same official BAAI weights from ModelScope if HF is unstable."""
    destination = target / "model.safetensors"
    part = target / "model.safetensors.part"
    if not part.exists():
        cache = target / ".cache/huggingface/download"
        fragments = sorted(cache.glob("*.incomplete"), key=lambda path: path.stat().st_size)
        if fragments:
            shutil.copyfile(fragments[-1], part)
    url = f"https://www.modelscope.cn/models/BAAI/{name}/resolve/master/model.safetensors"
    for attempt in range(1, 11):
        offset = part.stat().st_size if part.exists() else 0
        try:
            headers = {"Range": f"bytes={offset}-"} if offset else {}
            with requests.get(url, headers=headers, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                if offset and response.status_code != 206:
                    raise RuntimeError("ModelScope did not honor the resume range")
                total = int(response.headers.get("Content-Range", "0/0").split("/")[-1])
                if not total:
                    total = offset + int(response.headers["Content-Length"])
                with part.open("ab") as output, tqdm(
                    total=total, initial=offset, unit="B", unit_scale=True,
                    desc=f"下载 {name}", dynamic_ncols=True,
                ) as progress:
                    for block in response.iter_content(chunk_size=4 * 1024 * 1024):
                        if block:
                            output.write(block)
                            progress.update(len(block))
            if part.stat().st_size != total:
                raise RuntimeError(f"Incomplete weight: {part.stat().st_size}/{total} bytes")
            part.replace(destination)
            return
        except Exception as exc:
            if attempt == 10:
                raise
            print(f"ModelScope download interrupted ({type(exc).__name__}); resuming {attempt}/10", flush=True)
            time.sleep(3)


def main() -> None:
    root = Path(os.getenv("RAG_MODEL_ROOT", "/models/rag"))
    root.mkdir(parents=True, exist_ok=True)
    for name in ("bge-m3", "bge-reranker-v2-m3"):
        target = root / name
        weights = (target / "model.safetensors").exists() or (target / "pytorch_model.bin").exists()
        if (target / "config.json").exists() and weights:
            print(f"Cached: {target}", flush=True)
            continue
        print(f"Downloading BAAI/{name} to {target}", flush=True)
        for attempt in range(1, 3):
            try:
                snapshot_download(
                    repo_id=f"BAAI/{name}",
                    local_dir=str(target),
                    max_workers=2,
                    allow_patterns=[
                        "*.json", "*.safetensors", "*.bin", "*.model", "*.txt", "*.py"
                    ],
                )
                break
            except Exception as exc:
                if attempt == 2:
                    if name == "bge-reranker-v2-m3" and (target / "config.json").exists():
                        print("Hugging Face unavailable; switching to the BAAI ModelScope mirror", flush=True)
                        download_modelscope_weight(name, target)
                        break
                    raise
                print(f"Download interrupted ({type(exc).__name__}); retrying", flush=True)
                time.sleep(5)
        weights = (target / "model.safetensors").exists() or (target / "pytorch_model.bin").exists()
        if not (target / "config.json").exists() or not weights:
            raise RuntimeError(f"Incomplete model download: {target}")
        print(f"Ready: {target}", flush=True)


if __name__ == "__main__":
    main()
