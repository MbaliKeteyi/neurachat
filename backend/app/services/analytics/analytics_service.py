"""
NeuraChat Analytics Service
Usage tracking, conversation metrics, token accounting, and dashboard aggregation.
"""

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.models import UsageRecord, Conversation, Message, Memory, Document
from app.schemas.schemas import (
    UsageStatsResponse,
    ConversationMetricsResponse,
    DailyUsagePoint,
    AnalyticsDashboardResponse,
)

logger = logging.getLogger(__name__)


class AnalyticsService:
    """Centralized analytics and usage tracking."""

    async def track_usage(
        self,
        db: AsyncSession,
        user_id: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        operation_type: str,
        conversation_id: Optional[str] = None,
        message_id: Optional[str] = None,
        latency_ms: Optional[int] = None,
    ) -> UsageRecord:
        """Record a usage event for billing and analytics."""
        total_tokens = input_tokens + output_tokens
        cost_usd = self._estimate_cost(model, input_tokens, output_tokens)

        record = UsageRecord(
            user_id=uuid.UUID(user_id),
            conversation_id=uuid.UUID(conversation_id) if conversation_id else None,
            message_id=uuid.UUID(message_id) if message_id else None,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            operation_type=operation_type,
        )
        db.add(record)

        # Update user's cumulative token count
        from app.db.models.models import User
        from sqlalchemy import update
        await db.execute(
            update(User)
            .where(User.id == uuid.UUID(user_id))
            .values(
                total_tokens_used=User.total_tokens_used + total_tokens,
                last_active_at=datetime.now(timezone.utc),
            )
        )

        await db.commit()
        return record

    def _estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost in USD based on model pricing (as of 2024)."""
        pricing = {
            "gpt-4o": {"input": 0.0000025, "output": 0.00001},
            "gpt-4o-mini": {"input": 0.00000015, "output": 0.0000006},
            "gpt-4-turbo": {"input": 0.00001, "output": 0.00003},
            "gpt-3.5-turbo": {"input": 0.0000005, "output": 0.0000015},
        }
        rates = pricing.get(model, {"input": 0.000001, "output": 0.000002})
        return (input_tokens * rates["input"]) + (output_tokens * rates["output"])

    async def get_user_stats(
        self,
        db: AsyncSession,
        user_id: str,
        period: str = "7d",
    ) -> UsageStatsResponse:
        """Aggregate usage statistics for a user over a time period."""
        start_date = self._period_to_date(period)

        # Query usage records
        stmt = select(UsageRecord).where(
            and_(
                UsageRecord.user_id == uuid.UUID(user_id),
                UsageRecord.created_at >= start_date,
            )
        )
        result = await db.execute(stmt)
        records = result.scalars().all()

        # Aggregate
        total_tokens = sum(r.total_tokens for r in records)
        input_tokens = sum(r.input_tokens for r in records)
        output_tokens = sum(r.output_tokens for r in records)
        avg_latency = (
            sum(r.latency_ms for r in records if r.latency_ms) / max(1, sum(1 for r in records if r.latency_ms))
        )

        # Model usage breakdown
        models_used: Dict[str, int] = {}
        for r in records:
            models_used[r.model] = models_used.get(r.model, 0) + r.total_tokens

        # Count conversations
        conv_stmt = select(func.count(Conversation.id)).where(
            and_(
                Conversation.user_id == uuid.UUID(user_id),
                Conversation.created_at >= start_date,
            )
        )
        total_conversations = (await db.execute(conv_stmt)).scalar_one()

        # Count messages
        msg_stmt = (
            select(func.count(Message.id))
            .join(Conversation)
            .where(
                and_(
                    Conversation.user_id == uuid.UUID(user_id),
                    Message.created_at >= start_date,
                )
            )
        )
        total_messages = (await db.execute(msg_stmt)).scalar_one()

        # Documents uploaded
        doc_stmt = select(func.count(Document.id)).where(
            and_(
                Document.user_id == uuid.UUID(user_id),
                Document.created_at >= start_date,
            )
        )
        documents_count = (await db.execute(doc_stmt)).scalar_one()

        # Memories created
        mem_stmt = select(func.count(Memory.id)).where(
            and_(
                Memory.user_id == uuid.UUID(user_id),
                Memory.created_at >= start_date,
            )
        )
        memories_count = (await db.execute(mem_stmt)).scalar_one()

        return UsageStatsResponse(
            user_id=uuid.UUID(user_id),
            period=period,
            total_messages=total_messages,
            total_conversations=total_conversations,
            total_tokens_used=total_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            avg_response_latency_ms=round(avg_latency, 2),
            models_used=models_used,
            documents_uploaded=documents_count,
            memories_created=memories_count,
        )

    async def get_conversation_metrics(
        self,
        db: AsyncSession,
        conversation_id: str,
        user_id: str,
    ) -> ConversationMetricsResponse:
        """Detailed metrics for a single conversation."""
        # Get conversation
        stmt = select(Conversation).where(
            and_(
                Conversation.id == uuid.UUID(conversation_id),
                Conversation.user_id == uuid.UUID(user_id),
            )
        )
        result = await db.execute(stmt)
        conv = result.scalar_one_or_none()

        if not conv:
            raise ValueError(f"Conversation {conversation_id} not found")

        # Message stats
        msg_stmt = select(Message).where(Message.conversation_id == uuid.UUID(conversation_id))
        msgs = (await db.execute(msg_stmt)).scalars().all()

        latencies = [m.latency_ms for m in msgs if m.latency_ms]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

        tool_calls_count = sum(
            len(m.tool_calls) if hasattr(m, "tool_calls") else 0
            for m in msgs
        )

        # Duration
        if conv.last_message_at and conv.created_at:
            duration = (conv.last_message_at - conv.created_at.replace(tzinfo=timezone.utc)).total_seconds() / 60
        else:
            duration = 0.0

        return ConversationMetricsResponse(
            conversation_id=uuid.UUID(conversation_id),
            message_count=conv.message_count,
            total_tokens=conv.total_tokens,
            avg_response_latency_ms=round(avg_latency, 2),
            tool_calls_count=tool_calls_count,
            rag_retrievals_count=conv.metadata.get("rag_retrievals", 0) if conv.metadata else 0,
            memory_retrievals_count=conv.metadata.get("memory_retrievals", 0) if conv.metadata else 0,
            duration_minutes=round(duration, 2),
        )

    async def get_daily_usage(
        self,
        db: AsyncSession,
        user_id: str,
        days: int = 30,
    ) -> List[DailyUsagePoint]:
        """Get daily usage breakdown for chart display."""
        start_date = datetime.now(timezone.utc) - timedelta(days=days)

        stmt = (
            select(
                func.date(UsageRecord.created_at).label("date"),
                func.count(UsageRecord.id).label("messages"),
                func.sum(UsageRecord.total_tokens).label("tokens"),
            )
            .where(
                and_(
                    UsageRecord.user_id == uuid.UUID(user_id),
                    UsageRecord.created_at >= start_date,
                )
            )
            .group_by(func.date(UsageRecord.created_at))
            .order_by(func.date(UsageRecord.created_at))
        )

        result = await db.execute(stmt)
        rows = result.fetchall()

        # Build date-keyed dict and fill gaps
        data = {str(row.date): row for row in rows}
        points = []
        for i in range(days):
            date = (datetime.now(timezone.utc) - timedelta(days=days - 1 - i)).date()
            date_str = str(date)
            row = data.get(date_str)
            points.append(
                DailyUsagePoint(
                    date=date_str,
                    messages=row.messages if row else 0,
                    tokens=int(row.tokens) if row else 0,
                    conversations=0,  # Simplified
                )
            )

        return points

    async def get_dashboard(
        self,
        db: AsyncSession,
        user_id: str,
    ) -> AnalyticsDashboardResponse:
        """Full analytics dashboard."""
        summary = await self.get_user_stats(db, user_id, period="30d")
        daily_usage = await self.get_daily_usage(db, user_id, days=30)

        # Top conversations by token usage
        top_conv_stmt = (
            select(Conversation)
            .where(Conversation.user_id == uuid.UUID(user_id))
            .order_by(desc(Conversation.total_tokens))
            .limit(5)
        )
        top_convs = (await db.execute(top_conv_stmt)).scalars().all()

        from app.schemas.schemas import ConversationResponse
        top_conversations = [
            ConversationResponse.model_validate(c) for c in top_convs
        ]

        return AnalyticsDashboardResponse(
            summary=summary,
            daily_usage=daily_usage,
            top_conversations=top_conversations,
            recent_activity=[],
        )

    def _period_to_date(self, period: str) -> datetime:
        """Convert period string to start datetime."""
        mapping = {
            "24h": timedelta(hours=24),
            "7d": timedelta(days=7),
            "30d": timedelta(days=30),
            "90d": timedelta(days=90),
            "1y": timedelta(days=365),
        }
        delta = mapping.get(period, timedelta(days=7))
        return datetime.now(timezone.utc) - delta


# Singleton
analytics_service = AnalyticsService()
