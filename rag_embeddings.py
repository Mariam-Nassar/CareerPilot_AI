"""Local ONNX MiniLM sentence embeddings without a vector database dependency."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tarfile
import tempfile
from functools import lru_cache
from urllib.request import urlopen

import numpy as np

MODEL_NAME = "all-MiniLM-L6-v2"
MODEL_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
MODEL_SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
MODEL_CACHE = Path(os.getenv(
    "PATHFINDERS_MINILM_CACHE",
    str(Path.home() / ".cache" / "chroma" / "onnx_models" / MODEL_NAME),
))
EMBEDDING_DIMENSIONS = 384
MAX_SEQUENCE_LENGTH = 256


def _model_directory() -> Path:
    model_dir = MODEL_CACHE / "onnx"
    required = (model_dir / "model.onnx", model_dir / "tokenizer.json")
    if all(path.is_file() for path in required):
        return model_dir

    MODEL_CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix="pathfinders-minilm-", suffix=".tar.gz",
                                     dir=MODEL_CACHE, delete=False) as archive_file:
        archive_path = Path(archive_file.name)
        digest = hashlib.sha256()
        try:
            with urlopen(MODEL_URL, timeout=60) as response:
                while block := response.read(1024 * 1024):
                    archive_file.write(block)
                    digest.update(block)
            if digest.hexdigest() != MODEL_SHA256:
                raise RuntimeError("The downloaded MiniLM model archive failed its SHA-256 check.")
            with tarfile.open(archive_path, "r:gz") as archive:
                root = MODEL_CACHE.resolve()
                for member in archive.getmembers():
                    if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                        raise RuntimeError("The MiniLM model archive contains an unsupported entry.")
                    target = (MODEL_CACHE / member.name).resolve()
                    if not target.is_relative_to(root):
                        raise RuntimeError("The MiniLM model archive contains an unsafe path.")
                archive.extractall(MODEL_CACHE, filter="data")
        except Exception:
            archive_path.unlink(missing_ok=True)
            raise
        else:
            archive_path.unlink(missing_ok=True)
    if not all(path.is_file() for path in required):
        raise RuntimeError("The MiniLM model archive did not contain its ONNX model and tokenizer.")
    return model_dir


@lru_cache(maxsize=1)
def _runtime():
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise RuntimeError("ONNX Runtime and tokenizers are required for semantic search.") from exc
    model_dir = _model_directory()
    session = ort.InferenceSession(str(model_dir / "model.onnx"), providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=MAX_SEQUENCE_LENGTH)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    return session, tokenizer


def embed_texts(texts: list[str], *, batch_size: int = 32) -> list[list[float]]:
    """Return normalized 384D mean-pooled ONNX MiniLM embeddings."""
    if not isinstance(texts, list) or any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Embedding input must be a list of non-empty strings.")
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer.")
    if not texts:
        return []
    session, tokenizer = _runtime()
    input_names = {item.name for item in session.get_inputs()}
    outputs: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        encodings = tokenizer.encode_batch(texts[start:start + batch_size])
        batch = {
            "input_ids": np.asarray([item.ids for item in encodings], dtype=np.int64),
            "attention_mask": np.asarray([item.attention_mask for item in encodings], dtype=np.int64),
            "token_type_ids": np.asarray([item.type_ids for item in encodings], dtype=np.int64),
        }
        hidden = session.run(None, {name: batch[name] for name in input_names})[0]
        mask = batch["attention_mask"].astype(np.float32)[..., None]
        pooled = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1e-9)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        vectors = pooled / np.maximum(norms, 1e-12)
        if vectors.shape[1] != EMBEDDING_DIMENSIONS or not np.isfinite(vectors).all():
            raise RuntimeError("MiniLM returned invalid embedding vectors.")
        outputs.extend(vectors.astype(np.float32).tolist())
    return outputs
