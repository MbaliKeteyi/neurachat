# NeuraChat Operations Guide

---

## Monitoring

### Key Metrics to Watch

| Metric | Warning | Critical | Action |
|---|---|---|---|
| API error rate | > 1% | > 5% | Check logs, restart unhealthy workers |
| P95 response time | > 2s | > 5s | Scale API workers, check DB indexes |
| PostgreSQL connections | > 80% pool | > 95% pool | Add read replicas, tune pool size |
| Redis memory | > 70% | > 90% | Increase `maxmemory`, add eviction |
| ChromaDB disk | > 70% | > 85% | Expand volume, archive old collections |
| Worker queue depth | > 100 | > 500 | Scale Celery workers |

### Grafana Alerts (configure in Grafana UI)

```yaml
# Example alert rules to configure
- name: High Error Rate
  condition: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
  severity: critical

- name: High Latency
  condition: histogram_quantile(0.95, http_request_duration_seconds) > 2
  severity: warning

- name: API Down
  condition: up{job="neurachat-api"} == 0
  severity: critical
```

---

## Routine Operations

### Daily
```bash
# Check service health
docker compose ps
curl http://localhost:8000/ready | jq

# Review error logs
docker compose logs api --since=24h | grep ERROR

# Check disk usage
df -h
docker system df
```

### Weekly
```bash
# PostgreSQL backup
docker compose exec postgres pg_dump -U neurachat neurachat \
  | gzip > backups/neurachat_$(date +%Y%m%d).sql.gz

# Prune old Docker images
docker image prune -f --filter "until=168h"

# Review security logs
docker compose logs nginx --since=168h | grep " 401 \| 429 " | head -50
```

### Monthly
```bash
# Rotate logs
docker compose logs --no-color api > logs/api_$(date +%Y%m).log
gzip logs/api_$(date +%Y%m).log

# Dependency audit
pip audit --requirement backend/requirements.txt

# Review memory growth
docker compose exec postgres psql -U neurachat -c \
  "SELECT pg_size_pretty(pg_database_size('neurachat'));"
```

---

## Database Maintenance

### Index Health
```sql
-- Check index usage
SELECT schemaname, tablename, indexname, idx_scan, idx_tup_read
FROM pg_stat_user_indexes
ORDER BY idx_scan ASC;

-- Find slow queries
SELECT query, calls, mean_exec_time, total_exec_time
FROM pg_stat_statements
ORDER BY mean_exec_time DESC LIMIT 10;
```

### Vacuum & Analyze
```bash
# Auto-vacuum is enabled by default. Manual run:
docker compose exec postgres psql -U neurachat -c "VACUUM ANALYZE;"
```

### Table Size Monitoring
```sql
SELECT
  tablename,
  pg_size_pretty(pg_total_relation_size(tablename::regclass)) as size,
  pg_total_relation_size(tablename::regclass) as raw_bytes
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY raw_bytes DESC;
```

---

## Incident Response

### API Not Responding
```bash
# 1. Check container status
docker compose ps

# 2. Check recent logs
docker compose logs api --tail=100

# 3. Check resource limits
docker stats --no-stream

# 4. Restart if needed
docker compose restart api

# 5. If still failing, rebuild
docker compose up -d --build --no-deps api
```

### Database Connection Exhausted
```bash
# Check active connections
docker compose exec postgres psql -U neurachat -c \
  "SELECT count(*), state FROM pg_stat_activity GROUP BY state;"

# Kill idle connections
docker compose exec postgres psql -U neurachat -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity
   WHERE state = 'idle' AND query_start < NOW() - INTERVAL '5 minutes';"

# If persistent, restart API (releases connection pool)
docker compose restart api
```

### Redis Out of Memory
```bash
# Check memory usage
docker compose exec redis redis-cli -a $REDIS_PASSWORD INFO memory

# Clear cache (keep sessions)
docker compose exec redis redis-cli -a $REDIS_PASSWORD \
  --scan --pattern "neurachat:cache:*" | \
  xargs docker compose exec -T redis redis-cli -a $REDIS_PASSWORD DEL

# Increase memory limit (edit docker-compose.yml)
# maxmemory 1gb
docker compose restart redis
```

### Document Processing Stuck
```bash
# Check Celery worker status
docker compose exec worker celery -A app.workers.celery_app inspect active

# Check queue depth
docker compose exec redis redis-cli -a $REDIS_PASSWORD LLEN celery

# Restart workers (running tasks will re-queue)
docker compose restart worker

# Manually reprocess a document
docker compose exec api python -c "
import asyncio
from app.services.rag.rag_service import rag_service
# ... reprocess logic
"
```

---

## Backup & Recovery

### Full Backup
```bash
#!/bin/bash
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/backups/neurachat/$DATE"
mkdir -p $BACKUP_DIR

# PostgreSQL
docker compose exec postgres pg_dump -U neurachat neurachat \
  | gzip > $BACKUP_DIR/postgres.sql.gz

# Redis (RDB snapshot)
docker compose exec redis redis-cli -a $REDIS_PASSWORD BGSAVE
sleep 5
docker compose cp redis:/data/dump.rdb $BACKUP_DIR/redis.rdb

# ChromaDB volume
docker run --rm \
  -v neurachat_chroma_data:/data \
  -v $BACKUP_DIR:/backup \
  alpine tar czf /backup/chroma.tar.gz /data

# Uploads
tar czf $BACKUP_DIR/uploads.tar.gz /opt/neurachat/uploads/

echo "Backup complete: $BACKUP_DIR"
```

### Restore PostgreSQL
```bash
# Stop API to prevent writes during restore
docker compose stop api worker

# Restore
gunzip -c backup/postgres.sql.gz | \
  docker compose exec -T postgres psql -U neurachat neurachat

# Restart
docker compose start api worker
```

### Restore ChromaDB
```bash
docker compose stop api
docker run --rm \
  -v neurachat_chroma_data:/data \
  -v /opt/backups:/backup \
  alpine sh -c "cd /data && tar xzf /backup/chroma.tar.gz --strip-components=1"
docker compose start api
```
