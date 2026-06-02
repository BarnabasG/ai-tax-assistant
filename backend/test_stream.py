import asyncio
from src.rag import stream_rag_answer
async def main():
    try:
        async for c in stream_rag_answer("test", [], "gemma3:12b-cloud"):
            print(c)
    except Exception as e:
        import traceback
        traceback.print_exc()

asyncio.run(main())
