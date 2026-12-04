from __future__ import annotations

import os
from pathlib import Path
from threading import Lock

import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

MODEL_ROOT = Path(os.getenv("RAG_MODEL_ROOT", "/models/rag"))
EMBED_DIR = MODEL_ROOT / "bge-m3"
RERANK_DIR = MODEL_ROOT / "bge-reranker-v2-m3"
EMBED_DIMENSION = 1024


def device_name(env_name: str = "RAG_DEVICE") -> str:
    preferred = os.getenv(env_name, os.getenv("RAG_DEVICE", "auto"))
    if preferred == "auto":
        if not torch.cuda.is_available():
            return "cpu"
        # This server shares its GPUs with other users. Prefer CPU over making
        # the whole search request fail when a model cannot fit at load time.
        free_bytes, _ = torch.cuda.mem_get_info()
        required = 1536 if env_name == "RAG_RERANK_DEVICE" else 2048
        if free_bytes < required * 1024**2:
            return "cpu"
        return "cuda:0"
    if preferred.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError(f"{env_name}={preferred}, but CUDA is unavailable")
    return preferred


class LocalEncoder:
    def __init__(self) -> None:
        if not (EMBED_DIR / "config.json").exists():
            raise FileNotFoundError(f"Missing {EMBED_DIR}; run download_rag_models.py")
        self.device = device_name()
        self.tokenizer = AutoTokenizer.from_pretrained(str(EMBED_DIR), local_files_only=True)
        self.model = AutoModel.from_pretrained(str(EMBED_DIR), local_files_only=True)
        if self.device.startswith("cuda"):
            try:
                self.model = self.model.half().to(self.device).eval()
            except torch.OutOfMemoryError:
                del self.model
                torch.cuda.empty_cache()
                self.device = "cpu"
                self.model = AutoModel.from_pretrained(
                    str(EMBED_DIR), local_files_only=True
                ).eval()
        else:
            self.model = self.model.eval()
        self.max_length = int(os.getenv("RAG_EMBED_MAX_TOKENS", "1024"))
        self.lock = Lock()

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with self.lock, torch.inference_mode():
            inputs = self.tokenizer(
                texts,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            ).to(self.device)
            # BGE-M3 dense mode: CLS pooling followed by L2 normalization.
            hidden = self.model(**inputs).last_hidden_state[:, 0].float()
            vectors = F.normalize(hidden, p=2, dim=1).cpu().tolist()
        if any(len(vector) != EMBED_DIMENSION for vector in vectors):
            raise RuntimeError("Unexpected BGE-M3 embedding dimension")
        return vectors


class LocalReranker:
    def __init__(self) -> None:
        if not (RERANK_DIR / "config.json").exists():
            raise FileNotFoundError(f"Missing {RERANK_DIR}; run download_rag_models.py")
        self.device = device_name("RAG_RERANK_DEVICE")
        self.tokenizer = AutoTokenizer.from_pretrained(str(RERANK_DIR), local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(RERANK_DIR), local_files_only=True
        )
        if self.device.startswith("cuda"):
            try:
                self.model = self.model.half().to(self.device).eval()
            except torch.OutOfMemoryError:
                del self.model
                torch.cuda.empty_cache()
                self.device = "cpu"
                self.model = AutoModelForSequenceClassification.from_pretrained(
                    str(RERANK_DIR), local_files_only=True
                ).eval()
        else:
            self.model = self.model.eval()
        self.max_length = int(os.getenv("RAG_RERANK_MAX_TOKENS", "512"))
        self.batch_size = int(os.getenv("RAG_RERANK_BATCH_SIZE", "4"))
        self.lock = Lock()

    def score(self, query: str, passages: list[str]) -> list[float]:
        scores: list[float] = []
        with self.lock, torch.inference_mode():
            for offset in range(0, len(passages), self.batch_size):
                pairs = [[query, passage] for passage in passages[offset : offset + self.batch_size]]
                inputs = self.tokenizer(
                    pairs,
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                ).to(self.device)
                logits = self.model(**inputs, return_dict=True).logits.view(-1).float()
                scores.extend(logits.cpu().tolist())
        return scores
