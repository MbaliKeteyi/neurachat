# NeuraChat Architecture Diagrams
# All diagrams in Mermaid + PlantUML source

---

## 1. System Architecture (Mermaid)

```mermaid
C4Context
    title NeuraChat — System Context

    Person(user, "User", "Developer, knowledge worker, or end user")
    System(neurachat, "NeuraChat Platform", "Real-time AI chat with memory, RAG, and tool calling")
    System_Ext(openai, "OpenAI API", "LLM completions and embeddings")
    System_Ext(search, "Search APIs", "Web search tool integration (Tavily/SerpAPI)")

    Rel(user, neurachat, "Chat, upload documents, search memories", "HTTPS / WSS")
    Rel(neurachat, openai, "LLM completions, embeddings", "HTTPS")
    Rel(neurachat, search, "Web search tool calls", "HTTPS")
```

---

## 2. Container Architecture (Mermaid C4)

```mermaid
C4Container
    title NeuraChat — Container Diagram

    Person(user, "User")

    Container_Boundary(platform, "NeuraChat Platform") {
        Container(nginx, "Nginx", "Reverse Proxy", "SSL termination, rate limiting, WebSocket upgrade")
        Container(api, "FastAPI", "Python 3.12", "REST API, SSE streaming, WebSocket handler")
        Container(worker, "Celery Worker", "Python 3.12", "Async document processing, background tasks")
        ContainerDb(postgres, "PostgreSQL 16", "Relational DB", "Users, conversations, messages, analytics")
        ContainerDb(redis, "Redis 7", "In-memory store", "Cache, sessions, pub/sub, rate limiting")
        ContainerDb(chroma, "ChromaDB", "Vector DB", "Memory embeddings, document chunk embeddings")
        Container(prometheus, "Prometheus", "Metrics", "Time-series metrics collection")
        Container(grafana, "Grafana", "Dashboards", "Real-time monitoring visualization")
    }

    System_Ext(openai, "OpenAI API")

    Rel(user, nginx, "HTTPS / WSS")
    Rel(nginx, api, "HTTP / WS proxy")
    Rel(api, postgres, "SQLAlchemy async")
    Rel(api, redis, "aioredis")
    Rel(api, chroma, "HTTP client")
    Rel(api, openai, "HTTPS")
    Rel(worker, postgres, "SQLAlchemy async")
    Rel(worker, chroma, "HTTP client")
    Rel(worker, openai, "HTTPS")
    Rel(api, prometheus, "Metrics scrape")
    Rel(prometheus, grafana, "Query")
```

---

## 3. Memory System Architecture (Mermaid)

```mermaid
flowchart TB
    subgraph Input["Incoming Query"]
        Q[User Message]
    end

    subgraph STM["Short-Term Memory (Redis)"]
        direction LR
        R1[Message N-19]
        R2[Message N-18]
        R3[...]
        R4[Message N-1]
        R1 --> R2 --> R3 --> R4
    end

    subgraph LTM["Long-Term Memory (PostgreSQL + ChromaDB)"]
        direction TB
        PG[(PostgreSQL<br/>Memory Records)]
        CV[(ChromaDB<br/>Vector Index)]
        PG <--> CV
    end

    subgraph Retrieval["Retrieval & Ranking"]
        VS[Vector Similarity Search]
        IR[Importance Re-ranking]
        VS --> IR
    end

    subgraph Context["Context Assembly"]
        SP[System Prompt Builder]
    end

    subgraph Output["LLM Input"]
        LLM[Chat Completion API]
    end

    Q --> STM
    Q --> VS
    LTM --> VS
    STM --> SP
    IR --> SP
    SP --> LLM

    subgraph Background["Background: Auto-Summarization"]
        SUM[LLM Summarizer]
        FACTS[Fact Extractor]
        STORE[Save to LTM]
        SUM --> FACTS --> STORE
    end

    STM -. "threshold reached" .-> SUM
```

---

## 4. RAG Pipeline (Mermaid)

