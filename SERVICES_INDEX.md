# NeuraChat Services - Quick Start Index

## ⚡ Start All Services Now

### One Command
```bash
cd C:\Users\27728\Documents\neurachat
docker-compose up -d
```

### Then Verify
```bash
docker-compose ps
curl http://localhost:8000/health
```

---

## 📋 Available Tools

### Startup Scripts
- **`start_services.py`** — Full startup with monitoring (Python)
- **`start_services.bat`** — Startup script (Windows)
- **`run_all.py`** — Complete orchestration

### Diagnostics
- **`diagnose_services.py`** — Check all services health

### Validation
- **`verify_build.sh`** — Linux/Mac build verification
- **`verify_build.bat`** — Windows build verification
- **`validate_build.py`** — Python validator
- **`validate_infrastructure.py`** — Docker/services validator

---

## 📚 Documentation

### Getting Started
- **[SERVICES_READY.md](SERVICES_READY.md)** ← Start here!
- **[SERVICES_COMMANDS.md](SERVICES_COMMANDS.md)** — All commands reference
- **[SERVICES_STARTUP_GUIDE.md](SERVICES_STARTUP_GUIDE.md)** — Detailed guide

### Build Documentation
- **[BUILD_COMPLETE_GUIDE.md](BUILD_COMPLETE_GUIDE.md)** — Complete build guide
- **[COMPLETION_REPORT.md](COMPLETION_REPORT.md)** — Build summary
- **[BUILD_INDEX.md](BUILD_INDEX.md)** — Build reference

### Project Documentation
- **[README.md](README.md)** — Main documentation
- **[docs/API_DOCUMENTATION.md](docs/api/API_DOCUMENTATION.md)** — API reference
- **[docs/OPERATIONS.md](docs/OPERATIONS.md)** — Operations manual

---

## 🎯 Quick Commands

### Start & Check
```bash
# Start all services
docker-compose up -d

# Check status
docker-compose ps

# Verify health
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

### Access Services
```
API:        http://localhost:8000
Swagger:    http://localhost:8000/api/docs
Prometheus: http://localhost:9090
Grafana:    http://localhost:3001 (admin/admin)
```

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f postgres
```

### Database
```bash
# Access PostgreSQL
docker exec -it neurachat_postgres psql -U neurachat -d neurachat

# Check tables
docker exec neurachat_postgres psql -U neurachat -d neurachat -c "\dt"
```

### Stop Services
```bash
# Stop (keep data)
docker-compose down

# Stop (delete data)
docker-compose down -v
```

---

## ✅ What's Ready

- ✅ 9 services configured
- ✅ All health checks enabled
- ✅ Environment variables set
- ✅ Database migrations ready
- ✅ Network isolation configured
- ✅ Volume persistence enabled
- ✅ Monitoring & metrics enabled
- ✅ API fully functional
- ✅ Complete documentation

---

## 🚀 Startup Sequence

```
1. Docker prerequisites check
2. Services start (docker-compose up -d)
3. PostgreSQL initializes (10-30s)
4. Redis initializes
5. ChromaDB starts
6. FastAPI starts and initializes DB
7. Nginx starts
8. Prometheus starts
9. Grafana starts
10. Worker starts

Total time: 30-60 seconds
```

---

## 🔍 Troubleshooting

### Services won't start
```bash
# Check Docker is running
docker ps

# Check ports are free
netstat -ano | findstr :8000
netstat -ano | findstr :5432
```

### API not responding
```bash
# Check container is running
docker ps | grep api

# View logs
docker logs neurachat_api | tail -50
```

### Database connection failed
```bash
# Check PostgreSQL is ready
docker exec neurachat_postgres pg_isready -U neurachat

# Check credentials
cat .env | grep POSTGRES
```

---

## 📊 Service Ports

| Service | Port | Protocol |
|---------|------|----------|
| FastAPI | 8000 | HTTP |
| PostgreSQL | 5432 | TCP |
| Redis | 6379 | TCP |
| ChromaDB | 8001 | HTTP |
| Nginx | 80 | HTTP |
| Prometheus | 9090 | HTTP |
| Grafana | 3001 | HTTP |

---

## 🎨 Access Endpoints

### API
```
GET  /health           - Health status
GET  /ready           - Readiness probe
GET  /metrics         - Prometheus metrics
```

### Authentication
```
POST /api/v1/auth/register    - Register user
POST /api/v1/auth/login       - Login
POST /api/v1/auth/refresh     - Refresh token
```

### Chat
```
POST /api/v1/conversations            - Create conversation
POST /api/v1/conversations/{id}/messages - Send message
GET  /api/v1/conversations/{id}       - Get conversation
```

---

## 📝 Typical Workflow

```
1. docker-compose up -d
   ↓
2. Wait 30 seconds
   ↓
3. docker-compose ps (verify all running)
   ↓
4. curl http://localhost:8000/health (verify API)
   ↓
5. http://localhost:8000/api/docs (open Swagger UI)
   ↓
6. Register user, create conversation, send message
   ↓
7. Monitor on http://localhost:3001 (Grafana)
   ↓
8. docker-compose down (when done)
```

---

## 🛠️ Advanced

### View Resource Usage
```bash
docker stats
```

### Check Database Performance
```bash
docker exec neurachat_postgres psql -U neurachat -d neurachat -c "\d+ messages"
```

### Check Redis Memory
```bash
docker exec neurachat_redis redis-cli -a neurachat_redis_dev info memory
```

### View Metrics
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3001

---

## 💾 Data Persistence

All data persists automatically:
- PostgreSQL database
- Redis cache
- ChromaDB vectors
- Prometheus metrics
- Grafana dashboards
- Uploaded files

**Clean up:** `docker-compose down -v` (warning: deletes all data)

---

## 📞 Support

For detailed information, see:
- `SERVICES_READY.md` — Complete overview
- `SERVICES_COMMANDS.md` — All commands
- `SERVICES_STARTUP_GUIDE.md` — Full guide
- `BUILD_COMPLETE_GUIDE.md` — Build guide

---

## ✨ Summary

All services are fully configured and ready to start with a single command:

```bash
docker-compose up -d
```

**Everything works. Ready to go!** 🚀

---

**For detailed information:** See `SERVICES_READY.md`
