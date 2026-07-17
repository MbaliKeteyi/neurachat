# NeuraChat Security Documentation

---

## Authentication

### JWT Implementation
- **Algorithm:** HS256 (HMAC-SHA256)
- **Access token expiry:** 30 minutes
- **Refresh token expiry:** 7 days
- **Token rotation:** Refresh tokens are single-use; each refresh invalidates the previous token
- **Unique token IDs:** Every token has a `jti` (JWT ID) claim for future blacklisting support
- **Validation:** Signature, expiry, and token type are validated on every request

### Password Security
- **Algorithm:** bcrypt with auto-tuned work factor
- **Minimum requirements:** 8 chars, 1 uppercase letter, 1 digit
- **Storage:** Only the bcrypt hash is persisted — plaintext never touches disk
- **Comparison:** `passlib` constant-time comparison prevents timing attacks

### Session Management
- Refresh tokens stored in Redis with TTL matching the expiry window
- Logout immediately invalidates the refresh token
- Redis key: `refresh_token:{user_id}` — one active session per user (additional devices would need session expansion)

---

## Authorization

### User Isolation
Every database query includes a `user_id` filter. There is no way to access another user's data through the API.

Example pattern used throughout:
```python
stmt = select(Conversation).where(
    Conversation.id == conversation_id,
    Conversation.user_id == uuid.UUID(user_id),  # ALWAYS included
)
```

### UUID Primary Keys
All entity IDs are UUIDs v4 (random). This prevents:
- Sequential ID enumeration (`/users/1`, `/users/2`, ...)
- IDOR attacks via predictable IDs

---

## Transport Security

### HTTPS
- TLS termination at Nginx (production)
- HTTP Strict Transport Security (HSTS): `max-age=31536000; includeSubDomains; preload`
- HTTP → HTTPS redirect in production Nginx config

### Security Headers (All Responses)
```
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
X-XSS-Protection: 1; mode=block
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: geolocation=(), microphone=(), camera=()
Strict-Transport-Security: max-age=31536000 (production only)
```

Server fingerprinting headers (`Server`, `X-Powered-By`) are removed.

---

## Rate Limiting

### Configuration
- **General API:** 60 requests/minute per IP (sliding window via Redis)
- **Auth endpoints:** 10 requests/minute per IP (Nginx `limit_req` zone)
- **File uploads:** Capped by file size (50MB max), not rate

### Response on Limit
```
HTTP/1.1 429 Too Many Requests
Retry-After: 45
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 45
```

### Bypass Prevention
- Rate limits are keyed on `X-Forwarded-For` (stripped to first IP in chain) to prevent proxy bypass
- In production, Nginx additional zone limits provide a second layer

---

## Input Validation

All request bodies are validated by Pydantic v2 before reaching business logic:
- **Email:** `EmailStr` with DNS-format validation
- **Strings:** `max_length` enforced at schema level
- **Numbers:** `ge`/`le` bounds on tokens, scores, pagination
- **File uploads:** MIME type and size checked before writing to disk
- **SQL:** All database access via SQLAlchemy parameterized queries — no string interpolation

---

## File Upload Security

1. **Type validation:** Extension checked against allowlist (`pdf`, `txt`, `md`, `docx`, `csv`, `json`)
2. **Size limit:** 50MB hard cap — enforced in code before writing to disk
3. **Storage:** Files written to `/tmp/neurachat/uploads/{user_id}/` — outside the web root
4. **Filename sanitization:** UUID prefix added to filename to prevent directory traversal
5. **No execution:** Uploaded files are never executed, only parsed by specific parsers

---

## Secrets Management

### Development
- `.env` file (never committed — in `.gitignore`)
- `.env.example` provided with placeholders

### Production
- Environment variables injected at container runtime
- Docker secrets or external secret manager (Vault, AWS Secrets Manager) recommended
- Minimum 64-character `SECRET_KEY` generated with `openssl rand -hex 64`

### Key Rotation
To rotate the `SECRET_KEY`:
1. Generate new key: `openssl rand -hex 64`
2. Set new key in environment
3. Rolling restart of API workers
4. All existing JWT tokens are immediately invalidated (users must re-login)

---

## Dependency Security

### Automated Scanning
- **Bandit:** SAST scanning in CI pipeline (static analysis of Python code)
- **Safety:** Dependency vulnerability scanning on every push
- **Dependabot:** Automated PR creation for vulnerable dependencies (configure in `.github/dependabot.yml`)

### Third-Party Code
- All dependencies pinned to exact versions in `requirements.txt`
- Regular audits via `pip audit`

---

## Logging & Audit Trail

### What's Logged
- All API requests (method, path, status, latency, user_id, request_id)
- Authentication events (register, login, logout, token refresh)
- Authorization failures
- Rate limit violations (with IP)
- File upload events

### What's NOT Logged
- Passwords (never)
- JWT tokens (never)
- Full request bodies (to avoid logging sensitive content)
- OpenAI API keys (never)

### Log Format
Structured JSON logs with consistent fields:
```json
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "INFO",
  "request_id": "uuid",
  "user_id": "uuid",
  "method": "POST",
  "path": "/api/v1/conversations/",
  "status_code": 201,
  "process_time_ms": 45
}
```

---

## Threat Model

| Threat | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Brute-force login | High | Medium | Rate limiting (10/min on auth), account monitoring |
| JWT theft | Low | High | Short expiry (30min), HTTPS, secure cookie option |
| SQL injection | Low | Critical | SQLAlchemy parameterized queries (no raw SQL) |
| XSS | Low | Medium | JSON API (no HTML rendering), CSP headers |
| CSRF | Low | Medium | JWT stateless auth (no cookie session) |
| Path traversal via upload | Low | High | UUID filename prefix, server-side path joining |
| IDOR | Low | High | UUID keys + mandatory user_id filter on all queries |
| DDoS | Medium | High | Nginx rate limiting + upstream WAF recommended |
| API key leakage | Medium | High | Keys stored as hashes, never returned after creation |
| Data exfiltration | Low | Critical | User isolation + audit logging + monitoring alerts |
