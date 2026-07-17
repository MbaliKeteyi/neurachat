# NeuraChat API Documentation
# Complete reference for all v1 endpoints

Base URL: `https://your-domain.com/api/v1`
Interactive Docs: `https://your-domain.com/api/docs` (Swagger UI)
ReDoc: `https://your-domain.com/api/redoc`

---

## Authentication

All endpoints (except `/auth/register`, `/auth/login`, `/health`, `/ready`) require a valid JWT Bearer token:

```
Authorization: Bearer <access_token>
```

---

## 1. Authentication Endpoints

### POST /auth/register

Register a new user account.

**Request Body:**
```json
{
  "email": "user@example.com",        // required, valid email
  "username": "johndoe",               // required, 3-50 chars, alphanumeric + _-
  "password": "SecurePass1",           // required, min 8 chars, 1 uppercase, 1 digit
  "full_name": "John Doe"              // optional
}
```

**Response 201:**
```json
{
  "access_token": "eyJhbGci...",
  "refresh_token": "eyJhbGci...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Error Responses:**
- `409 Conflict` — Email already registered
- `422 Unprocessable Entity` — Validation failed (weak password, invalid email)

---

### POST /auth/login

Authenticate with email and password.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "SecurePass1"
}
```

**Response 200:**
```json
{
  "access_token": "eyJhbGci...",
  "refresh_token": "eyJhbGci...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Error Responses:**
- `401 Unauthorized` — Invalid credentials
- `403 Forbidden` — Account deactivated

---

### POST /auth/refresh

Exchange a refresh token for new tokens (rotates the refresh token).

**Request Body:**
```json
{
  "refresh_token": "eyJhbGci..."
}
```

**Response 200:**
```json
{
  "access_token": "eyJhbGci...",
  "refresh_token": "eyJhbGci...",   // NEW token — old one is now invalid
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Error Responses:**
- `401 Unauthorized` — Token expired, invalid, or already used (rotated)

---

### POST /auth/logout

Invalidate the current session (revokes refresh token).

**Auth:** Required

**Response:** `204 No Content`

---

### GET /auth/me

Get the authenticated user's profile.

**Auth:** Required

**Response 200:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "user@example.com",
  "username": "johndoe",
  "full_name": "John Doe",
  "avatar_url": null,
  "role": "user",
  "is_active": true,
  "is_verified": false,
  "preferences": {},
  "last_active_at": "2024-01-15T10:30:00Z",
  "total_tokens_used": 45230,
  "created_at": "2024-01-01T00:00:00Z",
  "updated_at": "2024-01-15T10:30:00Z"
}
```

---

## 2. Conversation Endpoints

### POST /conversations/

Create a new conversation thread.

**Auth:** Required

**Request Body:**
```json
{
  "title": "My AI Research Assistant",      // optional, max 500 chars
  "system_prompt": "You are a PhD-level...", // optional, custom AI behavior
  "model": "gpt-4o",                         // optional, default: gpt-4o
  "tags": ["research", "ai"],                // optional
  "metadata": {"project": "thesis"}          // optional, arbitrary key-value
}
```

**Response 201:**
```json
{
  "id": "conv-uuid",
  "user_id": "user-uuid",
  "title": "My AI Research Assistant",
  "system_prompt": "You are a PhD-level...",
  "model": "gpt-4o",
  "status": "active",
  "message_count": 0,
  "total_tokens": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "metadata": {"project": "thesis"},
  "tags": ["research", "ai"],
  "is_pinned": false,
  "last_message_at": null,
  "created_at": "2024-01-15T10:00:00Z",
  "updated_at": "2024-01-15T10:00:00Z"
}
```

---

### GET /conversations/

List conversations with filtering and pagination.

**Auth:** Required

**Query Parameters:**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `page` | int | 1 | Page number (≥1) |
| `page_size` | int | 20 | Items per page (1-100) |
| `status` | string | active | Filter: active \| archived \| deleted |
| `pinned_only` | bool | false | Only pinned conversations |
| `search` | string | — | Search conversation titles |

**Response 200:**
```json
{
  "conversations": [...],
  "total": 42,
  "page": 1,
  "page_size": 20,
  "has_more": true
}
```

---

### GET /conversations/{conversation_id}

Get a single conversation by ID.

**Auth:** Required (must own the conversation)

**Response 200:** Conversation object (see above)

**Error:** `404 Not Found` if not found or not owned by user

---

### PATCH /conversations/{conversation_id}

Update conversation properties.

**Auth:** Required

**Request Body (all optional):**
```json
{
  "title": "Updated Title",
  "system_prompt": "New system prompt",
  "tags": ["new", "tags"],
  "is_pinned": true,
  "status": "archived"
}
```

**Response 200:** Updated conversation object

---

### DELETE /conversations/{conversation_id}

Soft-delete a conversation (sets status to `deleted`).

**Auth:** Required

**Response:** `204 No Content`

---

## 3. Messages Endpoints

### POST /conversations/{conversation_id}/messages/

Send a message and receive a streaming AI response.

**Auth:** Required

**Request Body:**
```json
{
  "content": "Explain quantum entanglement.",   // required, max 32000 chars
  "role": "user",                                // optional, default: user
  "stream": true,                                // optional, default: true
  "use_memory": true,                            // inject long-term memories
  "use_rag": true,                               // inject document context
  "use_tools": true,                             // enable agent tool calling
  "model": "gpt-4o",                             // override conversation model
  "temperature": 0.7,                            // 0.0-2.0
  "max_tokens": 2048,                            // 1-8192
  "metadata": {}
}
```

**Response (Streaming SSE, Content-Type: text/event-stream):**

Each line is `data: <JSON>\n\n`

```
data: {"type":"stream_start","metadata":{"model":"gpt-4o"}}

