@echo off
REM NeuraChat Docker Services - Startup & Verification (Windows)

setlocal enabledelayedexpansion

cd /d "%~dp0"

echo.
echo ================================================================================
echo NeuraChat Docker Services - Startup ^& Verification
echo ================================================================================
echo.

REM Check prerequisites
echo [INFO] Checking prerequisites...

if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found
    exit /b 1
)
echo [PASS] docker-compose.yml found

if not exist ".env" (
    echo [ERROR] .env file not found
    exit /b 1
)
echo [PASS] .env file found

REM Check Docker
docker --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker not found. Please install Docker.
    exit /b 1
)
echo [PASS] Docker available

docker-compose --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] docker-compose not found.
    exit /b 1
)
echo [PASS] docker-compose available

echo.

REM Start services
echo [INFO] Starting all services with docker-compose up...
docker-compose up -d

if errorlevel 1 (
    echo [ERROR] Failed to start services
    exit /b 1
)

echo [PASS] docker-compose up command executed
echo.

REM Wait for services
echo [INFO] Waiting for services to become healthy (timeout: 180s)...
echo.

set elapsed=0
:wait_loop

REM Check services
set all_healthy=1

docker ps --format "table {{.Names}}" | findstr "neurachat_postgres" >nul
if errorlevel 1 (
    set all_healthy=0
) else (
    docker exec neurachat_postgres pg_isready -U neurachat -d neurachat >nul 2>&1
    if errorlevel 1 set all_healthy=0
)

docker ps --format "table {{.Names}}" | findstr "neurachat_redis" >nul
if errorlevel 1 (
    set all_healthy=0
) else (
    docker exec neurachat_redis redis-cli -a neurachat_redis_dev ping >nul 2>&1
    if errorlevel 1 set all_healthy=0
)

docker ps --format "table {{.Names}}" | findstr "neurachat_chromadb" >nul
if errorlevel 1 (
    set all_healthy=0
)

docker ps --format "table {{.Names}}" | findstr "neurachat_api" >nul
if errorlevel 1 (
    set all_healthy=0
)

if !all_healthy! equ 1 (
    echo.
    echo [PASS] All services are healthy!
    goto services_ready
)

if !elapsed! gtr 180 (
    echo [WARN] Timeout waiting for services
    goto services_ready
)

set /a elapsed+=5
echo [WAIT] Elapsed: !elapsed!s...
timeout /t 5 /nobreak >nul
goto wait_loop

:services_ready
echo.
echo ================================================================================
echo Service Status
echo ================================================================================
echo.

docker ps --format "table {{.Names}}\t{{.Status}}" | findstr "neurachat"

echo.
echo ================================================================================
echo API Endpoints
echo ================================================================================
echo.

echo Testing API endpoints...
timeout /t 3 /nobreak >nul

curl -s http://localhost:8000/health >nul 2>&1
if errorlevel 1 (
    echo [!] Health endpoint not yet responding
) else (
    echo [PASS] Health endpoint responding
)

curl -s http://localhost:8000/ready >nul 2>&1
if errorlevel 1 (
    echo [!] Readiness endpoint not yet responding
) else (
    echo [PASS] Readiness endpoint responding
)

echo.
echo ================================================================================
echo Access Points
echo ================================================================================
echo.

echo API:        http://localhost:8000
echo Swagger:    http://localhost:8000/api/docs
echo Prometheus: http://localhost:9090
echo Grafana:    http://localhost:3001 (admin/admin)
echo Nginx:      http://localhost:80
echo.

echo Database access:
echo   Host:       localhost:5432
echo   User:       neurachat
echo   Database:   neurachat
echo.

echo To view logs:   docker-compose logs -f [service_name]
echo To stop:        docker-compose down
echo.

echo ================================================================================
echo Startup Complete
echo ================================================================================
echo.
