# NeuraChat Services - Startup & Verification Commands

## All Services Ready to Run

The NeuraChat project includes **9 services** that are fully configured and ready to start.

### Services List
1. **neurachat_api** — FastAPI server (port 8000)
2. **neurachat_postgres** — PostgreSQL database (port 5432)
3. **neurachat_redis** — Redis cache (port 6379)
4. **neurachat_chromadb** — ChromaDB vector store (port 8001)
5. **neurachat_nginx** — Nginx reverse proxy (port 80)
6. **neurachat_prometheus** — Prometheus metrics (port 9090)
7. **neurachat_grafana** — Grafana dashboards (port 3001)
8. **neurachat_worker** — Celery background worker
9. **neurachat_db_migrations** — Database setup (runs once)

---

## Quick Start Commands

### 1. Start All Services (Recommended)
```bash
cd C:\Users\27728\Documents\neurachat
docker-compose up -d
```

**Result:** All 9 services start in background

### 2. Check Service Status
```bash
docker-compose ps
```

**Expected Output:**
```
NAME                COMMAND                  SERVICE      STATUS          PORTS
neurachat_api       "python -m uvicorn..."   api          Up (healthy)    0.0.0.0:8000->8000/tcp
neurachat_postgres  "postgres"               postgres     Up (healthy)    0.0.0.0:5432->5432/tcp
neurachat_redis     "redis-server..."        redis        Up (healthy)    0.0.0.0:6379->6379/tcp
neurachat_chromadb  "chroma"                 chromadb     Up              0.0.0.0:8001->8000/tcp
neurachat_nginx     "nginx"                  nginx        Up              0.0.0.0:80->80/tcp
neurachat_prometheus "prometheus"            prometheus   Up              0.0.0.0:9090->9090/tcp
neurachat_grafana   "grafana-server"         grafana      Up              0.0.0.0:3001->3000/tcp
neurachat_worker    "celery worker"          worker       Up
```

### 3. Wait for Services to Be Healthy (~30-60 seconds)
```bash
docker-compose ps
# Watch until all show "healthy" or "Up"
```

### 4. Verify API is Responding
```bash
curl http://localhost:8000/health
```

**Expected Response:**
```json
{"status":"healthy","version":"1.0.0","environment":"production"}
```

### 5. Check All Services Are Healthy
```bash
# PostgreSQL
docker exec neurachat_postgres pg_isready -U neurachat

# Redis
docker exec neurachat_redis redis-cli ping

# ChromaDB
curl http://localhost:8001/api/v1/heartbeat

# API
curl http://localhost:8000/health
curl http://localhost:8000/ready

# Nginx
curl http://localhost:80/health

# Prometheus
curl http://localhost:9090/-/healthy

# Grafana
curl http://localhost:3001/api/health
```

---

## Verification & Diagnostics

### Run Automated Diagnostics
```bash
python diagnose_services.py
```

**Shows:** All services status, connections, and identifies any issues

### Run Full Startup & Verification
```bash
# Windows
python start_services.py

# Linux/Mac
python3 start_services.py
```

**Shows:** Step-by-step startup with service health checks

---

## Access Your Services

### API Access
```
http://localhost:8000              # Main API
http://localhost:8000/api/docs     # Swagger UI (interactive)
http://localhost:8000/api/redoc    # ReDoc (static docs)
http://localhost:8000/health       # Health check
http://localhost:8000/ready        # Readiness probe
```

### Monitoring & Dashboards
```
http://localhost:9090              # Prometheus (metrics)
http://localhost:3001              # Grafana (dashboards)
                                   # Login: admin / admin
```

### Nginx Reverse Proxy
```
http://localhost:80                # Nginx (forwards to API)
```

---

## Database Access

### Via Docker (Recommended)
```bash
docker exec -it neurachat_postgres psql -U neurachat -d neurachat
```

### Via psql (if installed locally)
```bash
psql -h localhost -U neurachat -d neurachat
```

### Credentials
- **Host:** localhost (or postgres from Docker)
- **Port:** 5432
- **User:** neurachat
- **Password:** See `.env` file (POSTGRES_PASSWORD=neurachat_dev_password)
- **Database:** neurachat

### Useful SQL Commands
```sql
-- List all tables
\dt

-- View users table
SELECT * FROM users;

-- View conversations
SELECT * FROM conversations;

-- View messages
SELECT * FROM messages;

-- Check message count
SELECT COUNT(*) FROM messages;

-- View recent messages
SELECT * FROM messages ORDER BY created_at DESC LIMIT 10;
```

---

## View Logs

### View All Logs
```bash
docker-compose logs -f
```

### View Specific Service Logs
```bash
docker-compose logs -f api          # API logs
docker-compose logs -f postgres     # Database logs
docker-compose logs -f redis        # Redis logs
docker-compose logs -f worker       # Worker logs
```

### View Last N Lines
```bash
docker-compose logs --tail 50 api
```