data: {"type":"text","content":"Quantum entanglement "}

data: {"type":"text","content":"is a phenomenon where..."}

data: {"type":"tool_call","tool_call":{"id":"call_abc","name":"web_search","arguments":"{\"query\":\"quantum entanglement 2024\"}"}}

data: {"type":"tool_result","tool_call":{"id":"call_abc","name":"web_search","result":{"results":[...]}}}

data: {"type":"text","content":"According to recent research..."}

data: {"type":"done","metadata":{"input_tokens":847,"output_tokens":312,"latency_ms":2341,"model":"gpt-4o","tool_calls":[]}}
```

**Stream chunk types:**
| Type | Description |
|---|---|
| `stream_start` | LLM begins generating |
| `text` | Incremental text content |
| `tool_call` | Agent is calling a tool |
| `tool_result` | Tool execution result |
| `agent_done` | Agent loop finished |
| `done` | Final metadata (tokens, latency) |
| `error` | An error occurred |

---

### GET /conversations/{conversation_id}/messages/

Get message history with cursor-based pagination.

**Auth:** Required

**Query Parameters:**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `limit` | int | 50 | Messages to return (1-200) |
| `before_id` | UUID | — | Load messages before this message ID |

**Response 200:**
```json
[
  {
    "id": "msg-uuid",
    "conversation_id": "conv-uuid",
    "role": "user",
    "content": "Explain quantum entanglement.",
    "input_tokens": 12,
    "output_tokens": 0,
    "model": null,
    "finish_reason": null,
    "latency_ms": null,
    "metadata": {},
    "is_error": false,
    "tool_calls": [],
    "created_at": "2024-01-15T10:05:00Z",
    "updated_at": "2024-01-15T10:05:00Z"
  },
  {
    "id": "msg-uuid-2",
    "role": "assistant",
    "content": "Quantum entanglement is...",
    "input_tokens": 847,
    "output_tokens": 312,
    "model": "gpt-4o",
    "finish_reason": "stop",
    "latency_ms": 2341,
    "tool_calls": [
      {
        "tool_call_id": "call_abc",
        "tool_name": "web_search",
        "input_args": {"query": "quantum entanglement 2024"},
        "output": {"results": [...]},
        "status": "success",
        "execution_time_ms": 145
      }
    ],
    ...
  }
]
```

---

### DELETE /conversations/{conversation_id}/messages/{message_id}

Delete a specific message.

**Auth:** Required

**Response:** `204 No Content`

---

## 4. Memory Endpoints

### GET /memory/

List all stored memories for the authenticated user.

**Auth:** Required

**Query Parameters:**
| Parameter | Type | Default | Description |
|---|---|---|---|
| `memory_type` | string | — | Filter: short_term \| long_term \| episodic \| semantic \| summary |
| `limit` | int | 50 | Max results (1-200) |
| `offset` | int | 0 | Pagination offset |

**Response 200:**
```json
[
  {
    "id": "mem-uuid",
    "user_id": "user-uuid",
    "conversation_id": "conv-uuid",
    "memory_type": "long_term",
    "content": "User prefers TypeScript over JavaScript for new projects.",
    "summary": null,
    "importance_score": 0.85,
    "access_count": 7,
    "last_accessed_at": "2024-01-15T09:00:00Z",
    "metadata": {},
    "created_at": "2024-01-10T14:00:00Z",
    "updated_at": "2024-01-15T09:00:00Z"
  }
]
```

---

### POST /memory/search

Semantic search over user memories using vector similarity.

**Auth:** Required

**Request Body:**
```json
{
  "query": "user programming preferences",   // required
  "memory_type": "long_term",                // optional filter
  "top_k": 5,                                // 1-20, default 5
  "min_importance": 0.3                      // 0.0-1.0, default 0.0
}
```

**Response 200:**
```json
{
  "query": "user programming preferences",
  "memories": [...],
  "total_found": 3
}
```

---

### DELETE /memory/{memory_id}

Permanently delete a memory from PostgreSQL and ChromaDB.

**Auth:** Required

**Response:** `204 No Content`

**Error:** `404 Not Found`

---

## 5. Document / RAG Endpoints

### POST /documents/upload

Upload a document for RAG indexing (async processing).

**Auth:** Required

**Request:** `multipart/form-data`
- `file` — File to upload (PDF, TXT, MD, DOCX, CSV, JSON, max 50MB)

**Response 201:**
```json
{
  "id": "doc-uuid",
  "user_id": "user-uuid",
  "filename": "abc123_research.pdf",
  "original_filename": "research.pdf",
  "file_type": "pdf",
  "file_size": 2048576,
  "status": "pending",               // pending → processing → ready | failed
  "chunk_count": 0,
  "error_message": null,
  "created_at": "2024-01-15T10:00:00Z",
  "updated_at": "2024-01-15T10:00:00Z"
}
```

**Error Responses:**
- `413 Request Entity Too Large` — File exceeds 50MB
- `422 Unprocessable Entity` — Unsupported file type

---

### GET /documents/

List uploaded documents.

**Auth:** Required

**Query Parameters:**
| Parameter | Type | Description |
|---|---|---|
| `status` | string | Filter: pending \| processing \| ready \| failed |
| `limit` | int | Max results (default 20) |
| `offset` | int | Pagination offset |

**Response 200:**
```json
{
  "documents": [...],
  "total": 12
}
```

---

### GET /documents/{document_id}

Get document status (poll this after upload).

**Auth:** Required

**Response 200:** Document object

When `status` is `ready`:
- `chunk_count` shows how many chunks were created
- Document is now searchable via `/documents/query`

---

### DELETE /documents/{document_id}

Delete a document, its chunks from ChromaDB, and the file from disk.

**Auth:** Required

**Response:** `204 No Content`

---

### POST /documents/query

Semantic search over the user's uploaded documents (RAG retrieval).

**Auth:** Required

**Request Body:**
```json
{
  "query": "What were the main conclusions?",   // required
  "document_ids": ["doc-uuid-1", "doc-uuid-2"], // optional, filter to specific docs
  "top_k": 5,                                    // 1-20, default 5
  "use_hybrid_search": true                      // combine semantic + keyword
}
```

**Response 200:**
```json
{
  "query": "What were the main conclusions?",
  "results": [
    {
      "content": "The study concluded that...",
      "document_id": "doc-uuid",
      "document_name": "research.pdf",
      "chunk_index": 23,
      "similarity_score": 0.8741,
      "metadata": {
        "original_filename": "research.pdf",
        "file_type": "pdf",
        "chunk_index": 23
      }
    }
  ],
  "total_results": 5,
  "retrieval_time_ms": 87
}
```

---

## 6. Analytics Endpoints

### GET /analytics/dashboard

Full analytics dashboard for the authenticated user.

**Auth:** Required

**Response 200:**
```json
{
  "summary": {
    "user_id": "user-uuid",
    "period": "30d",
    "total_messages": 847,
    "total_conversations": 23,
    "total_tokens_used": 1245830,
    "input_tokens": 890000,
    "output_tokens": 355830,
    "avg_response_latency_ms": 1847.3,
    "models_used": {
      "gpt-4o": 980340,
      "gpt-4o-mini": 265490
    },
    "documents_uploaded": 7,
    "memories_created": 134
  },
  "daily_usage": [
    {"date": "2024-01-01", "messages": 34, "tokens": 45230, "conversations": 3},
    ...
  ],
  "top_conversations": [...],
  "recent_activity": []
}
```

---

### GET /analytics/usage

Usage statistics for a configurable time period.

**Auth:** Required

**Query Parameters:**
| Parameter | Values | Default |
|---|---|---|
| `period` | 24h, 7d, 30d, 90d, 1y | 7d |

**Response 200:** UsageStats object (see dashboard summary above)

---

### GET /analytics/conversations/{conversation_id}

Detailed metrics for a specific conversation.

**Auth:** Required

**Response 200:**
```json
{
  "conversation_id": "conv-uuid",
  "message_count": 47,
  "total_tokens": 58234,
  "avg_response_latency_ms": 1923.4,
  "tool_calls_count": 12,
  "rag_retrievals_count": 8,
  "memory_retrievals_count": 23,
  "duration_minutes": 127.5
}
```

---

## 7. WebSocket Endpoint

### WS /ws/chat

Real-time bidirectional chat over WebSocket.

**URL:** `ws://localhost:8000/api/v1/ws/chat`

