#!/usr/bin/env python
"""
NeuraChat Build Validator
Validates all critical imports and configuration without running servers.
"""

import sys
import traceback
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))


def validate_imports():
    """Validate all critical imports."""
    errors = []
    
    tests = [
        ("app.core.config", ["settings"]),
        ("app.core.security", ["hash_password", "create_access_token"]),
        ("app.core.redis", ["cache", "get_redis", "check_redis_connection"]),
        ("app.core.logging", ["setup_logging"]),
        ("app.core.middleware", ["RequestIDMiddleware", "RateLimitMiddleware"]),
        ("app.core.events", ["startup_handler", "shutdown_handler"]),
        ("app.db.session", ["engine", "get_db", "create_tables"]),
        ("app.db.models.models", ["Base", "User", "Conversation", "Message"]),
        ("app.schemas.schemas", ["TokenResponse", "ChatMessageRequest"]),
        ("app.services.ai.llm", ["llm_service"]),
        ("app.services.ai.chroma", ["chroma_service"]),
        ("app.services.ai.cache", ["warm_up_cache"]),
        ("app.api.v1.router", ["api_router"]),
        ("app.main", ["app", "create_application"]),
    ]
    
    for module_name, exports in tests:
        try:
            module = __import__(module_name, fromlist=exports)
            for export in exports:
                if not hasattr(module, export):
                    errors.append(f"✗ {module_name} missing export: {export}")
                else:
                    print(f"✓ {module_name}.{export}")
        except Exception as e:
            errors.append(f"✗ Failed to import {module_name}: {str(e)}")
            traceback.print_exc()
    
    return errors


def validate_config():
    """Validate configuration loading."""
    try:
        from app.core.config import settings
        
        required_settings = [
            "ENVIRONMENT",
            "SECRET_KEY",
            "DATABASE_URL",
            "REDIS_URL",
            "OPENAI_API_KEY",
            "CHROMA_HOST",
        ]
        
        errors = []
        for setting in required_settings:
            if not hasattr(settings, setting):
                errors.append(f"✗ Missing setting: {setting}")
            else:
                value = getattr(settings, setting)
                if setting == "OPENAI_API_KEY" and "sk-test" not in value:
                    print(f"✓ {setting} configured (value present)")
                else:
                    print(f"✓ {setting} = {str(value)[:50]}...")
        
        return errors
    except Exception as e:
        return [f"✗ Config validation failed: {str(e)}"]


def validate_database_models():
    """Validate all database models."""
    try:
        from app.db.models.models import Base
        
        # Check all tables are defined
        tables = Base.metadata.tables.keys()
        required_tables = [
            "users",
            "conversations",
            "messages",
            "memories",
            "documents",
            "usage_records",
        ]
        
        errors = []
        for table in required_tables:
            if table in tables:
                print(f"✓ Table defined: {table}")
            else:
                errors.append(f"✗ Missing table: {table}")
        
        print(f"\n✓ Total tables defined: {len(tables)}")
        return errors
    except Exception as e:
        return [f"✗ Model validation failed: {str(e)}"]


def validate_alembic():
    """Validate Alembic migration setup."""
    try:
        alembic_ini = Path(__file__).parent / "alembic.ini"
        env_py = Path(__file__).parent / "alembic" / "env.py"
        versions_dir = Path(__file__).parent / "alembic" / "versions"
        
        errors = []
        if alembic_ini.exists():
            print(f"✓ alembic.ini exists")
        else:
            errors.append("✗ alembic.ini missing")
        
        if env_py.exists():
            print(f"✓ alembic/env.py exists")
        else:
            errors.append("✗ alembic/env.py missing")
        
        if versions_dir.exists():
            print(f"✓ alembic/versions exists")
        else:
            errors.append("✗ alembic/versions missing")
        
        return errors
    except Exception as e:
        return [f"✗ Alembic validation failed: {str(e)}"]


def validate_requirements():
    """Validate requirements.txt."""
    try:
        req_file = Path(__file__).parent / "requirements.txt"
        if not req_file.exists():
            return ["✗ requirements.txt not found"]
        
        with open(req_file) as f:
            lines = f.readlines()
        
        required_packages = [
            "fastapi",
            "sqlalchemy",
            "redis",
            "openai",
            "chromadb",
            "celery",
            "pydantic",
            "pytest",
        ]
        
        errors = []
        found = set()
        for line in lines:
            for pkg in required_packages:
                if line.lower().startswith(pkg):
                    found.add(pkg)
        
        for pkg in required_packages:
            if pkg in found:
                print(f"✓ {pkg} in requirements.txt")
            else:
                errors.append(f"✗ {pkg} not in requirements.txt")
        
        print(f"\n✓ Total requirements: {len(lines)}")
        return errors
    except Exception as e:
        return [f"✗ Requirements validation failed: {str(e)}"]


def main():
    """Run all validations."""
    print("=" * 70)
    print("NeuraChat Build Validator")
    print("=" * 70)
    
    all_errors = []
    
    print("\n[1] Validating imports...")
    all_errors.extend(validate_imports())
    
    print("\n[2] Validating configuration...")
    all_errors.extend(validate_config())
    
    print("\n[3] Validating database models...")
    all_errors.extend(validate_database_models())
    
    print("\n[4] Validating Alembic migrations...")
    all_errors.extend(validate_alembic())
    
    print("\n[5] Validating requirements...")
    all_errors.extend(validate_requirements())
    
    print("\n" + "=" * 70)
    if all_errors:
        print(f"❌ Build validation FAILED with {len(all_errors)} error(s):")
        for error in all_errors:
            print(f"  {error}")
        sys.exit(1)
    else:
        print("✅ Build validation PASSED - All checks successful!")
        sys.exit(0)


if __name__ == "__main__":
    main()
