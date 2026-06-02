import asyncio
from src.qdrant_store import store
from src.embedding_model import encode_query

async def test():
    store.connect()
    query = "What is the VAT fraction for motoring road fuel?"
    dense, sparse = encode_query(query)
    
    res = await store.hybrid_search(dense_vector=dense, sparse_vector=sparse, limit=5)
    for r in res:
        print(r.id, r.score, r.payload.get('section_id'), r.payload.get('title'))

if __name__ == '__main__':
    asyncio.run(test())
