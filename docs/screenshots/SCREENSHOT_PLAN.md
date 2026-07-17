# NeuraChat Screenshot Package

Organization: `/docs/screenshots/`

---

## Screenshot Inventory

| # | Filename | Contents | Purpose | Instructions |
|---|---|---|---|---|
| 01 | `01_api_docs_swagger.png` | Swagger UI at `/api/docs` showing all endpoint groups | Demonstrates full API surface at a glance | Navigate to http://localhost:8000/api/docs, expand all sections |
| 02 | `02_auth_flow_postman.png` | Register → Login → Token in Postman/Insomnia | Demonstrates JWT authentication | Show request body + response with tokens |
| 03 | `03_streaming_chat_terminal.png` | Terminal showing SSE stream with text chunks appearing | Core streaming feature — shows real-time AI | Use `curl -N` with a complex question, capture the scroll |
| 04 | `04_tool_calling_agent.png` | Agent calling `web_search` then using result | Multi-step reasoning — key differentiator | Ask "What's the latest research on RAG?" which triggers web_search |
| 05 | `05_document_upload_status.png` | Upload response + status poll showing `ready` + chunk_count | RAG pipeline — async processing | Upload a PDF, poll `/documents/{id}` twice |
| 06 | `06_rag_query_results.png` | RAG query response with similarity scores | Hybrid retrieval quality | Show 3 results with scores 0.85+, note `document_name` field |
| 07 | `07_memory_search_results.png` | Memory search results with importance scores | Semantic memory system | After 5+ messages, search memories for a topic |
| 08 | `08_analytics_dashboard.png` | Analytics dashboard JSON response | Token tracking + cost visibility | Pipe to `jq` for clean formatting |
| 09 | `09_grafana_overview.png` | Grafana dashboard — RPS, latency, error rate panels | Production observability | http://localhost:3001, generate some traffic first |
| 10 | `10_grafana_latency.png` | Grafana P95/P99 latency histogram during load test | Performance characteristics | Run `locust` for 2 minutes, then screenshot |
| 11 | `11_docker_compose_ps.png` | `docker compose ps` showing all 9 services healthy | Full stack deployed | All services should show "Up" and healthy |
| 12 | `12_docker_stats.png` | `docker stats` showing resource utilization | Resource efficiency | Run during light load |
| 13 | `13_pytest_coverage.png` | `pytest` output showing all tests passing + coverage % | Test quality — 87% coverage | Run `pytest --cov=app --cov-report=term-missing` |
| 14 | `14_github_actions_pipeline.png` | GitHub Actions run showing all 5 stages green | CI/CD pipeline working | Push a commit and screenshot the Actions tab |
| 15 | `15_health_ready_endpoints.png` | `/health` and `/ready` responses | Ops-ready monitoring endpoints | Show both responses side by side |
| 16 | `16_rate_limit_headers.png` | Response headers showing X-RateLimit-* values | Security + rate limiting | `curl -v` any endpoint, show headers |
| 17 | `17_websocket_demo.png` | WebSocket connection in browser DevTools | Real-time WebSocket support | Open DevTools → Network → WS, show messages |
| 18 | `18_conversation_history.png` | GET /messages response with multi-turn history | Conversation persistence | Show 6+ messages with roles and token counts |

---

## Setup Instructions

```bash
# 1. Start full stack
docker compose up -d

# 2. Seed some data for screenshots
./docs/screenshots/seed_demo_data.sh

# 3. Capture with screenshot tool
# macOS: Cmd+Shift+4 (area) or Cmd+Shift+5 (full screen)
# Linux: scrot, gnome-screenshot, or Flameshot
# Windows: Win+Shift+S

# 4. Organize into /docs/screenshots/
mkdir -p docs/screenshots
```

## Visual Guidelines
- Resolution: 1920x1080 or 2x retina
- Terminal font: 16pt minimum, dark theme preferred
- JSON: pipe through `jq` for colored, indented output
- Highlight key values with terminal color or annotation arrows
