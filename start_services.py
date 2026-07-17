#!/usr/bin/env python3
"""
NeuraChat Docker Services Startup & Verification
Starts all services and verifies they are operational.
"""

import subprocess
import time
import sys
import requests
import json
from pathlib import Path
from datetime import datetime

# Configuration
PROJECT_ROOT = Path(__file__).parent
COMPOSE_FILE = PROJECT_ROOT / "docker-compose.yml"
ENV_FILE = PROJECT_ROOT / ".env"
TIMEOUT = 180  # 3 minutes for all services to start
CHECK_INTERVAL = 5  # Check every 5 seconds

# Service configurations
SERVICES = {
    "postgres": {
        "container": "neurachat_postgres",
        "port": 5432,
        "health_cmd": "docker exec neurachat_postgres pg_isready -U neurachat -d neurachat",
        "description": "PostgreSQL Database"
    },
    "redis": {
        "container": "neurachat_redis",
        "port": 6379,
        "health_cmd": "docker exec neurachat_redis redis-cli -a neurachat_redis_dev ping",
        "description": "Redis Cache"
    },
    "chromadb": {
        "container": "neurachat_chromadb",
        "port": 8001,
        "health_cmd": "curl -s http://localhost:8001/api/v1/heartbeat",
        "description": "ChromaDB Vector Store"
    },
    "prometheus": {
        "container": "neurachat_prometheus",
        "port": 9090,
        "health_cmd": "curl -s http://localhost:9090/-/healthy",
        "description": "Prometheus Metrics"
    },
    "grafana": {
        "container": "neurachat_grafana",
        "port": 3001,
        "health_cmd": "curl -s http://localhost:3001/api/health",
        "description": "Grafana Dashboard"
    },
    "nginx": {
        "container": "neurachat_nginx",
        "port": 80,
        "health_cmd": "curl -s http://localhost:80/health",
        "description": "Nginx Reverse Proxy"
    },
    "api": {
        "container": "neurachat_api",
        "port": 8000,
        "health_cmd": "curl -s http://localhost:8000/health",
        "description": "NeuraChat FastAPI"
    },
    "worker": {
        "container": "neurachat_worker",
        "port": None,
        "health_cmd": "docker ps | grep neurachat_worker",
        "description": "Celery Worker"
    }
}

# Color output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'

def log_info(msg):
    print(f"{BLUE}[INFO]{RESET} {msg}")

def log_success(msg):
    print(f"{GREEN}[✓]{RESET} {msg}")

def log_error(msg):
    print(f"{RED}[✗]{RESET} {msg}")

def log_warning(msg):
    print(f"{YELLOW}[!]{RESET} {msg}")

def run_command(cmd, shell=True, capture=False):
    """Run a shell command."""
    try:
        if capture:
            result = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=10)
            return result.returncode == 0, result.stdout.strip()
        else:
            result = subprocess.run(cmd, shell=shell, timeout=10)
            return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False, "" if capture else False
    except Exception as e:
        return False, str(e) if capture else False

def docker_ps():
    """Get list of running containers."""
    success, output = run_command("docker ps --format '{{.Names}}'", capture=True)
    if success:
        return [line.strip() for line in output.split('\n') if line.strip()]
    return []

def docker_logs(container, lines=20):
    """Get container logs."""
    success, output = run_command(f"docker logs --tail {lines} {container}", capture=True)
    if success:
        return output
    return ""

def check_service_health(service_name, service_info):
    """Check if a service is healthy."""
    try:
        success, output = run_command(service_info["health_cmd"], capture=True)
        return success
    except:
        return False

def wait_for_services(timeout=TIMEOUT):
    """Wait for all services to become healthy."""
    start_time = time.time()
    all_healthy = False
    
    log_info(f"Waiting for services to become healthy (timeout: {timeout}s)...")
    print()
    
    while time.time() - start_time < timeout:
        elapsed = int(time.time() - start_time)
        running = docker_ps()
        
        # Check each service
        results = {}
        for service_name, service_info in SERVICES.items():
            container = service_info["container"]
            if container in running:
                is_healthy = check_service_health(service_name, service_info)
                results[service_name] = is_healthy
            else:
                results[service_name] = False
        
        # Display status
        print(f"\r[{elapsed}s] ", end="", flush=True)
        for service_name, is_healthy in results.items():
            status = f"{GREEN}✓{RESET}" if is_healthy else f"{RED}✗{RESET}"
            print(f"{status} {service_name[:12]:<12}", end=" ", flush=True)
        
        # Check if all healthy
        if all(results.values()):
            all_healthy = True
            break
        
        time.sleep(CHECK_INTERVAL)
    
    print()  # Newline
    return all_healthy