```mermaid
flowchart LR
    subgraph Ingestion["Document Ingestion (Async)"]
        UP[File Upload<br/>PDF·TXT·DOCX·CSV]
        PARSE[Document Parser<br/>PyMuPDF / python-docx]
        CHUNK[Recursive Chunker<br/>512 tokens / 64 overlap]
        EMBED[Batch Embeddings<br/>text-embedding-3-small]
        IDX[ChromaDB Index<br/>+ PostgreSQL chunks]
        UP --> PARSE --> CHUNK --> EMBED --> IDX
    end

    subgraph Retrieval["Hybrid Retrieval"]
        QUERY[User Query]
        SEM[Semantic Search<br/>Cosine Similarity]
        KW[Keyword Boost<br/>BM25-style]
        MERGE[Score Merge<br/>0.7·semantic + 0.3·keyword]
        RERANK[LLM Reranker<br/>GPT-4o-mini]
        CTX[Context Strings<br/>for Prompt]

        QUERY --> SEM
        QUERY --> KW
        SEM --> MERGE
        KW --> MERGE
        MERGE --> RERANK --> CTX
    end

    IDX --> SEM
```

---

## 5. Agent Reasoning Loop (Mermaid)

```mermaid
stateDiagram-v2
    [*] --> BuildContext : User sends message

    BuildContext --> AssemblePrompt : Memory + RAG retrieved
    AssemblePrompt --> LLMCall : System prompt built

    LLMCall --> StreamText : Content generated
    LLMCall --> ToolCall : Tool invoked

    StreamText --> CheckFinish
    ToolCall --> ExecuteTool : Dispatch to registry

    ExecuteTool --> AddToolResult : Result obtained
    AddToolResult --> LLMCall : Continue reasoning

    CheckFinish --> [*] : finish_reason = stop
    CheckFinish --> LLMCall : finish_reason = tool_calls
    CheckFinish --> [*] : max_iterations reached

    state ExecuteTool {
        [*] --> Dispatch
        Dispatch --> web_search
        Dispatch --> calculate
        Dispatch --> get_datetime
        Dispatch --> save_memory
        Dispatch --> summarize_doc
        Dispatch --> analyze_sentiment
    }
```

---

## 6. Authentication Flow (Mermaid Sequence)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant R as Redis

    Note over C,R: Registration
    C->>API: POST /auth/register {email, password}
    API->>API: bcrypt hash password
    API->>DB: INSERT user
    API->>API: Create access + refresh tokens
    API->>R: SET refresh_token:{user_id} = token (TTL 7d)
    API-->>C: {access_token, refresh_token}

    Note over C,R: Authenticated Request
    C->>API: GET /conversations (Bearer token)
    API->>API: Decode + validate JWT
    API->>DB: SELECT conversations WHERE user_id=?
    API-->>C: [conversations...]

    Note over C,R: Token Refresh
    C->>API: POST /auth/refresh {refresh_token}
    API->>R: GET refresh_token:{user_id}
    R-->>API: stored_token
    API->>API: Compare tokens (rotation check)
    API->>API: Create new access + refresh tokens
    API->>R: SET refresh_token:{user_id} = new_token
    API-->>C: {new_access_token, new_refresh_token}

    Note over C,R: Logout
    C->>API: POST /auth/logout
    API->>R: DEL refresh_token:{user_id}
    API-->>C: 204 No Content
```

---

## 7. WebSocket Architecture (Mermaid)

```mermaid
flowchart TB
    subgraph Clients
        C1[Browser Tab 1]
        C2[Browser Tab 2]
        C3[Mobile App]
    end

    subgraph API_Workers["FastAPI Workers (4x)"]
        W1[Worker 1<br/>ConnectionManager]
        W2[Worker 2<br/>ConnectionManager]
        W3[Worker 3<br/>ConnectionManager]
        W4[Worker 4<br/>ConnectionManager]
    end

    subgraph Redis_PubSub["Redis Pub/Sub"]
        CH1[Channel: ws:user:123]
        CH2[Channel: ws:conv:abc]
    end

    C1 --> W1
    C2 --> W1
    C3 --> W3

    W1 <--> CH1
    W2 <--> CH1
    W3 <--> CH1
    W4 <--> CH2

    Note1[If user_123 is on Worker 2<br/>but message arrives at Worker 1,<br/>Redis Pub/Sub broadcasts it<br/>across all workers]
