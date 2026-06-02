import asyncio
from src.rag import stream_rag_answer
from src.qdrant_store import store

async def test():
    store.connect()
    query = "What is the VAT fraction for calculating VAT on fuel scale charges?"
    async for chunk in stream_rag_answer(query, chat_history=[], model="gemma3:12b-cloud"):
        print(chunk, end="", flush=True)
    print()

if __name__ == '__main__':
    asyncio.run(test())
