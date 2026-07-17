"""
NeuraChat Conversation Endpoints
CRUD operations for conversations with streaming chat support.
"""

import uuid
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, desc, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.db.session import get_db
from app.db.models.models import Conversation, ConversationStatus
from app.schemas.schemas import (
    ConversationCreateRequest,
    ConversationUpdateRequest,
    ConversationResponse,
    ConversationListResponse,
    ErrorResponse,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post(
    "/",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation",
)
async def create_conversation(
    payload: ConversationCreateRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new conversation thread.

    Optionally provide:
    - `title`: displayed in the sidebar
    - `system_prompt`: customize the AI's behavior for this conversation
    - `model`: which LLM to use
    - `tags`: for organization
    """
    conversation = Conversation(
        user_id=uuid.UUID(user_id),
        title=payload.title,
        system_prompt=payload.system_prompt,
        model=payload.model,
        tags=payload.tags or [],
        metadata=payload.metadata or {},
        status=ConversationStatus.ACTIVE,
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)

    logger.info(f"Conversation created: {conversation.id} for user {user_id}")
    return ConversationResponse.model_validate(conversation)


@router.get(
    "/",
    response_model=ConversationListResponse,
    summary="List all conversations",
)
async def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Optional[str] = Query(default="active", alias="status"),
    pinned_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None, max_length=100),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    List conversations with pagination, filtering, and search.
    """
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == uuid.UUID(user_id))
        .order_by(desc(Conversation.is_pinned), desc(Conversation.last_message_at))
    )

    if status_filter:
        try:
            stmt = stmt.where(Conversation.status == ConversationStatus(status_filter))
        except ValueError:
            pass

    if pinned_only:
        stmt = stmt.where(Conversation.is_pinned.is_(True))

    if search:
        stmt = stmt.where(Conversation.title.ilike(f"%{search}%"))

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # Paginate
    stmt = stmt.limit(page_size).offset((page - 1) * page_size)
    result = await db.execute(stmt)
    conversations = result.scalars().all()

    return ConversationListResponse(
        conversations=[ConversationResponse.model_validate(c) for c in conversations],
        total=total,
        page=page,
        page_size=page_size,
        has_more=(page * page_size) < total,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Get a conversation by ID",
)
async def get_conversation(
    conversation_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == uuid.UUID(user_id),
    )
    result = await db.execute(stmt)
    conv = result.scalar_one_or_none()

    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation {conversation_id} not found",
        )

    return ConversationResponse.model_validate(conv)


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Update a conversation",
)
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdateRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == uuid.UUID(user_id),
    )
    result = await db.execute(stmt)
    conv = result.scalar_one_or_none()

    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if key == "status" and value:
            value = ConversationStatus(value)
        setattr(conv, key, value)

    await db.commit()
    await db.refresh(conv)
    return ConversationResponse.model_validate(conv)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == uuid.UUID(user_id),
    )
    result = await db.execute(stmt)
    conv = result.scalar_one_or_none()

    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    # Soft delete
    conv.status = ConversationStatus.DELETED
    await db.commit()

    # Clear short-term memory
    from app.services.memory.memory_service import memory_service
    await memory_service.clear_short_term_memory(user_id, str(conversation_id))
