"""
HMRC RAG API: FastAPI endpoints for chat, search, autocomplete, and manual browsing.
"""

import json
import os
import re
from contextlib import asynccontextmanager

import aiohttp
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from src.etl.parse import strip_html, parse_section
from src.llm import router
from src.qdrant_store import store
from src.rag import stream_rag_answer
from src.embedding_model import encode_query


def main():
    import uvicorn
    uvicorn.run("src.api:app", host="0.0.0.0", port=8002, reload=True)

if __name__ == "__main__":
    main()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.ensure_collection()
    yield
    await router.close()

app = FastAPI(title="HMRC RAG API", lifespan=lifespan)

# CORS: locked down to known frontend origins, overridable via env var
_cors_origins_str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
_cors_origins = [o.strip() for o in _cors_origins_str.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request Models with Validation

class ChatRequest(BaseModel):
    query: str = Field(..., max_length=2000)
    history: list[dict] = Field(default=[], max_length=20)
    model: str = Field(default="", max_length=100)

class SearchRequest(BaseModel):
    query: str = Field(..., max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)


# Section ID validation regex
_SECTION_ID_RE = re.compile(r'^[A-Z]{2,6}\d{4,6}(-\d+)?$|^GOV:[a-zA-Z0-9\-\/]+$')


# Endpoints

@app.post("/chat")
async def chat_endpoint(req: ChatRequest, request: Request):
    return StreamingResponse(
        stream_rag_answer(req.query, req.history, req.model, request=request),
        media_type="text/event-stream"
    )

@app.post("/search")
async def search_endpoint(req: SearchRequest):
    dense, sparse = await encode_query(req.query)
    
    results = await store.hybrid_search(dense, sparse, limit=req.limit)
    
    # Group by manual
    manuals = {}
    for r in results:
        p = r.payload
        slug = p["manual_slug"]
        if slug not in manuals:
            manuals[slug] = {
                "manual_title": p["manual_title"],
                "results": []
            }
        manuals[slug]["results"].append({
            "section_id": p["section_id"],
            "title": p["title"],
            "score": r.score,
            "text": p.get("text", "")
        })
        
    return {"groups": manuals}


class TitleRequest(BaseModel):
    query: str = Field(..., max_length=2000)
    response: str = Field(default="", max_length=5000)
    model: str = Field(default="gemma3:12b-cloud", max_length=100)

@app.post("/generate-title")
async def generate_title(req: TitleRequest):
    content = f"Generate a very short, 4 to 8 word title for this conversation. Question: {req.query}"
    if req.response:
        content += f"\nAnswer: {req.response}"
    content += "\nOnly output the title, no quotes or punctuation."
    
    messages = [{"role": "user", "content": content}]
    
    async def try_model(model_name: str) -> str:
        full_response = ""
        async for chunk in router.stream_chat(messages, model_name):
            try:
                data = json.loads(chunk.strip())
                if "token" in data:
                    full_response += data["token"]
            except Exception:
                pass
        return full_response.strip().strip('"').strip("'").strip("*")

    try:
        title = await try_model("gemma3:12b-cloud")
        if not title:
            raise ValueError("Empty response")
        return {"title": title}
    except Exception:
        if req.model and req.model != "gemma3:12b-cloud":
            try:
                title = await try_model(req.model)
                if title:
                    return {"title": title}
            except Exception:
                pass
        return {"title": req.query[:30]}

@app.get("/graph")
async def get_graph(entity: str = Query(..., pattern=r'^[A-Z]{2,6}\d{4,6}(-\d+)?$|^GOV:[a-zA-Z0-9\-\/]+$')):
    """Agentic Knowledge Graph traversal: returns outbound links and related pages."""
    results = await store.get_by_section_id(entity)
    if not results:
        return {"entity": entity, "related": [], "error": "Not found"}
        
    p = results[0].payload
    related = p.get("related_pages", [])
    
    # We currently only return outbound links extracted in the payload.
    return {
        "entity": entity,
        "title": p.get("title", ""),
        "manual": p.get("manual_title", ""),
        "related": related
    }

@app.get("/page")
async def get_page(code: str = Query(..., pattern=r'^[A-Z]{2,6}\d{4,6}(-\d+)?$|^GOV:[a-zA-Z0-9\-\/]+$')):
    results = await store.get_by_section_id(code)
    if not results:
        return {"error": "Page not found"}
        
    p = results[0].payload
    
    if code.startswith("GOV:"):
        slug_path = code[4:]
        data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
        
        full_text = None
        
        # 1. Try direct match on raw_json_mainstream/{slug_path}.json (e.g. guidance/insurance-sector-partial-exemption-framework.json)
        json_path = os.path.join(data_dir, "raw_json_mainstream", f"{slug_path}.json")
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                details = data.get("details", {})
                body = details.get("body", "")
                if body:
                    full_text = strip_html(body)
            except Exception as e:
                print(f"Failed to read/parse mainstream JSON cache at {json_path}: {e}")
                
        # 2. Try splitting into guide slug and part slug (e.g. child-benefit/eligibility)
        if not full_text and "/" in slug_path:
            guide_slug, part_slug = slug_path.rsplit("/", 1)
            guide_json_path = os.path.join(data_dir, "raw_json_mainstream", f"{guide_slug}.json")
            if os.path.exists(guide_json_path):
                try:
                    with open(guide_json_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    details = data.get("details", {})
                    if "parts" in details:
                        parts = details["parts"]
                        for part in parts:
                            if part.get("slug") == part_slug:
                                full_text = strip_html(part.get("body", ""))
                                break
                    if not full_text:
                        body = details.get("body", "")
                        if body:
                            full_text = strip_html(body)
                except Exception as e:
                    print(f"Failed to read/parse mainstream guide JSON cache at {guide_json_path}: {e}")
                    
        # 3. Try to fetch on-the-fly from GOV.UK Content API if cache is missing
        if not full_text:
            gov_url = p.get("gov_url")
            if gov_url:
                try:
                    api_url = gov_url.replace("www.gov.uk/", "www.gov.uk/api/content/")
                    async with aiohttp.ClientSession() as session:
                        async with session.get(api_url, timeout=5) as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                details = data.get("details", {})
                                
                                # Check if it's a guide with parts
                                if "/" in slug_path:
                                    _, part_slug = slug_path.rsplit("/", 1)
                                    parts = details.get("parts", [])
                                    for part in parts:
                                        if part.get("slug") == part_slug:
                                            full_text = strip_html(part.get("body", ""))
                                            break
                                            
                                if not full_text:
                                    body = details.get("body", "")
                                    if body:
                                        full_text = strip_html(body)
                except Exception as e:
                    print(f"Failed to fetch mainstream page on-the-fly: {e}")
                    
        # 4. Final fallback to DB chunk text
        if not full_text:
            full_text = p.get("text", "")
            
        return {
            "section_id": p["section_id"],
            "title": p["title"],
            "manual_title": p["manual_title"],
            "text": full_text,
            "related_pages": [],
            "breadcrumb": [],
            "gov_url": p["gov_url"],
            "updated_at": p["updated_at"]
        }

    manual_slug = p["manual_slug"]
    
    # Read pristine full text directly from the local JSON cache
    doc = parse_section(manual_slug, code)
    
    if not doc:
        # Fallback: fetch on-the-fly if cache is missing
        gov_url = p.get("gov_url")
        if gov_url:
            try:
                # Convert GOV.UK URL to API URL
                api_url = gov_url.replace("www.gov.uk/", "www.gov.uk/api/content/")
                async with aiohttp.ClientSession() as session:
                    async with session.get(api_url, timeout=5) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            # Save to cache for next time
                            manual_dir = os.path.join(os.path.dirname(__file__), "..", "data", "raw_json", manual_slug)
                            os.makedirs(manual_dir, exist_ok=True)
                            with open(os.path.join(manual_dir, f"{code}.json"), "w") as f:
                                json.dump(data, f)
                            # Re-parse
                            doc = parse_section(manual_slug, code)
            except Exception as e:
                print(f"Failed to fetch on-the-fly: {e}")

    if doc:
        full_text = doc["text"]
    else:
        # Final fallback to chunk text
        full_text = p.get("text", "")
        context_header = f"Manual: {p['manual_title']}\nSection: {p['section_id']} - {p['title']}\n\n"
        if full_text.startswith(context_header):
            full_text = full_text[len(context_header):]
        full_text = full_text + "\n\n[Warning: Document too long and local cache missing, showing partial chunk]"

    return {
        "section_id": p["section_id"],
        "title": p["title"],
        "manual_title": p["manual_title"],
        "text": full_text,
        "related_pages": p["related_pages"],
        "breadcrumb": p["breadcrumb"],
        "gov_url": p["gov_url"],
        "updated_at": p["updated_at"]
    }

@app.get("/autocomplete")
async def autocomplete(q: str):
    if len(q) < 3:
        return {"suggestions": []}
        
    results = await store.search_by_title(q, limit=5)
    
    # Deduplicate sources
    seen_sources = set()
    suggestions = []
    for r in results:
        p = r.payload
        sid = p["section_id"]
        if sid not in seen_sources:
            suggestions.append({
                "code": sid,
                "title": p["title"],
                "manual": p["manual_title"]
            })
            seen_sources.add(sid)
    return {"suggestions": suggestions}

@app.get("/manual-tree")
async def manual_tree(manual: str):
    results = await store.get_sections_for_manual(manual)
    
    # The frontend can build the hierarchy from the breadcrumbs
    sections = []
    for r in results:
        p = r.payload
        sections.append({
            "id": p["section_id"],
            "title": p["title"],
            "breadcrumb": p["breadcrumb"]
        })
    return {"sections": sections}

@app.get("/models")
async def list_models():
    return await router.get_available_models()
