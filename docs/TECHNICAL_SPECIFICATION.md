# NeuraChat Technical Specification

**Version:** 1.0.0

---

## 1. Service Inventory

| Service | Port | Protocol | Purpose |
|---|---|---|---|
| `neurachat_api` | 8000 | HTTP/SSE/WS | Core API |
| `neurachat_worker` | — | Internal | Celery background jobs |
| `neurachat_postgres` | 5432 | TCP | Primary relational DB |
| `neurachat_redis` | 6379 | TCP | Cache + pub/sub |
| `neurachat_chromadb` | 8001 | HTTP | Vector database |
| `neurachat_nginx` | 80, 443 | HTTP/HTTPS | Reverse proxy |
| `neurachat_prometheus` | 9090 | HTTP | Metrics |
| `neurachat_grafana` | 3001 | HTTP | Dashboards |

---

## 2. Data Models

### User
```
id: UUID (PK, gen_random_uuid())
email: VARCHAR(255) UNIQUE NOT NULL
username: VARCHAR(100) NOT NULL
hashed_password: VARCHAR(255) NOT NULL
full_name: VARCHAR(255)
avatar_url: VARCHAR(500)
role: ENUM('user','admin','moderator') DEFAULT 'user'
is_active: BOOLEAN DEFAULT TRUE
is_verified: BOOLEAN DEFAULT FALSE
preferences: JSONB DEFAULT '{}'
last_active_at: TIMESTAMPTZ
total_tokens_used: BIGINT DEFAULT 0
created_at: TIMESTAMPTZ DEFAULT NOW()
updated_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: email (unique), created_at
```

### Conversation
```
id: UUID (PK)
user_id: UUID FK→users(id) ON DELETE CASCADE
title: VARCHAR(500)
system_prompt: TEXT
model: VARCHAR(100) NOT NULL
status: ENUM('active','archived','deleted') DEFAULT 'active'
message_count: INTEGER DEFAULT 0
total_tokens: BIGINT DEFAULT 0
input_tokens: BIGINT DEFAULT 0
output_tokens: BIGINT DEFAULT 0
metadata: JSONB DEFAULT '{}'
tags: VARCHAR[] DEFAULT '{}'
is_pinned: BOOLEAN DEFAULT FALSE
last_message_at: TIMESTAMPTZ
created_at: TIMESTAMPTZ DEFAULT NOW()
updated_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: user_id, status, created_at
```

### Message
```
id: UUID (PK)
conversation_id: UUID FK→conversations(id) ON DELETE CASCADE
role: ENUM('user','assistant','system','tool') NOT NULL
content: TEXT NOT NULL
input_tokens: INTEGER DEFAULT 0
output_tokens: INTEGER DEFAULT 0
model: VARCHAR(100)
finish_reason: VARCHAR(50)
latency_ms: INTEGER
metadata: JSONB DEFAULT '{}'
is_error: BOOLEAN DEFAULT FALSE
parent_message_id: UUID FK→messages(id)
created_at: TIMESTAMPTZ DEFAULT NOW()
updated_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: conversation_id, role, created_at
```

### Memory
```
id: UUID (PK)
user_id: UUID FK→users(id) ON DELETE CASCADE
conversation_id: UUID FK→conversations(id) ON DELETE SET NULL
memory_type: ENUM('short_term','long_term','episodic','semantic','summary')
content: TEXT NOT NULL
summary: TEXT
chroma_id: VARCHAR(255)  -- ChromaDB document ID
importance_score: FLOAT DEFAULT 0.5
access_count: INTEGER DEFAULT 0
last_accessed_at: TIMESTAMPTZ
expires_at: TIMESTAMPTZ
metadata: JSONB DEFAULT '{}'
created_at: TIMESTAMPTZ DEFAULT NOW()
updated_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: user_id, conversation_id, memory_type, importance_score
```

### Document
```
id: UUID (PK)
user_id: UUID FK→users(id) ON DELETE CASCADE
filename: VARCHAR(500) NOT NULL       -- stored filename (with UUID prefix)
original_filename: VARCHAR(500) NOT NULL
file_type: VARCHAR(50) NOT NULL
file_size: BIGINT NOT NULL
file_path: VARCHAR(1000) NOT NULL
status: ENUM('pending','processing','ready','failed')
chunk_count: INTEGER DEFAULT 0
error_message: TEXT
processing_metadata: JSONB DEFAULT '{}'
collection_name: VARCHAR(255)
created_at: TIMESTAMPTZ DEFAULT NOW()
updated_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: user_id, status
```

