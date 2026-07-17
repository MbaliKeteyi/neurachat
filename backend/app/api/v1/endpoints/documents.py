"""
NeuraChat Document & RAG Endpoints
File upload, processing, and retrieval-augmented generation queries.
"""

import os
import uuid
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.core.config import settings
from app.db.session import get_db
from app.db.models.models import Document, DocumentStatus
from app.schemas.schemas import (
    DocumentResponse,
    DocumentListResponse,
    RAGQueryRequest,
    RAGQueryResponse,
    RAGChunkResult,
)
from app.services.rag.rag_service import rag_service
from app.services.ai.chroma import chroma_service

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document for RAG indexing",
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a document for processing and RAG indexing.

    **Supported formats:** PDF, TXT, MD, DOCX, CSV, JSON
    **Max size:** 50MB

    The document is processed asynchronously. Poll `/documents/{id}` to
    check when `status` changes from `processing` to `ready`.
    """
    # Validate file type
    filename = file.filename or "unnamed"
    file_ext = filename.rsplit(".", 1)[-1].lower()
    if file_ext not in settings.ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File type '{file_ext}' not supported. Allowed: {settings.ALLOWED_FILE_TYPES}",
        )

    # Validate file size
    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds maximum of {settings.MAX_UPLOAD_SIZE_MB}MB",
        )

    # Save file to disk
    upload_dir = Path(settings.UPLOAD_DIR) / user_id
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_name = f"{uuid.uuid4().hex}_{filename}"
    file_path = str(upload_dir / safe_name)

    with open(file_path, "wb") as f:
        f.write(content)

    # Create DB record
    document = Document(
        user_id=uuid.UUID(user_id),
        filename=safe_name,
        original_filename=filename,
        file_type=file_ext,
        file_size=len(content),
        file_path=file_path,
        status=DocumentStatus.PENDING,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    # Process in background
    background_tasks.add_task(
        _process_document_background,
        document_id=str(document.id),
        user_id=user_id,
        file_path=file_path,
        file_type=file_ext,
        original_filename=filename,
    )

    logger.info(f"Document uploaded: {document.id} for user {user_id}")
    return DocumentResponse.model_validate(document)


async def _process_document_background(
    document_id: str,
    user_id: str,
    file_path: str,
    file_type: str,
    original_filename: str,
):
    """Background task for document ingestion."""
    from app.db.session import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        try:
            await rag_service.ingest_document(
                db=db,
                document_id=document_id,
                user_id=user_id,
                file_path=file_path,
                file_type=file_type,
                original_filename=original_filename,
            )
        except Exception as e:
            logger.error(f"Background document processing failed: {e}")


@router.get(
    "/",
    response_model=DocumentListResponse,
    summary="List uploaded documents",
)
async def list_documents(
    status_filter: str = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(Document.user_id == uuid.UUID(user_id))
    if status_filter:
        try:
            stmt = stmt.where(Document.status == DocumentStatus(status_filter))
        except ValueError:
            pass

    from sqlalchemy import func, desc
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.order_by(desc(Document.created_at)).limit(limit).offset(offset)
    result = await db.execute(stmt)
    documents = result.scalars().all()

    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in documents],
        total=total,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document status",
)
async def get_document(
    document_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(
        Document.id == document_id,
        Document.user_id == uuid.UUID(user_id),
    )
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    return DocumentResponse.model_validate(doc)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document and its index",
)
async def delete_document(
    document_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Document).where(
        Document.id == document_id,
        Document.user_id == uuid.UUID(user_id),
    )
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    # Remove from ChromaDB
    await chroma_service.delete_document_chunks(str(document_id))

    # Remove file from disk
    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)

    await db.delete(doc)
    await db.commit()


@router.post(
    "/query",
    response_model=RAGQueryResponse,
    summary="Query the knowledge base (RAG)",
)
async def query_knowledge_base(
    payload: RAGQueryRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Semantic search over the user's uploaded documents.

    Returns the most relevant chunks along with similarity scores.
    These chunks are automatically injected into chat context when
    `use_rag=true` in message requests.
    """
    import time
    start = time.monotonic()

    doc_ids = [str(d) for d in payload.document_ids] if payload.document_ids else None
    results = await rag_service.retrieve(
        user_id=user_id,
        query=payload.query,
        document_ids=doc_ids,
        top_k=payload.top_k,
        use_hybrid=payload.use_hybrid_search,
    )

    elapsed_ms = int((time.monotonic() - start) * 1000)

    chunks = [
        RAGChunkResult(
            content=r["content"],
            document_id=r.get("document_id", ""),
            document_name=r.get("metadata", {}).get("original_filename", "Unknown"),
            chunk_index=r.get("chunk_index", 0),
            similarity_score=round(r.get("score", 0.0), 4),
            metadata=r.get("metadata"),
        )
        for r in results
    ]

    return RAGQueryResponse(
        query=payload.query,
        results=chunks,
        total_results=len(chunks),
        retrieval_time_ms=elapsed_ms,
    )