```

---

## 8. PlantUML — Full Component Diagram

```plantuml
@startuml NeuraChat_Components
!theme aws-orange
skinparam componentStyle rectangle

title NeuraChat — Full Component Diagram

package "Client Layer" {
    [Web Browser] as WEB
    [Mobile App] as MOB
    [CLI / SDK] as CLI
}

package "Edge Layer" {
    [Nginx Reverse Proxy] as NGINX
    note right of NGINX
        - SSL Termination
        - Rate Limiting (60 req/min)
        - WebSocket Upgrade
        - SSE Passthrough (no buffering)
    end note
}

package "API Layer (FastAPI)" {
    [Auth Router] as AUTH
    [Conversations Router] as CONV
    [Messages Router\n(SSE Streaming)] as MSG
    [Memory Router] as MEMR
    [Documents Router] as DOCR
    [Analytics Router] as ANAL
    [WebSocket Handler] as WSH
}

package "Core Services" {
    [LLM Service\n(OpenAI Compatible)] as LLMS
    [Memory Service\n(3-Tier)] as MEMS
    [RAG Service\n(Hybrid Retrieval)] as RAGS
    [Agent Service\n(Tool Calling)] as AGTS
    [Analytics Service\n(Token Tracking)] as ANAS
}

package "Data Layer" {
    database "PostgreSQL 16" as PG {
        [users]
        [conversations]
        [messages]
        [memories]
        [documents]
        [usage_records]
    }

    database "Redis 7" as REDIS {
        [short_term_memory]
        [sessions]
        [rate_limits]
        [pubsub]
    }

    database "ChromaDB" as CHROMA {
        [conversation_memories]
        [user_documents]
    }
}

package "External APIs" {
    [OpenAI API\n(GPT-4o + Embeddings)] as OAI
}

package "Observability" {
    [Prometheus] as PROM
    [Grafana] as GRAF
}

WEB --> NGINX
MOB --> NGINX
CLI --> NGINX

NGINX --> AUTH
NGINX --> CONV
NGINX --> MSG
NGINX --> MEMR
NGINX --> DOCR
NGINX --> ANAL
NGINX --> WSH

MSG --> LLMS
MSG --> MEMS
MSG --> RAGS
MSG --> AGTS
MSG --> ANAS

LLMS --> OAI
MEMS --> PG
MEMS --> REDIS
MEMS --> CHROMA
RAGS --> CHROMA
RAGS --> PG
AGTS --> LLMS
AGTS --> PG
ANAS --> PG

AUTH --> PG
AUTH --> REDIS

LLMS ..> PROM : metrics
NGINX ..> PROM : metrics
PROM --> GRAF

@enduml
```

---

## 9. PlantUML — Database ERD

```plantuml
@startuml NeuraChat_ERD
!theme plain
skinparam linetype ortho

title NeuraChat — Entity Relationship Diagram

entity "users" as USR {
    * id : UUID <<PK>>
    --
    * email : VARCHAR(255) <<UK>>
    * username : VARCHAR(100)
    * hashed_password : VARCHAR(255)
    full_name : VARCHAR(255)
    avatar_url : VARCHAR(500)
    * role : ENUM('user','admin','moderator')
    * is_active : BOOLEAN
    * is_verified : BOOLEAN
    preferences : JSONB
    last_active_at : TIMESTAMPTZ
    total_tokens_used : BIGINT
    * created_at : TIMESTAMPTZ
    * updated_at : TIMESTAMPTZ
}

entity "api_keys" as KEYS {
    * id : UUID <<PK>>
    --
    * user_id : UUID <<FK>>
    * name : VARCHAR(100)
    * key_hash : VARCHAR(255) <<UK>>
    * key_prefix : VARCHAR(10)
    is_active : BOOLEAN
    expires_at : TIMESTAMPTZ
    last_used_at : TIMESTAMPTZ
    scopes : VARCHAR[]
}

