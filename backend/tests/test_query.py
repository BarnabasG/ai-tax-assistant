import asyncio
import sys
from src.qdrant_store import QdrantStore
from src.embedding_model import encode_query

async def main():
    query = sys.argv[1]
    dense, sparse = await encode_query(query)
    
    store = QdrantStore()
    results = store.hybrid_search(dense, sparse, limit=5)
    
    for i, r in enumerate(results):
        print(f"[{i+1}] {r.payload.get('section_id')} - Score: {r.score}")

if __name__ == "__main__":
    asyncio.run(main())
