@echo off
REM NeuraChat Build Testing Script (Windows)
REM Run this to verify the build is complete and successful

setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ======================================================================
echo NeuraChat Build Verification Script (Windows)
echo ======================================================================
echo.

set TESTS_PASSED=0
set TESTS_FAILED=0

REM ========================================================================
echo === 1. Configuration Verification ===
echo.

REM Check .env
if exist ".env" (
    echo [PASS] .env file found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] .env file not found
    set /a TESTS_FAILED+=1
)

REM Check alembic.ini
if exist "backend\alembic.ini" (
    echo [PASS] alembic.ini found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] alembic.ini not found
    set /a TESTS_FAILED+=1
)

REM Check alembic/env.py
if exist "backend\alembic\env.py" (
    echo [PASS] alembic/env.py found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] alembic/env.py not found
    set /a TESTS_FAILED+=1
)

REM Check requirements.txt
if exist "backend\requirements.txt" (
    for /F %%A in ('find /V /C "" ^< "backend\requirements.txt"') do (
        set REQ_COUNT=%%A
    )
    echo [PASS] requirements.txt found (!REQ_COUNT! packages)
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] requirements.txt not found
    set /a TESTS_FAILED+=1
)

echo.
echo === 2. Infrastructure Verification ===
echo.

REM Check docker-compose.yml
if exist "docker-compose.yml" (
    echo [PASS] docker-compose.yml found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] docker-compose.yml not found
    set /a TESTS_FAILED+=1
)

REM Check Dockerfile
if exist "infrastructure\docker\Dockerfile.api" (
    echo [PASS] Dockerfile.api found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] Dockerfile.api not found
    set /a TESTS_FAILED+=1
)

REM Check nginx.conf
if exist "infrastructure\nginx\nginx.conf" (
    echo [PASS] nginx.conf found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] nginx.conf not found
    set /a TESTS_FAILED+=1
)

REM Check prometheus.yml
if exist "infrastructure\docker\prometheus\prometheus.yml" (
    echo [PASS] prometheus.yml found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] prometheus.yml not found
    set /a TESTS_FAILED+=1
)

echo.
echo === 3. Validator Scripts ===
echo.

REM Check build validator
if exist "backend\validate_build.py" (
    echo [PASS] validate_build.py found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] validate_build.py not found
    set /a TESTS_FAILED+=1
)

REM Check infrastructure validator
if exist "validate_infrastructure.py" (
    echo [PASS] validate_infrastructure.py found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] validate_infrastructure.py not found
    set /a TESTS_FAILED+=1
)

echo.
echo === 4. Python Structure ===
echo.

REM Check core modules
for %%F in (
    "backend\app\core\config.py"
    "backend\app\core\security.py"
    "backend\app\core\redis.py"
    "backend\app\db\session.py"
    "backend\app\db\models\models.py"
) do (
    if exist %%F (
        echo [PASS] %%~nF found
        set /a TESTS_PASSED+=1
    ) else (
        echo [FAIL] %%~nF not found
        set /a TESTS_FAILED+=1
    )
)

echo.
echo === 5. Tests ===
echo.

REM Check unit tests
if exist "backend\tests\unit\test_unit.py" (
    echo [PASS] unit tests found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] unit tests not found
    set /a TESTS_FAILED+=1
)

REM Check integration tests
if exist "backend\tests\integration\test_integration.py" (
    echo [PASS] integration tests found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] integration tests not found
    set /a TESTS_FAILED+=1
)

REM Check pytest config
if exist "backend\pytest.ini" (
    echo [PASS] pytest.ini found
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] pytest.ini not found
    set /a TESTS_FAILED+=1
)

echo.
echo === 6. Documentation ===
echo.

for %%D in (
    "README.md"
    "BUILD_FIXES_REPORT.md"
    "BUILD_STATUS.md"
    "FIXES_SUMMARY.md"
) do (
    if exist %%D (
        for /F %%S in ('powershell -Command "(Get-Item %%D).Length"') do (
            set /A KB=%%S/1024
            echo [PASS] %%D found (!KB! KB^)
        )
        set /a TESTS_PASSED+=1
    ) else (
        echo [FAIL] %%D not found
        set /a TESTS_FAILED+=1
    )
)

echo.
echo === 7. Critical Checks ===
echo.

REM Check Python syntax
python -m py_compile backend\app\main.py >nul 2>&1
if %errorlevel% equ 0 (
    echo [PASS] main.py syntax valid
    set /a TESTS_PASSED+=1
) else (
    echo [FAIL] main.py syntax error
    set /a TESTS_FAILED+=1
)

echo.
echo ======================================================================
echo SUMMARY
echo ======================================================================
echo.
echo Tests Passed: %TESTS_PASSED%
echo Tests Failed: %TESTS_FAILED%
echo.

if %TESTS_FAILED% equ 0 (
    echo [SUCCESS] All checks passed! Build is ready for testing.
    exit /b 0
) else (
    echo [ERROR] Some checks failed. See above for details.
    exit /b 1
)
