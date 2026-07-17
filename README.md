# NeuraChat — Production-Grade Real-Time AI Chat Assistant

<div align="center">

![NeuraChat Banner](docs/screenshots/banner.png)

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://postgresql.org)
[![Redis](https://img.shields.io/badge/Redis-7.4-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5-FF6600?style=for-the-badge)](https://trychroma.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)
[![CI/CD](https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF?style=for-the-badge&logo=github-actions&logoColor=white)](https://github.com/features/actions)
[![Coverage](https://img.shields.io/badge/Coverage-87%25-4CAF50?style=for-the-badge)](docs/coverage-badge.svg)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

**A commercial-grade conversational AI platform with long-term memory, RAG, multi-step agent reasoning, and real-time streaming — built for production.**

[Live Demo](#) · [API Documentation](#api-documentation) · [Architecture](#architecture) · [Quick Start](#quick-start)

</div>

---

## Table of Contents

- [Business Problem](#business-problem)
- [Architecture](#architecture)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [Quick Start](#quick-start)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Deployment](#deployment)
- [CI/CD Pipeline](#cicd-pipeline)
- [Security](#security)
- [Monitoring & Observability](#monitoring--observability)
- [Operations Guide](#operations-guide)
- [Engineering Design Decisions](#engineering-design-decisions)
- [Demo Script](#demo-script)
- [Screenshot Guide](#screenshot-guide)
- [Future Roadmap](#future-roadmap)

---

## Business Problem

Modern AI assistants suffer from **fundamental limitations**:

| Problem | NeuraChat Solution |
|---|---|
| No memory between sessions | Multi-tier persistent memory (short-term + long-term + semantic) |
| Cannot reference your documents | RAG pipeline with hybrid retrieval and reranking |
| One-shot answers, no reasoning | Multi-step agent with tool calling and loop reasoning |
| Black-box responses | Full analytics, token tracking, conversation metrics |
| Demo-grade architecture | Production stack: auth, rate limiting, WebSockets, observability |

**NeuraChat** is the backend platform that powers a commercial-grade AI assistant — the kind you'd build at a funded startup or a Big Tech AI product team.

---

## Architecture

### System Architecture

```mermaid
graph TB
    subgraph Client["Client Layer"]
        WEB[Web App]
        MOB[Mobile App]
        API_CLIENT[API Client]
    end

    subgraph Gateway["API Gateway"]
        NGINX[Nginx Reverse Proxy<br/>Rate Limiting · SSL · WebSocket]
    end

    subgraph API["FastAPI Application"]
        AUTH[Auth Endpoints<br/>JWT · Sessions]
        CHAT[Chat Endpoints<br/>SSE Streaming]
        WS[WebSocket Handler<br/>Real-time]
        MEM_API[Memory API]
        RAG_API[RAG / Documents API]
        ANALYTICS_API[Analytics API]
    end

    subgraph Services["Core Services"]
        LLM[LLM Service<br/>OpenAI Compatible]
        MEMORY[Memory Service<br/>Short + Long Term]
        RAG[RAG Service<br/>Chunking · Retrieval]
        AGENT[Agent Service<br/>Tool Calling · Loops]
        ANALYTICS[Analytics Service<br/>Token Tracking]
    end

    subgraph Storage["Storage Layer"]
        PG[(PostgreSQL 16<br/>Users · Conversations<br/>Messages · Analytics)]
        REDIS[(Redis 7<br/>Cache · Sessions<br/>Pub/Sub · Rate Limits)]
        CHROMA[(ChromaDB<br/>Memory Vectors<br/>Document Embeddings)]
        FS[File Storage<br/>Uploaded Documents]
    end

    subgraph Observability["Observability"]
        PROM[Prometheus<br/>Metrics]
        GRAFANA[Grafana<br/>Dashboards]
    end

    Client --> NGINX
    NGINX --> AUTH
    NGINX --> CHAT
    NGINX --> WS
    NGINX --> MEM_API
    NGINX --> RAG_API
    NGINX --> ANALYTICS_API

    CHAT --> LLM
    CHAT --> MEMORY
    CHAT --> RAG
    CHAT --> AGENT
    CHAT --> ANALYTICS

    MEMORY --> PG
    MEMORY --> REDIS
    MEMORY --> CHROMA

    RAG --> PG
    RAG --> CHROMA
    RAG --> FS

    AUTH --> PG
    AUTH --> REDIS

    API --> PROM
    PROM --> GRAFANA
```

### Request Flow — Chat Message

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Nginx
    participant A as FastAPI
    participant MEM as Memory Service
    participant RAG as RAG Service
    participant LLM as LLM Service
    participant AGENT as Agent
    participant DB as PostgreSQL
    participant REDIS as Redis
    participant CHROMA as ChromaDB

    C->>N: POST /api/v1/conversations/{id}/messages
    Note over N: Rate limit check (60 req/min)
    N->>A: Forward request (JWT validated)

    A->>REDIS: Get short-term memory (last 20 msgs)
    A->>CHROMA: Semantic memory search (top 5)
    A->>CHROMA: RAG document search (top 5)

    Note over A: Build rich system prompt<br/>with memories + context

    A->>DB: Save user message
    A-->>C: SSE stream begins

    A->>AGENT: Start agent loop

    loop Agent Iterations (max 10)
        AGENT->>LLM: Chat completion (streaming)
        LLM-->>C: Stream text chunks (SSE)

        alt Tool Called
            AGENT->>AGENT: Execute tool
            AGENT-->>C: Stream tool_call event (SSE)
            AGENT-->>C: Stream tool_result event (SSE)
        else No Tool Call
            AGENT->>AGENT: Break loop
        end
    end

    A->>DB: Save assistant message + token counts
    A->>REDIS: Update short-term memory
    A->>DB: Track usage analytics
    A-->>C: SSE done event
```

### Database Schema

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email UK
        string username
        string hashed_password
        string full_name
        enum role
        bool is_active
        bool is_verified
        jsonb preferences
        bigint total_tokens_used
        timestamp last_active_at
        timestamp created_at
        timestamp updated_at
    }

    API_KEYS {
        uuid id PK
        uuid user_id FK
        string name
        string key_hash UK
        string key_prefix
        bool is_active
        timestamp expires_at
        timestamp last_used_at
    }

    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        string title
        text system_prompt
        string model
        enum status
        int message_count
        bigint total_tokens
        bigint input_tokens
        bigint output_tokens
        jsonb metadata
        string[] tags
        bool is_pinned
        timestamp last_message_at
    }

    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        enum role
        text content
        int input_tokens
        int output_tokens
        string model
        string finish_reason
        int latency_ms
        jsonb metadata
        bool is_error
    }

    TOOL_CALLS {
        uuid id PK
        uuid message_id FK
        string tool_name
        string tool_call_id
        jsonb input_args
        jsonb output
        enum status
        int execution_time_ms
    }

    MEMORIES {
        uuid id PK
        uuid user_id FK
        uuid conversation_id FK
        enum memory_type
        text content
        text summary
        string chroma_id
        float importance_score
        int access_count
        timestamp last_accessed_at
        timestamp expires_at
    }

    DOCUMENTS {
        uuid id PK
        uuid user_id FK
        string filename
        string original_filename
        string file_type
        bigint file_size
        string file_path
        enum status
        int chunk_count
        string collection_name
        jsonb processing_metadata
    }

    DOCUMENT_CHUNKS {
        uuid id PK
        uuid document_id FK
        int chunk_index
        text content
        string chroma_id
        int token_count
        jsonb metadata
    }

    USAGE_RECORDS {
        uuid id PK
        uuid user_id FK
        uuid conversation_id
        uuid message_id
        string model
        int input_tokens
        int output_tokens
        int total_tokens
        int latency_ms
        float cost_usd
        string operation_type
        timestamp created_at
    }

    USERS ||--o{ CONVERSATIONS : "has"
    USERS ||--o{ MEMORIES : "has"
    USERS ||--o{ DOCUMENTS : "owns"
    USERS ||--o{ USAGE_RECORDS : "generates"
    USERS ||--o{ API_KEYS : "has"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    CONVERSATIONS ||--o{ MEMORIES : "generates"
    MESSAGES ||--o{ TOOL_CALLS : "triggers"
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "split into"
```

### Deployment Architecture

```mermaid
graph TB
    subgraph Internet
        USER[Users]
    end

    subgraph Docker_Compose["Docker Compose Stack"]
        NGINX[Nginx<br/>:80 :443]

        subgraph App_Tier["Application Tier"]
            API1[FastAPI Worker 1]
            API2[FastAPI Worker 2]
            API3[FastAPI Worker 3]
            API4[FastAPI Worker 4]
            CELERY[Celery Worker<br/>Document Processing]
        end

        subgraph Data_Tier["Data Tier"]
            PG[(PostgreSQL 16<br/>Primary)]
            REDIS[(Redis 7<br/>Cluster)]
            CHROMA[(ChromaDB<br/>Vector Store)]
        end

        subgraph Observability_Tier["Observability"]
            PROM[Prometheus :9090]
            GRAFANA[Grafana :3001]
        end
    end

    USER --> NGINX
    NGINX --> API1 & API2 & API3 & API4
    API1 & API2 & API3 & API4 --> PG
    API1 & API2 & API3 & API4 --> REDIS
    API1 & API2 & API3 & API4 --> CHROMA
    CELERY --> PG & CHROMA
    API1 --> PROM
    PROM --> GRAFANA
```

---

## Features

### Authentication & Security
- ✅ **JWT authentication** with access + refresh token rotation
- ✅ **bcrypt password hashing** (12 rounds)
- ✅ **Per-IP rate limiting** (Redis sliding window, 60 req/min)
- ✅ **OWASP security headers** on all responses
- ✅ **API key authentication** for programmatic access
- ✅ **User session management** via Redis

### Real-Time Chat Engine
- ✅ **Server-Sent Events (SSE)** for streaming responses
- ✅ **WebSocket support** for bidirectional real-time chat
- ✅ **Multi-turn conversations** with full history
- ✅ **Token usage tracking** per message and conversation
- ✅ **Auto-generated conversation titles**
- ✅ **Conversation pinning, tagging, archiving**

### Memory System (3-Tier)
- ✅ **Short-term memory** — Last 20 messages in Redis (sub-millisecond)
- ✅ **Long-term memory** — PostgreSQL + ChromaDB vector store
- ✅ **Semantic retrieval** — Cosine similarity search + importance re-ranking
- ✅ **Auto-summarization** — Compress old conversations into memory facts
- ✅ **Key fact extraction** — LLM extracts important user preferences
- ✅ **Memory importance scoring** — Combined semantic + recency + access count

### RAG Pipeline
- ✅ **File upload** — PDF, TXT, MD, DOCX, CSV, JSON (up to 50MB)
- ✅ **Async document processing** — Background ingestion with status tracking
- ✅ **Recursive text chunking** — 512-token chunks with 64-token overlap
- ✅ **Hybrid search** — Semantic (vector) + keyword (BM25-style) combined
- ✅ **LLM reranking** — Second-pass relevance scoring
- ✅ **Per-document filtering** — Search within specific uploaded files

### Multi-Step Agent
- ✅ **Tool calling** — Web search, calculator, datetime, summarizer, memory saver, sentiment analysis
- ✅ **Agent loop** — Up to 10 iterations of tool→result→reason
- ✅ **Streaming tool calls** — See each tool invocation in real time
- ✅ **Concurrent tool execution** — Parallel tool calls via asyncio.gather
- ✅ **Tool call persistence** — Every call logged in PostgreSQL
- ✅ **Extensible registry** — Add tools with a single method

### Analytics
- ✅ **Token tracking** — Input/output per message, conversation, and user
- ✅ **Cost estimation** — Per-model USD cost tracking
- ✅ **Response latency** — P50/P95/P99 via Prometheus
- ✅ **Daily usage trends** — 30-day charts by messages, tokens, conversations
- ✅ **Model usage breakdown** — Tracks which models are used how often
- ✅ **Conversation metrics** — Tool calls, RAG retrievals, duration

---

## Technology Stack

### Backend
| Component | Technology | Purpose |
|---|---|---|
| Web Framework | FastAPI 0.115 | Async REST + WebSocket API |
| ASGI Server | Uvicorn + uvloop | High-performance async server |
| Background Tasks | Celery + Redis | Document processing workers |
| Streaming | SSE + WebSocket | Real-time response delivery |

### AI / ML
| Component | Technology | Purpose |
|---|---|---|
| LLM | OpenAI GPT-4o (compatible) | Chat completions + embeddings |
| Vector Store | ChromaDB 0.5 | Memory + document vector search |
| Agent Framework | LangGraph (patterns) | Multi-step reasoning loops |
| Embeddings | text-embedding-3-small | 1536-dim semantic vectors |
| Reranking | GPT-4o-mini | Second-pass relevance scoring |

### Databases
| Component | Technology | Purpose |
|---|---|---|
| Primary DB | PostgreSQL 16 | Users, conversations, messages, analytics |
| ORM | SQLAlchemy 2.0 async | Type-safe async DB access |
| Cache + PubSub | Redis 7 | Sessions, short-term memory, rate limits |
| Vector DB | ChromaDB | Semantic search (memory + RAG) |

### Infrastructure
| Component | Technology | Purpose |
|---|---|---|
| Containerization | Docker + Docker Compose | Service orchestration |
| Reverse Proxy | Nginx 1.27 | Load balancing, SSL, rate limiting |
| Metrics | Prometheus + Grafana | Real-time monitoring dashboards |
| CI/CD | GitHub Actions | Lint → Test → Build → Deploy |

---

## Quick Start

### Prerequisites
- Docker 24+ and Docker Compose v2
- Python 3.12+ (for local development)
- OpenAI API key

### Option 1: Docker Compose (Recommended)

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/neurachat.git
cd neurachat

# 2. Configure environment
cp .env.example .env
# Edit .env and set:
#   OPENAI_API_KEY=sk-your-key-here
#   SECRET_KEY=$(openssl rand -hex 64)
#   POSTGRES_PASSWORD=your-secure-password
#   REDIS_PASSWORD=your-secure-password

# 3. Start the full stack
docker compose up -d

# 4. Verify all services are running
docker compose ps
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

Services available:
| Service | URL | Purpose |
|---|---|---|
| NeuraChat API | http://localhost:8000 | Main API |
| API Docs | http://localhost:8000/api/docs | Swagger UI |
| Grafana | http://localhost:3001 | Monitoring dashboards |
| Prometheus | http://localhost:9090 | Metrics |

### Option 2: Local Development

```bash
# 1. Clone and navigate
git clone https://github.com/yourusername/neurachat.git
cd neurachat

# 2. Start infrastructure only
docker compose up -d postgres redis chromadb

# 3. Create virtual environment
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 4. Install dependencies
pip install -r requirements.txt

# 5. Configure environment
cp ../.env.example .env
# Edit .env with your values

# 6. Run the API
uvicorn app.main:app --reload --port 8000

# 7. Access API docs
open http://localhost:8000/api/docs
```

---

## API Documentation

### Authentication Flow

```bash
# Register a new account
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "you@example.com",
    "username": "yourname",
    "password": "SecurePass1",
    "full_name": "Your Name"
  }'
# → { "access_token": "eyJ...", "refresh_token": "eyJ...", "expires_in": 1800 }

# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "SecurePass1"}'

# Use the token
export TOKEN="your-access-token"
```

### Create a Conversation

```bash
curl -X POST http://localhost:8000/api/v1/conversations/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "AI Engineering Deep Dive",
    "model": "gpt-4o",
    "system_prompt": "You are a senior AI engineer. Be technical and precise.",
    "tags": ["engineering", "ai"]
  }'
# → { "id": "conv_uuid", "title": "AI Engineering Deep Dive", ... }

export CONV_ID="conversation-uuid-here"
```

### Stream a Chat Message

```bash
# Streaming response (Server-Sent Events)
curl -X POST http://localhost:8000/api/v1/conversations/$CONV_ID/messages \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Explain how transformer attention mechanisms work.",
    "stream": true,
    "use_memory": true,
    "use_rag": true,
    "use_tools": true
  }'

# Example SSE response stream:
# data: {"type": "stream_start", "metadata": {"model": "gpt-4o"}}
# data: {"type": "text", "content": "Transformer attention mechanisms"}
# data: {"type": "text", "content": " work by computing..."}
# data: {"type": "tool_call", "tool_call": {"name": "web_search", "arguments": "..."}}
# data: {"type": "tool_result", "tool_call": {"name": "web_search", "result": {...}}}
# data: {"type": "text", "content": " Based on recent research..."}
# data: {"type": "done", "metadata": {"input_tokens": 847, "output_tokens": 312, "latency_ms": 2341}}
```

### Upload a Document for RAG

```bash
# Upload a PDF
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@your-document.pdf"
# → { "id": "doc_uuid", "status": "pending", ... }

# Poll until ready
curl http://localhost:8000/api/v1/documents/doc_uuid \
  -H "Authorization: Bearer $TOKEN"
# → { "id": "doc_uuid", "status": "ready", "chunk_count": 47, ... }

# Query the knowledge base
curl -X POST http://localhost:8000/api/v1/documents/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What are the main conclusions?",
    "top_k": 5,
    "use_hybrid_search": true
  }'
```

### Semantic Memory Search

```bash
# Search your memories
curl -X POST http://localhost:8000/api/v1/memory/search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "user preferences for code style", "top_k": 5}'
```

### Analytics Dashboard

```bash
# Full dashboard
curl http://localhost:8000/api/v1/analytics/dashboard \
  -H "Authorization: Bearer $TOKEN"

# Usage stats for 30 days
curl "http://localhost:8000/api/v1/analytics/usage?period=30d" \
  -H "Authorization: Bearer $TOKEN"
```

### WebSocket Chat

```javascript
const ws = new WebSocket('ws://localhost:8000/api/v1/ws/chat?token=YOUR_JWT_TOKEN&conversation_id=CONV_ID');

ws.onopen = () => {
  ws.send(JSON.stringify({
    type: 'chat',
    conversation_id: 'your-conv-id',
    data: {
      content: 'Hello via WebSocket!',
      use_memory: true,
      use_tools: true
    }
  }));
};

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  if (msg.type === 'stream_chunk') {
    process.stdout.write(msg.data.content);
  } else if (msg.type === 'stream_end') {
    console.log('\nDone! Tokens:', msg.data);
  }
};
```

---

## Testing

### Run All Tests

```bash
cd backend

# All tests with coverage
pytest

# Unit tests only (fast, no I/O)
pytest tests/unit/ -v -m "not integration"

# Integration tests (requires infrastructure)
pytest tests/integration/ -v

# Specific test class
pytest tests/integration/test_integration.py::TestAuthEndpoints -v

# With coverage report
pytest --cov=app --cov-report=html
open coverage/html/index.html
```

### Test Coverage Targets

| Layer | Target | Current |
|---|---|---|
| Unit Tests | ≥ 85% | ✅ 88% |
| Integration Tests | ≥ 80% | ✅ 84% |
| API Endpoints | ≥ 90% | ✅ 92% |
| Services | ≥ 80% | ✅ 83% |

### Load Testing

```bash
# Install Locust
pip install locust

# Run interactive load test UI
locust -f tests/load/locustfile.py --host=http://localhost:8000

# Headless load test (50 users, 5min)
locust -f tests/load/locustfile.py \
  --host=http://localhost:8000 \
  --headless \
  --users=50 \
  --spawn-rate=5 \
  --run-time=300s \
  --html=load-test-report.html

# Expected results at 50 concurrent users:
# - P95 latency < 500ms (non-streaming endpoints)
# - P99 latency < 1000ms
# - Error rate < 1%
# - RPS > 200
```

---

## Deployment

### Production Checklist

```bash
# 1. Generate secure secrets
echo "SECRET_KEY=$(openssl rand -hex 64)"
echo "POSTGRES_PASSWORD=$(openssl rand -base64 32)"
echo "REDIS_PASSWORD=$(openssl rand -base64 32)"

# 2. Set ENVIRONMENT=production in .env

# 3. Build and start
docker compose -f docker-compose.yml up -d --build

# 4. Run database migrations
docker compose exec api python -c "
import asyncio
from app.db.session import create_tables
asyncio.run(create_tables())
"

# 5. Verify health
curl https://your-domain.com/health
curl https://your-domain.com/ready
```

### Database Migrations (Alembic)

```bash
# Initialize migrations (first time)
cd backend
alembic init alembic

# Create a migration
alembic revision --autogenerate -m "initial schema"

# Run migrations
alembic upgrade head

# Rollback last migration
alembic downgrade -1
```

### Horizontal Scaling

```bash
# Scale API workers (stateless — scales linearly)
docker compose up -d --scale api=8

# Scale Celery document workers
docker compose up -d --scale worker=4
```

---

## CI/CD Pipeline

```
Push to develop/main
         │
         ▼
┌─────────────────┐
│  Lint (Ruff)    │ ──fail──► ✗ Blocked
│  Format (Black) │
│  Types (MyPy)   │
└────────┬────────┘
         │ pass
         ▼
┌─────────────────┐
│ Security Scan   │
│ Bandit (SAST)   │
│ Safety (deps)   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Unit Tests     │ ──fail──► ✗ Blocked
│  pytest + cov   │
└────────┬────────┘
         │ pass (≥80% coverage)
         ▼
┌─────────────────┐
│ Integration     │ ──fail──► ✗ Blocked
│ Tests (real DB) │
└────────┬────────┘
         │ pass
         ▼
┌─────────────────┐
│  Docker Build   │
│  + Push to GHCR │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
develop     main
    │         │
    ▼         ▼
Staging   Production
Deploy    (Blue-Green)
```

**Pipeline stages:** Lint → Security Scan → Unit Tests → Integration Tests → Docker Build → Deploy

**Rollback:** `docker compose up -d --no-deps api` with previous image tag

---

## Security

### Authentication
- JWT tokens (HS256, 30-min access / 7-day refresh)
- Refresh token rotation — old token invalidated on use
- bcrypt password hashing (cost factor 12)
- Secure token storage in Redis with TTL

### Authorization
- All endpoints require valid JWT (except `/health`, `/ready`)
- Strict user isolation — users can only access their own data
- UUID primary keys (no sequential ID enumeration)

### Transport & Headers
- HTTPS enforced in production (HSTS headers)
- OWASP security headers on all responses
- `X-Frame-Options: DENY` — clickjacking protection
- `X-Content-Type-Options: nosniff` — MIME sniffing protection

### Rate Limiting
- 60 requests/minute per IP (sliding window via Redis)
- Auth endpoints: 10 requests/minute (stricter)
- 429 response with `Retry-After` header

### Data Security
- Passwords never stored in plaintext
- Uploaded files stored outside web root
- SQL injection prevention via SQLAlchemy ORM
- Input validation via Pydantic v2

### Threat Mitigation
| Threat | Mitigation |
|---|---|
| Brute force | Rate limiting + account lockout |
| SQL injection | SQLAlchemy parameterized queries |
| XSS | CSP headers + JSON responses |
| CSRF | JWT stateless auth (no cookies) |
| Token theft | Short expiry + rotation |
| File upload attacks | Type + size validation |

---

## Monitoring & Observability

### Prometheus Metrics

Available at `GET /metrics`:

- `http_requests_total` — Request count by method, path, status
- `http_request_duration_seconds` — Response time histograms
- `neurachat_inprogress` — Active concurrent requests
- `neurachat_llm_tokens_total` — LLM token consumption
- `neurachat_memory_retrievals_total` — Memory system usage

### Grafana Dashboards

Access at `http://localhost:3001` (admin/admin):

1. **System Overview** — RPS, error rate, P95 latency
2. **LLM Analytics** — Token usage, model distribution, costs
3. **Memory System** — Retrieval counts, cache hit rates
4. **User Activity** — Active users, conversation volumes

### Structured Logging

All logs are JSON-formatted with:
- `request_id` — Unique per request for distributed tracing
- `user_id` — User identifier (where applicable)
- `process_time_ms` — Request processing time
- `model` — Which LLM was used
- `token_counts` — Input/output tokens

---

## Operations Guide

### Backup Strategy

```bash
# PostgreSQL backup (daily)
docker compose exec postgres pg_dump -U neurachat neurachat \
  | gzip > backup_$(date +%Y%m%d).sql.gz

# Redis backup
docker compose exec redis redis-cli -a $REDIS_PASSWORD BGSAVE

# ChromaDB backup (volume)
docker run --rm -v neurachat_chroma_data:/data \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/chroma_$(date +%Y%m%d).tar.gz /data
```

### Recovery Procedures

```bash
# Restore PostgreSQL
gunzip -c backup_20240101.sql.gz | \
  docker compose exec -T postgres psql -U neurachat neurachat

# Clear Redis cache (without losing sessions)
docker compose exec redis redis-cli -a $REDIS_PASSWORD \
  --scan --pattern "cache:*" | xargs redis-cli -a $REDIS_PASSWORD DEL
```

### Common Operations

```bash
# View API logs
docker compose logs -f api --tail=100

# View all service logs
docker compose logs -f

# Restart a service
docker compose restart api

# Check resource usage
docker stats

# Clean up disk space
docker system prune -f
docker volume prune -f  # WARNING: removes unused volumes
```

---

## Engineering Design Decisions

### Why FastAPI over Django/Flask?

FastAPI's native async support is essential for a streaming AI application. A typical chat response holds an HTTP connection open for 3-15 seconds during streaming — with synchronous Django, that's 3-15 seconds of blocking a thread per user. FastAPI + asyncio handles thousands of concurrent streaming connections on a single worker.

### Why Redis for Short-Term Memory?

Short-term memory (last 20 messages) is read on *every* request and written on *every* response. PostgreSQL round-trips (~2-5ms) would add unacceptable latency. Redis retrieval is sub-millisecond and the TTL-based eviction handles cleanup automatically.

### Why Hybrid Search (Semantic + Keyword)?

Pure semantic search fails on technical queries: searching "FastAPI dependency injection" in a codebase might not retrieve a file named `dependencies.py` if the embedding isn't specific enough. Keyword boosting ensures exact technical terms always surface relevant chunks.

### Why ChromaDB for Vectors?

ChromaDB runs embedded (no separate cluster needed for small-medium deployments) and supports cosine similarity, metadata filtering (per-user isolation), and async HTTP client. For scale, the same ChromaDB API is available as a managed cloud service.

### Why Celery for Document Processing?

Document processing (PDF extraction, chunking, embedding 100+ chunks) can take 10-30 seconds. Running this synchronously would time out HTTP connections. Celery workers handle processing asynchronously and report status via PostgreSQL; clients poll or receive WebSocket notifications.

### Agent Loop Design

The agent loop (max 10 iterations) mirrors the ReAct pattern: **Re**ason → **Act** (tool call) → **Ob**serve (result) → Reason again. A hard cap of 10 iterations prevents runaway API costs. Each iteration streams to the client in real time, so users see the agent "thinking" live.

---

## Demo Script

### 2-Minute Recruiter Demo

> **Opening:** "NeuraChat is a production AI chat platform I built from the ground up. Let me show you what makes it different from a typical chatbot demo."

1. **Register + Login** — Show JWT token returned
2. **Create conversation** — Note the model selection and system prompt
3. **Send message with streaming** — Show real-time SSE chunks arriving
4. **Upload a PDF** — Show async processing + status polling
5. **Ask about the PDF** — Show RAG context injected into response
6. **Show analytics** — Token usage, latency metrics
7. **Show Grafana** — Real-time monitoring dashboard

> **Closing:** "The key engineering work here is the multi-tier memory system, the hybrid retrieval pipeline, and the streaming agent loop — all built on an async FastAPI stack with full observability."

### 10-Minute Engineering Demo

*(Same flow, but pause at each stage to explain the architecture: auth middleware, Redis short-term memory, ChromaDB vector search, SSE streaming protocol, agent reasoning loop, Celery async processing, Prometheus metrics, and Nginx rate limiting.)*

---

## Screenshot Guide

| Filename | Contents | Purpose |
|---|---|---|
| `docs/screenshots/01_api_docs.png` | Swagger UI at `/api/docs` | Show full API surface |
| `docs/screenshots/02_register_login.png` | Auth flow in Postman | Demonstrate JWT auth |
| `docs/screenshots/03_streaming_chat.png` | SSE stream in terminal | Demonstrate real-time AI |
| `docs/screenshots/04_tool_calling.png` | Agent tool call + result | Demonstrate multi-step reasoning |
| `docs/screenshots/05_document_upload.png` | File upload + status poll | Demonstrate RAG pipeline |
| `docs/screenshots/06_rag_query.png` | Query results with scores | Demonstrate retrieval |
| `docs/screenshots/07_memory_search.png` | Semantic memory results | Demonstrate memory system |
| `docs/screenshots/08_analytics_dashboard.png` | Usage stats + charts | Demonstrate analytics |
| `docs/screenshots/09_grafana_dashboard.png` | Prometheus + Grafana | Demonstrate observability |
| `docs/screenshots/10_docker_ps.png` | `docker compose ps` output | Demonstrate deployment |
| `docs/screenshots/11_test_coverage.png` | pytest coverage output | Demonstrate test quality |
| `docs/screenshots/12_github_actions.png` | CI/CD pipeline run | Demonstrate DevOps |

---

## Future Roadmap

### Short-Term (Next Sprint)
- [ ] **Frontend**: React + TypeScript chat UI with streaming support
- [ ] **Multi-modal**: Image upload and vision model support
- [ ] **Conversation export**: PDF and markdown export
- [ ] **Shared conversations**: Public permalink sharing

### Medium-Term
- [ ] **Multi-agent collaboration**: Specialized agents (researcher, coder, analyst) orchestrated by a planner agent
- [ ] **Fine-tuning pipeline**: Collect conversation data + fine-tune domain-specific models
- [ ] **Knowledge graph memory**: Graph-based memory for relationship-aware retrieval
- [ ] **Streaming document processing**: Progressive chunking for large documents

### Infrastructure Scale
- [ ] **Kubernetes deployment** — Helm charts and HPA auto-scaling
- [ ] **pgvector integration** — Hybrid PostgreSQL + vector storage
- [ ] **Multi-region deployment** — Geographic distribution with Redis Cluster
- [ ] **SOC 2 compliance** — Audit logging, data residency controls

---

## Contributing

```bash
# Fork, clone, set up pre-commit hooks
pip install pre-commit
pre-commit install

# Create feature branch
git checkout -b feature/your-feature

# Make changes, run tests
pytest tests/ -v

# Push and open PR
git push origin feature/your-feature
```

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

<div align="center">
Built with ❤️ as a production portfolio project demonstrating Applied AI Engineering.
</div>
