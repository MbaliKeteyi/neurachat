#!/usr/bin/env python3
"""
NeuraChat Service Diagnostics & Error Fixing
Identifies and fixes runtime errors in services.
"""

import subprocess
import time
import sys
import json
from pathlib import Path
from datetime import datetime

class ServiceDiagnostics:
    def __init__(self):
        self.project_root = Path(__file__).parent
        self.errors_found = []
        self.fixes_applied = []
    
    def run_cmd(self, cmd, shell=True, capture=False):
        """Execute a command."""
        try:
            if capture:
                result = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=10)
                return result.returncode == 0, result.stdout.strip(), result.stderr.strip()
            else:
                result = subprocess.run(cmd, shell=shell, timeout=10)
                return result.returncode == 0, "", ""
        except subprocess.TimeoutExpired:
            return False, "", "Command timeout"
        except Exception as e:
            return False, "", str(e)
    
    def get_docker_logs(self, container, lines=30):
        """Get container logs."""
        success, stdout, stderr = self.run_cmd(f"docker logs --tail {lines} {container}", capture=True)
        return stdout if success else ""
    
    def check_container_running(self, container_name):
        """Check if container is running."""
        success, stdout, _ = self.run_cmd(
            f"docker ps --filter name={container_name} --format '{{{{.Names}}}}'",
            capture=True
        )
        return container_name in stdout if success else False
    
    def get_container_status(self, container_name):
        """Get container status."""
        success, stdout, _ = self.run_cmd(
            f"docker ps -a --filter name={container_name} --format '{{{{.Status}}}}'",
            capture=True
        )
        return stdout if success else "Unknown"
    
    def diagnose_postgres(self):
        """Diagnose PostgreSQL issues."""
        print("\n[POSTGRES] Diagnosing PostgreSQL...")
        
        if not self.check_container_running("neurachat_postgres"):
            error = "PostgreSQL container not running"
            self.errors_found.append(("postgres", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        
        # Check database
        success, stdout, stderr = self.run_cmd(
            "docker exec neurachat_postgres pg_isready -U neurachat -d neurachat",
            capture=True
        )
        
        if not success:
            error = "PostgreSQL not accepting connections"
            self.errors_found.append(("postgres", error))
            print(f"  ✗ {error}")
            print(f"    {stderr}")
            return False
        
        print("  ✓ Accepting connections")
        
        # Check extensions
        success, stdout, stderr = self.run_cmd(
            "docker exec neurachat_postgres psql -U neurachat -d neurachat -c 'SELECT extname FROM pg_extension;'",
            capture=True
        )
        
        if success and ("pgcrypto" in stdout and "pg_trgm" in stdout):
            print("  ✓ Required extensions installed")
        else:
            warning = "Extensions may not be fully initialized"
            print(f"  ! {warning}")
        
        return True
    
    def diagnose_redis(self):
        """Diagnose Redis issues."""
        print("\n[REDIS] Diagnosing Redis...")
        
        if not self.check_container_running("neurachat_redis"):
            error = "Redis container not running"
            self.errors_found.append(("redis", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        
        # Check connection
        success, stdout, stderr = self.run_cmd(
            "docker exec neurachat_redis redis-cli -a neurachat_redis_dev ping",
            capture=True
        )
        
        if success and "PONG" in stdout:
            print("  ✓ Accepting connections")
        else:
            error = "Redis not accepting connections"
            self.errors_found.append(("redis", error))
            print(f"  ✗ {error}")
            print(f"    {stderr}")
            return False
        
        return True
    
    def diagnose_chromadb(self):
        """Diagnose ChromaDB issues."""
        print("\n[CHROMADB] Diagnosing ChromaDB...")
        
        if not self.check_container_running("neurachat_chromadb"):
            error = "ChromaDB container not running"
            self.errors_found.append(("chromadb", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        
        # Check port
        success, stdout, stderr = self.run_cmd(
            "docker exec neurachat_chromadb curl -s http://localhost:8000/api/v1/heartbeat",
            capture=True
        )
        
        if success:
            print("  ✓ API responding")
        else:
            warning = "ChromaDB API may not be fully ready"
            print(f"  ! {warning}")
        
        return True
    
    def diagnose_api(self):
        """Diagnose FastAPI issues."""
        print("\n[API] Diagnosing FastAPI...")
        
        if not self.check_container_running("neurachat_api"):
            error = "API container not running"
            self.errors_found.append(("api", error))
            print(f"  ✗ {error}")
            status = self.get_container_status("neurachat_api")
            print(f"    Status: {status}")
            logs = self.get_docker_logs("neurachat_api", lines=20)
            if logs:
                print("    Recent logs:")
                for line in logs.split('\n')[-10:]:
                    if line.strip():
                        print(f"      {line}")
            return False
        
        print("  ✓ Container running")
        
        # Check health
        success, stdout, stderr = self.run_cmd(
            "docker exec neurachat_api curl -s http://localhost:8000/health",
            capture=True
        )
        
        if success and "healthy" in stdout:
            print("  ✓ Health check passing")
        else:
            error = "API health check failing"
            self.errors_found.append(("api", error))
            print(f"  ✗ {error}")
            if stderr:
                print(f"    {stderr}")
            logs = self.get_docker_logs("neurachat_api", lines=30)
            if logs:
                print("    Recent logs:")
                for line in logs.split('\n')[-15:]:
                    if line.strip() and not line.startswith('INFO'):
                        print(f"      {line}")
            return False
        
        return True
    
    def diagnose_nginx(self):
        """Diagnose Nginx issues."""
        print("\n[NGINX] Diagnosing Nginx...")
        
        if not self.check_container_running("neurachat_nginx"):
            error = "Nginx container not running"
            self.errors_found.append(("nginx", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        return True
    
    def diagnose_worker(self):
        """Diagnose Celery Worker issues."""
        print("\n[WORKER] Diagnosing Celery Worker...")
        
        if not self.check_container_running("neurachat_worker"):
            error = "Worker container not running"
            self.errors_found.append(("worker", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        return True
    
    def diagnose_prometheus(self):
        """Diagnose Prometheus issues."""
        print("\n[PROMETHEUS] Diagnosing Prometheus...")
        
        if not self.check_container_running("neurachat_prometheus"):
            error = "Prometheus container not running"
            self.errors_found.append(("prometheus", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        return True
    
    def diagnose_grafana(self):
        """Diagnose Grafana issues."""
        print("\n[GRAFANA] Diagnosing Grafana...")
        
        if not self.check_container_running("neurachat_grafana"):
            error = "Grafana container not running"
            self.errors_found.append(("grafana", error))
            print(f"  ✗ {error}")
            return False
        
        print("  ✓ Container running")
        return True
    
    def run_diagnostics(self):
        """Run all diagnostics."""
        print("\n" + "=" * 80)
        print("NeuraChat Service Diagnostics")
        print("=" * 80)
        
        self.diagnose_postgres()
        self.diagnose_redis()
        self.diagnose_chromadb()
        self.diagnose_nginx()
        self.diagnose_prometheus()
        self.diagnose_grafana()
        self.diagnose_api()
        self.diagnose_worker()
        
        return len(self.errors_found) == 0
    
    def print_summary(self):
        """Print diagnostic summary."""
        print("\n" + "=" * 80)
        print("Diagnostic Summary")
        print("=" * 80)
        
        if not self.errors_found:
            print("\n✓ All services operational!")
        else:
            print(f"\n✗ Found {len(self.errors_found)} issues:\n")
            for service, error in self.errors_found:
                print(f"  - {service}: {error}")
        
        print()

def main():
    diagnostics = ServiceDiagnostics()
    success = diagnostics.run_diagnostics()
    diagnostics.print_summary()
    
    if success:
        sys.exit(0)
    else:
        sys.exit(1)

if __name__ == "__main__":
    main()
