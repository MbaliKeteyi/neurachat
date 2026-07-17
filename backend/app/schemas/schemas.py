"""
NeuraChat Pydantic Schemas
Request/response models for all API endpoints.
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ─── Shared Bases ─────────────────────────────────────────────────────────────

class TimestampMixin(BaseModel):
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ─── Auth Schemas ─────────────────────────────────────────────────────────────

class UserRegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(None, max_length=255)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserResponse(TimestampMixin):
    id: uuid.UUID
    email: str
    username: str
    full_name: Optional[str]
    avatar_url: Optional[str]
    role: str
    is_active: bool
    is_verified: bool
    preferences: Optional[Dict[str, Any]]
    last_active_at: Optional[datetime]
    total_tokens_used: int


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, max_length=255)
    avatar_url: Optional[str] = None
    preferences: Optional[Dict[str, Any]] = None


# ─── Conversation Schemas ─────────────────────────────────────────────────────

class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=500)
    system_prompt: Optional[str] = None
    model: str = "gpt-4o"
    tags: Optional[List[str]] = []
    metadata: Optional[Dict[str, Any]] = {}


class ConversationUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=500)
    system_prompt: Optional[str] = None
    tags: Optional[List[str]] = None
    is_pinned: Optional[bool] = None
    status: Optional[str] = None


class ConversationResponse(TimestampMixin):
    id: uuid.UUID
    user_id: uuid.UUID
    title: Optional[str]
    system_prompt: Optional[str]
    model: str
    status: str
    message_count: int
    total_tokens: int
    input_tokens: int
    output_tokens: int
    metadata: Optional[Dict[str, Any]]
    tags: Optional[List[str]]
    is_pinned: bool
    last_message_at: Optional[datetime]


class ConversationListResponse(BaseModel):
    conversations: List[ConversationResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


# ─── Message Schemas ──────────────────────────────────────────────────────────

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=32000)
    role: MessageRole = MessageRole.USER
    model: Optional[str] = None
    stream: bool = True
    use_memory: bool = True
    use_rag: bool = True
    use_tools: bool = True
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, ge=1, le=8192)
    metadata: Optional[Dict[str, Any]] = {}


class ToolCallResponse(BaseModel):
    tool_call_id: str
    tool_name: str
    input_args: Dict[str, Any]
    output: Optional[Dict[str, Any]]
    status: str
    execution_time_ms: Optional[int]


class MessageResponse(TimestampMixin):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    input_tokens: int
    output_tokens: int
    model: Optional[str]
    finish_reason: Optional[str]
    latency_ms: Optional[int]
    metadata: Optional[Dict[str, Any]]
    is_error: bool
    tool_calls: List[ToolCallResponse] = []


class StreamChunk(BaseModel):
    """Schema for Server-Sent Events streaming chunks."""
    type: str  # "text" | "tool_call" | "error" | "done" | "metadata"
    content: Optional[str] = None
    tool_call: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    message_id: Optional[str] = None
    conversation_id: Optional[str] = None


# ─── Memory Schemas ───────────────────────────────────────────────────────────

class MemoryResponse(TimestampMixin):
    id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: Optional[uuid.UUID]
    memory_type: str
    content: str
    summary: Optional[str]
    importance_score: float
    access_count: int
    last_accessed_at: Optional[datetime]
    metadata: Optional[Dict[str, Any]]


class MemorySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    memory_type: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_importance: float = Field(default=0.0, ge=0.0, le=1.0)


class MemorySearchResponse(BaseModel):
    memories: List[MemoryResponse]
    query: str
    total_found: int


# ─── Document / RAG Schemas ───────────────────────────────────────────────────

class DocumentResponse(TimestampMixin):
    id: uuid.UUID
    user_id: uuid.UUID
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    status: str
    chunk_count: int
    error_message: Optional[str]


class DocumentListResponse(BaseModel):
    documents: List[DocumentResponse]
    total: int


class RAGQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    document_ids: Optional[List[uuid.UUID]] = None
    top_k: int = Field(default=5, ge=1, le=20)
    use_hybrid_search: bool = True


class RAGChunkResult(BaseModel):
    content: str
    document_id: str
    document_name: str
    chunk_index: int
    similarity_score: float
    metadata: Optional[Dict[str, Any]]


class RAGQueryResponse(BaseModel):
    query: str
    results: List[RAGChunkResult]
    total_results: int
    retrieval_time_ms: int


# ─── Analytics Schemas ────────────────────────────────────────────────────────

class UsageStatsResponse(BaseModel):
    user_id: uuid.UUID
    period: str
    total_messages: int
    total_conversations: int
    total_tokens_used: int
    input_tokens: int
    output_tokens: int
    avg_response_latency_ms: float
    models_used: Dict[str, int]
    documents_uploaded: int
    memories_created: int


class ConversationMetricsResponse(BaseModel):
    conversation_id: uuid.UUID
    message_count: int
    total_tokens: int
    avg_response_latency_ms: float
    tool_calls_count: int
    rag_retrievals_count: int
    memory_retrievals_count: int
    duration_minutes: float


class DailyUsagePoint(BaseModel):
    date: str
    messages: int
    tokens: int
    conversations: int


class AnalyticsDashboardResponse(BaseModel):
    summary: UsageStatsResponse
    daily_usage: List[DailyUsagePoint]
    top_conversations: List[ConversationResponse]
    recent_activity: List[Dict[str, Any]]


# ─── WebSocket Schemas ────────────────────────────────────────────────────────

class WSMessageType(str, Enum):
    CHAT = "chat"
    STREAM_START = "stream_start"
    STREAM_CHUNK = "stream_chunk"
    STREAM_END = "stream_end"
    ERROR = "error"
    TYPING = "typing"
    PING = "ping"
    PONG = "pong"
    CONNECTED = "connected"


class WSMessage(BaseModel):
    type: WSMessageType
    conversation_id: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    timestamp: Optional[datetime] = None


# ─── Pagination ───────────────────────────────────────────────────────────────

class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


# ─── Error Response ───────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error: str
    message: str
    detail: Optional[Any] = None
    request_id: Optional[str] = None
