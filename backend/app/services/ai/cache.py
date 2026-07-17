"""NeuraChat AI Cache Warming

Pre-loads embeddings and LLM models on startup for faster first request.
"""

import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


async def warm_up_cache():
    """
    Warm up AI services cache on application startup.
    
    This ensures:
    - Embedding model is loaded
    - LLM connection is verified
    - ChromaDB collections exist
    """
    try:
        from app.services.ai.llm import llm_service
        from app.services.ai.chroma import chroma_service

        logger.info("🔥 Warming up AI services cache...")

        # Test embedding model by creating a dummy embedding
        test_embedding = await llm_service.create_embedding("test warmup")
        logger.info(f"✓ Embedding model warmed up ({len(test_embedding)} dimensions)")

        # Verify ChromaDB collections exist
        await chroma_service.ensure_collections()
        logger.info("✓ ChromaDB collections verified")

        logger.info("✅ AI services cache warmup complete")

    except Exception as e:
        logger.warning(f"⚠️  Cache warmup failed (non-fatal): {e}")
        # Don't fail startup if warmup fails; services will work without pre-warming
