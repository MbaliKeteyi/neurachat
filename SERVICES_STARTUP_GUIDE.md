# NeuraChat Services Startup Instructions

## Quick Start

### Option 1: Automated Startup (Recommended)

**Windows:**
```cmd
start_services.bat
```

**Linux/Mac:**
```bash
chmod +x start_services.py
python3 start_services.py
```

### Option 2: Manual Startup

**1. Start all services:**
```bash
docker-compose up -d
```

**2. Check service status:**
```bash
docker-compose ps
```

**3. Wait for services to be healthy (~1-2 minutes)**

**4. Verify API is responding:**
```bash
curl http://localhost:8000/health
```

## Service Verification

### Run Diagnostics
```bash
python3 diagnose_services.py
```

### Check Individual Services

**PostgreSQL:**
```bash
docker exec neurachat_postgres pg_isready -U neurachat
```

**Redis:**
```bash
docker exec neurachat_redis redis-cli ping
```

**ChromaDB:**
```bash
curl http://localhost:8001/api/v1/heartbeat
```

**API:**
```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

## Access Points

| Service | URL | Purpose |
|---------|-----|---------|
| FastAPI | http://localhost:8000 | Main API |
| Swagger UI | http://localhost:8000/api/docs | API Documentation |
| ReDoc | http://localhost:8000/api/redoc | Alternative API Docs |
| Nginx | http://localhost:80 | Reverse Proxy |
| Prometheus | http://localhost:9090 | Metrics |
| Grafana | http://localhost:3001 | Dashboards (admin/admin) |

## Troubleshooting

### Check Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f postgres
docker-compose logs -f redis
```

### Service Won't Start

**Check resource availability:**
```bash
docker system df
docker stats
```

**Clear and restart:**
```bash
docker-compose down -v
docker-compose up -d
```

### API Not Responding

**Check container status:**
```bash
docker ps | grep neurachat_api
```

**Check logs:**
```bash
docker logs neurachat_api
```

**Verify database connection:**
```bash
docker exec neurachat_api curl http://localhost:8000/ready
```

## Database Access

**Via Docker:**
```bash
docker exec -it neurachat_postgres psql -U neurachat -d neurachat
```

**Via psql (if installed):**
```bash
psql -h localhost -U neurachat -d neurachat
```

**Default credentials:**
- User: `neurachat`
- Password: See `.env` file (POSTGRES_PASSWORD)
- Host: `localhost` (or `postgres` from within Docker)
- Port: `5432`
- Database: `neurachat`

## Stop Services

```bash
docker-compose down
```

## Clean Up Everything

```bash
docker-compose down -v
```

## Environment Variables

All services use variables from `.env` file:
- `POSTGRES_PASSWORD` — Database password
- `REDIS_PASSWORD` — Redis authentication
- `OPENAI_API_KEY` — OpenAI API key
- `SECRET_KEY` — Application secret
- `ENVIRONMENT` — environment (production for docker-compose)

## Common Issues & Solutions

### Port Already In Use
**Problem:** `Error: bind: address already in use`

**Solution:**
```bash
# Find what's using the port
lsof -i :8000  # Mac/Linux
netstat -ano | findstr :8000  # Windows

# Kill the process or change port in docker-compose.yml
```

### Out of Memory
**Problem:** Container keeps restarting

**Solution:**
```bash
# Increase Docker memory limit
docker stats  # Check current usage
# Increase Docker Desktop memory allocation
```

### Database Connection Failed
**Problem:** API can't connect to PostgreSQL

**Solution:**
1. Check PostgreSQL is running: `docker ps | grep postgres`
2. Check credentials in `.env` match compose file
3. Wait longer for PostgreSQL to start (~10-30 seconds)
4. Check logs: `docker logs neurachat_postgres`

### Redis Connection Failed
**Problem:** API can't connect to Redis

**Solution:**
1. Check Redis password in `.env`
2. Verify Redis is running: `docker ps | grep redis`
3. Test connection: `redis-cli -a <password> ping`

## Next Steps

After services are running:

1. **Test API:**
   - Visit http://localhost:8000/api/docs
   - Try sample requests

2. **Initialize Database:**
   - Migrations run on startup
   - Check: `docker exec neurachat_postgres psql -U neurachat -d neurachat -c "\dt"`

3. **Verify Integration:**
   - Run: `python3 diagnose_services.py`
   - Check logs: `docker-compose logs -f`

4. **Load Sample Data (Optional):**
   - Create test user via API
   - Upload sample documents
   - Test chat functionality

## Support

For detailed troubleshooting, see:
- `BUILD_COMPLETE_GUIDE.md` — Full guide
- `docs/OPERATIONS.md` — Operations manual
- `README.md` — Main documentation
