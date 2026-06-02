"""
Centralized Embedding Model: Nomic Embed Text (dense) + BM25 (sparse)
"""

import os
import aiohttp
from typing import Optional

from fastembed import SparseTextEmbedding
from fastapi.concurrency import run_in_threadpool
from qdrant_client.models import SparseVector

# Model identifiers
DENSE_MODEL = "bge-m3"
SPARSE_MODEL = "Qdrant/bm25"
DENSE_DIM = 1024
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

_sparse_encoder: Optional[SparseTextEmbedding] = None


def _get_optimal_threads() -> Optional[int]:
    """Calculate thread count to prevent 100% CPU usage."""
    cpu_count = os.cpu_count()
    if cpu_count:
        return max(1, int(cpu_count * 0.75))
    return None


def _get_sparse_encoder() -> SparseTextEmbedding:
    """Lazy-initialize the sparse embedding encoder."""
    global _sparse_encoder
    if _sparse_encoder is None:
        _sparse_encoder = SparseTextEmbedding(model_name=SPARSE_MODEL, threads=_get_optimal_threads())
    return _sparse_encoder


async def encode_passages(texts: list[str]) -> tuple[list[list[float]], list[SparseVector]]:
    """Encode a batch of document passages into dense and sparse vectors."""
    if not texts:
        return [], []

    clean_texts = [t.replace('\x00', '') for t in texts]

    # Sparse: fastembed ONNX (runs fast on CPU)
    sparse_encoder = _get_sparse_encoder()
    
    def _run_sparse():
        sparse_raw = []
        sub_batch_size = 16
        for i in range(0, len(clean_texts), sub_batch_size):
            sub_batch = clean_texts[i:i+sub_batch_size]
            sparse_raw.extend(list(sparse_encoder.passage_embed(sub_batch)))
        return sparse_raw
        
    sparse_raw = await run_in_threadpool(_run_sparse)
    
    sparse_vecs = [
        SparseVector(
            indices=s.indices.tolist(),
            values=s.values.tolist(),
        )
        for s in sparse_raw
    ]
    # Dense: Ollama HTTP (leverages GPU)
    dense_vecs = []
    async with aiohttp.ClientSession() as session:
        # Sub-batch requests to prevent VRAM exhaustion
        sub_batch_size = 32
        for i in range(0, len(clean_texts), sub_batch_size):
            sub_batch = clean_texts[i:i+sub_batch_size]
            async with session.post(
                f"{OLLAMA_URL}/api/embed", 
                json={"model": DENSE_MODEL, "input": sub_batch, "keep_alive": "20m"}
            ) as resp:
                data = await resp.json()
                dense_vecs.extend(data.get("embeddings", []))

    return dense_vecs, sparse_vecs


async def encode_query(text: str) -> tuple[list[float], SparseVector]:
    """Encode a single search query into a dense vector and sparse vector."""
    clean_text = text.replace('\x00', '')

    # Sparse: fastembed is blocking, so run in threadpool
    def _run_sparse():
        sparse_encoder = _get_sparse_encoder()
        return list(sparse_encoder.query_embed([clean_text]))[0]
        
    sparse_raw = await run_in_threadpool(_run_sparse)
    sparse_vec = SparseVector(
        indices=sparse_raw.indices.tolist(),
        values=sparse_raw.values.tolist(),
    )

    # Dense: Ollama HTTP
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{OLLAMA_URL}/api/embed", 
            json={"model": DENSE_MODEL, "input": clean_text, "keep_alive": "20m"}
        ) as resp:
            data = await resp.json()
            dense_vec = data.get("embeddings", [[]])[0]

    return dense_vec, sparse_vec
