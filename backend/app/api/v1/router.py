"""
NeuraChat API v1 Router
Central router mounting all endpoint modules.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    conversations,
    messages,
    memory,
    documents,
    analytics,
    users,
    websocket,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(conversations.router, prefix="/conversations", tags=["Conversations"])
api_router.include_router(messages.router, prefix="/conversations/{conversation_id}/messages", tags=["Messages"])
api_router.include_router(memory.router, prefix="/memory", tags=["Memory"])
api_router.include_router(documents.router, prefix="/documents", tags=["Documents & RAG"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
api_router.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])
