"""
NeuraChat Memory Endpoints
CRUD and semantic search for user memories.
"""

import uuid
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.db.session import get_db
from app.db.models.models import MemoryType
from app.schemas.schemas import (
    MemoryResponse,
    MemorySearchRequest,
    MemorySearchResponse,
    ErrorResponse,
)
from app.services.memory.memory_service import memory_service

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get(
    "/",
    response_model=list[MemoryResponse],
    summary="List user memories",
)
async def list_memories(
    memory_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List all stored memories for the authenticated user."""
    mem_type = MemoryType(memory_type) if memory_type else None
    memories, total = await memory_service.get_user_memories(
        db=db, user_id=user_id, memory_type=mem_type, limit=limit, offset=offset
    )
    return [MemoryResponse.model_validate(m) for m in memories]


@router.post(
    "/search",
    response_model=MemorySearchResponse,
    summary="Semantic memory search",
)
async def search_memories(
    payload: MemorySearchRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Search memories using vector similarity."""
    results = await memory_service.retrieve_relevant_memories(
        db=db,
        user_id=user_id,
        query=payload.query,
        top_k=payload.top_k,
        min_importance=payload.min_importance,
    )
    memories = [MemoryResponse.model_validate(mem) for mem, _ in results]
    return MemorySearchResponse(
        memories=memories,
        query=payload.query,
        total_found=len(memories),
    )


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a memory",
)
async def delete_memory(
    memory_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Permanently delete a memory from both PostgreSQL and ChromaDB."""
    deleted = await memory_service.delete_memory(
        db=db, memory_id=str(memory_id), user_id=user_id
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found",
        )