entity "conversations" as CONV {
    * id : UUID <<PK>>
    --
    * user_id : UUID <<FK>>
    title : VARCHAR(500)
    system_prompt : TEXT
    * model : VARCHAR(100)
    * status : ENUM('active','archived','deleted')
    * message_count : INTEGER
    * total_tokens : BIGINT
    * input_tokens : BIGINT
    * output_tokens : BIGINT
    metadata : JSONB
    tags : VARCHAR[]
    is_pinned : BOOLEAN
    last_message_at : TIMESTAMPTZ
}

entity "messages" as MSG {
    * id : UUID <<PK>>
    --
    * conversation_id : UUID <<FK>>
    * role : ENUM('user','assistant','system','tool')
    * content : TEXT
    input_tokens : INTEGER
    output_tokens : INTEGER
    model : VARCHAR(100)
    finish_reason : VARCHAR(50)
    latency_ms : INTEGER
    metadata : JSONB
    is_error : BOOLEAN
    parent_message_id : UUID <<FK self>>
}

entity "tool_calls" as TOOL {
    * id : UUID <<PK>>
    --
    * message_id : UUID <<FK>>
    * tool_name : VARCHAR(100)
    * tool_call_id : VARCHAR(100)
    input_args : JSONB
    output : JSONB
    * status : ENUM
    error_message : TEXT
    execution_time_ms : INTEGER
}

entity "memories" as MEM {
    * id : UUID <<PK>>
    --
    * user_id : UUID <<FK>>
    conversation_id : UUID <<FK>>
    * memory_type : ENUM('short_term','long_term','episodic','semantic','summary')
    * content : TEXT
    summary : TEXT
    chroma_id : VARCHAR(255)
    * importance_score : FLOAT
    access_count : INTEGER
    last_accessed_at : TIMESTAMPTZ
    expires_at : TIMESTAMPTZ
    metadata : JSONB
}

entity "documents" as DOC {
    * id : UUID <<PK>>
    --
    * user_id : UUID <<FK>>
    * filename : VARCHAR(500)
    * original_filename : VARCHAR(500)
    * file_type : VARCHAR(50)
    * file_size : BIGINT
    * file_path : VARCHAR(1000)
    * status : ENUM('pending','processing','ready','failed')
    chunk_count : INTEGER
    error_message : TEXT
    collection_name : VARCHAR(255)
    processing_metadata : JSONB
}

entity "document_chunks" as CHUNK {
    * id : UUID <<PK>>
    --
    * document_id : UUID <<FK>>
    * chunk_index : INTEGER
    * content : TEXT
    chroma_id : VARCHAR(255)
    token_count : INTEGER
    metadata : JSONB
}

entity "usage_records" as USAGE {
    * id : UUID <<PK>>
    --
    * user_id : UUID <<FK>>
    conversation_id : UUID
    message_id : UUID
    * model : VARCHAR(100)
    input_tokens : INTEGER
    output_tokens : INTEGER
    total_tokens : INTEGER
    latency_ms : INTEGER
    cost_usd : FLOAT
    * operation_type : VARCHAR(50)
    * created_at : TIMESTAMPTZ
}

USR ||--o{ CONV : "has"
USR ||--o{ MEM : "has"
USR ||--o{ DOC : "owns"
USR ||--o{ USAGE : "generates"
USR ||--o{ KEYS : "has"
CONV ||--o{ MSG : "contains"
CONV ||--o{ MEM : "generates"
MSG ||--o{ TOOL : "triggers"
MSG }o--|| MSG : "parent"
DOC ||--o{ CHUNK : "split into"

@enduml
```

---

## 10. CI/CD Pipeline (Mermaid Gitgraph)

```mermaid
gitGraph
    commit id: "Initial commit"
    branch develop
    checkout develop
    commit id: "Add auth service"
    commit id: "Add memory system"
    commit id: "Add RAG pipeline"

    branch feature/agent
    checkout feature/agent
    commit id: "Tool registry"
    commit id: "Agent loop"
    commit id: "Tests: agent"

    checkout develop
    merge feature/agent id: "Merge agent feature"
    commit id: "CI: lint + test pass"

    checkout main
    merge develop id: "Release v1.0.0" tag: "v1.0.0"
    commit id: "Deploy to production"
```