**Query Parameters:**
| Parameter | Required | Description |
|---|---|---|
| `token` | Yes | JWT access token |
| `conversation_id` | No | Auto-join a conversation room |

**Client → Server messages:**
```json
// Send a chat message
{
  "type": "chat",
  "conversation_id": "conv-uuid",
  "data": {
    "content": "Hello!",
    "use_memory": true,
    "use_rag": true,
    "use_tools": true
  }
}

// Heartbeat ping
{ "type": "ping", "ts": 1705312345678 }
```

**Server → Client events:**
```json
// Connection confirmed
{ "type": "connected", "data": {"user_id": "...", "connection_id": "..."} }

// Stream chunk
{ "type": "stream_chunk", "conversation_id": "...", "data": {"content": "Hello!", "chunk_type": "text"} }

// Stream complete
{ "type": "stream_end", "conversation_id": "...", "data": {"input_tokens": 10, "output_tokens": 25} }

// Error
{ "type": "error", "data": {"error": "Conversation not found"} }

// Pong
{ "type": "pong", "data": {"ts": 1705312345678} }
```

**Close codes:**
- `4001` — Unauthorized (invalid or missing token)
- `1000` — Normal closure

---

## 8. System Endpoints

### GET /health

Health check (no auth required).

**Response 200:**
```json
{"status": "healthy", "version": "1.0.0", "environment": "production"}
```

