import asyncio
import aiohttp
from src.qdrant_store import store
from src.embedding_model import encode_query

async def test():
    store.connect()
    query = "What is the VAT fraction for motoring road fuel?"
    
    # 1. Embed via Ollama
    async with aiohttp.ClientSession() as session:
        async with session.post("http://localhost:11434/api/embed", json={"model": "nomic-embed-text", "input": query}) as resp:
            data = await resp.json()
            dense = data["embeddings"][0]
    
    # 2. Hybrid search with fastembed bm25
    _, sparse = encode_query(query)
    
    res = await store.hybrid_search(dense_vector=dense, sparse_vector=sparse, limit=5)
    for r in res:
        print(r.id, r.score, r.payload.get('section_id'), r.payload.get('title'))

if __name__ == '__main__':
    asyncio.run(test())
