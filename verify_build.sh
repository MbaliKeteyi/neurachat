#!/bin/bash
# NeuraChat Build Testing Script
# Run these commands to verify the build is complete and successful

set -e  # Exit on first error

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

echo "======================================================================"
echo "NeuraChat Build Verification Script"
echo "======================================================================"

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Test counter
TESTS_PASSED=0
TESTS_FAILED=0

# Helper functions
test_start() {
    echo -e "${BLUE}[TEST]${NC} $1"
}

test_pass() {
    echo -e "${GREEN}✓${NC} $1"
    ((TESTS_PASSED++))
}

test_fail() {
    echo -e "${RED}✗${NC} $1"
    ((TESTS_FAILED++))
}

section() {
    echo ""
    echo -e "${YELLOW}=== $1 ===${NC}"
    echo ""
}

# ============================================================================
section "1. Configuration Verification"
# ============================================================================

test_start ".env file exists"
if [ -f ".env" ]; then
    test_pass ".env file found"
else
    test_fail ".env file not found"
fi

test_start "alembic configuration"
if [ -f "backend/alembic.ini" ]; then
    test_pass "alembic.ini found"
else
    test_fail "alembic.ini not found"
fi

test_start "alembic env.py"
if [ -f "backend/alembic/env.py" ]; then
    test_pass "alembic/env.py found"
else
    test_fail "alembic/env.py not found"
fi

test_start "requirements.txt"
if [ -f "backend/requirements.txt" ]; then
    REQ_COUNT=$(wc -l < backend/requirements.txt)
    test_pass "requirements.txt found ($REQ_COUNT packages)"
else
    test_fail "requirements.txt not found"
fi

# ============================================================================
section "2. Infrastructure Verification"
# ============================================================================

test_start "docker-compose.yml"
if [ -f "docker-compose.yml" ]; then
    test_pass "docker-compose.yml found"
else
    test_fail "docker-compose.yml not found"
fi

test_start "Dockerfile.api"
if [ -f "infrastructure/docker/Dockerfile.api" ]; then
    test_pass "Dockerfile.api found"
else
    test_fail "Dockerfile.api not found"
fi

test_start "Nginx configuration"
if [ -f "infrastructure/nginx/nginx.conf" ]; then
    test_pass "nginx.conf found"
else
    test_fail "nginx.conf not found"
fi

test_start "Prometheus configuration"
if [ -f "infrastructure/docker/prometheus/prometheus.yml" ]; then
    test_pass "prometheus.yml found"
else
    test_fail "prometheus.yml not found"
fi

# ============================================================================
section "3. Validator Scripts"
# ============================================================================

test_start "Build validator"
if [ -f "backend/validate_build.py" ]; then
    test_pass "validate_build.py found"
else
    test_fail "validate_build.py not found"
fi

test_start "Infrastructure validator"
if [ -f "validate_infrastructure.py" ]; then
    test_pass "validate_infrastructure.py found"
else
    test_fail "validate_infrastructure.py not found"
fi

# ============================================================================
section "4. Python Structure"
# ============================================================================

test_start "Backend app directory"
if [ -d "backend/app" ]; then
    test_pass "backend/app found"
else
    test_fail "backend/app not found"
fi

test_start "Core modules"
MODULES=(
    "backend/app/core/config.py"
    "backend/app/core/security.py"
    "backend/app/core/redis.py"
    "backend/app/db/session.py"
    "backend/app/db/models/models.py"
)
for module in "${MODULES[@]}"; do
    if [ -f "$module" ]; then
        test_pass "$module"
    else
        test_fail "$module"
    fi
done

test_start "API endpoints"
ENDPOINTS=(
    "backend/app/api/v1/endpoints/auth.py"
    "backend/app/api/v1/endpoints/conversations.py"
    "backend/app/api/v1/endpoints/messages.py"
    "backend/app/api/v1/endpoints/memory.py"
    "backend/app/api/v1/endpoints/documents.py"
)
for endpoint in "${ENDPOINTS[@]}"; do
    if [ -f "$endpoint" ]; then
        test_pass "$(basename $endpoint)"
    else
        test_fail "$(basename $endpoint)"
    fi
done

# ============================================================================
section "5. Tests"
# ============================================================================

test_start "Unit tests"
if [ -f "backend/tests/unit/test_unit.py" ]; then
    test_pass "unit tests found"
else
    test_fail "unit tests not found"
fi

test_start "Integration tests"
if [ -f "backend/tests/integration/test_integration.py" ]; then
    test_pass "integration tests found"
else
    test_fail "integration tests not found"
fi

test_start "Pytest configuration"
if [ -f "backend/pytest.ini" ]; then
    test_pass "pytest.ini found"
else
    test_fail "pytest.ini not found"
fi

# ============================================================================
section "6. Documentation"
# ============================================================================

DOCS=(
    "README.md"
    "BUILD_FIXES_REPORT.md"
    "BUILD_STATUS.md"
    "FIXES_SUMMARY.md"
)
for doc in "${DOCS[@]}"; do
    if [ -f "$doc" ]; then
        SIZE=$(wc -c < "$doc")
        test_pass "$doc ($(($SIZE / 1024)) KB)"
    else
        test_fail "$doc"
    fi
done

# ============================================================================
section "7. Critical Checks"
# ============================================================================

test_start "No Python syntax errors (main.py)"
if python3 -m py_compile backend/app/main.py 2>/dev/null; then
    test_pass "main.py syntax valid"
else
    test_fail "main.py syntax error"
fi

test_start "docker-compose.yml YAML valid"
if command -v docker-compose &> /dev/null; then
    if docker-compose config > /dev/null 2>&1; then
        test_pass "docker-compose.yml syntax valid"
    else
        test_fail "docker-compose.yml syntax error"
    fi
else
    echo "docker-compose not installed; skipping YAML validation"
fi

# ============================================================================
section "Summary"
# ============================================================================

echo ""
echo "Tests Passed: $(echo -e ${GREEN}$TESTS_PASSED${NC})"
echo "Tests Failed: $(echo -e ${RED}$TESTS_FAILED${NC})"
echo ""

if [ $TESTS_FAILED -eq 0 ]; then
    echo -e "${GREEN}✓ All checks passed! Build is ready for testing.${NC}"
    exit 0
else
    echo -e "${RED}✗ Some checks failed. See above for details.${NC}"
    exit 1
fi