### GET /ready

Readiness check — verifies all dependencies.

**Response 200:**
```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "chromadb": "ok"
  }
}
```

**Response 503:** If any dependency is unhealthy.

### GET /metrics

Prometheus metrics (restricted to internal network in production).

---

## Rate Limits

| Endpoint Group | Limit | Window |
|---|---|---|
| Auth endpoints | 10 req/min | per IP |
| All other API | 60 req/min | per IP |
| File uploads | 10 req/min | per user |

Rate limit headers on every response:
```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 58
X-RateLimit-Reset: 45
Retry-After: 45  (only on 429)
```

---

## Error Response Format

All errors follow this structure:
```json
{
  "error": "snake_case_error_code",
  "message": "Human-readable description",
  "detail": null,
  "request_id": "uuid-for-tracing"
}
```

Common HTTP status codes:
| Code | Meaning |
|---|---|
| 200 | Success |
| 201 | Created |
| 204 | No Content (DELETE success) |
| 400 | Bad Request |
| 401 | Unauthorized (missing/invalid token) |
| 403 | Forbidden (valid token, wrong permissions) |
| 404 | Not Found |
| 409 | Conflict (duplicate) |
| 413 | Payload Too Large |
| 422 | Unprocessable Entity (validation failed) |
| 429 | Too Many Requests |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