def print_service_status():
    """Print status of all services."""
    print()
    log_info("Service Status:")
    print()
    
    running = docker_ps()
    
    for service_name, service_info in SERVICES.items():
        container = service_info["container"]
        description = service_info["description"]
        port = service_info["port"]
        
        if container in running:
            is_healthy = check_service_health(service_name, service_info)
            status_icon = f"{GREEN}✓{RESET}"
            status_text = "Running" if is_healthy else "Running (Unhealthy)"
            port_str = f":{port}" if port else "(no port)"
            
            log_success(f"{description:<30} {status_text:<20} localhost{port_str}")
        else:
            log_error(f"{description:<30} Not Running")
    
    print()

def verify_api_endpoints():
    """Verify API endpoints are responding."""
    print()
    log_info("Verifying API Endpoints:")
    print()
    
    endpoints = [
        ("GET", "/health", "Health Check"),
        ("GET", "/ready", "Readiness Check"),
        ("GET", "/api/v1/auth/me", "Current User (requires auth)"),
        ("GET", "/api/docs", "API Documentation"),
    ]
    
    base_url = "http://localhost:8000"
    
    for method, endpoint, description in endpoints:
        url = base_url + endpoint
        try:
            if method == "GET":
                response = requests.get(url, timeout=5)
                if response.status_code in [200, 401, 422]:  # 401 expected for /auth/me
                    log_success(f"{description:<30} {response.status_code} OK")
                else:
                    log_warning(f"{description:<30} {response.status_code}")
            elif method == "POST":
                response = requests.post(url, timeout=5)
                if response.status_code in [200, 201, 401, 422]:
                    log_success(f"{description:<30} {response.status_code} OK")
                else:
                    log_warning(f"{description:<30} {response.status_code}")
        except requests.exceptions.ConnectionError:
            log_error(f"{description:<30} Connection Refused")
        except Exception as e:
            log_error(f"{description:<30} {str(e)}")
    
    print()

def print_service_logs():
    """Print logs from critical services."""
    print()
    log_info("Critical Service Logs (last 10 lines):")
    print()
    
    critical_services = ["api", "postgres", "redis", "chromadb"]
    
    for service in critical_services:
        service_info = SERVICES[service]
        container = service_info["container"]
        
        print(f"{YELLOW}--- {service_info['description']} ({container}) ---{RESET}")
        logs = docker_logs(container, lines=10)
        if logs:
            # Print only last 5 lines to save space
            lines = logs.split('\n')[-5:]
            for line in lines:
                if line.strip():
                    print(f"  {line}")
        else:
            print(f"  {RED}(no logs available){RESET}")
        print()

def main():
    """Main execution."""
    print()
    print("=" * 80)
    print("NeuraChat Docker Services - Startup & Verification")
    print("=" * 80)
    print()
    
    # Check prerequisites
    log_info("Checking prerequisites...")
    
    if not COMPOSE_FILE.exists():
        log_error(f"docker-compose.yml not found: {COMPOSE_FILE}")
        sys.exit(1)
    
    if not ENV_FILE.exists():
        log_error(f".env file not found: {ENV_FILE}")
        sys.exit(1)
    
    log_success("docker-compose.yml found")
    log_success(".env file found")
    
    # Check Docker
    success, _ = run_command("docker --version", capture=True)
    if not success:
        log_error("Docker not found. Please install Docker.")
        sys.exit(1)
    log_success("Docker available")
    
    success, _ = run_command("docker-compose --version", capture=True)
    if not success:
        log_error("docker-compose not found.")
        sys.exit(1)
    log_success("docker-compose available")
    
    print()
    
    # Start services
    log_info("Starting all services with docker-compose up...")
    success = run_command(f"cd {PROJECT_ROOT} && docker-compose up -d")
    
    if not success:
        log_error("Failed to start services")
        sys.exit(1)
    
    log_success("docker-compose up command executed")
    print()
    
    # Wait for services
    all_healthy = wait_for_services(TIMEOUT)
    print()
    
    if not all_healthy:
        log_warning("Some services did not become healthy within timeout")
    
    # Print status
    print_service_status()
    
    # Verify API
    verify_api_endpoints()
    
    # Print logs
    print_service_logs()
    
    # Final status
    print()
    print("=" * 80)
    log_success("Services startup complete!")
    print("=" * 80)
    print()
    print("Access points:")
    print(f"  API:        http://localhost:8000")
    print(f"  Swagger:    http://localhost:8000/api/docs")
    print(f"  Prometheus: http://localhost:9090")
    print(f"  Grafana:    http://localhost:3001 (admin/admin)")
    print(f"  Nginx:      http://localhost:80")
    print()
    print("Database access:")
    print(f"  Host:       localhost:5432")
    print(f"  User:       neurachat")
    print(f"  Database:   neurachat")
    print()
    print("To view logs: docker-compose logs -f [service_name]")
    print("To stop services: docker-compose down")
    print()

if __name__ == "__main__":
    main()