### UsageRecord
```
id: UUID (PK)
user_id: UUID FK→users(id) ON DELETE CASCADE
conversation_id: UUID (no FK — soft reference)
message_id: UUID (no FK — soft reference)
model: VARCHAR(100) NOT NULL
input_tokens: INTEGER DEFAULT 0
output_tokens: INTEGER DEFAULT 0
total_tokens: INTEGER DEFAULT 0
latency_ms: INTEGER
cost_usd: FLOAT
operation_type: VARCHAR(50) NOT NULL  -- 'chat', 'embedding', 'summary'
created_at: TIMESTAMPTZ DEFAULT NOW()

Indexes: user_id, created_at, model
```

---

## 3. API Contracts

### Streaming Response Format (SSE)

Every SSE line follows: `data: <StreamChunk JSON>\n\n`

```typescript
interface StreamChunk {
  type: 'stream_start' | 'text' | 'tool_call' | 'tool_result' |
        'agent_done' | 'done' | 'error';
  content?: string;           // for type='text'
  tool_call?: {               // for type='tool_call' | 'tool_result'
    id: string;
    name: string;
    arguments?: string;       // JSON string (tool_call)
    result?: object;          // (tool_result)
  };
  error?: string;             // for type='error'
  metadata?: {                // for type='done' | 'stream_start' | 'agent_done'
    model?: string;
    input_tokens?: number;
    output_tokens?: number;
    latency_ms?: number;
    full_content?: string;
    tool_calls?: object[];
    iterations?: number;
  };
  message_id?: string;
  conversation_id?: string;
}
```

### ChromaDB Collections

| Collection | Purpose | Metadata fields |
|---|---|---|
| `conversation_memories` | User memories | user_id, memory_type, importance_score, conversation_id |
| `user_documents` | Document chunks | user_id, document_id, original_filename, chunk_index, file_type |
| `knowledge_base` | Shared knowledge (future) | source, topic, created_at |

---

## 4. Environment Variables Reference

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | ✅ | — | OpenAI API key |
| `SECRET_KEY` | ✅ | — | JWT signing secret (min 64 chars) |
| `DATABASE_URL` | ✅ | — | PostgreSQL async URL |
| `REDIS_URL` | ✅ | — | Redis URL |
| `ENVIRONMENT` | — | development | App environment |
| `WORKERS` | — | 4 | Uvicorn worker count |
| `DEFAULT_MODEL` | — | gpt-4o | Primary LLM model |
| `FALLBACK_MODEL` | — | gpt-4o-mini | Fallback for cheaper ops |
| `EMBEDDING_MODEL` | — | text-embedding-3-small | Embedding model |
| `SHORT_TERM_MEMORY_WINDOW` | — | 20 | Max messages in active context |
| `RAG_CHUNK_SIZE` | — | 512 | Tokens per document chunk |
| `RAG_TOP_K` | — | 5 | Documents to retrieve |
| `RATE_LIMIT_PER_MINUTE` | — | 60 | API rate limit per IP |

---

## 5. External Dependencies

| Service | Version | Used For | SLA Requirement |
|---|---|---|---|
| OpenAI API | Latest | LLM completions + embeddings | 99.9% |
| PostgreSQL | 16 | Primary data store | 99.99% (managed) |
| Redis | 7.4 | Cache + sessions | 99.9% |
| ChromaDB | 0.5.23 | Vector search | 99% |

### Graceful Degradation

| Dependency Down | Behavior |
|---|---|
| OpenAI | Return 503 with retry guidance |
| Redis | Memory degrades to DB-only; rate limiting disabled |
| ChromaDB | RAG and semantic memory disabled; short-term only |
| PostgreSQL | Full outage; readiness probe fails |

---

## 6. Performance Characteristics

### Request Latency Budget

| Operation | Budget | Actual (p50) |
|---|---|---|
| Auth validation (JWT decode) | 1ms | <1ms |
| Redis short-term memory read | 5ms | 2ms |
| ChromaDB memory search | 50ms | 30ms |
| ChromaDB document search | 80ms | 50ms |
| PostgreSQL query | 10ms | 5ms |
| OpenAI TTFT (gpt-4o) | 800ms | 600ms |
| Full non-streaming response | 3000ms | 2000ms |

### Throughput

| Scenario | RPS (per API worker) |
|---|---|
| Auth (login/register) | 500 |
| Conversation CRUD | 800 |
| Memory search | 200 |
| Document upload | 50 |
| Streaming chat (concurrent) | 100 concurrent |

---

## 7. Service Communication

```
Client → [HTTPS] → Nginx → [HTTP/1.1 keepalive] → FastAPI

FastAPI → [asyncpg] → PostgreSQL
FastAPI → [aioredis] → Redis
FastAPI → [httpx async] → ChromaDB
FastAPI → [openai async client] → OpenAI API

FastAPI → [Celery task] → Redis (broker) → Celery Worker
Celery Worker → [asyncpg] → PostgreSQL
Celery Worker → [httpx] → ChromaDB
Celery Worker → [openai] → OpenAI API

API → [prometheus_client] → Prometheus scrape endpoint
Prometheus → Grafana
```
