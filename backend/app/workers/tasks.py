"""
NeuraChat Celery Tasks
Background task definitions for document processing and memory summarization.
"""

import asyncio
import logging
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="process_document",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def process_document(
    self,
    document_id: str,
    user_id: str,
    file_path: str,
    file_type: str,
    original_filename: str,
):
    """
    Celery task: Process an uploaded document through the RAG ingestion pipeline.
    Retries up to 3 times on failure with 30-second delays.
    """
    try:
        logger.info(f"[Task] Processing document {document_id} for user {user_id}")

        async def _run():
            from app.db.session import AsyncSessionLocal
            from app.services.rag.rag_service import rag_service

            async with AsyncSessionLocal() as db:
                await rag_service.ingest_document(
                    db=db,
                    document_id=document_id,
                    user_id=user_id,
                    file_path=file_path,
                    file_type=file_type,
                    original_filename=original_filename,
                )

        asyncio.run(_run())
        logger.info(f"[Task] Document {document_id} processed successfully")
        return {"status": "success", "document_id": document_id}

    except Exception as exc:
        logger.error(f"[Task] Document processing failed for {document_id}: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(name="summarize_conversation_async")
def summarize_conversation_async(user_id: str, conversation_id: str):
    """
    Celery task: Summarize a conversation and save to long-term memory.
    """
    async def _run():
        from app.db.session import AsyncSessionLocal
        from app.services.memory.memory_service import memory_service
        from app.core.redis import cache

        key = f"memory:short_term:{user_id}:{conversation_id}"
        messages = await cache.get(key) or []

        if not messages:
            return

        async with AsyncSessionLocal() as db:
            await memory_service._summarize_and_store(user_id, conversation_id, messages)

    asyncio.run(_run())
    return {"status": "summarized", "conversation_id": conversation_id}
