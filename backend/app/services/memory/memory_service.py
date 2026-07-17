"""
NeuraChat Memory Service
Multi-tier memory: short-term (Redis), long-term (PostgreSQL + ChromaDB),
semantic retrieval, importance ranking, and auto-summarization.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, update, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis import cache
from app.db.models.models import Memory, MemoryType, Conversation, Message
from app.services.ai.llm import llm_service
from app.services.ai.chroma import chroma_service

logger = logging.getLogger(__name__)


class MemoryService:
    """
    Manages the full memory lifecycle:
    - Short-term: Recent conversation messages in Redis
    - Long-term: Persistent facts in PostgreSQL + ChromaDB
    - Semantic: Vector similarity search for relevant context
    - Summarization: Auto-compress old conversations
    """

    SHORT_TERM_KEY = "memory:short_term:{user_id}:{conversation_id}"
    USER_CONTEXT_KEY = "memory:user_context:{user_id}"

    # ─── Short-Term Memory (Redis) ─────────────────────────────────────────────

    async def get_short_term_memory(
        self,
        user_id: str,
        conversation_id: str,
    ) -> List[Dict[str, str]]:
        """Get recent messages for active context window."""
        key = self.SHORT_TERM_KEY.format(
            user_id=user_id, conversation_id=conversation_id
        )
        data = await cache.get(key)
        if not data:
            return []
        return data if isinstance(data, list) else []

    async def update_short_term_memory(
        self,
        user_id: str,
        conversation_id: str,
        role: str,
        content: str,
    ) -> None:
        """Append a message to short-term memory, enforcing the window size."""
        key = self.SHORT_TERM_KEY.format(
            user_id=user_id, conversation_id=conversation_id
        )
        messages = await self.get_short_term_memory(user_id, conversation_id)
        messages.append({"role": role, "content": content})

        # Keep only the last N messages
        if len(messages) > settings.SHORT_TERM_MEMORY_WINDOW:
            messages = messages[-settings.SHORT_TERM_MEMORY_WINDOW:]

        await cache.set(key, messages, ttl=settings.REDIS_SESSION_TTL)

        # Trigger summarization if threshold reached
        if len(messages) >= settings.LONG_TERM_MEMORY_THRESHOLD:
            await self._maybe_trigger_summarization(user_id, conversation_id, messages)

    async def clear_short_term_memory(
        self, user_id: str, conversation_id: str
    ) -> None:
        """Clear short-term memory for a conversation."""
        key = self.SHORT_TERM_KEY.format(
            user_id=user_id, conversation_id=conversation_id
        )
        await cache.delete(key)

    # ─── Long-Term Memory (PostgreSQL + ChromaDB) ──────────────────────────────

    async def save_long_term_memory(
        self,
        db: AsyncSession,
        user_id: str,
        content: str,
        memory_type: MemoryType = MemoryType.LONG_TERM,
        conversation_id: Optional[str] = None,
        importance_score: float = 0.5,
        metadata: Optional[Dict] = None,
    ) -> Memory:
        """Persist a memory to PostgreSQL and index it in ChromaDB."""
        memory = Memory(
            user_id=uuid.UUID(user_id),
            conversation_id=uuid.UUID(conversation_id) if conversation_id else None,
            memory_type=memory_type,
            content=content,
            importance_score=importance_score,
            metadata=metadata or {},
        )
        db.add(memory)
        await db.flush()  # Get the ID before ChromaDB

        # Index in ChromaDB for semantic search
        try:
            chroma_id = await chroma_service.add_memory(
                memory_id=str(memory.id),
                user_id=user_id,
                content=content,
                metadata={
                    "memory_type": memory_type.value,
                    "importance_score": importance_score,
                    "conversation_id": conversation_id or "",
                    **(metadata or {}),
                },
            )
            memory.chroma_id = chroma_id
        except Exception as e:
            logger.error(f"ChromaDB indexing failed for memory {memory.id}: {e}")

        await db.commit()
        await db.refresh(memory)

        # Invalidate user context cache
        await cache.delete(self.USER_CONTEXT_KEY.format(user_id=user_id))

        logger.debug(f"Saved long-term memory {memory.id} for user {user_id}")
        return memory

    async def retrieve_relevant_memories(
        self,
        db: AsyncSession,
        user_id: str,
        query: str,
        top_k: int = settings.MEMORY_RETRIEVAL_TOP_K,
        min_importance: float = 0.0,
    ) -> List[Tuple[Memory, float]]:
        """
        Retrieve semantically relevant memories using vector search.
        Returns list of (memory, similarity_score) tuples.
        """
        # Semantic search in ChromaDB
        try:
            chroma_results = await chroma_service.search_memories(
                user_id=user_id,
                query=query,
                top_k=top_k * 2,  # Over-fetch for re-ranking
            )
        except Exception as e:
            logger.error(f"ChromaDB search failed: {e}")
            return []

        if not chroma_results:
            return []

        # Fetch full memory records from PostgreSQL
        memory_ids = [
            uuid.UUID(r["id"]) for r in chroma_results
            if r.get("score", 0) >= settings.MEMORY_SIMILARITY_THRESHOLD
        ]
        score_map = {r["id"]: r["score"] for r in chroma_results}

        if not memory_ids:
            return []

        stmt = (
            select(Memory)
            .where(
                Memory.id.in_(memory_ids),
                Memory.user_id == uuid.UUID(user_id),
                Memory.importance_score >= min_importance,
            )
        )
        result = await db.execute(stmt)
        memories = result.scalars().all()

        # Re-rank: combine semantic similarity with importance score
        ranked = []
        for memory in memories:
            semantic_score = score_map.get(str(memory.id), 0.0)
            combined_score = (0.7 * semantic_score) + (0.3 * memory.importance_score)
            ranked.append((memory, combined_score))

        ranked.sort(key=lambda x: x[1], reverse=True)

        # Update access counts
        accessed_ids = [m.id for m, _ in ranked[:top_k]]
        await db.execute(
            update(Memory)
            .where(Memory.id.in_(accessed_ids))
            .values(
                access_count=Memory.access_count + 1,
                last_accessed_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()

        return ranked[:top_k]

    async def get_user_memories(
        self,
        db: AsyncSession,
        user_id: str,
        memory_type: Optional[MemoryType] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Memory], int]:
        """Get all memories for a user with optional type filter."""
        stmt = (
            select(Memory)
            .where(Memory.user_id == uuid.UUID(user_id))
            .order_by(desc(Memory.importance_score), desc(Memory.created_at))
        )
        if memory_type:
            stmt = stmt.where(Memory.memory_type == memory_type)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.limit(limit).offset(offset)
        result = await db.execute(stmt)
        memories = result.scalars().all()

        return list(memories), total

    async def delete_memory(
        self,
        db: AsyncSession,
        memory_id: str,
        user_id: str,
    ) -> bool:
        """Delete a memory from PostgreSQL and ChromaDB."""
        stmt = select(Memory).where(
            Memory.id == uuid.UUID(memory_id),
            Memory.user_id == uuid.UUID(user_id),
        )
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        if memory.chroma_id:
            try:
                await chroma_service.delete_memory(memory.chroma_id)
            except Exception as e:
                logger.error(f"Failed to delete ChromaDB memory {memory.chroma_id}: {e}")

        await db.delete(memory)
        await db.commit()
        return True

    # ─── Memory Summarization ──────────────────────────────────────────────────

    async def _maybe_trigger_summarization(
        self,
        user_id: str,
        conversation_id: str,
        messages: List[Dict],
    ) -> None:
        """
        Check if summarization should run and trigger it asynchronously.
        """
        lock_key = f"memory:summarizing:{user_id}:{conversation_id}"
        if await cache.exists(lock_key):
            return  # Already summarizing

        await cache.set(lock_key, True, ttl=300)

        # Run summarization in background
        import asyncio
        asyncio.create_task(
            self._summarize_and_store(user_id, conversation_id, messages)
        )

    async def _summarize_and_store(
        self,
        user_id: str,
        conversation_id: str,
        messages: List[Dict],
    ) -> None:
        """Summarize conversation and persist as long-term memory."""
        from app.db.session import AsyncSessionLocal

        try:
            summary = await llm_service.summarize_conversation(messages)
            facts = await llm_service.extract_key_facts(
                "\n".join(m["content"] for m in messages if m["role"] == "user")
            )

            async with AsyncSessionLocal() as db:
                # Store summary memory
                await self.save_long_term_memory(
                    db=db,
                    user_id=user_id,
                    content=summary,
                    memory_type=MemoryType.SUMMARY,
                    conversation_id=conversation_id,
                    importance_score=0.7,
                    metadata={"message_count": len(messages)},
                )

                # Store individual facts
                for fact in facts:
                    await self.save_long_term_memory(
                        db=db,
                        user_id=user_id,
                        content=fact,
                        memory_type=MemoryType.SEMANTIC,
                        conversation_id=conversation_id,
                        importance_score=0.6,
                    )

            logger.info(
                f"Summarization complete for conversation {conversation_id}: "
                f"{len(facts)} facts extracted"
            )

        except Exception as e:
            logger.error(f"Summarization failed for conversation {conversation_id}: {e}")
        finally:
            lock_key = f"memory:summarizing:{user_id}:{conversation_id}"
            await cache.delete(lock_key)

    # ─── Context Building ──────────────────────────────────────────────────────

    async def build_context_for_query(
        self,
        db: AsyncSession,
        user_id: str,
        conversation_id: str,
        query: str,
    ) -> Dict[str, Any]:
        """
        Build a complete context package for an incoming query:
        - Recent messages (short-term)
        - Relevant long-term memories
        - Memory strings for prompt injection
        """
        # Get short-term context
        recent_messages = await self.get_short_term_memory(user_id, conversation_id)

        # Get semantically relevant memories
        relevant_memories = await self.retrieve_relevant_memories(
            db=db,
            user_id=user_id,
            query=query,
        )

        memory_strings = [
            memory.content
            for memory, score in relevant_memories
            if score >= settings.MEMORY_SIMILARITY_THRESHOLD
        ]

        return {
            "recent_messages": recent_messages,
            "relevant_memories": memory_strings,
            "memory_count": len(memory_strings),
        }


# Singleton
memory_service = MemoryService()
