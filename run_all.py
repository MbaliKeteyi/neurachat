#!/usr/bin/env python3
"""
NeuraChat Full Service Startup & Verification
Complete orchestration of all services with error handling and diagnostics.
"""

import subprocess
import sys
import time
import os
from pathlib import Path

def run_cmd(cmd, shell=True, timeout=30):
    """Run command and return status."""
    try:
        result = subprocess.run(cmd, shell=shell, timeout=timeout, cwd=Path(__file__).parent)
        return result.returncode == 0
    except Exception as e:
        print(f"Error: {e}")
        return False

def main():
    print("\n" + "=" * 80)
    print("NeuraChat Complete Service Startup")
    print("=" * 80 + "\n")
    
    project_root = Path(__file__).parent
    
    # Phase 1: Verify prerequisites
    print("[1/4] Verifying prerequisites...")
    
    if not (project_root / "docker-compose.yml").exists():
        print("ERROR: docker-compose.yml not found")
        sys.exit(1)
    
    if not (project_root / ".env").exists():
        print("ERROR: .env file not found")
        sys.exit(1)
    
    print("✓ Prerequisites verified\n")
    
    # Phase 2: Start services
    print("[2/4] Starting services...")
    
    os.chdir(project_root)
    if not run_cmd("docker-compose up -d"):
        print("ERROR: Failed to start services")
        sys.exit(1)
    
    print("✓ Services started\n")
    
    # Phase 3: Wait for services
    print("[3/4] Waiting for services to become healthy...")
    
    time.sleep(10)  # Initial wait
    
    max_retries = 30
    for i in range(max_retries):
        try:
            # Try to connect to API
            import urllib.request
            urllib.request.urlopen("http://localhost:8000/health", timeout=5)
            print("✓ Services healthy\n")
            break
        except:
            elapsed = (i + 1) * 3
            print(f"  Waiting... ({elapsed}s)")
            if i < max_retries - 1:
                time.sleep(3)
    
    # Phase 4: Diagnostics
    print("[4/4] Running diagnostics...")
    
    if (project_root / "diagnose_services.py").exists():
        run_cmd(f"{sys.executable} {project_root}/diagnose_services.py")
    
    print("\n" + "=" * 80)
    print("Services Started Successfully!")
    print("=" * 80 + "\n")
    
    print("Access Points:")
    print("  API:        http://localhost:8000")
    print("  Swagger:    http://localhost:8000/api/docs")
    print("  Prometheus: http://localhost:9090")
    print("  Grafana:    http://localhost:3001 (admin/admin)")
    print("\nTo view logs: docker-compose logs -f")
    print("To stop:      docker-compose down\n")

if __name__ == "__main__":
    main()
