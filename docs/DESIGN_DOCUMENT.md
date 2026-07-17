# NeuraChat Engineering Design Document

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** June 2026

---

## 1. System Goals

### Primary Goals
1. **Real-time streaming** — Sub-200ms time-to-first-token on chat responses
2. **Persistent memory** — Users' conversations inform future sessions across devices
3. **Document grounding** — AI responses can reference user-uploaded knowledge
4. **Production reliability** — 99.9% uptime, graceful degradation, no data loss
5. **Horizontal scalability** — Stateless API workers scale independently of data layer

### Non-Goals (v1.0)
- Multi-tenant SaaS billing (tracked as future roadmap)
- Real-time collaboration (multiple users in one conversation)
- Voice/audio input (text only in v1)
- On-premise LLM hosting (OpenAI API only in v1)

---

## 2. Design Decisions

### 2.1 Streaming Architecture: SSE vs WebSocket

**Decision:** SSE for chat responses, WebSocket for real-time bi-directional communication.

**Rationale:**
- SSE is simpler (unidirectional, HTTP-based, auto-reconnect built-in)
- SSE works through HTTP/2 multiplexing without protocol upgrade
- WebSocket is used for features that genuinely need bi-directional messaging (typing indicators, multi-device sync)
- SSE is sufficient for 90% of the streaming use case (user sends message → receives stream)

**Trade-off:** WebSocket has lower overhead per message but requires connection management complexity. We use both: SSE for the core chat loop, WebSocket for real-time presence and notifications.

### 2.2 Memory Architecture: 3-Tier

**Decision:** Redis (short-term) + PostgreSQL (persistent) + ChromaDB (semantic).

**Rationale:**
- **Redis**: The last 20 messages must be retrieved in <5ms per request. Redis hash retrieval is O(1) at sub-millisecond latency. TTL-based expiry handles cleanup.
- **PostgreSQL**: Memories need ACID guarantees, complex queries (filter by type, importance), and relationships (memory → conversation → user). Relational DB is the right tool.
- **ChromaDB**: Semantic search requires vector operations that PostgreSQL handles poorly. ChromaDB's HNSW index provides cosine similarity at O(log n) query time.

**Trade-off:** 3 databases add operational complexity. The alternative (pgvector) would reduce services but ChromaDB's dedicated vector operations outperform pgvector for large collections. We accept the operational cost for better retrieval quality.

### 2.3 Chunking Strategy

**Decision:** Recursive character-based chunking at 512 tokens with 64-token overlap.

**Rationale:**
- 512 tokens fits comfortably in embedding model context (8192 token max for text-embedding-3-small)
- 64-token overlap (~25%) ensures context across chunk boundaries isn't lost
- Recursive splitting on `\n\n`, `\n`, `. ` preserves semantic boundaries better than hard character splits

**Trade-off:** Overlap increases storage by ~12% but significantly improves retrieval quality at boundaries.

### 2.4 Agent Loop: ReAct Pattern

**Decision:** Implement ReAct (Reason-Act-Observe) with a 10-iteration cap.

**Rationale:**
- ReAct is the most widely validated multi-step reasoning pattern for tool-augmented LLMs
- 10 iterations prevents runaway API costs while allowing complex multi-tool queries
- Each iteration is streamed to the client, providing transparency into agent reasoning

**Trade-off:** Hard iteration cap may cut off very complex queries. Mitigated by tools that can chain sub-tasks.

### 2.5 Async-First Architecture

**Decision:** Full async Python (asyncio, asyncpg, aioredis, chromadb async client).

**Rationale:**
- AI chat is I/O-bound, not CPU-bound: most time is waiting on OpenAI API, DB queries, Redis reads
- asyncio allows a single worker to handle thousands of concurrent streaming connections
- Synchronous alternatives (Flask, Django) would require one thread per connection, capping at ~100-200 concurrent users per worker

**Trade-off:** Async code is harder to debug. We mitigate with structured logging and distributed tracing.

---

## 3. Scalability Considerations

### Stateless API Layer
The FastAPI application holds no in-process state:
- No in-memory caches (Redis)
- No user sessions in memory (Redis)
- No file storage on API nodes (shared volume / S3)

This enables horizontal scaling by simply running more workers:
```
docker compose up -d --scale api=16
```

### Database Scaling

| Service | Scaling Strategy |
|---|---|
| PostgreSQL | Read replicas for analytics queries, connection pooling via PgBouncer |
| Redis | Redis Cluster for memory + Sentinel for HA |
| ChromaDB | Cloud-hosted ChromaDB for production scale (100M+ vectors) |

### Token Budget Management

Each request tracks input + output tokens. For cost control:
- Short-term memory is limited to 20 messages (~4000 tokens context)
- RAG injects max 5 chunks (~2560 tokens)
- Memory injects max 5 memories (~500 tokens)
- Total context budget per request: ~10,000 tokens

### Rate Limiting at Scale

The current Redis sliding window rate limiter is per-node. At scale, this should move to a centralized Redis Cluster to prevent limit bypass across multiple API nodes.

---

## 4. Trade-offs Summary

| Decision | Chosen | Alternative | Reason |
|---|---|---|---|
| LLM provider | OpenAI API | Self-hosted Llama | Quality, reliability, time-to-ship |
| Vector DB | ChromaDB | pgvector, Pinecone | Dedicated vector ops, easy local dev |
| Memory store | Redis | In-process dict | Distributed, persistent, TTL support |
| Auth | JWT | OAuth2/sessions | Stateless, mobile-friendly |
| Streaming | SSE + WS | Long polling | Lower latency, native browser support |
| Document processing | Celery | FastAPI background | Reliable retry, scalable workers |
| ORM | SQLAlchemy async | Tortoise ORM | Maturity, ecosystem, type safety |
| Chunker | Custom recursive | LangChain splitter | Fewer dependencies, full control |

---

## 5. Security Model

### Defense in Depth

```
Layer 1: Network (Nginx rate limiting, IP allowlisting for /metrics)
Layer 2: Transport (HTTPS, HSTS)
Layer 3: Authentication (JWT, bcrypt, token rotation)
Layer 4: Authorization (UUID-keyed user isolation in every query)
Layer 5: Input validation (Pydantic v2 schemas with strict types)
Layer 6: Storage (hashed passwords, no PII in logs)
```

### Data Isolation

Every database query includes `WHERE user_id = ?` to prevent cross-user data access. UUIDs prevent sequential ID enumeration attacks. There are no admin endpoints that bypass user isolation.

---

## 6. Failure Modes

| Failure | Impact | Mitigation |
|---|---|---|
| OpenAI API down | Chat unavailable | Fallback to gpt-4o-mini; 503 response with retry guidance |
| Redis down | No rate limiting, no short-term memory | API continues with degraded memory (PostgreSQL only) |
| ChromaDB down | No semantic search | RAG disabled; memory falls back to recent messages only |
| PostgreSQL down | Full outage | Health check fails; load balancer stops routing traffic |
| Worker down | Document processing paused | Jobs re-queue on restart (Celery persistent broker) |

---

## 7. Performance Targets

| Metric | Target | How Measured |
|---|---|---|
| Time-to-first-token | < 800ms | Prometheus histogram (p95) |
| Non-streaming API p95 | < 200ms | Prometheus histogram |
| WebSocket connect | < 100ms | Client-side measurement |
| Memory retrieval | < 20ms | Custom Redis + Chroma metric |
| Document ingestion | < 30s for 50MB | Celery task timing |
| Concurrent streaming users | 500 per worker | Load test with Locust |
