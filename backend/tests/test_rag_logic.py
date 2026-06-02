import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from src.rag import verify_citations, stream_rag_answer

@pytest.mark.parametrize("response, allowed, expected", [
    ("According to [VIT12345], yes.", {"VIT12345"}, []),
    ("Check [VIT12345] and [HALLU9999].", {"VIT12345"}, ["HALLU9999"]),
    ("No citations here.", {"VIT12345"}, []),
    ("Invalid [VIT12] code.", {"VIT12345"}, []),
])
def test_verify_citations(response, allowed, expected):
    assert verify_citations(response, allowed) == expected

@pytest.mark.asyncio
async def test_stream_rag_answer():
    with patch("src.rag.bgem3_encode_query", new_callable=AsyncMock) as mock_encode, \
         patch("src.rag.run_in_threadpool", new_callable=AsyncMock) as mock_pool, \
         patch("src.rag.store.hybrid_search", new_callable=AsyncMock) as mock_search, \
         patch("src.rag.router.stream_chat") as mock_stream, \
         patch("src.rag.condense_query", new_callable=AsyncMock) as mock_condense:
         
        mock_condense.return_value = "query"
        mock_encode.return_value = ([0.1], MagicMock(indices=[1], values=[0.5]))
        
        # run_in_threadpool is only called for rerank
        mock_pool.return_value = [
            MagicMock(payload={"section_id": "VIT123", "manual_title": "VAT", "title": "Test Section", "text": "Context text"})
        ]
        
        mock_result = MagicMock()
        mock_result.payload = {
            "section_id": "VIT123",
            "manual_title": "VAT",
            "title": "Test Section",
            "text": "Context text"
        }
        mock_search.return_value = [mock_result]
        
        async def mock_gen(*args, **kwargs):
            yield json.dumps({"token": "Hello"})
            yield json.dumps({"token": " [VIT123]"})
            
        mock_stream.side_effect = mock_gen
        
        chunks = []
        async for chunk in stream_rag_answer("query", [], "model"):
            chunks.append(chunk)
            
        assert len(chunks) > 0
        final_chunk = json.loads(chunks[-1])
        assert final_chunk["done"] is True
        assert final_chunk["sources"][0]["section_id"] == "VIT123"
        assert final_chunk["hallucinated_citations"] == []

@pytest.mark.asyncio
async def test_stream_rag_answer_no_results():
    with patch("src.rag.bgem3_encode_query", new_callable=AsyncMock) as mock_encode, \
         patch("src.rag.store.hybrid_search", new_callable=AsyncMock) as mock_search, \
         patch("src.rag.condense_query", new_callable=AsyncMock) as mock_condense:
         
        mock_condense.return_value = "query"
        mock_encode.return_value = ([0.1], MagicMock(indices=[1], values=[0.5]))
        mock_search.return_value = []
        
        chunks = []
        async for chunk in stream_rag_answer("query", [], "model"):
            chunks.append(chunk)
            
        data = json.loads(chunks[0])
        assert "could not find any relevant HMRC guidance" in data["token"]

@pytest.mark.asyncio
async def test_stream_rag_answer_embed_fail():
    with patch("src.rag.bgem3_encode_query", new_callable=AsyncMock) as mock_encode, \
         patch("src.rag.condense_query", new_callable=AsyncMock) as mock_condense:
         
        mock_condense.return_value = "query"
        mock_encode.return_value = ([], None)
        
        chunks = []
        async for chunk in stream_rag_answer("query", [], "model"):
            chunks.append(chunk)
            
        data = json.loads(chunks[0])
        assert "error" in data
        assert "Failed to embed" in data["error"]
