"""
Embed: Chunks text, generates dense and sparse vectors via BGE-M3, and upserts to Qdrant.

Uses the centralized embedding_model module (fastembed/ONNX) for both dense
and sparse embeddings, replacing the previous Ollama + BM25 approach.
"""

import asyncio
import hashlib
import os
import signal
import uuid
from typing import AsyncGenerator

from dotenv import load_dotenv
from qdrant_client.models import PointStruct, SparseVector
from tqdm import tqdm

from src.embedding_model import encode_passages
from src.qdrant_store import store

load_dotenv()

# Re-export for backward compatibility (used by evaluate.py etc.)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "nomic-embed-text"
CHUNK_SIZE = 800   # Smaller chunks produce denser, more focused embeddings
CHUNK_OVERLAP = 150
BATCH_SIZE = 50
MIN_CHUNK_SIZE = 50  # Skip stub chunks shorter than this

SHUTTING_DOWN = False


def handle_shutdown(sig, frame):
    global SHUTTING_DOWN
    if not SHUTTING_DOWN:
        tqdm.write("\n\n⚠️ Graceful shutdown initiated. Finishing current batch...")
        SHUTTING_DOWN = True
    else:
        tqdm.write("\nForce quitting!")
        os._exit(1)


signal.signal(signal.SIGINT, handle_shutdown)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Paragraph-aware chunking: splits on paragraph boundaries first,
    merges small paragraphs, and only falls back to sentence splitting for
    paragraphs that exceed chunk_size.
    """
    if not text:
        return []

    # Step 1: Split on paragraph boundaries
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    if not paragraphs:
        return []

    chunks = []
    current_chunk = ""

    for para in paragraphs:
        # If adding this paragraph would exceed chunk_size
        if current_chunk and (len(current_chunk) + len(para) + 2) > chunk_size:
            # Save what we have
            chunks.append(current_chunk.strip())
            # Start new chunk with overlap from the end of the previous
            if overlap > 0 and len(current_chunk) > overlap:
                current_chunk = current_chunk[-overlap:].strip() + "\n\n" + para
            else:
                current_chunk = para
        elif len(para) > chunk_size:
            # This single paragraph is too long — save current chunk first
            if current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = ""

            # Fall back to sentence splitting for this oversized paragraph
            sentences = para.replace(". ", ".\n").split("\n")
            sent_chunk = ""
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if sent_chunk and (len(sent_chunk) + len(sent) + 1) > chunk_size:
                    chunks.append(sent_chunk.strip())
                    if overlap > 0 and len(sent_chunk) > overlap:
                        sent_chunk = sent_chunk[-overlap:].strip() + " " + sent
                    else:
                        sent_chunk = sent
                else:
                    sent_chunk = (sent_chunk + " " + sent).strip() if sent_chunk else sent

            if sent_chunk:
                current_chunk = sent_chunk
        else:
            # Merge this paragraph into the current chunk
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para

    # Don't forget the last chunk
    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    # Filter out stub chunks that are too short to embed meaningfully
    chunks = [c for c in chunks if len(c) >= MIN_CHUNK_SIZE]

    return chunks


# generate_sparse_vector removed — use embedding_model.encode_query() directly


async def embed_and_upsert_batch(docs: list[dict]):
    """Takes parsed docs, chunks them, embeds them, and upserts to Qdrant.
    
    Uses BGE-M3 for both dense and sparse embeddings in a single batch call.
    Stores raw chunk text in the payload (without the context header),
    and uses context_header + chunk only for embedding input.
    """
    if not docs:
        return

    points = []
    texts_to_embed = []
    point_metadata = []

    for doc in docs:
        chunks = chunk_text(doc["text"])
        if not chunks:
            # If text is empty or weird, create a dummy chunk so it's still searchable by title
            chunks = [doc["title"]]
            
        for i, chunk in enumerate(chunks):
            # Context header for embedding input only (not stored)
            context_header = f"Manual: {doc['manual_title']}\nSection: {doc['section_id']} - {doc['title']}\n\n"
            embed_text = context_header + chunk
            
            texts_to_embed.append(embed_text)
            
            # Point ID: section_id if 1 chunk, else section_id-chunk_index
            point_id = doc["section_id"] if len(chunks) == 1 else f"{doc['section_id']}-{i}"
            
            payload = {
                "section_id": doc["section_id"],
                "manual_slug": doc["manual_slug"],
                "manual_title": doc["manual_title"],
                "title": doc["title"],
                "text": chunk,  # Store raw chunk WITHOUT context header
                "chunk_index": i,
                "tax_type": doc["tax_type"],
                "related_pages": doc["related_pages"],
                "breadcrumb": doc["breadcrumb"],
                "gov_url": doc["gov_url"],
                "updated_at": doc["updated_at"],
                "audience_level": doc.get("audience_level", "internal_manual"),
                "source_type": doc.get("source_type", "hmrc_manual"),
            }
            
            point_metadata.append((point_id, payload))

    # Generate dense + sparse embeddings in one batch via BGE-M3
    dense_embeddings, sparse_embeddings = await encode_passages(texts_to_embed)

    # Assemble points
    for (point_id, payload), dense, sparse in zip(point_metadata, dense_embeddings, sparse_embeddings):
        if not dense:
            continue  # Skip failed embeddings
            
        # UUID generation
        hashed_id = hashlib.md5(point_id.encode()).hexdigest()
        qdrant_id = str(uuid.UUID(hashed_id))
        
        # Store original ID in payload for easy retrieval
        payload["chunk_id"] = point_id

        point = PointStruct(
            id=qdrant_id,
            vector={
                "dense": dense,
                "bm25": sparse
            },
            payload=payload
        )
        points.append(point)

    if points:
        await store.upsert_batch(points)


async def process_pipeline(docs: list[dict]):
    """Main embedding pipeline processor."""
    await store.ensure_collection()
    
    batch = []
    for doc in tqdm(docs, desc="Embedding & Upserting", unit="doc"):
        if SHUTTING_DOWN:
            break
            
        batch.append(doc)
        if len(batch) >= BATCH_SIZE:
            await embed_and_upsert_batch(batch)
            yield batch
            batch = []
            
    # Final batch
    if batch and not SHUTTING_DOWN:
        await embed_and_upsert_batch(batch)
        yield batch