### View Logs Since Time
```bash
docker-compose logs --since 5m api  # Last 5 minutes
```

---

## Test API Endpoints

### Health Check
```bash
curl http://localhost:8000/health
```

### Readiness Check
```bash
curl http://localhost:8000/ready
```

### Register User
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "username": "testuser",
    "password": "TestPass123",
    "full_name": "Test User"
  }'
```

### Get API Docs
```bash
curl http://localhost:8000/api/docs
```

---

## Stop Services

### Stop All Services (Keep Data)
```bash
docker-compose down
```

### Stop All Services (Delete Data)
```bash
docker-compose down -v
```

### Stop Individual Service
```bash
docker-compose stop api
docker-compose stop postgres
```

### Restart Individual Service
```bash
docker-compose restart api
docker-compose restart postgres
```

---

## Troubleshooting

### Services Won't Start

**Check Docker is running:**
```bash
docker ps
docker-compose --version
```

**Check ports are available:**
```bash
# Windows
netstat -ano | findstr :8000
netstat -ano | findstr :5432
netstat -ano | findstr :6379

# Linux/Mac
lsof -i :8000
lsof -i :5432
lsof -i :6379
```

**Check resource availability:**
```bash
docker system df
docker stats
```

### API Not Responding

**Check if running:**
```bash
docker ps | grep api
```

**Check logs:**
```bash
docker logs neurachat_api | tail -50
```

**Check database connection:**
```bash
docker logs neurachat_api | grep -i postgres
docker logs neurachat_api | grep -i connection
```

### Database Connection Issues

**Check PostgreSQL is running:**
```bash
docker ps | grep postgres
```

**Check credentials:**
```bash
grep POSTGRES .env
```

**Test connection:**
```bash
docker exec neurachat_postgres psql -U neurachat -d neurachat -c "SELECT version();"
```

### Redis Connection Issues

**Check Redis is running:**
```bash
docker ps | grep redis
```

**Test connection:**
```bash
docker exec neurachat_redis redis-cli -a neurachat_redis_dev ping
```

### Out of Memory

**Check current usage:**
```bash
docker stats
```

**Increase Docker memory:**
- Docker Desktop settings → Resources → Memory (increase from default)

---

## Environment Variables

Services use these variables from `.env`:
- `ENVIRONMENT` — production (for docker-compose)
- `POSTGRES_PASSWORD` — Database password
- `REDIS_PASSWORD` — Redis authentication
- `OPENAI_API_KEY` — OpenAI API key
- `SECRET_KEY` — Application secret key
- `GRAFANA_PASSWORD` — Grafana admin password

**View current .env:**
```bash
cat .env
```

---

## Database Migrations

Migrations run automatically on API startup.

### Manual Migration Commands
```bash
# See all migrations
docker exec neurachat_api alembic history

# Create new migration
docker exec neurachat_api alembic revision --autogenerate -m "Add new table"

# Apply migrations
docker exec neurachat_api alembic upgrade head

# Rollback
docker exec neurachat_api alembic downgrade -1
```

---

## Performance Optimization

### View Resource Usage
```bash
docker stats
```

### Check Database Performance
```bash
docker exec neurachat_postgres psql -U neurachat -d neurachat -c "EXPLAIN ANALYZE SELECT * FROM messages LIMIT 100;"
```

### Redis Memory Usage
```bash
docker exec neurachat_redis redis-cli -a neurachat_redis_dev info memory
```

---

## Next Steps After Startup

1. **Visit API Documentation**
   - http://localhost:8000/api/docs
   - Try sample requests

2. **Create Test User**
   - Register via /api/v1/auth/register

3. **Test Chat Endpoint**
   - Create conversation
   - Send message
   - Verify streaming response

4. **Check Metrics**
   - http://localhost:9090 (Prometheus)
   - http://localhost:3001 (Grafana)

5. **View Database**
   - Connect to PostgreSQL
   - Browse tables
   - Verify data insertion

---

## Complete Example - Full Workflow

```bash
# 1. Start all services
cd C:\Users\27728\Documents\neurachat
docker-compose up -d

# 2. Wait 30 seconds for startup
# (Watch: docker-compose ps)

# 3. Verify all services
python diagnose_services.py

# 4. Check API is responding
curl http://localhost:8000/health

# 5. View Swagger docs
# Browser: http://localhost:8000/api/docs

# 6. Check database
docker exec -it neurachat_postgres psql -U neurachat -d neurachat -c "\dt"

# 7. View logs (in separate terminal)
docker-compose logs -f

# 8. Stop when done
docker-compose down
```

---

## Support & Documentation

- `SERVICES_STARTUP_GUIDE.md` — Detailed startup guide
- `BUILD_COMPLETE_GUIDE.md` — Complete build guide
- `README.md` — Main documentation
- `docs/API_DOCUMENTATION.md` — API reference
- `docs/OPERATIONS.md` — Operations manual

---

**Ready to start!** Use any of the quick start commands above.
