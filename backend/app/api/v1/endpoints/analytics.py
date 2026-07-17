"""
NeuraChat Analytics Endpoints
Usage stats, conversation metrics, and dashboard aggregation.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user_id
from app.db.session import get_db
from app.schemas.schemas import (
    UsageStatsResponse,
    ConversationMetricsResponse,
    AnalyticsDashboardResponse,
)
from app.services.analytics.analytics_service import analytics_service
import uuid

router = APIRouter()


@router.get(
    "/dashboard",
    response_model=AnalyticsDashboardResponse,
    summary="Get analytics dashboard",
)
async def get_dashboard(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Full analytics dashboard with 30-day usage, top conversations, and trends."""
    return await analytics_service.get_dashboard(db=db, user_id=user_id)


@router.get(
    "/usage",
    response_model=UsageStatsResponse,
    summary="Get usage statistics",
)
async def get_usage_stats(
    period: str = Query(default="7d", pattern="^(24h|7d|30d|90d|1y)$"),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Aggregate usage statistics for a given period.

    **Periods:** `24h`, `7d`, `30d`, `90d`, `1y`
    """
    return await analytics_service.get_user_stats(db=db, user_id=user_id, period=period)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationMetricsResponse,
    summary="Get metrics for a specific conversation",
)
async def get_conversation_metrics(
    conversation_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Detailed performance and usage metrics for a single conversation."""
    return await analytics_service.get_conversation_metrics(
        db=db,
        conversation_id=str(conversation_id),
        user_id=user_id,
    )
