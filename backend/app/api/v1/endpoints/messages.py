"""
NeuraChat Messages Endpoints
Streaming and non-streaming chat with memory, RAG, and tool calling.
"""

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.db.session import get_db
from app.db.models.models import (
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
)
from app.schemas.schemas import (
    ChatMessageRequest,
    MessageResponse,
    StreamChunk,
    ErrorResponse,
)
from app.services.ai.llm import llm_service, AVAILABLE_TOOLS
from app.services.memory.memory_service import memory_service
from app.services.rag.rag_service import rag_service
from app.services.agent.agent_service import agent_service
from app.services.analytics.analytics_service import analytics_service

router = APIRouter()
logger = logging.getLogger(__name__)


async def _get_conversation_or_404(
    conversation_id: uuid.UUID,
    user_id: str,
    db: AsyncSession,
) -> Conversation:
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == uuid.UUID(user_id),
        Conversation.status != ConversationStatus.DELETED,
    )
    result = await db.execute(stmt)
    conv = result.scalar_one_or_none()

    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation {conversation_id} not found",
        )
    return conv


@router.post(
    "/",
    summary="Send a message (streaming SSE)",
    responses={
        200: {"description": "Server-Sent Events stream of response chunks"},
        404: {"model": ErrorResponse, "description": "Conversation not found"},
    },
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: ChatMessageRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Send a message and receive a streaming response.

    **Streaming format:** Server-Sent Events (SSE)
    Each event is a JSON-encoded `StreamChunk` with `type`:
    - `stream_start` — model begins generating
    - `text` — incremental text content
    - `tool_call` — agent is calling a tool
    - `tool_result` — tool execution result
    - `done` — generation complete with token counts
    - `error` — an error occurred

    **Features enabled per request:**
    - `use_memory`: Inject relevant long-term memories into context
    - `use_rag`: Retrieve relevant document chunks
    - `use_tools`: Enable agent tool calling
    """
    conv = await _get_conversation_or_404(conversation_id, user_id, db)

    async def generate():
        start_time = time.monotonic()
        try:
            # 1. Build context from memory and RAG
            context = await memory_service.build_context_for_query(
                db=db,
                user_id=user_id,
                conversation_id=str(conversation_id),
                query=payload.content,
            )

            rag_context = []
            rag_results = []
            if payload.use_rag:
                rag_context, rag_results = await rag_service.build_rag_context(
                    user_id=user_id,
                    query=payload.content,
                )

            # 2. Build system prompt
            system_prompt = llm_service.build_system_prompt(
                base_prompt=conv.system_prompt,
                memories=context["relevant_memories"] if payload.use_memory else [],
                rag_context=rag_context if payload.use_rag else [],
            )

            # 3. Assemble message history
            recent_msgs = context["recent_messages"]
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(recent_msgs)
            messages.append({"role": "user", "content": payload.content})

            # 4. Save user message to DB and memory
            user_msg = Message(
                conversation_id=conversation_id,
                role=MessageRole.USER,
                content=payload.content,
                metadata=payload.metadata or {},
            )
            db.add(user_msg)
            await db.flush()

            await memory_service.update_short_term_memory(
                user_id=user_id,
                conversation_id=str(conversation_id),
                role="user",
                content=payload.content,
            )

            # 5. Stream from agent or LLM
            full_response = ""
            input_tokens = 0
            output_tokens = 0
            tool_calls_made = []

            stream_source = (
                agent_service.run_agent_stream(
                    db=db,
                    user_id=user_id,
                    conversation_id=str(conversation_id),
                    messages=messages,
                    model=payload.model or conv.model,
                    temperature=payload.temperature or 0.7,
                    max_tokens=payload.max_tokens or 2048,
                    enable_tools=payload.use_tools,
                )
                if payload.use_tools
                else llm_service.stream_complete(
                    messages=messages,
                    model=payload.model or conv.model,
                    temperature=payload.temperature or 0.7,
                    max_tokens=payload.max_tokens or 2048,
                )
            )

            async for chunk in stream_source:
                if chunk.type == "text":
                    full_response += chunk.content or ""
                elif chunk.type in ("done", "agent_done"):
                    meta = chunk.metadata or {}
                    input_tokens = meta.get("input_tokens", 0)
                    output_tokens = meta.get("output_tokens", 0)
                    if not full_response:
                        full_response = meta.get("final_response", "")

                yield f"data: {chunk.model_dump_json()}\n\n"

            # 6. Persist assistant message
            latency_ms = int((time.monotonic() - start_time) * 1000)
            if full_response:
                asst_msg = Message(
                    conversation_id=conversation_id,
                    role=MessageRole.ASSISTANT,
                    content=full_response,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    model=payload.model or conv.model,
                    latency_ms=latency_ms,
                    metadata={
                        "rag_used": len(rag_results) > 0,
                        "memory_used": len(context["relevant_memories"]) > 0,
                        "tools_used": len(tool_calls_made) > 0,
                    },
                )
                db.add(asst_msg)

                # Update memory with assistant response
                await memory_service.update_short_term_memory(
                    user_id=user_id,
                    conversation_id=str(conversation_id),
                    role="assistant",
                    content=full_response,
                )

                # Update conversation stats
                await db.execute(
                    update(Conversation)
                    .where(Conversation.id == conversation_id)
                    .values(
                        message_count=Conversation.message_count + 2,
                        total_tokens=Conversation.total_tokens + input_tokens + output_tokens,
                        input_tokens=Conversation.input_tokens + input_tokens,
                        output_tokens=Conversation.output_tokens + output_tokens,
                        last_message_at=datetime.now(timezone.utc),
                    )
                )

                # Auto-title conversation
                if conv.message_count == 0 and not conv.title:
                    title = await llm_service.generate_conversation_title(payload.content)
                    await db.execute(
                        update(Conversation)
                        .where(Conversation.id == conversation_id)
                        .values(title=title)
                    )

                await db.commit()

                # Track usage
                await analytics_service.track_usage(
                    db=db,
                    user_id=user_id,
                    model=payload.model or conv.model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    operation_type="chat",
                    conversation_id=str(conversation_id),
                    message_id=str(asst_msg.id),
                    latency_ms=latency_ms,
                )

        except Exception as e:
            logger.error(f"Message stream error: {e}", exc_info=True)
            error_chunk = StreamChunk(type="error", error=str(e))
            yield f"data: {error_chunk.model_dump_json()}\n\n"

    if payload.stream:
        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    else:
        # Non-streaming: collect full response
        chunks = []
        async for chunk in generate():
            if chunk.startswith("data: "):
                data = json.loads(chunk[6:])
                if data.get("type") == "text":
                    chunks.append(data.get("content", ""))
        return {"response": "".join(chunks)}


@router.get(
    "/",
    response_model=list[MessageResponse],
    summary="Get message history for a conversation",
)
async def get_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    before_id: Optional[uuid.UUID] = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve message history with cursor-based pagination.
    Use `before_id` to load older messages.
    """
    await _get_conversation_or_404(conversation_id, user_id, db)

    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .limit(limit)
    )

    if before_id:
        # Get the timestamp of the cursor message
        cursor_stmt = select(Message.created_at).where(Message.id == before_id)
        cursor_time = (await db.execute(cursor_stmt)).scalar_one_or_none()
        if cursor_time:
            stmt = stmt.where(Message.created_at < cursor_time)

    result = await db.execute(stmt)
    messages = result.scalars().all()

    return [MessageResponse.model_validate(m) for m in messages]


@router.delete(
    "/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a message",
)
async def delete_message(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Delete a specific message (and optionally regenerate from there)."""
    await _get_conversation_or_404(conversation_id, user_id, db)

    stmt = select(Message).where(
        Message.id == message_id,
        Message.conversation_id == conversation_id,
    )
    result = await db.execute(stmt)
    msg = result.scalar_one_or_none()

    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    await db.delete(msg)
    await db.commit()
