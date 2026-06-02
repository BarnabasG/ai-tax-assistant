import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from src.embed import chunk_text

@pytest.mark.parametrize("text, size, overlap, expected_count", [
    # Paragraphs that are each >50 chars so they survive MIN_CHUNK_SIZE
    ("A" * 60 + "\n\n" + "B" * 60, 70, 10, 2),
    # Single chunk >50 chars
    ("A" * 60, 100, 10, 1),
    # Empty text
    ("", 100, 10, 0),
    # Three paragraphs each >50 chars
    ("A" * 55 + "\n\n" + "B" * 55 + "\n\n" + "C" * 55, 60, 10, 3),
])
def test_chunk_text(text, size, overlap, expected_count):
    chunks = chunk_text(text, chunk_size=size, overlap=overlap)
    assert len(chunks) == expected_count


def test_chunk_text_min_size_filter():
    """Chunks shorter than MIN_CHUNK_SIZE are filtered out."""
    # A short stub line should be dropped
    from src.embed import MIN_CHUNK_SIZE
    chunks = chunk_text("Short.", chunk_size=100, overlap=10)
    assert len(chunks) == 0  # 6 chars < MIN_CHUNK_SIZE

    # A line at exactly MIN_CHUNK_SIZE should be kept
    chunks = chunk_text("X" * MIN_CHUNK_SIZE, chunk_size=200, overlap=10)
    assert len(chunks) == 1

@pytest.mark.asyncio
async def test_embed_and_upsert_batch():
    docs = [{
        "section_id": "VIT123",
        "manual_slug": "vat",
        "manual_title": "VAT",
        "title": "Title",
        "text": "Short text content",
        "tax_type": "VAT",
        "related_pages": [],
        "breadcrumb": [],
        "gov_url": "url",
        "updated_at": "date"
    }]
    
    with patch("src.embed.encode_passages") as mock_encode, \
         patch("src.embed.store.upsert_batch", new_callable=AsyncMock) as mock_upsert:
        
        # Dense vec list, sparse vec list
        mock_sparse = MagicMock()
        mock_sparse.indices = [1]
        mock_sparse.values = [0.5]
        mock_encode.return_value = ([[0.1] * 1024], [mock_sparse])
        
        from src.embed import embed_and_upsert_batch
        await embed_and_upsert_batch(docs)
        
        mock_upsert.assert_called_once()
        args, _ = mock_upsert.call_args
        assert len(args[0]) == 1
        assert args[0][0].payload["section_id"] == "VIT123"

@pytest.mark.asyncio
async def test_process_pipeline():
    docs = [{"id": i} for i in range(10)]
    with patch("src.embed.store.ensure_collection", new_callable=AsyncMock), \
         patch("src.embed.embed_and_upsert_batch", new_callable=AsyncMock) as mock_upsert:
        
        from src.embed import process_pipeline
        batches = []
        async for batch in process_pipeline(docs):
            batches.append(batch)
            
        assert len(batches) > 0
        mock_upsert.assert_called()

def test_handle_shutdown():
    from src.embed import handle_shutdown
    with patch("os._exit") as mock_exit:
        # Reset shutdown state for testing
        import src.embed
        src.embed.SHUTTING_DOWN = False
        
        # First call sets SHUTTING_DOWN
        handle_shutdown(None, None)
        assert src.embed.SHUTTING_DOWN is True
        
        # Second call exits
        handle_shutdown(None, None)
        mock_exit.assert_called_once_with(1)
