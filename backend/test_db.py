import asyncio
from src.qdrant_store import store

async def test():
    store.connect()
    count = await store.count()
    print("Total chunks in DB:", count)

if __name__ == '__main__':
    asyncio.run(test())
