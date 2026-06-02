import sys
import asyncio
from src.etl.ingest import load_state
from src.etl.parse import parse_all
from src.etl.discover import discover_all
from src.embed import chunk_text
from src.embedding_model import encode_passages

async def main():
    print("Loading docs...", flush=True)
    sections = await discover_all()
    docs = parse_all(sections)
    state = load_state()
    processed_set = set(state.get("processed_sections", []))
    docs_to_process = [d for d in docs if d["section_id"] not in processed_set]
    
    if not docs_to_process: return
    
    first_batch = docs_to_process[:50]
    texts_to_embed = []
    for doc in first_batch:
        chunks = chunk_text(doc["text"])
        if not chunks: chunks = [doc["title"]]
        for i, chunk in enumerate(chunks):
            context_header = f"Manual: {doc['manual_title']}\nSection: {doc['section_id']} - {doc['title']}\n\n"
            texts_to_embed.append(context_header + chunk)
            
    print(f"Chunks to embed: {len(texts_to_embed)}", flush=True)
    
    for i, t in enumerate(texts_to_embed):
        print(f"Encoding chunk {i} (len: {len(t)})...", flush=True)
        try:
            encode_passages([t])
        except Exception as e:
            print(f"FAILED on chunk {i}: {e}", flush=True)
            sys.exit(1)
            
    print("Success!", flush=True)

if __name__ == "__main__":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
