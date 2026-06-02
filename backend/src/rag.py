import json
import logging
import re
from typing import AsyncGenerator

from fastapi import Request
from fastapi.concurrency import run_in_threadpool

from src.embedding_model import encode_query as bgem3_encode_query
from src.llm import router, condense_query
from src.qdrant_store import store
from src.reranker import rerank

logger = logging.getLogger(__name__)


# embed_query is no longer needed since encode_query returns both dense and sparse and is async


# HyDE (Hypothetical Document Embeddings)

HYDE_PROMPT = """Write a short paragraph (3-5 sentences) that would appear in an HMRC technical manual or GOV.UK guidance page answering this question. Write factually and use specific UK tax terminology. Do NOT include disclaimers or caveats.

Question: {query}

Paragraph:"""


async def hyde_expand(query: str, model: str = "gemma3:12b-cloud") -> str:
    """Generate a hypothetical document for dense embedding enrichment.
    Used on first-turn queries; falls back to raw query on failure/timeout."""
    messages = [{"role": "user", "content": HYDE_PROMPT.format(query=query)}]
    result = await router.generate_single(messages, model, timeout_secs=3)
    return result if result else query


# System Prompt

SYSTEM_PROMPT = """You are a helpful UK tax assistant. You answer queries using the provided context, which contains excerpts from technical HMRC Internal Manuals and/or GOV.UK guidance.

STRUCTURE your response as a natural, cohesive, and directly helpful answer. You may use paragraphs and bullet points for readability. Start with a direct answer, then provide necessary supporting details. If there are caveats, limitations, or edge cases, mention them naturally.
Do NOT use rigid headings like "Brief answer" or "Detailed explanation".

RULES:
1. Ground every claim in the provided context. If a specific claim cannot be supported by the context, do not make it.
2. Adapt your tone depending on the source material:
   - GOV.UK guides: clear, direct, accessible professional English.
   - HMRC technical manuals: high technical and legal precision.
   - Blend sources seamlessly into a single cohesive response. Do NOT use labels like "Simple Guidance" or "Technical details".
3. Cite your sources using their exact code in square brackets:
   - HMRC manuals: [VIT13500]
   - GOV.UK guides: [GOV:self-assessment-tax-returns/deadlines]
   - Cite at most 2 sources per paragraph. If a single source covers an entire paragraph, cite it once at the end.
4. If the context does not contain information to answer the query at all, state: "I could not find specific HMRC guidance on this topic." Otherwise, answer as fully as possible and omit the refusal.
5. At the absolute end of your response, output exactly 3 suggested follow-up questions wrapped in a <suggestions> tag, separated by pipes. Example: <suggestions>What is the VAT rate?|How do I apply?|Are there exceptions?</suggestions>

CONTEXT:
{context}
"""


def verify_citations(response: str, allowed_codes: set[str]) -> list[str]:
    """Finds all citations like [VIT13500] or [GOV:slug] (using standard or fullwidth brackets) and returns hallucinated ones."""
    pattern = r'(?:\[|【)([A-Z]{2,6}\d{4,6}|GOV:[a-zA-Z0-9\-\/]+)(?:\]|】)'
    citations = re.findall(pattern, response)
    hallucinated = [c for c in citations if c not in allowed_codes]
    return hallucinated


# Sliding Window

MAX_HISTORY_MESSAGES = 20  # 10 user-assistant turns


async def stream_rag_answer(
    query: str,
    chat_history: list[dict],
    model: str,
    request: Request | None = None,
) -> AsyncGenerator[str, None]:
    """Full RAG pipeline: Query rewrite -> HyDE -> Embed -> Hybrid Search -> Rerank -> Stream."""
    # 1. Query Condensation
    search_query = await condense_query(query, chat_history)

    # 2. HyDE Query Expansion (first turn only)
    dense_query = search_query
    if not chat_history:
        hyde_doc = await hyde_expand(search_query)
        if hyde_doc and hyde_doc != search_query:
            dense_query = hyde_doc  # Use HyDE output for dense embedding

    # 3. Embedding
    dense, _ = await bgem3_encode_query(dense_query)
    # Keep original query for sparse search to improve lexical matching
    _, sparse = await bgem3_encode_query(search_query)
    
    if not dense:
        yield json.dumps({"error": "Failed to embed query."}) + "\n\n"
        return
        
    # 4. Hybrid Search (broader pool for reranker)
    results = await store.hybrid_search(dense_vector=dense, sparse_vector=sparse, limit=20)
    
    if not results:
        yield json.dumps({"token": "I could not find any relevant HMRC guidance for this query."}) + "\n\n"
        return

    # 5. Cross-Encoder Reranking
    results = await run_in_threadpool(rerank, search_query, results, 8)

    # 6. Build context & prompt
    context_blocks = []
    allowed_codes = set()
    
    for r in results:
        p = r.payload
        code = p["section_id"]
        allowed_codes.add(code)
        block = f"--- [{code}] {p['manual_title']} - {p['title']} ---\n{p['text']}\n"
        context_blocks.append(block)
        
    context_str = "\n".join(context_blocks)
    sys_prompt = SYSTEM_PROMPT.format(context=context_str)
    
    # Apply sliding window to chat history for the generation prompt
    truncated_history = chat_history[-MAX_HISTORY_MESSAGES:] if chat_history else []
    
    messages = [{"role": "system", "content": sys_prompt}] + truncated_history + [{"role": "user", "content": query}]
    
    # Deduplicate sources
    seen_sources = set()
    unique_sources = []
    for r in results:
        sid = r.payload["section_id"]
        if sid not in seen_sources:
            unique_sources.append({
                "section_id": sid,
                "title": r.payload["title"],
                "text": r.payload.get("text", "")
            })
            seen_sources.add(sid)

    # Yield early metadata containing sources before the chat starts streaming
    yield json.dumps({"sources": unique_sources}) + "\n\n"

    # 7. Stream response with disconnect detection
    full_response = ""
    async for chunk_json in router.stream_chat(messages, model):
        # Check if client has disconnected
        if request is not None:
            try:
                is_disconnected = await request.is_disconnected()
                if is_disconnected:
                    logger.info("Client disconnected, stopping generation")
                    break
            except Exception:
                pass

        try:
            data = json.loads(chunk_json.strip())
            if "token" in data:
                full_response += data["token"]
        except json.JSONDecodeError:
            pass
        yield chunk_json
        
    # 8. Verification
    hallucinated = verify_citations(full_response, allowed_codes)
    
    metadata = {
        "done": True,
        "sources": unique_sources,
        "hallucinated_citations": hallucinated
    }
    yield json.dumps(metadata) + "\n\n"
