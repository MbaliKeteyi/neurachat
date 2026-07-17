# NeuraChat Demo Scripts

---

## RECRUITER DEMO — 2 Minutes

### Script

---

**[00:00 — Opening]**

> "I want to show you NeuraChat — a production-grade AI assistant platform I built from scratch. This is not a tutorial chatbot. This is the kind of system you'd build at a funded AI startup."

*Screen: Project README or GitHub repo*

---

**[00:15 — System Overview]**

> "The system runs 9 Docker services: FastAPI handling API + WebSocket, PostgreSQL for persistence, Redis for sessions and short-term memory, ChromaDB as the vector database, Nginx as the reverse proxy, Celery for background jobs, and Prometheus + Grafana for observability."

*Screen: `docker compose ps` showing all services healthy*

```bash
docker compose ps
```

---

**[00:30 — Register + Authenticate]**

> "Let's start fresh. I'll register an account and get back a JWT token immediately."

*Screen: Terminal or Postman*

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@neurachat.ai","username":"demo","password":"Demo12345"}'
```

> "Access token, refresh token, 30-minute expiry with rotation — standard JWT auth."

---

**[00:45 — Create Conversation + Stream Response]**

> "I'll create a conversation and send a message. Watch this — it streams back in real time."

```bash
# Create conversation
CONV=$(curl -s -X POST http://localhost:8000/api/v1/conversations/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"Tech Demo","model":"gpt-4o"}' | jq -r '.id')

# Send message — watch SSE stream
curl -N http://localhost:8000/api/v1/conversations/$CONV/messages/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"What is RAG and how does it work?","stream":true,"use_tools":true}'
```

> "See the `stream_start`, then each `text` chunk, then `done` with token counts. That's Server-Sent Events — the same protocol used by ChatGPT."

---

**[01:10 — Upload Document + RAG Query]**

> "Now I'll upload a PDF. The system processes it asynchronously, chunks it, generates embeddings, and indexes it in ChromaDB."

```bash
# Upload
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@research-paper.pdf"

# Query the knowledge base
curl -X POST http://localhost:8000/api/v1/documents/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"main conclusions of the paper","top_k":3}'
```

> "Look at the similarity scores — 0.87, 0.81, 0.79. That's hybrid search: semantic vectors plus keyword boosting, with an optional LLM reranking pass."

---

**[01:35 — Analytics + Monitoring]**

> "Every token is tracked. Here's my usage dashboard."

```bash
curl http://localhost:8000/api/v1/analytics/dashboard \
  -H "Authorization: Bearer $TOKEN" | jq '.summary'
```

> "And in Grafana you can see request rates, P95 latency, and token consumption in real time."

*Screen: Switch to Grafana at http://localhost:3001*

---

**[01:50 — Close]**

> "To summarize what you're seeing: JWT auth, streaming SSE, 3-tier memory system, RAG with hybrid retrieval, a multi-step agent with tool calling, full token analytics, and production observability — all in one deployable stack. Questions?"

---

---

## TECHNICAL ENGINEERING DEMO — 10 Minutes

### Script

---

**[00:00 — Context + Problem Statement]**

> "Let me walk through the engineering decisions behind NeuraChat. Most AI demos are one-shot: you send a message, you get a response. NeuraChat solves three harder problems: memory that persists across sessions, knowledge retrieval from user documents, and multi-step reasoning with real tools."

*Screen: Architecture diagram from docs/architecture/DIAGRAMS.md*

---

**[00:45 — Architecture Walkthrough]**

> "The request path looks like this: Browser → Nginx (rate limiting, SSL) → FastAPI (4 workers) → Services (memory, RAG, agent) → Storage (Postgres, Redis, Chroma). Nothing in the API layer holds state, so scaling is just `docker compose scale api=16`."

*Walk through the Mermaid sequence diagram showing a full request lifecycle*

---

**[01:30 — Auth + Security Layer]**

> "Authentication uses JWT with refresh token rotation. The access token is 30 minutes, refresh is 7 days. On each refresh, the old token is invalidated — this prevents token reuse after logout. Passwords are bcrypt with 12 rounds."

```python
# core/security.py — show the token creation
def create_access_token(subject, expires_delta=None, extra_claims=None):
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=30))
    payload = {"sub": str(subject), "exp": expire, "jti": str(uuid.uuid4()), "type": "access"}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
```

> "Notice the `jti` claim — a unique ID per token. This enables future token blacklisting without storing all issued tokens."

*Run auth endpoints, show token decode*

---

**[02:30 — 3-Tier Memory System]**

> "This is the part I'm most proud of. Memory works in three layers."

*Open `services/memory/memory_service.py`*

> "Layer 1: Short-term. Redis hash, last 20 messages, sub-millisecond retrieval. Window slides — when you hit 20 messages, we trigger background summarization."

> "Layer 2: Long-term. PostgreSQL + ChromaDB. When summarization fires, we hit GPT-4o-mini to generate a summary AND extract key facts. Both get embedded and stored in ChromaDB."

> "Layer 3: Retrieval. On each incoming query, we do cosine similarity search in ChromaDB, fetch full records from Postgres, then re-rank: `score = 0.7 * semantic_similarity + 0.3 * importance_score`. High-importance memories surface even if not perfectly semantically similar."

```python
# Retrieval re-ranking
ranked = []
for memory in memories:
    semantic_score = score_map.get(str(memory.id), 0.0)
    combined_score = (0.7 * semantic_score) + (0.3 * memory.importance_score)
    ranked.append((memory, combined_score))
ranked.sort(key=lambda x: x[1], reverse=True)
```

*Demo: Send 10 messages, search memories, show retrieved results*

---

**[04:00 — RAG Pipeline]**

> "Documents go through a 5-stage pipeline: parse → chunk → embed → index → retrieve."

*Open `services/rag/rag_service.py`*

> "Chunking is recursive: we try to split on double newlines first, then single newlines, then periods, then spaces. This preserves paragraph and sentence boundaries, which matters for embedding quality."

> "Hybrid search is the key insight. Pure semantic search fails on technical queries: 'FastAPI dependency injection' might not retrieve `dependencies.py` if the embedding isn't specific enough. We boost chunks where query terms appear literally."

```python
# Hybrid scoring
for result in results:
    content_lower = result["content"].lower()
    term_matches = sum(1 for term in query_terms if term in content_lower)
    keyword_boost = term_matches / max(len(query_terms), 1) * 0.15
    result["hybrid_score"] = result["score"] + keyword_boost
```

*Upload a PDF, poll status, run a query, show similarity scores*

---

**[05:30 — Agent System + Tool Calling]**

> "The agent implements the ReAct pattern: Reason → Act (tool call) → Observe (result) → Reason again. The loop runs for up to 10 iterations."

*Open `services/agent/agent_service.py`*

> "Tool calls stream in real time. You see the tool invocation, then the result, then the next reasoning step. The tool registry is extensible — adding a new tool is one method with no framework changes."

> "Concurrent tool execution via `asyncio.gather` — if the agent calls three tools in one turn, they run in parallel, not sequentially."

```python
# Concurrent tool execution
tool_tasks = [self._execute_tool(tc, tool_context, db) for tc in pending_tool_calls]
tool_results = await asyncio.gather(*tool_tasks, return_exceptions=True)
```

*Demo: Ask a question that triggers web_search + save_to_memory in sequence*

---

**[07:00 — Testing Strategy]**

> "87% test coverage across unit and integration tests. Let me show the structure."

```bash
pytest tests/unit/ -v               # Pure unit tests — no I/O, fast
pytest tests/integration/ -v        # Real SQLite + mocked external services
locust -f tests/load/locustfile.py  # Load tests at 50+ concurrent users
```

> "The conftest uses SQLite for tests — no PostgreSQL needed in CI. ChromaDB and Redis are mocked with AsyncMock. This keeps the test suite fast: full suite in under 30 seconds."

*Run `pytest tests/unit/ -v` live*

---

**[08:15 — CI/CD Pipeline]**

*Open `.github/workflows/ci-cd.yml`*

> "Five stages: Lint (Ruff + Black), Security scan (Bandit SAST + Safety dependency scan), Unit tests, Integration tests with real services, Docker build + push to GHCR. Main branch triggers blue-green production deploy."

> "The integration test stage spins up real Postgres and Redis via GitHub Actions services, so we're testing against the actual database driver, not mocks."

---

**[09:00 — Observability]**

*Open Grafana at http://localhost:3001*

> "Prometheus metrics are scraped from the `/metrics` endpoint via prometheus-fastapi-instrumentator. You get request rate, error rate, latency histograms, and in-progress requests out of the box. I've added custom metrics for LLM token consumption."

> "The Nginx access logs include upstream response time — useful for separating API processing time from LLM streaming time."

---

**[09:45 — Close + Discussion]**

> "The core engineering value here: a full async Python stack, multi-tier memory with semantic retrieval, hybrid RAG with reranking, a streaming agent loop, and production-grade infrastructure — all composable and independently scalable. I'm happy to dig into any part of this."

---

## Recording Plan

### Screens to Capture

| Timestamp | Screen | Action | What to Show |
|---|---|---|---|
| 0:00 | Terminal | `docker compose ps` | All 9 services healthy |
| 0:20 | Terminal | `curl register` | JSON token response |
| 0:40 | Terminal | `curl stream message` | SSE chunks appearing in real time |
| 1:00 | Terminal | `curl upload PDF` | Processing status |
| 1:20 | Terminal | `curl query documents` | Similarity scores |
| 1:40 | Grafana | Dashboard overview | Metrics panel with charts |
| 2:00 | Swagger UI | `/api/docs` | Full API surface |
| 2:20 | GitHub Actions | CI pipeline | Green checks on all stages |
| 2:40 | Terminal | `pytest -v` | Test results + coverage % |
| 3:00 | VS Code | `memory_service.py` | Re-ranking algorithm |
| 3:20 | VS Code | `agent_service.py` | Agent loop and tool registry |
| 3:40 | VS Code | `rag_service.py` | Hybrid search code |

### Technical Recording Tips
- Use `--tail -f` on docker logs during demo to show live activity
- Use `jq` to format JSON responses cleanly
- Pre-upload a PDF so document processing is instant during demo
- Record at 1920x1080 with large terminal font (18pt minimum)
